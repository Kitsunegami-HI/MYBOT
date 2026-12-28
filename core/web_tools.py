"""联网工具：网页搜索与读取网页正文。

失败时一律返回以「失败：」开头的说明，不向外抛异常；这些函数是同步的，由调用方放进线程执行。
"""
import ipaddress
import queue
import re
import socket
import threading
import time
from datetime import date
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import getproxies

import requests
from requests.adapters import HTTPAdapter
from urllib3 import HTTPConnectionPool, HTTPSConnectionPool

from . import tool_settings as settings

SEARCH_TIMEOUT = 8
SEARCH_DEADLINE = 18        # 所有搜索服务加起来的上限，要小于工作模式每次工具调用的 20 秒
PAGE_TIMEOUT = 8
PAGE_DEADLINE = 15
MAX_PAGE_BYTES = 2 * 1024 * 1024
CACHE_SECONDS = 600
USER_AGENT = "Mozilla/5.0 (compatible; MyBot/1.0)"

_cache: dict = {}
_usage = {"day": None, "count": 0}
_lock = threading.Lock()


class SearchError(Exception):
    """可以直接展示给用户的搜索失败原因（不含密钥和请求地址）。"""


# ==================== 搜索 ====================

def _proxies():
    proxy = settings.top("proxy")
    return {"http": proxy, "https": proxy} if proxy else None


def _json(response, provider: str) -> dict:
    reasons = {401: "API Key 无效", 402: "额度或余额不足", 403: "没有权限或余额不足",
               429: "请求太频繁或额度用完", 432: "本月额度用完", 433: "付费额度达到上限"}
    if response.status_code != 200:
        raise SearchError(f"{provider} {reasons.get(response.status_code, f'返回 HTTP {response.status_code}')}")
    try:
        data = response.json()
    except ValueError:
        raise SearchError(f"{provider} 返回的不是 JSON")
    if not isinstance(data, dict):
        raise SearchError(f"{provider} 返回格式不对")
    return data


def _tavily(query: str, count: int, seconds: float) -> list:
    key = settings.secret("web_search", "tavily_api_key", "MYBOT_TAVILY_API_KEY")
    data = _json(requests.post(
        "https://api.tavily.com/search", headers={"Authorization": f"Bearer {key}"},
        json={"query": query, "max_results": count, "search_depth": "basic"},
        timeout=seconds, proxies=_proxies()), "Tavily")
    return [(r.get("title"), r.get("url"), r.get("content")) for r in data.get("results") or []]


def _bocha(query: str, count: int, seconds: float) -> list:
    key = settings.secret("web_search", "bocha_api_key", "MYBOT_BOCHA_API_KEY")
    data = _json(requests.post(
        "https://api.bocha.cn/v1/web-search", headers={"Authorization": f"Bearer {key}"},
        json={"query": query, "count": count, "summary": True, "freshness": "noLimit"},
        timeout=seconds, proxies=_proxies()), "博查")
    pages = ((data.get("data") or {}).get("webPages") or {}).get("value") or []
    return [(r.get("name"), r.get("url"), r.get("summary") or r.get("snippet")) for r in pages]


def _searxng(query: str, count: int, seconds: float) -> list:
    base = str(settings.option("web_search", "searxng_url", "")).rstrip("/")
    data = _json(requests.get(base + "/search", params={"q": query, "format": "json"},
                              timeout=seconds), "SearXNG")
    return [(r.get("title"), r.get("url"), r.get("content")) for r in data.get("results") or []][:count]


def _is_link(url) -> bool:
    return str(url or "").startswith(("http://", "https://"))


def _ddgs(query: str, count: int, seconds: float) -> list:
    try:
        try:
            from ddgs import DDGS          # duckduckgo_search 已改名为 ddgs，旧包不再更新
        except ImportError:
            from duckduckgo_search import DDGS
    except ImportError:
        raise SearchError("缺少依赖 ddgs，请运行 pip install -r requirements.txt")
    # ddgs 自己不读系统代理，这里补上（Windows 会读系统设置里的代理）
    proxy = settings.top("proxy") or getproxies().get("https") or None

    def fetch():
        failure = None
        # 个别来源会返回 /go/... 这种残缺网址，多取一些再过滤；一条能用的都没有就换几个固定来源
        for backend in ("auto", "duckduckgo,brave,mojeek"):
            try:
                rows = DDGS(proxy=proxy, timeout=5).text(query, region="cn-zh", max_results=count * 3, backend=backend)
            except Exception as error:
                if "No results" not in str(error):
                    failure = SearchError(f"免费搜索引擎连不上（{type(error).__name__}）")
                continue
            usable = [(r.get("title"), r.get("href"), r.get("body")) for r in rows if _is_link(r.get("href"))]
            if usable:
                return usable
        if failure:
            raise failure
        return []

    # ddgs 会分批等多个引擎，全连不上时总时间远超它的 timeout 参数，所以在这里统一限时
    box = queue.Queue()

    def work():
        try:
            box.put((fetch(), None))
        except Exception as error:
            box.put((None, error))

    threading.Thread(target=work, daemon=True, name="ddgs-search").start()
    try:
        rows, error = box.get(timeout=seconds)
    except queue.Empty:
        raise SearchError("免费搜索引擎连不上（超时）")
    if error:
        raise error
    return rows


# 名称 -> (显示名, 实现, 是否已配置, 怎么配置)
PROVIDERS = {
    "bocha": ("博查", _bocha,
              lambda: bool(settings.secret("web_search", "bocha_api_key", "MYBOT_BOCHA_API_KEY")),
              "在 config/.env 写 MYBOT_BOCHA_API_KEY=你的key，然后重启"),
    "tavily": ("Tavily", _tavily,
               lambda: bool(settings.secret("web_search", "tavily_api_key", "MYBOT_TAVILY_API_KEY")),
               "在 config/.env 写 MYBOT_TAVILY_API_KEY=你的key，然后重启"),
    "searxng": ("SearXNG", _searxng,
                lambda: bool(settings.option("web_search", "searxng_url")),
                "在 agents.yaml 填 tools.web_search.searxng_url"),
    "ddgs": ("ddgs 免费搜索", _ddgs, lambda: True, "免 key"),
}


def _provider_order() -> tuple:
    """返回 (要依次尝试的搜索服务, 配置问题)。"""
    chosen = str(settings.option("web_search", "provider", "auto")).lower()
    if chosen == "auto":
        return [n for n in PROVIDERS if PROVIDERS[n][2]()], ""
    if chosen not in PROVIDERS:
        return [], f"不认识的搜索服务 {chosen}，可选 auto / {' / '.join(PROVIDERS)}"
    label, _, ready, how = PROVIDERS[chosen]
    if not ready():
        return [], f"选了 {label} 但还没配置：{how}"
    fallback = settings.option("web_search", "fallback", True) is not False
    return [chosen] + (["ddgs"] if fallback and chosen != "ddgs" else []), ""


def search_status() -> str:
    order, problem = _provider_order()
    if problem:
        return problem
    names = " → ".join(PROVIDERS[n][0] for n in order)
    return names + ("（没有配 key，国内网络可能连不上）" if order == ["ddgs"] else "")


def _take_quota() -> bool:
    limit = settings.number("web_search", "daily_limit", 200, 0, 1000000)
    with _lock:
        if _usage["day"] != date.today():
            _usage.update(day=date.today(), count=0)
        if limit and _usage["count"] >= limit:
            return False
        _usage["count"] += 1
        return True


def web_search(query: str) -> str:
    query = str(query or "").strip()[:200]
    if not query:
        return "失败：搜索词为空"
    if not settings.tool_enabled("web_search"):
        return "失败：联网搜索已在配置里关闭（tools.web_search.enabled）"
    order, problem = _provider_order()
    if problem:
        return f"失败：{problem}"
    count = settings.number("web_search", "max_results", 5, 1, 10)
    cache_key = (query, count, tuple(order))
    with _lock:
        hit = _cache.get(cache_key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    if not _take_quota():
        return "失败：今天的搜索次数用完了（tools.web_search.daily_limit）"
    errors = []
    deadline = time.monotonic() + SEARCH_DEADLINE
    for name in order:
        label, search = PROVIDERS[name][:2]
        left = deadline - time.monotonic()
        if left < 2:
            errors.append("时间不够，没再尝试其他搜索服务")
            break
        try:
            rows = search(query, count, min(left, 12 if name == "ddgs" else SEARCH_TIMEOUT))
        except SearchError as error:
            errors.append(str(error))
            continue
        except requests.RequestException as error:
            errors.append(f"{label} 连不上（{type(error).__name__}）")
            continue
        except Exception as error:
            errors.append(f"{label} 返回内容无法解析（{type(error).__name__}）")
            continue
        rows = [r for r in rows if _is_link(r[1])]
        if not rows:
            continue
        lines = [f"{i}. {title or '无标题'}\n   {' '.join(str(body or '').split())[:400]}\n   {url}"
                 for i, (title, url, body) in enumerate(rows[:count], 1)]
        text = f"搜索结果（来源 {label}）：\n" + "\n\n".join(lines)
        with _lock:
            if len(_cache) >= 100:
                _cache.clear()
            _cache[cache_key] = (time.monotonic(), text)
        return text
    if errors:
        tip = "" if any(PROVIDERS[n][2]() for n in ("bocha", "tavily", "searxng")) else \
            "。建议配置博查或 Tavily 的 key，见 docs/TOOLS_AND_SKILLS.md"
        return "失败：" + "；".join(errors) + tip
    return f"未找到关于 '{query}' 的搜索结果"


# ==================== 读取网页 ====================

class BlockedAddress(OSError):
    pass


_FAKE_IP = ipaddress.ip_network("198.18.0.0/15")     # Clash 等代理软件的 fake-ip，不是真实内网
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _is_private(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or ip.sixtofour
        if ip in _NAT64:
            inner = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if inner:
            ip = inner
    if ip.version == 4 and ip in _FAKE_IP:
        return False
    return not ip.is_global or ip.is_multicast


def _public_addresses(host: str, port: int) -> list:
    addresses = [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    if not addresses or any(_is_private(a) for a in addresses):
        raise BlockedAddress("不能访问本机或内网地址")
    return sorted(dict.fromkeys(addresses), key=lambda a: ":" in a)      # IPv4 优先，很多网络没有 IPv6


def _guarded(pool_class):
    """连接时只连刚检查过的那几个 IP，避免检查之后域名又被解析到内网。"""
    base = pool_class.ConnectionCls

    class Connection(base):
        def _new_conn(self):
            name = self._dns_host
            addresses = _public_addresses(name, self.port)[:3]
            try:
                for address in addresses:
                    self._dns_host = address
                    try:
                        return super()._new_conn()
                    except Exception:
                        if address == addresses[-1]:
                            raise
            finally:
                self._dns_host = name

    return type("Guarded" + pool_class.__name__, (pool_class,), {"ConnectionCls": Connection})


class _GuardedAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _guarded(HTTPConnectionPool), "https": _guarded(HTTPSConnectionPool)}


def _check_url(url: str):
    parts = urlsplit(url)
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or parts.username is not None:
        raise ValueError("只支持普通的 http/https 网址")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        _public_addresses(host, port)
    except socket.gaierror:
        # 走代理时本机可能解析不了外网域名，交给代理；明显的内网名字仍然拒绝
        if "." not in host or host.endswith((".local", ".lan", ".internal", ".localhost", ".home")):
            raise BlockedAddress("不能访问本机或内网地址")


def _download(url: str) -> tuple:
    deadline = time.monotonic() + PAGE_DEADLINE
    with requests.Session() as session:
        session.mount("http://", _GuardedAdapter())
        session.mount("https://", _GuardedAdapter())
        session.auth = lambda request: request       # 不使用本机 .netrc 里的账号
        session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7"})
        for _ in range(6):
            _check_url(url)
            with session.get(url, timeout=PAGE_TIMEOUT, stream=True, allow_redirects=False,
                             proxies=_proxies()) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code != 200:
                    raise ValueError(f"网站返回 HTTP {response.status_code}")
                kind = response.headers.get("content-type", "").lower()
                if kind and not any(k in kind for k in ("text/", "html", "json", "xml")):
                    raise ValueError(f"不是网页或文本（{kind.split(';')[0]}）")
                body = bytearray()
                for chunk in response.iter_content(32768):
                    body += chunk
                    if len(body) >= MAX_PAGE_BYTES or time.monotonic() > deadline:
                        break
                return url, kind, bytes(body[:MAX_PAGE_BYTES])
    raise ValueError("跳转次数太多")


def _decode(body: bytes, kind: str) -> str:
    found = re.search(r"charset=[\"']?([\w-]+)", kind) or \
        re.search(r"charset=[\"']?([\w-]+)", body[:4096].decode("ascii", "ignore"), re.I)
    declared = found.group(1).lower() if found else ""
    if declared in ("gb2312", "gbk", "x-gbk"):
        declared = "gb18030"       # 声明 gb2312 的网页常混有它不包含的字，用超集解码才不会丢字
    for encoding in ([declared] if declared else []) + ["utf-8", "gb18030"]:
        try:
            # 大网页可能刚好截在一个字中间，末尾允许丢几个字节
            return body.decode(encoding, "ignore" if encoding == declared else "strict")
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "template"}
    BREAK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "section", "article"}

    def __init__(self):
        super().__init__()
        self.depth, self.parts = 0, []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


def extract_text(html: str) -> str:
    try:
        import trafilatura                 # 提取正文更干净；没装就用下面的简易版
        text = trafilatura.extract(html)
        if text:
            return text.strip()
    except Exception:
        pass
    parser = _TextParser()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def _jina(url: str) -> str:
    key = settings.secret("read_webpage", "jina_api_key", "MYBOT_JINA_API_KEY")
    response = requests.get("https://r.jina.ai/" + url, timeout=12, proxies=_proxies(),
                            headers={"Authorization": f"Bearer {key}"} if key else {})
    return response.text.strip() if response.status_code == 200 else ""


def read_webpage(url: str) -> str:
    if not settings.tool_enabled("read_webpage"):
        return "失败：读网页已在配置里关闭（tools.read_webpage.enabled）"
    url = str(url or "").strip()
    for code, char in (("&#44;", ","), ("&#91;", "["), ("&#93;", "]"), ("&amp;", "&")):
        url = url.replace(code, char)          # QQ 消息里的网址带转义
    if url and "://" not in url:
        url = "https://" + url
    limit = settings.number("read_webpage", "max_chars", 6000, 500, 20000)
    title, text, reason = "", "", "网页里没有可读的正文（可能要登录，或靠脚本加载）"
    try:
        url, kind, body = _download(url)
        text = _decode(body, kind)
        if "html" in kind or "<html" in text[:1000].lower():
            found = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
            title = unescape(" ".join(found.group(1).split()))[:120] if found else ""
            text = extract_text(text)
    except (BlockedAddress, ValueError) as error:
        # 内网地址、格式不对的网址不会再转给第三方
        return f"失败：{error}"
    except requests.RequestException as error:
        cause = str(error)
        if "本机或内网" in cause:
            return "失败：不能访问本机或内网地址"
        reason = f"网页打不开（{type(error).__name__}）"
    except Exception as error:
        reason = f"网页读取异常（{type(error).__name__}）"
    if len(text) < 80 and settings.option("read_webpage", "jina_fallback", False) is True:
        try:
            text = _jina(url) or text
        except requests.RequestException:
            pass
    if not text.strip():
        return f"失败：{reason}"
    more = "\n（正文较长，后面已截断）" if len(text) > limit else ""
    return f"网页正文\n标题：{title or '无'}\n网址：{url}\n\n{text[:limit]}{more}"


# ==================== 天气（Open-Meteo，免 key） ====================

_WMO = {0: "晴", 1: "大致晴朗", 2: "多云", 3: "阴", 45: "雾", 48: "雾凇", 51: "小毛毛雨", 53: "毛毛雨",
        55: "大毛毛雨", 56: "冻毛毛雨", 57: "冻毛毛雨", 61: "小雨", 63: "中雨", 65: "大雨", 66: "冻雨",
        67: "冻雨", 71: "小雪", 73: "中雪", 75: "大雪", 77: "米雪", 80: "阵雨", 81: "较强阵雨",
        82: "强阵雨", 85: "阵雪", 86: "强阵雪", 95: "雷雨", 96: "雷雨伴冰雹", 99: "强雷雨伴冰雹"}


def _find_place(city: str):
    """它的地名库里多数城市不带「市」字，且同名村镇很多：几种写法都试，取人口最多的。"""
    city = str(city or "").strip()
    main = re.match(r"(?:.{2,}?(?:省|自治区))?(.{2,}?)市", city)
    names = [city] + ([main.group(1)] if main else []) + [re.sub(r"(?<=..)[市县区]$", "", city)]
    best = None
    for name in dict.fromkeys(n for n in names if n):
        found = requests.get("https://geocoding-api.open-meteo.com/v1/search", timeout=4, proxies=_proxies(),
                             params={"name": name, "count": 10, "language": "zh"}).json().get("results") or []
        for place in found:
            if best is None or (place.get("population") or 0) > (best.get("population") or 0):
                best = place
        if best and (best.get("population") or 0) >= 100000:
            break
    return best


def open_meteo(city: str) -> str:
    try:
        place = _find_place(city)
        if not place:
            return f"失败：没找到城市 {city}，可以换成所在的地级市或英文名"
        data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=5, proxies=_proxies(), params={
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}).json()
        now, daily = data["current"], data["daily"]
        days = [f"{day}：{_WMO.get(code, '未知')}，{low}~{high}°C，降水概率 {rain}%" for day, code, low, high, rain in zip(
            daily["time"], daily["weather_code"], daily["temperature_2m_min"],
            daily["temperature_2m_max"], daily["precipitation_probability_max"])]
        where = "，".join(p for p in (place.get("name"), place.get("admin1"), place.get("country")) if p)
        return (f"{where} 当前天气：{_WMO.get(now['weather_code'], '未知')}，气温{now['temperature_2m']}°C，"
                f"体感{now['apparent_temperature']}°C，湿度{now['relative_humidity_2m']}%，"
                f"风速{now['wind_speed_10m']}km/h\n" + "\n".join(days) + "\n（数据 Open-Meteo.com）"
                + ("" if (place.get("population") or 0) >= 100000 else "\n注意：同名地点较多，请核对省份，不对就改查所在地级市"))
    except Exception as error:
        return f"失败：天气服务连不上或返回异常（{type(error).__name__}）"

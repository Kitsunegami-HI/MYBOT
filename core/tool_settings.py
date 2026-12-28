"""工具开关与配置：读取 agents.yaml 的 tools / skills 两节。没写的项用这里的默认值。"""
import os

_tools: dict = {}
_skills: dict = {}


def load(tools_section=None, skills_section=None):
    global _tools, _skills
    _tools = tools_section if isinstance(tools_section, dict) else {}
    _skills = skills_section if isinstance(skills_section, dict) else {}


def _switch(section: dict, name: str) -> bool:
    """支持 name: false 和 name: {enabled: false} 两种写法，默认开。"""
    value = section.get(name)
    if isinstance(value, dict):
        value = value.get("enabled")
    return str(value).strip().lower() not in ("false", "off", "no", "0")     # 带引号的 "false" 也算关


def tool_enabled(name: str) -> bool:
    # search_enabled 是旧文档里写过、但从未生效的开关，这里补上
    if name == "web_search" and _tools.get("search_enabled") is False:
        return False
    if name == "use_skill" and not _switch({"skills": _skills}, "skills"):
        return False
    return _switch(_tools, name)


def skill_enabled(name: str) -> bool:
    return _switch(_skills, name)


def top(key: str, default=None):
    value = _tools.get(key)
    return default if value in (None, "") else value


def option(name: str, key: str, default=None):
    section = _tools.get(name)
    value = section.get(key) if isinstance(section, dict) else None
    return default if value in (None, "") else value


def number(name: str, key: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(option(name, key, default))))
    except (TypeError, ValueError):
        return default


def secret(name: str, key: str, env: str) -> str:
    """密钥优先读 agents.yaml，没有再读环境变量（config/.env 启动时会载入环境变量）。"""
    return str(option(name, key, "") or os.environ.get(env, "")).strip().strip("\"'")

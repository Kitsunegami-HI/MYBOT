"""
表情选择：解析 AI 回复里的 {{expr:xxx}} 标签、按句子切分、关键词兜底识别情绪。

旧逻辑的问题（详见 docs/VRM_EXPRESSION.md）：
- 一条回复里多个 {{expr}} 会在同一瞬间依次设置，只有最后一个生效；
- 表情在文字生成完就切换，而语音要排队几秒后才开始播，表情和说话对不上；
- 流式路径会把 {{expr:happy}} 原样送进 TTS 念出来、原样发成 B 站弹幕；
- 关键词兜底是“第一个命中就返回”：“天气”里的“气”→ 生气、“可笑”→ 开心、“不开心”→ 开心。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# 逻辑表情名（与 vmc_client.EXPRESSIONS 的键一致）
BASIC = ("neutral", "happy", "angry", "sad", "relaxed", "surprised")

# 各种写法 → 逻辑名。AI 常写 joy / smile / 开心 / VRM0 预设名等
SYNONYMS = {
    "neutral": "neutral", "normal": "neutral", "calm": "neutral", "default": "neutral", "平静": "neutral", "默认": "neutral",
    "happy": "happy", "joy": "happy", "smile": "happy", "laugh": "happy", "开心": "happy", "高兴": "happy", "笑": "happy",
    "angry": "angry", "mad": "angry", "生气": "angry", "愤怒": "angry",
    "sad": "sad", "sorrow": "sad", "cry": "sad", "难过": "sad", "伤心": "sad", "哭": "sad",
    "relaxed": "relaxed", "fun": "relaxed", "relax": "relaxed", "放松": "relaxed", "温柔": "relaxed",
    "surprised": "surprised", "surprise": "surprised", "shock": "surprised", "wow": "surprised", "惊讶": "surprised", "吃惊": "surprised",
    # 扩展表情：交给 vmc_client / 网页按模型能力回落
    "excited": "excited", "兴奋": "excited", "confused": "confused", "困惑": "confused",
    "embarrassed": "embarrassed", "shy": "embarrassed", "blush": "embarrassed", "害羞": "embarrassed",
    "proud": "proud", "得意": "proud", "sleepy": "sleepy", "困": "sleepy",
    "love": "love", "喜欢": "love", "playful": "playful", "调皮": "playful",
    "disgusted": "disgusted", "厌恶": "disgusted", "fearful": "fearful", "害怕": "fearful",
    "determined": "determined", "认真": "determined",
}

TAG_RE = re.compile(r"\{\{\s*expr\s*[:：]\s*([^}:：]+?)\s*(?:[:：]\s*([0-9.]+)\s*)?\}\}", re.I)
ANY_TAG_RE = re.compile(r"\{\{\s*(?:expr|anim)\s*[:：][^}]*\}\}", re.I)
SENTENCE_RE = re.compile(r"[^。！？!?…\n~～]*[。！？!?…\n~～]+|[^。！？!?…\n~～]+$")


def normalize(name: str) -> Optional[str]:
    """把 AI 写的表情名规范成逻辑名；不认识返回 None（不切换，而不是强行回中性）"""
    if not name:
        return None
    key = str(name).strip().lower()
    return SYNONYMS.get(key) or SYNONYMS.get(str(name).strip())


# ---------- 动作标签 [wave] / [nod] ----------
# 参考 aituber-kit：AI 在回复里写 [wave]、[nod]，前端查表播放对应 .vrma。
# 只有登记过的标签才会被识别和去掉（[1]、[OK] 这类普通方括号文字原样保留）。
# 登记表来自 avatar_config.yaml 的 vrm.action_tags（标签 → 动作 ID），由 set_action_tags() 更新。
DEFAULT_ACTION_TAGS: Dict[str, str] = {
    "wave": "wave", "nod": "nod", "shake": "shake", "greet": "greet", "think": "think",
    "dance": "dance1", "挥手": "wave", "点头": "nod", "摇头": "shake",
}
ACTION_TAG_RE = re.compile(r"\[\s*([^\[\]\s{}]{1,24})\s*\]")
_MAX_ACTION_TAG_LEN = 28          # 流式过滤时 "[" 之后最多等多少字符
_action_tags: Dict[str, str] = dict(DEFAULT_ACTION_TAGS)


def set_action_tags(mapping) -> Dict[str, str]:
    """更新动作标签表（标签不区分大小写）。非法项忽略；传空/非字典则恢复默认表"""
    global _action_tags
    table: Dict[str, str] = {}
    if isinstance(mapping, dict):
        for k, v in mapping.items():
            k = str(k or "").strip().lower()
            v = str(v or "").strip()
            if k and v and ACTION_TAG_RE.fullmatch("[" + k + "]"):
                table[k] = v
    _action_tags = table or dict(DEFAULT_ACTION_TAGS)
    return dict(_action_tags)


def action_tags() -> Dict[str, str]:
    return dict(_action_tags)


def action_for_tag(tag: str) -> Optional[str]:
    """[wave] / wave → 动作 ID；没登记返回 None"""
    m = ACTION_TAG_RE.fullmatch(str(tag or "").strip())
    name = m.group(1) if m else str(tag or "").strip()
    return _action_tags.get(name.lower())


def find_actions(text: str) -> List[str]:
    """按出现顺序返回文本里已登记动作标签对应的动作 ID"""
    out = []
    for m in ACTION_TAG_RE.finditer(text or ""):
        a = _action_tags.get(m.group(1).lower())
        if a:
            out.append(a)
    return out


def _strip_action_tags(text: str) -> str:
    return ACTION_TAG_RE.sub(lambda m: "" if m.group(1).lower() in _action_tags else m.group(0), text or "")


def strip_tags(text: str) -> str:
    """去掉 {{expr}} / {{anim}} 和已登记的 [动作] 标签：这些都不能被念出来、不能出现在聊天文字里"""
    return _strip_action_tags(ANY_TAG_RE.sub("", text or ""))


@dataclass
class Segment:
    text: str                     # 已去掉标签的文本
    expression: Optional[str]     # 该段开始时要切换到的表情（None 表示保持）
    intensity: float = 1.0
    actions: List[str] = field(default_factory=list)   # 该段开始时要播放的动作 ID（来自 [wave] 等标签）


def split_by_expression(text: str, default_intensity: float = 1.0) -> Tuple[List[Segment], bool]:
    """
    按 {{expr}} 表情标签和 [wave] 动作标签把回复切成若干段：
    - 表情标签：该段从标签处开始使用该表情；
    - 动作标签：该段开始念的时候播放动作（标签在句末时，前一段念完才播放）。
    返回 (段列表, 是否有显式表情标签)。没有任何标签时返回一个 expression=None 的整段。
    """
    text = text or ""
    markers = []
    for m in TAG_RE.finditer(text):
        markers.append((m.start(), m.end(), "expr", m))
    for m in ACTION_TAG_RE.finditer(text):
        act = _action_tags.get(m.group(1).lower())
        if act:
            markers.append((m.start(), m.end(), "act", act))
    markers.sort(key=lambda x: x[0])
    has_expr = any(k == "expr" for _, _, k, _ in markers)
    if not markers:
        return [Segment(strip_tags(text), None)], False

    segs: List[Segment] = []
    cur = Segment("", None)
    pos = 0
    for st, en, kind, val in markers:
        if st < pos:          # 重叠（理论上不会出现）
            continue
        chunk = strip_tags(text[pos:st])
        if chunk:
            cur.text += chunk
        if kind == "expr":
            expr = normalize(val.group(1))
            try:
                inten = max(0.0, min(1.0, float(val.group(2)))) if val.group(2) else default_intensity
            except ValueError:
                inten = default_intensity
            if cur.text.strip():
                segs.append(cur)
                cur = Segment("", expr, inten)
            else:
                cur.expression, cur.intensity = expr, inten
        else:
            if cur.text.strip():
                segs.append(cur)
                cur = Segment("", None)
            cur.actions.append(val)
        pos = en
    cur.text += strip_tags(text[pos:])
    if cur.text.strip() or cur.actions:
        segs.append(cur)
    elif cur.expression and segs:
        # 句末的表情标签（后面没有文字）：作用于前一段
        segs[-1].expression, segs[-1].intensity = cur.expression, cur.intensity
    elif cur.expression:
        segs.append(cur)

    # 合并相邻段：后一段没有新表情、也没有动作时并入前一段，减少 TTS 切段
    merged: List[Segment] = []
    for s in segs:
        if merged and not s.actions and (s.expression is None or (
                s.expression == merged[-1].expression and s.intensity == merged[-1].intensity)):
            merged[-1].text += s.text
        else:
            merged.append(s)
    return merged, has_expr


# ---------- 关键词兜底 ----------
# (词, 分值)。分值越高越确定；单字词只给低分，避免“天气”“空气”被当成生气
_KEYWORDS = {
    "happy": [("哈哈", 2), ("嘻嘻", 2), ("嘿嘿", 1.5), ("开心", 2), ("高兴", 2), ("太好了", 2), ("好棒", 2),
              ("耶", 1), ("喜欢", 1), ("谢谢", 0.8), ("笑死", 1.5), ("♪", 1), ("✨", 0.8), ("^_^", 2), ("(*^", 2),
              ("～", 0.3), ("~", 0.3), ("喵~", 0.6)],
    "angry": [("生气", 2.5), ("可恶", 2), ("气死", 2.5), ("讨厌", 1.5), ("哼", 1), ("烦死", 2), ("闭嘴", 2),
              ("过分", 1.5), ("笨蛋", 1), ("不许", 1)],
    "sad": [("呜呜", 2.5), ("难过", 2), ("伤心", 2), ("哭", 1.5), ("可惜", 1), ("遗憾", 1.5), ("对不起", 1),
            ("抱歉", 0.8), ("唉", 1), ("委屈", 2), ("寂寞", 1.5)],
    "surprised": [("哇", 1.5), ("天哪", 2), ("天啊", 2), ("真的吗", 2), ("居然", 1.5), ("竟然", 1.5),
                  ("吓", 1.5), ("诶？", 1.5), ("欸", 1), ("什么？", 1.5), ("！？", 2), ("?!", 2)],
    "relaxed": [("放松", 1.5), ("舒服", 1.5), ("慢慢来", 1.5), ("没关系", 1.5), ("别担心", 1.5), ("晚安", 1.5),
                ("辛苦了", 1.5)],
    "embarrassed": [("害羞", 2.5), ("脸红", 2.5), ("才不是", 2), ("才没有", 2), ("讨厌啦", 2)],
}
# 词前出现这些字时视为否定：“不开心”“没生气”
_NEGATIONS = ("不", "没", "别", "不太", "没有", "并不")
# 否定后的反转：不开心→难过；没生气→不变
_NEGATED_TO = {"happy": "sad"}


def detect(text: str, threshold: float = 1.5) -> Tuple[Optional[str], float]:
    """
    关键词打分识别情绪。返回 (逻辑表情, 强度 0.4~1.0)。
    分数不够时返回 (None, 0)：保持当前表情或回到中性，而不是乱切。
    越靠后的句子权重越高（结尾通常是情绪落点），感叹号加分。
    """
    text = strip_tags(text or "")
    if not text.strip():
        return None, 0.0
    scores = {k: 0.0 for k in _KEYWORDS}
    n = len(text)
    for emo, words in _KEYWORDS.items():
        for w, base in words:
            start = 0
            while True:
                i = text.find(w, start)
                if i < 0:
                    break
                start = i + len(w)
                pre = text[max(0, i - 2):i]
                negated = any(pre.endswith(neg) for neg in _NEGATIONS)
                # “讨厌啦”“哼~”这类口癖在 embarrassed 里已单独计分，这里不重复给 angry
                if emo == "angry" and w in ("讨厌", "哼") and text[start:start + 1] in ("啦", "~", "～", "♪"):
                    continue
                pos_w = 0.7 + 0.6 * (i / max(1, n))          # 0.7(开头)~1.3(结尾)
                tail = text[start:start + 3]
                bang = 1.3 if ("！" in tail or "!" in tail) else 1.0
                s = base * pos_w * bang
                if negated:
                    tgt = _NEGATED_TO.get(emo)
                    if tgt:
                        scores[tgt] += s * 0.8
                    continue
                scores[emo] += s
    emo, best = max(scores.items(), key=lambda kv: kv[1])
    if best < threshold:
        return None, 0.0
    second = sorted(scores.values())[-2]
    if best - second < 0.5:     # 两种情绪势均力敌（例如“哈哈 可惜”）时不切换
        return None, 0.0
    intensity = max(0.4, min(1.0, 0.35 + best / 6.0))
    return emo, intensity


class StreamTagFilter:
    """
    流式输出时把 {{expr:..}} / {{anim:..}} / [wave] 这类标签从文字里去掉（标签可能被拆在多个 chunk 中）。
    feed() 返回可以安全输出的文本；flush() 返回剩余文本。
    未登记的方括号文字（如 [1]）原样放行。
    """

    def __init__(self):
        self._buf = ""

    def feed(self, chunk: str) -> str:
        self._buf += chunk or ""
        out = ""
        while True:
            i2 = self._buf.find("{{")
            i1 = self._buf.find("[")
            cands = [x for x in (i2, i1) if x >= 0]
            if not cands:
                # 末尾单个 "{" 可能是标签开头，先留着
                if self._buf.endswith("{"):
                    out += self._buf[:-1]
                    self._buf = "{"
                else:
                    out += self._buf
                    self._buf = ""
                return out
            i = min(cands)
            if i == i1:
                j = self._buf.find("]", i)
                if j < 0:
                    out += self._buf[:i]
                    self._buf = self._buf[i:]
                    if len(self._buf) > _MAX_ACTION_TAG_LEN or "\n" in self._buf:   # 不是标签，放行
                        out += self._buf[0]
                        self._buf = self._buf[1:]
                        continue
                    return out
                tag = self._buf[i:j + 1]
                m = ACTION_TAG_RE.fullmatch(tag)
                if m and m.group(1).lower() in _action_tags:
                    out += self._buf[:i]
                    self._buf = self._buf[j + 1:]
                else:
                    # 不是登记的标签：放行这个 "["，继续往后找（里面可能还嵌着别的标签）
                    out += self._buf[:i + 1]
                    self._buf = self._buf[i + 1:]
                continue
            j = self._buf.find("}}", i)
            if j < 0:
                out += self._buf[:i]
                self._buf = self._buf[i:]
                if len(self._buf) > 64:      # 不是标签，放行
                    out += self._buf
                    self._buf = ""
                return out
            tag = self._buf[i:j + 2]
            out += self._buf[:i] + ("" if ANY_TAG_RE.fullmatch(tag) else tag)
            self._buf = self._buf[j + 2:]

    def flush(self) -> str:
        rest, self._buf = self._buf, ""
        return strip_tags(rest)


def has_open_tag(text: str) -> bool:
    """文本末尾是否有还没收完整的标签（流式切句时用，避免把半个标签送进 TTS）"""
    text = text or ""
    i = text.rfind("{{")
    if i >= 0 and "}}" not in text[i:]:
        return True
    i = text.rfind("[")
    return i >= 0 and "]" not in text[i:] and len(text) - i <= _MAX_ACTION_TAG_LEN and "\n" not in text[i:]


def action_prompt_hint(tags: Optional[Dict[str, str]] = None) -> str:
    """告诉主 AI 可以用哪些动作标签（只列英文标签，避免提示词太长）"""
    names = [k for k in (tags or _action_tags) if k.isascii()]
    if not names:
        return ""
    return ("\n\n【动作指令】需要做动作时，在句子里插入方括号动作标签，可用：" + "、".join("[%s]" % n for n in names) +
            "。一条回复最多 2 个，标签不会被念出来，也不会显示给用户。例：[wave]你好呀！")


PROMPT_HINT = (
    "\n\n【表情指令】你有一个虚拟形象。可以在句子开头插入表情标签控制她的表情，"
    "格式 {{expr:名称}} 或 {{expr:名称:强度0~1}}，名称只能是 neutral、happy、angry、sad、relaxed、surprised 之一。"
    "情绪变化时再加，不要每句都加，一条回复最多 3 个。标签不会被念出来，也不会显示给用户。"
    "例：{{expr:surprised}}诶？真的吗！{{expr:happy:0.8}}那太好了~"
)

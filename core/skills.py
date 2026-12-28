"""技能：skills/<名字>/SKILL.md，写着「遇到这类任务该怎么一步步用工具」。
平时只把名字和一句话说明给模型，用到时才读全文。"""
import re
from pathlib import Path

import yaml

from . import tool_settings as settings

ROOT = Path(__file__).resolve().parent.parent / "skills"
MAX_CHARS = 6000
_cache = {"stamp": None, "skills": {}}


def _parse(file: Path):
    text = file.read_text(encoding="utf-8-sig")
    if not text.startswith("---"):
        raise ValueError("缺少开头的 --- 说明")
    head, body = text[3:].split("\n---", 1)
    info = yaml.safe_load(head)
    return str(info["description"]).strip()[:150], body.strip()[:MAX_CHARS]


def all_skills() -> dict:
    stamp = tuple((str(f), f.stat().st_mtime_ns) for f in sorted(ROOT.glob("*/SKILL.md")))
    if stamp != _cache["stamp"]:
        found = {}
        for name, _ in stamp:
            file = Path(name)
            try:
                found[file.parent.name] = _parse(file)
            except Exception as error:
                print(f"[技能] {file.parent.name} 格式不对，已跳过: {error}")
        _cache.update(stamp=stamp, skills=found)
    return _cache["skills"]


def enabled_skills() -> dict:
    return {n: s for n, s in all_skills().items() if settings.skill_enabled(n)}


def use_skill(name: str) -> str:
    skill = enabled_skills().get(str(name or "").strip())
    if skill is None:
        return f"失败：没有或未启用这个技能，可用：{'、'.join(enabled_skills()) or '无'}"
    return f"技能说明\n{skill[1]}"


def catalog() -> dict:
    """列出全部技能（包括关掉的）、步骤全文，以及步骤里提到的工具。"""
    from . import tools
    known = {t["name"]: t for t in tools.catalog()}
    return {
        "enabled": settings.tool_enabled("use_skill"),
        "skills": [{
            "name": name, "description": description, "content": body, "enabled": settings.skill_enabled(name),
            "tools": [{"name": n, "title": known[n]["title"], "enabled": known[n]["enabled"]}
                      for n in known if re.search(rf"(?<![A-Za-z0-9_]){n}(?![A-Za-z0-9_])", body)],
        } for name, (description, body) in all_skills().items()],
    }

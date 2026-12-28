"""插件清单（plugin.json / __plugin__）、配置项校验和 ZIP 安装。

这里只读文件、不执行插件代码，所以停用中的插件也能看信息、改配置。
格式约定见 docs/PLUGIN_SPEC.md。
"""
import ast
import copy
import io
import json
import math
import os
import re
import stat
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Optional

API_VERSION = 1
DEFAULT_PRIORITY = 100
SECRET_MASK = "********"
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_UNPACKED_BYTES = 80 * 1024 * 1024
MAX_FILES = 1000

_ID = re.compile(r"[a-z][a-z0-9_]{1,47}")
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ENTRY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.py")
_SECRET = re.compile(r"(?:api_?key|token|secret|password|passwd|cookie|sessdata)$|(?:^|_)key$", re.I)
_RESERVED = {"storage", "configs"}
_TYPES = {"boolean", "string", "integer", "number", "array", "object"}


class PluginError(ValueError):
    """可以直接显示给用户的插件错误。"""


@dataclass
class Manifest:
    id: str
    name: str = ""
    version: str = ""
    description: str = ""
    author: str = ""
    homepage: str = ""
    license: str = ""
    entry: str = "main.py"
    priority: int = DEFAULT_PRIORITY
    requirements: list = field(default_factory=list)
    commands: dict = field(default_factory=dict)
    config_schema: Optional[dict] = None
    default_config: dict = field(default_factory=dict)
    kind: str = "legacy"            # package | single | legacy（没有写清单的旧插件）
    error: str = ""

    def defaults(self) -> dict:
        """schema 里的 default 打底，__default_config__ 优先。"""
        values = {k: p["default"] for k, p in properties(self.config_schema).items() if "default" in p}
        values.update(self.default_config)
        return copy.deepcopy(values)


# ==================== 清单 ====================
def check_id(value) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value) or value in _RESERVED:
        raise PluginError("插件 id 只能用小写字母、数字和下划线，以字母开头，长 2~48 位，且不能是 storage 或 configs")
    return value


def parse_manifest(data, *, kind: str, plugin_id: Optional[str] = None) -> Manifest:
    """校验清单。plugin_id 是文件夹名或文件名，清单里的 id 必须和它一致。"""
    if not isinstance(data, dict):
        raise PluginError("清单必须是一个对象")
    if kind == "package":
        for key in ("api_version", "id", "name", "version", "description"):
            if data.get(key) in (None, ""):
                raise PluginError(f"plugin.json 缺少必填字段 {key}")
    version = data.get("api_version", API_VERSION)
    if type(version) is not int or version < 1:
        raise PluginError("api_version 必须是正整数")
    if version > API_VERSION:
        raise PluginError(f"插件需要接口版本 {version}，当前 MyBot 只支持到 {API_VERSION}，请先更新 MyBot")

    found = check_id(data["id"]) if kind == "package" else data.get("id", plugin_id)
    if plugin_id is not None and found != plugin_id:
        raise PluginError(f"清单里的 id（{found}）和文件名或文件夹名（{plugin_id}）不一致")

    text = {}
    for key in ("name", "version", "description", "author", "homepage", "license"):
        value = data.get(key, "")
        if not isinstance(value, str):
            raise PluginError(f"{key} 必须是文字")
        text[key] = value.strip()
    if text["homepage"] and not re.match(r"https?://", text["homepage"], re.I):
        raise PluginError("homepage 必须以 http:// 或 https:// 开头")

    entry = data.get("entry", "main.py")
    if not isinstance(entry, str) or not _ENTRY.fullmatch(entry):
        raise PluginError("entry 必须是插件文件夹最外层的 .py 文件名")
    priority = data.get("priority", DEFAULT_PRIORITY)
    if type(priority) is not int or not 0 <= priority <= 1000:
        raise PluginError("priority 必须是 0~1000 的整数")
    requirements = data.get("requirements", [])
    if not isinstance(requirements, list) or not all(isinstance(r, str) and r.strip() for r in requirements):
        raise PluginError("requirements 必须是文字列表，如 [\"httpx>=0.27\"]")
    commands = data.get("commands", {})
    if not isinstance(commands, dict) or not all(k and isinstance(v, str) for k, v in commands.items()):
        raise PluginError("commands 必须写成 {\"/命令\": \"说明\"}")

    schema = data.get("config_schema")
    if schema is not None:
        check_schema(schema)
    default_config = data.get("default_config", {})
    if not isinstance(default_config, dict):
        raise PluginError("default_config 必须是一个对象")
    text["name"] = text["name"] or found
    return Manifest(id=found, entry=entry, priority=priority, requirements=requirements, commands=commands,
                    config_schema=schema, default_config=default_config, kind=kind, **text)


def _read_single(path: Path, plugin_id: str) -> Manifest:
    """用语法树读取单文件插件的声明，不会运行插件。"""
    try:
        source = path.read_text(encoding="utf-8-sig")
    except OSError:
        return Manifest(plugin_id, name=plugin_id)      # 真正的原因由后面的导入报告
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise PluginError(f"第 {error.lineno} 行有语法错误：{error.msg}") from None

    names = ("__plugin__", "__config_schema__", "__default_config__")
    found, commands = {}, {}
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
            continue
        name = node.targets[0].id
        if name == "__commands__" and isinstance(node.value, ast.Dict):
            commands = {k.value: "" for k in node.value.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        elif name in names:
            try:
                found[name] = ast.literal_eval(node.value)
            except ValueError:
                if name == "__plugin__":
                    raise PluginError("__plugin__ 里只能写固定值，不能写变量或函数调用") from None

    schema, defaults = found.get("__config_schema__"), found.get("__default_config__")
    if "__plugin__" in found:
        data = found["__plugin__"]
        if isinstance(data, dict):
            data = dict(data)
            data.setdefault("config_schema", schema)
            data.setdefault("default_config", defaults or {})
        manifest = parse_manifest(data, kind="single", plugin_id=plugin_id)
    else:
        doc = (ast.get_docstring(tree) or "").strip()
        manifest = Manifest(plugin_id, name=plugin_id, description=doc.split("\n", 1)[0][:200],
                            config_schema=schema if isinstance(schema, dict) else None,
                            default_config=defaults if isinstance(defaults, dict) else {})
    manifest.commands = {**commands, **manifest.commands}
    return manifest


def read_manifest(base, plugin_id: str) -> Manifest:
    """读取一个插件的清单。清单有问题时不抛错，写在 error 里，方便面板显示。"""
    file = Path(base) / plugin_id / "plugin.json"
    package = file.is_file()
    try:
        if package:
            data = json.loads(file.read_text(encoding="utf-8-sig"))
            manifest = parse_manifest(data, kind="package", plugin_id=plugin_id)
            if not (file.parent / manifest.entry).is_file():
                raise PluginError(f"找不到入口文件 {manifest.entry}")
            return manifest
        return _read_single(Path(base) / f"{plugin_id}.py", plugin_id)
    except PluginError as error:
        message = str(error)
    except (OSError, ValueError) as error:
        message = f"读取失败：{error}"
    return Manifest(plugin_id, name=plugin_id, kind="package" if package else "single", error=message)


def discover(base) -> list:
    """列出插件：plugins/<id>.py，以及带 plugin.json 的文件夹。_ 或 . 开头的跳过。"""
    found = set()
    for entry in os.listdir(base):
        if entry.startswith(("_", ".")):
            continue
        if entry.endswith(".py"):
            found.add(entry[:-3])
        elif os.path.isfile(os.path.join(base, entry, "plugin.json")):
            found.add(entry)
    return sorted(found)


# ==================== 配置项 ====================
def properties(schema) -> dict:
    props = schema.get("properties") if isinstance(schema, dict) else None
    return {k: p for k, p in props.items() if isinstance(p, dict)} if isinstance(props, dict) else {}


def is_secret(key: str, prop: dict) -> bool:
    return prop.get("type", "string") == "string" and (prop.get("format") == "password" or bool(_SECRET.search(key)))


def check_schema(schema):
    if not isinstance(schema, dict) or not isinstance(schema.get("properties"), dict):
        raise PluginError("config_schema 必须包含 properties")
    for key, prop in schema["properties"].items():
        if not isinstance(key, str) or not _KEY.fullmatch(key):
            raise PluginError(f"配置项名 {key} 只能用字母、数字和下划线")
        if not isinstance(prop, dict) or prop.get("type") not in _TYPES:
            raise PluginError(f"配置项 {key} 的 type 必须是 {'、'.join(sorted(_TYPES))} 之一")
        if "enum" in prop and (not isinstance(prop["enum"], list) or not prop["enum"]):
            raise PluginError(f"配置项 {key} 的 enum 必须是非空列表")
        for limit in ("minimum", "maximum", "maxLength"):
            if limit in prop and (isinstance(prop[limit], bool) or not isinstance(prop[limit], (int, float))):
                raise PluginError(f"配置项 {key} 的 {limit} 必须是数字")
        if "default" in prop:
            check_value(key, prop, prop["default"])
    required = schema.get("required", [])
    if not isinstance(required, list) or not all(k in schema["properties"] for k in required):
        raise PluginError("required 里只能写 properties 中有的配置项")


def check_value(key: str, prop: dict, value):
    label, kind = prop.get("title") or key, prop.get("type")
    number = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    valid = {
        "boolean": isinstance(value, bool), "string": isinstance(value, str), "number": number,
        "integer": number and value == int(value), "array": isinstance(value, list), "object": isinstance(value, dict),
    }
    if not valid.get(kind, True):
        names = {"boolean": "开或关", "string": "文字", "number": "数字", "integer": "整数",
                 "array": "列表", "object": "JSON 对象"}
        raise PluginError(f"「{label}」必须是{names[kind]}")
    if kind == "integer":
        value = int(value)
    if prop.get("enum") and value not in prop["enum"]:
        raise PluginError(f"「{label}」只能选：{'、'.join(map(str, prop['enum']))}")
    if kind in ("integer", "number"):
        if "minimum" in prop and value < prop["minimum"]:
            raise PluginError(f"「{label}」不能小于 {prop['minimum']}")
        if "maximum" in prop and value > prop["maximum"]:
            raise PluginError(f"「{label}」不能大于 {prop['maximum']}")
    if kind == "string" and "maxLength" in prop and len(value) > prop["maxLength"]:
        raise PluginError(f"「{label}」最多 {prop['maxLength']} 个字")
    if kind == "array" and isinstance(prop.get("items"), dict) and prop["items"].get("type") in _TYPES:
        value = [check_value(f"{label} 的每一项", prop["items"], item) for item in value]
    return value


def merge_config(schema, current: dict, incoming) -> dict:
    """校验提交的配置并合并。没提交的项和显示为 ******** 的密钥保持原值。"""
    if not isinstance(incoming, dict):
        raise PluginError("配置必须是一个对象")
    props = properties(schema)
    if not props:
        return {**current, **incoming}
    merged = dict(current)
    for key, value in incoming.items():
        if key not in props:
            if key in current:
                merged[key] = value
                continue
            raise PluginError(f"插件没有声明配置项 {key}")
        if value == SECRET_MASK and is_secret(key, props[key]):
            continue
        merged[key] = check_value(key, props[key], value)
    for key in schema.get("required") or []:
        if merged.get(key) in (None, "", []):
            raise PluginError(f"「{props.get(key, {}).get('title') or key}」不能为空")
    return merged


def public_config(schema, config: dict) -> dict:
    """给控制台看的配置：密钥只显示占位符。"""
    props = properties(schema)
    return {k: SECRET_MASK if isinstance(v, str) and v and is_secret(k, props.get(k, {})) else v
            for k, v in config.items()}


def public_schema(schema):
    """统一标出密钥项，前端据此使用密码框。"""
    if not properties(schema):
        return None
    result = copy.deepcopy(schema)
    result["properties"] = properties(result)
    for key, prop in result["properties"].items():
        if is_secret(key, prop):
            prop["format"] = "password"
    return result


# ==================== ZIP 安装 ====================
def install_zip(data: bytes, base) -> Manifest:
    """检查并解压到 plugins/<id>/。不会执行插件，也不会覆盖已有插件。"""
    if len(data) > MAX_ZIP_BYTES:
        raise PluginError("ZIP 不能超过 20 MB")
    base = Path(base)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive, \
                tempfile.TemporaryDirectory(prefix=".install-", dir=base) as tmp:
            members = [m for m in archive.infolist() if not m.filename.startswith("__MACOSX/")]
            if len(members) > MAX_FILES or sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
                raise PluginError("ZIP 里的文件太多或解压后太大")
            for member in members:
                path = PurePosixPath(member.filename)
                if (path.is_absolute() or ".." in path.parts or "\\" in member.filename or ":" in member.filename
                        or stat.S_ISLNK(member.external_attr >> 16)):
                    raise PluginError("ZIP 里有不安全的文件路径")
            root = Path(tmp) / "files"
            root.mkdir()
            archive.extractall(root, members)
            if not (root / "plugin.json").is_file():
                children = list(root.iterdir())
                if len(children) != 1 or not (children[0] / "plugin.json").is_file():
                    raise PluginError("ZIP 里没有 plugin.json。请放在最外层，或放在唯一的一个文件夹里")
                root = children[0]
            manifest = parse_manifest(json.loads((root / "plugin.json").read_text(encoding="utf-8-sig")),
                                      kind="package")
            if not (root / manifest.entry).is_file():
                raise PluginError(f"找不到入口文件 {manifest.entry}")
            target = base / manifest.id
            if target.exists() or (base / f"{manifest.id}.py").exists():
                raise PluginError(f"插件 {manifest.id} 已存在。要更新请先删除 plugins 文件夹里的旧版本")
            root.rename(target)
            return manifest
    except PluginError:
        raise
    except zipfile.BadZipFile:
        raise PluginError("这不是有效的 ZIP 文件") from None
    except (OSError, ValueError, RuntimeError, NotImplementedError) as error:
        raise PluginError(f"无法安装：{error}") from None

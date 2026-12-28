import os
import importlib
import inspect
import json
import re
import asyncio
import sys
from importlib import metadata
from typing import Dict, Any, Optional
from . import plugin_manifest as spec
from .event import BaseEvent, GroupMessageEvent
from .plugin_manifest import Manifest, PluginError


def _write_json(path: str, data):
    """先写临时文件再替换，避免写到一半留下损坏的文件。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(path + ".tmp", path)


class PluginSession:
    """
    为插件提供用户会话管理，自动清除过期会话
    每个插件实例拥有独立的会话空间
    """
    def __init__(self, timeout: int = 600):
        self._data: Dict[str, Any] = {}
        self._timeout = timeout

    def get(self, user_id: str, key: str, default=None):
        """获取用户会话中的值，如果会话过期则返回默认值"""
        now = asyncio.get_event_loop().time()
        session = self._data.get(user_id)
        if session and (now - session.get('_timestamp', 0) < self._timeout):
            return session.get(key, default)
        else:
            # 过期则清理
            self._data.pop(user_id, None)
        return default

    def set(self, user_id: str, key: str, value):
        """设置用户会话中的值，刷新时间戳"""
        now = asyncio.get_event_loop().time()
        session = self._data.get(user_id, {'_timestamp': now})
        session[key] = value
        session['_timestamp'] = now
        self._data[user_id] = session

    def clear_user(self, user_id: str):
        """清除指定用户的所有会话数据"""
        self._data.pop(user_id, None)

    def get_all(self, user_id: str) -> dict:
        """获取指定用户的所有会话数据"""
        now = asyncio.get_event_loop().time()
        session = self._data.get(user_id)
        if session and (now - session.get('_timestamp', 0) < self._timeout):
            return {k: v for k, v in session.items() if k != '_timestamp'}
        return {}


class PluginStorage:
    """
    简单 JSON 文件存储，保存于 plugins/storage/ 目录下
    每个插件拥有独立的 JSON 文件
    """
    def __init__(self, storage_dir: str, plugin_name: str):
        os.makedirs(storage_dir, exist_ok=True)
        self.filepath = os.path.join(storage_dir, f"{plugin_name}.json")
        self._data = {}
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, 'r', encoding='utf-8') as f:
                    self._data = json.load(f)
            except:
                self._data = {}

    def get(self, key: str, default=None):
        """获取存储值"""
        return self._data.get(key, default)

    def set(self, key: str, value):
        """设置存储值并立即保存"""
        self._data[key] = value
        self.save()

    def delete(self, key: str):
        """删除存储键"""
        if key in self._data:
            del self._data[key]
            self.save()

    def save(self):
        """保存到文件"""
        with open(self.filepath, 'w', encoding='utf-8') as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get_all(self) -> dict:
        """获取全部存储数据"""
        return self._data.copy()


class Plugin:
    """
    插件实例类
    每个加载的插件对应一个 Plugin 实例
    """
    def __init__(self, name: str, module, manager: 'PluginManager', manifest: Optional[Manifest] = None):
        self.name = name
        self.module = module
        self.manager = manager
        self.manifest = manifest or Manifest(name, name=name)
        # 旧插件可能在运行时才算出这两项，静态读取拿不到，以模块里的为准
        if self.manifest.config_schema is None:
            self.manifest.config_schema = getattr(module, "__config_schema__", None)
        if not self.manifest.default_config:
            self.manifest.default_config = getattr(module, "__default_config__", None) or {}
        self.priority = self.manifest.priority
        self.commands: dict = getattr(module, "__commands__", {})
        self.has_event_handler = hasattr(module, "handle_event")
        self.session = PluginSession()
        self.storage = PluginStorage(os.path.join(manager.base_path, "storage"),
                                     getattr(module, "__storage_name__", None) or name)
        self.config_schema = self.manifest.config_schema
        self.config = manager.read_config(self.manifest)

        # 定时任务支持
        self.schedule_task = None
        if hasattr(module, "schedule") and callable(module.schedule):
            self.schedule_task = asyncio.create_task(self._run_schedule(module.schedule))

    def save_config(self, new_config: dict):
        """供插件自己保存配置；控制台走 PluginManager.update_config，会先校验"""
        self.config = new_config
        _write_json(self.manager.config_path(self.name), new_config)

    async def reply(self, event: BaseEvent, text: str):
        """回复到消息来源：群消息回群里，私聊回私聊"""
        target = f"group_{event.group_id}" if isinstance(event, GroupMessageEvent) else f"private_{event.user_id}"
        await event.adapter.send_message(target, text)

    async def call_hook(self, name: str):
        """调用可选的 on_config_change / on_unload，出错只记日志"""
        hook = getattr(self.module, name, None)
        if not callable(hook):
            return
        try:
            result = hook(self)
            if inspect.isawaitable(result):
                await asyncio.wait_for(result, 5)
        except Exception as e:
            print(f"[插件 {self.name}] {name} 出错: {type(e).__name__}: {e}")

    async def handle_event(self, event: BaseEvent):
        """
        处理事件
        优先调用 handle_event，否则检查命令匹配
        """
        # 注入插件实例引用到模块，方便插件内使用 self
        if hasattr(self.module, 'plugin_instance'):
            self.module.plugin_instance = self

        # 1. 如果有事件处理器，调用它
        if self.has_event_handler:
            handler = getattr(self.module, "handle_event")
            sig = inspect.signature(handler)
            params = list(sig.parameters.keys())
            if len(params) >= 2:
                await handler(event, self)
            else:
                await handler(event)
            return

        # 2. 检查命令匹配（仅对消息事件）
        if not event.type.value.startswith("message"):
            return

        text = event.message if hasattr(event, "message") else ""
        for prefix, handler in self.commands.items():
            if text.startswith(prefix):
                args = text[len(prefix):].strip()
                sig = inspect.signature(handler)
                params = list(sig.parameters.keys())
                if len(params) >= 3:
                    await handler(event, args, self)
                else:
                    await handler(event, args)
                return

    async def _run_schedule(self, func):
        """
        运行定时任务
        插件在模块中定义 async def schedule(plugin): 即可
        """
        try:
            await func(self)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"[插件 {self.name}] 定时任务错误: {e}")

    async def stop(self):
        """停止插件：先取消定时任务，再让插件释放自己的资源"""
        if self.schedule_task:
            task, self.schedule_task = self.schedule_task, None
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self.call_hook("on_unload")


class PluginManager:
    """
    插件管理器
    负责扫描、加载、管理所有插件
    """
    # AI 对话主插件：平台适配器和控制台都直接引用它，停用或重载会让它们拿到旧实例
    PROTECTED = {"agent_plugin"}

    def __init__(self, plugin_folder: str = "plugins"):
        self.plugin_folder = plugin_folder
        self.plugins: Dict[str, Plugin] = {}
        self.manifests: Dict[str, Manifest] = {}
        self.errors: Dict[str, str] = {}
        self.disabled = set()
        self.base_path = os.path.join(os.path.dirname(__file__), "..", self.plugin_folder)
        self.base_path = os.path.abspath(self.base_path)

    # ---------- 发现与状态 ----------
    def config_path(self, name: str) -> str:
        return os.path.join(self.base_path, "configs", f"{name}.json")

    def _read_json(self, name: str) -> dict:
        try:
            with open(self.config_path(name), "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            print(f"[插件] {name}.json 读取失败，使用默认值: {e}")
            return {}

    def scan(self):
        """重新读取插件清单和启停状态，不执行插件代码"""
        os.makedirs(self.base_path, exist_ok=True)
        self.disabled = set(self._read_json("_state").get("disabled") or []) - self.PROTECTED
        self.manifests = {name: spec.read_manifest(self.base_path, name) for name in spec.discover(self.base_path)}
        for name, plugin in self.plugins.items():
            self.manifests[name] = plugin.manifest      # 运行中的以加载时的清单为准

    def _set_disabled(self, name: str, disabled: bool):
        (self.disabled.add if disabled else self.disabled.discard)(name)
        _write_json(self.config_path("_state"), {"disabled": sorted(self.disabled)})

    def _require(self, name: str) -> Manifest:
        self.scan()
        if name not in self.manifests:
            raise KeyError(name)
        return self.manifests[name]

    # ---------- 加载与卸载 ----------
    def load_all(self):
        """按 priority 从小到大加载所有未停用的插件"""
        self.scan()
        for manifest in sorted(self.manifests.values(), key=lambda m: (m.priority, m.id)):
            self.load_plugin(manifest.id)

    def _module_name(self, manifest: Manifest) -> str:
        name = f"{self.plugin_folder}.{manifest.id}"
        return f"{name}.{manifest.entry[:-3]}" if manifest.kind == "package" else name

    def _forget_module(self, name: str):
        """清掉导入缓存，下次加载时读取新代码"""
        root = f"{self.plugin_folder}.{name}"
        for key in [k for k in sys.modules if k == root or k.startswith(root + ".")]:
            del sys.modules[key]
        parent = sys.modules.get(self.plugin_folder)
        if parent is not None and hasattr(parent, name):
            delattr(parent, name)

    def load_plugin(self, name: str) -> bool:
        """
        加载单个插件。重复发现时保留原实例，避免重复启动定时任务。
        """
        if name in self.plugins:
            return True
        if name in self.disabled:
            return False
        manifest = self.manifests.get(name) or spec.read_manifest(self.base_path, name)
        self.errors.pop(name, None)
        try:
            if manifest.error:
                raise PluginError(manifest.error)
            importlib.invalidate_caches()
            mod = importlib.import_module(self._module_name(manifest))
            self.plugins[name] = Plugin(name, mod, self, manifest)
            print(f"[插件] 已加载: {name}")
            return True
        except Exception as e:
            self.errors[name] = str(e) if isinstance(e, PluginError) else f"{type(e).__name__}: {e}"
            print(f"[插件] 加载失败 {name}: {self.errors[name]}")
            if name not in self.PROTECTED:
                self._forget_module(name)
            return False

    async def unload_plugin(self, name: str) -> bool:
        """停止并卸载单个插件"""
        plugin = self.plugins.pop(name, None)
        if plugin is None:
            return False
        await plugin.stop()
        self._forget_module(name)
        print(f"[插件] 已卸载: {name}")
        return True

    async def reload_plugin(self, name: str) -> bool:
        """重新读取清单和代码"""
        if name in self.PROTECTED:
            raise PluginError("这是核心插件，修改后需要重启 MyBot")
        await self.unload_plugin(name)
        self._require(name)
        return self.load_plugin(name)

    async def set_enabled(self, name: str, enabled: bool) -> dict:
        """启用或停用，重启后仍然有效"""
        self._require(name)
        if name in self.PROTECTED and not enabled:
            raise PluginError("这是核心插件，不能停用")
        if name not in self.PROTECTED:
            self._set_disabled(name, not enabled)
        if enabled:
            self.load_plugin(name)
        else:
            await self.unload_plugin(name)
            self.errors.pop(name, None)
        return self.get_plugin_info(name)

    def install(self, data: bytes) -> str:
        """安装 ZIP。装好后先停用，由用户看过信息和配置再启用"""
        os.makedirs(self.base_path, exist_ok=True)
        manifest = spec.install_zip(data, self.base_path)
        self.scan()
        self._set_disabled(manifest.id, True)
        return manifest.id

    # ---------- 配置 ----------
    def read_config(self, manifest: Manifest) -> dict:
        """默认值 + 已保存的值。插件升级后新增的配置项会自动带上默认值"""
        return {**manifest.defaults(), **self._read_json(manifest.id)}

    async def update_config(self, name: str, incoming) -> dict:
        """校验并保存配置，运行中的插件立即拿到新值"""
        manifest = self._require(name)
        plugin = self.plugins.get(name)
        config = spec.merge_config(manifest.config_schema, self.read_config(manifest), incoming)
        _write_json(self.config_path(name), config)
        if plugin:
            plugin.config = config
            await plugin.call_hook("on_config_change")
        return self.get_plugin_info(name)

    # ---------- 查询 ----------
    def get_plugin(self, name: str) -> Optional[Plugin]:
        """获取插件实例"""
        return self.plugins.get(name)

    def get_all_plugins(self) -> Dict[str, Plugin]:
        """获取所有插件实例"""
        return self.plugins

    def _ordered(self) -> list:
        """priority 小的先处理，相同时保持加载顺序"""
        return sorted(self.plugins.values(), key=lambda p: getattr(p, "priority", spec.DEFAULT_PRIORITY))

    async def _dispatch_command(self, event: BaseEvent) -> bool:
        """
        先在所有插件的 __commands__ 里找命令（例如 /ban）。
        命中后执行命令并取消事件，后面的插件（包括 AI 对话插件）不会再处理这条消息。
        返回是否命中。
        """
        text = (getattr(event, "message", "") or "").strip()
        if not text:
            return False
        # 前缀越长越优先，避免 /ban 抢先匹配 /banlist 之类的命令
        candidates = []
        for plugin in self._ordered():
            for prefix, handler in (plugin.commands or {}).items():
                candidates.append((prefix, plugin, handler))
        candidates.sort(key=lambda c: len(c[0]), reverse=True)
        for prefix, plugin, handler in candidates:
            if not prefix or not text.startswith(prefix):
                continue
            rest = text[len(prefix):]
            if rest and rest[0].isascii() and rest[0].isalpha():
                continue   # “/bananas” 不应当被当成 “/ban”；“/ban123” 仍然有效
            args = rest.strip()
            try:
                params = list(inspect.signature(handler).parameters.keys())
                if len(params) >= 3:
                    await handler(event, args, plugin)
                else:
                    await handler(event, args)
            except Exception as e:
                print(f"[插件 {plugin.name}] 命令 {prefix} 执行出错: {e}")
            event.cancel()
            return True
        return False

    async def process_event(self, event: BaseEvent):
        """
        将事件分发给所有插件处理。
        - 消息事件先匹配命令，命中就只执行命令，不再交给 AI 回复；
        - 每个插件单独捕获异常：一个插件出错只记日志，不影响其他插件，也不会让适配器断线；
        - 事件被取消（cancelled）后停止分发。
        """
        if event.type.value.startswith("message"):
            if await self._dispatch_command(event):
                return
        for plugin in self._ordered():
            if event.is_cancelled():
                break
            try:
                await plugin.handle_event(event)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                import traceback
                print(f"[插件 {plugin.name}] 处理事件出错，已跳过: {e}")
                traceback.print_exc()

    def get_plugin_info(self, name: str) -> Optional[dict]:
        """给控制台看的插件信息，密钥已隐藏。停用的插件也能查"""
        manifest = self.manifests.get(name)
        if manifest is None:
            return None
        plugin = self.plugins.get(name)
        error = "" if plugin else self.errors.get(name) or manifest.error
        status = ("running" if plugin else "disabled" if name in self.disabled else "error" if error else "pending")
        commands = dict(manifest.commands)
        if plugin:
            commands = {k: manifest.commands.get(k) or (inspect.getdoc(h) or "").split("\n", 1)[0]
                        for k, h in (plugin.commands or {}).items()}
        requirements = []
        for item in manifest.requirements:
            package = re.match(r"[A-Za-z0-9._-]*", item.strip()).group()
            try:
                metadata.version(package)
                installed = True
            except (metadata.PackageNotFoundError, ValueError):
                installed = False
            requirements.append({"spec": item, "installed": installed})
        return {
            "name": name, "id": name, "display_name": manifest.name or name, "version": manifest.version,
            "description": manifest.description, "author": manifest.author, "homepage": manifest.homepage,
            "license": manifest.license, "kind": manifest.kind, "priority": manifest.priority,
            "status": status, "enabled": name not in self.disabled, "protected": name in self.PROTECTED,
            "error": error,
            "commands": [{"name": k, "description": v} for k, v in commands.items()],
            "has_commands": bool(commands),
            "has_event_handler": bool(plugin and plugin.has_event_handler),
            "has_schedule": bool(plugin and plugin.schedule_task is not None),
            "requirements": requirements,
            "config_schema": spec.public_schema(manifest.config_schema),
            "config": spec.public_config(manifest.config_schema, self.read_config(manifest)),
            "config_defaults": spec.public_config(manifest.config_schema, manifest.defaults()),
        }

    def list_plugins(self) -> list:
        """列出所有插件，包括停用和加载失败的"""
        self.scan()
        return [self.get_plugin_info(name) for name in sorted(self.manifests)]

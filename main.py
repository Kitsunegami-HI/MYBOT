# main.py
import sys
import io
import os

# ===== 强制 UTF-8 输出（必须在所有操作之前）=====
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import asyncio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _load_dotenv():
    """加载 config/.env 中的本地密钥配置到环境变量，避免密钥明文写在 agents.yaml"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", ".env")
    if not os.path.exists(env_path):
        return
    try:
        # utf-8-sig：记事本保存的文件开头可能带 BOM，否则第一行的 key 会读不到
        with open(env_path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())
    except Exception as e:
        print(f"⚠️ 加载 config/.env 失败: {e}")


_load_dotenv()

from core.bot import Bot
from core.bootstrap import ensure_config
from core.web_server import app, set_bot_instance
import uvicorn


async def main():
    if ensure_config():
        print("📝 已从模板创建 config/agents.yaml，请配置需要启用的功能")
    print("=" * 50)
    print("🚀 MyBot 启动中...")
    print(f"🐍 Python 编码: {sys.getdefaultencoding()}")
    print("=" * 50)

    # 初始化 Bot
    bot = Bot()
    set_bot_instance(bot)

    # 加载适配器
    await load_adapters(bot)

    # 启动 Bot
    bot_task = asyncio.create_task(bot.run())
    print("🎯 Bot 正在运行...")

    # 启动 Web 服务（默认只监听本机；需要局域网访问时设置 MYBOT_WEB_HOST 或 agents.yaml 的 web.host）
    host, port = _get_web_bind()
    from core.auth import get_admin_token
    token = get_admin_token()
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    print(f"🌐 Web 仪表盘: http://{shown_host}:{port}  （监听 {host}）")
    print(f"🔑 首次登录请打开: http://{shown_host}:{port}/?token={token}")
    print("   （管理令牌保存在 config/.env 的 MYBOT_ADMIN_TOKEN，请勿外传）")
    print(f"📡 VMC WebSocket: ws://{shown_host}:{port}/ws/vmc")
    print(f"📺 VRM 预览: http://{shown_host}:{port}/vrm-viewer")
    print(f"⛏️ Minecraft 桥接 WebSocket: ws://{shown_host}:{port}/ws/minecraft")
    if host in ("0.0.0.0", "::"):
        print("⚠️ Web 控制台正在监听所有网卡，局域网内其他设备可以访问登录页，请勿把该端口映射到公网")
    print("=" * 50)

    config = uvicorn.Config(app, host=host, port=port, log_level="info", access_log=True)
    _install_access_log_redaction()
    server = uvicorn.Server(config)
    try:
        await server.serve()
    finally:
        bot_task.cancel()
        await asyncio.gather(bot_task, return_exceptions=True)
        await bot.shutdown()


def _get_web_bind():
    """Web 监听地址：环境变量 MYBOT_WEB_HOST/MYBOT_WEB_PORT > agents.yaml 的 web.host/web.port > 127.0.0.1:8000"""
    web_cfg = {}
    try:
        import yaml
        with open("config/agents.yaml", "r", encoding="utf-8") as f:
            web_cfg = (yaml.safe_load(f) or {}).get("web", {}) or {}
    except Exception:
        pass
    host = os.environ.get("MYBOT_WEB_HOST") or web_cfg.get("host") or "127.0.0.1"
    try:
        port = int(os.environ.get("MYBOT_WEB_PORT") or web_cfg.get("port") or 8000)
    except (TypeError, ValueError):
        port = 8000
    return str(host), port


def _install_access_log_redaction():
    """访问日志里隐藏 ?token=xxx，避免管理令牌写进日志"""
    import logging
    import re

    pattern = re.compile(r"(token=)[^&\s]+")

    class _RedactToken(logging.Filter):
        def filter(self, record):
            if isinstance(record.args, tuple):
                record.args = tuple(pattern.sub(r"\1***", a) if isinstance(a, str) else a
                                    for a in record.args)
            return True

    logging.getLogger("uvicorn.access").addFilter(_RedactToken())


async def load_adapters(bot: Bot):
    import yaml
    from pathlib import Path

    config_path = Path("config/agents.yaml")
    if not config_path.exists():
        print("⚠️ 配置文件不存在，跳过适配器加载")
        return

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # ---- 1. AgentManager ----
    agent_manager = None
    try:
        from plugins.agent_plugin import agent
        agent_manager = agent
        print(f"✅ 成功导入 AgentManager，地址: {id(agent_manager)}")
    except ImportError as e:
        print(f"❌ 导入 agent_plugin 失败: {e}")
    except Exception as e:
        print(f"❌ 导入 agent 时异常: {e}")

    if agent_manager is None:
        print("❌ agent_manager 为 None，请检查 plugins/agent_plugin.py")

    # ---- 2. OneBot ----
    onebot_url = config.get("adapters", {}).get("onebot_ws_url", "")
    if onebot_url:
        try:
            from adapters.onebot_adapter import OneBotAdapter
            bot.add_adapter(OneBotAdapter(ws_url=onebot_url))
            print(f"✅ OneBot 适配器已加载: {onebot_url}")
        except Exception as e:
            print(f"⚠️ OneBot 适配器加载失败: {e}")

    # ---- 3. 控制台 ----
    try:
        from adapters.console_adapter import ConsoleAdapter
        bot.add_adapter(ConsoleAdapter())
        print("✅ 控制台适配器已加载")
    except Exception as e:
        print(f"⚠️ 控制台适配器加载失败: {e}")

    # ---- 4. B 站适配器由直播控制台按场次创建，彩排和启动时都不连接外部房间。 ----

    # ---- 5. Minecraft 真实玩家适配器 ----
    mc_cfg = config.get("minecraft", {})
    if mc_cfg.get("enabled", False):
        try:
            from adapters.minecraft_player_adapter import MinecraftPlayerAdapter
            from urllib.parse import quote
            from core.auth import get_admin_token
            web_host, web_port = _get_web_bind()
            if web_host in ("0.0.0.0", "::", ""):
                web_host = "127.0.0.1"
            # 中转地址可用 minecraft.relay_url 指定；默认连本机 Web 服务
            relay = mc_cfg.get("relay_url") or f"ws://{web_host}:{web_port}/ws/minecraft"
            sep = "&" if "?" in relay else "?"
            adapter = MinecraftPlayerAdapter(
                ws_url=f"{relay}{sep}role=adapter&token={quote(get_admin_token())}")
            bot.add_adapter(adapter)
            if agent_manager:
                agent_manager.set_mc_adapter(adapter)
                # 注入到 tools 以便工具函数调用
                import core.tools as tools
                tools.set_agent(agent_manager)
            print("✅ Minecraft 真实玩家适配器已加载（联机模式）")
        except ImportError:
            print("⚠️ 未找到 MinecraftPlayerAdapter，请确认 adapters/minecraft_player_adapter.py 存在")
        except Exception as e:
            print(f"⚠️ Minecraft 适配器加载失败: {e}")
    else:
        print("ℹ️ Minecraft 适配器未启用（请在 agents.yaml 中设置 minecraft.enabled=true）")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 MyBot 已退出")
    except Exception as e:
        import traceback
        print("=" * 60)
        print("❌ 启动失败，详细错误堆栈：")
        traceback.print_exc()
        print("=" * 60)
        input("按回车键退出...")

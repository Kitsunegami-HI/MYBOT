# web_server.py
import os
import yaml
import json
from urllib.parse import quote
import zipfile
import shutil
import tempfile
import importlib
import asyncio
import threading
import time
import secrets
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.staticfiles import StaticFiles
from core.bot import Bot

# ===== 强制 UTF-8 输出 =====
import sys
import io
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ===== OSC 依赖 =====
from pythonosc import osc_server, dispatcher

app = FastAPI(title="MyBot 控制面板")

# ===== 鉴权：除只读展示资源外，所有页面 / API / WebSocket 都需要管理令牌 =====
from core.auth import AuthMiddleware, LOGIN_PAGE, get_admin_token, session_cookie_header, verify_login_token
get_admin_token()
app.add_middleware(AuthMiddleware)
from core.work_scene import BUILD_ROOT, UnityWebStaticFiles, unity_build_status
CONFIG_PATH = Path("config/agents.yaml")
log_messages = []
bot: Bot = None
_work_manager = None


def get_work_manager():
    global _work_manager
    if _work_manager is None:
        from core.workflow import WorkManager
        settings = (load_config() or {}).get("work_mode", {})
        _work_manager = WorkManager(max_rounds=settings.get("max_rounds", 8),
                                    max_seconds=settings.get("max_seconds", 180))
    return _work_manager


def get_work_backend(reload=False):
    from plugins.agent_plugin import agent
    if reload:
        agent.reload()
    return agent.sub_ai


class WorkRequest(BaseModel):
    mode: Literal["work"]
    goal: str = Field(min_length=1, max_length=6000)


@app.get("/api/work/scene")
async def work_scene_status():
    return unity_build_status()


@app.get("/unity-scene", response_class=HTMLResponse)
async def unity_scene_page():
    return HTMLResponse(Path("templates/unity_scene.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store"})


@app.get("/work-scene", response_class=HTMLResponse)
async def basic_work_scene_page():
    return HTMLResponse(Path("templates/basic_work_scene.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store"})


@app.get("/api/work/tasks")
async def list_work_tasks():
    backend = get_work_backend()
    enabled = (load_config() or {}).get("work_mode", {}).get("enabled", True)
    return {"tasks": get_work_manager().listing(), "enabled": bool(enabled),
            "configured": bool(backend and backend.client and backend.model), "mode": "work",
            "executor": {"role": "sub_ai", "model": backend.model if backend else ""}}


@app.post("/api/work/tasks", status_code=202)
async def start_work_task(data: WorkRequest):
    if not (load_config() or {}).get("work_mode", {}).get("enabled", True):
        return JSONResponse(status_code=403, content={"error": "工作模式已在配置中关闭"})
    backend = get_work_backend(reload=True)
    if not backend or not backend.client or not backend.model:
        return JSONResponse(status_code=503, content={"error": "请先配置子 AI 的工作模型（llm_sub_model）和 API Key，并重新加载配置"})
    try:
        return get_work_manager().start(data.goal, backend, data.mode,
                                        executor={"role": "sub_ai", "model": backend.model})
    except ValueError as error:
        return JSONResponse(status_code=400, content={"error": str(error)})
    except RuntimeError as error:
        return JSONResponse(status_code=429, content={"error": str(error)})


@app.get("/api/work/tasks/{task_id}")
async def get_work_task(task_id: str):
    task = get_work_manager().get(task_id)
    return task if task else JSONResponse(status_code=404, content={"error": "未找到任务"})


@app.post("/api/work/tasks/{task_id}/cancel")
async def cancel_work_task(task_id: str):
    try:
        return await get_work_manager().cancel(task_id)
    except KeyError:
        return JSONResponse(status_code=404, content={"error": "未找到任务"})


@app.get("/api/work/tasks/{task_id}/artifacts/{filename:path}")
async def download_work_artifact(task_id: str, filename: str):
    import hashlib
    from core.workflow import Workspace
    manager = get_work_manager()
    task = manager.get(task_id)
    if not task or filename not in {a["path"] for a in task["artifacts"]}:
        return JSONResponse(status_code=404, content={"error": "未找到任务产物"})
    try:
        file = Workspace(manager.root / task_id / "files").path(filename)
        if not file.is_file():
            raise ValueError("文件不存在")
        artifact = next(a for a in task["artifacts"] if a["path"] == filename)
        if file.stat().st_size > 200000 or hashlib.sha256(file.read_bytes()).hexdigest() != artifact["sha256"]:
            return JSONResponse(status_code=409, content={"error": "产物已变化，请重新检查后下载"})
        return FileResponse(file, filename=file.name, media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "无效的产物路径"})


@app.on_event("shutdown")
async def stop_work_tasks():
    if _work_manager is not None:
        await _work_manager.shutdown()

os.makedirs("static", exist_ok=True)
BUILD_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/static/unity-work", UnityWebStaticFiles(directory=str(BUILD_ROOT)), name="unity-work")
app.mount("/static", StaticFiles(directory="static"), name="static")

stats = {
    "total_messages": 0,
    "tool_calls": 0,
    "start_time": datetime.now().isoformat(),
    "daily_messages": {},
    "total_tokens": 0
}

PROVIDERS = {
    "deepseek": {"name": "DeepSeek", "api_base": "https://api.deepseek.com/v1", "models": ["deepseek-chat", "deepseek-reasoner"]},
    "openai": {"name": "OpenAI", "api_base": "https://api.openai.com/v1", "models": ["gpt-3.5-turbo", "gpt-4o", "gpt-4-turbo"]},
    "qwen": {"name": "通义千问", "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1", "models": ["qwen-plus", "qwen-max"]},
    "custom": {"name": "自定义", "api_base": "", "models": []}
}

# ===== main.py 注入 =====
def set_bot_instance(bot_instance: Bot):
    global bot
    bot = bot_instance
    print("● Bot 实例已注入到 web_server")

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def save_config(data: dict):
    # 先写临时文件再替换，避免写到一半崩溃留下损坏的配置
    tmp_path = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
    os.replace(tmp_path, CONFIG_PATH)


# ===== 配置脱敏与合并 =====
SECRET_MASK = "********"
_SECRET_HINTS = ("key", "cookie", "token", "secret", "password", "sessdata")


def _is_secret_field(name) -> bool:
    n = str(name).lower()
    return any(h in n for h in _SECRET_HINTS)


def mask_secrets(obj):
    """返回给前端的配置：密钥类字段只显示占位符，不下发明文。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _is_secret_field(k) and isinstance(v, str) and v:
                out[k] = SECRET_MASK
            else:
                out[k] = mask_secrets(v)
        return out
    if isinstance(obj, list):
        return [mask_secrets(v) for v in obj]
    return obj


def merge_config(old, new):
    """
    把前端提交的（可能只是部分的）配置合并进现有配置：
    - 字典递归合并，前端没提交的键保持原值（不会再把 minecraft / memory / B 站房间号等清空）；
    - 值为占位符 ******** 的密钥字段保持原值；
    - 列表和普通值直接替换。
    """
    if not isinstance(old, dict) or not isinstance(new, dict):
        return new
    merged = dict(old)
    for k, v in new.items():
        if v == SECRET_MASK and _is_secret_field(k):
            continue
        if isinstance(v, dict) and isinstance(old.get(k), dict):
            merged[k] = merge_config(old[k], v)
        else:
            merged[k] = v
    return merged

# ============================================================
# VMC OSC → WebSocket 中继
# ============================================================
class VMCConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        dead = []
        for conn in list(self.active_connections):
            try:
                await conn.send_json(message)
            except Exception:
                dead.append(conn)
        for conn in dead:
            self.disconnect(conn)

vmc_manager = VMCConnectionManager()
vmc_main_loop = None

def handle_vmc_osc(address: str, *args):
    if not address.startswith("/VMC/Ext"):
        return
    data = None
    if address == "/VMC/Ext/Bone/Pos" and len(args) >= 8:
        bone_name, px, py, pz, qx, qy, qz, qw = args[:8]
        data = {
            "type": "bone",
            "name": bone_name,
            "position": [px, py, pz],
            "rotation": [qx, qy, qz, qw]
        }
    elif address == "/VMC/Ext/Blend/Val" and len(args) >= 2:
        name, weight = args[0], args[1]
        data = {
            "type": "blendshape",
            "name": name,
            "weight": weight
        }
    if data and vmc_main_loop:
        asyncio.run_coroutine_threadsafe(vmc_manager.broadcast(data), vmc_main_loop)

def start_vmc_osc_server():
    # 此中继用于接收外部动捕数据并转发给网页 VRM 预览（/ws/vmc），
    # 与「发送给 Warudo」是两条独立链路。端口必须与 Warudo 的 VMC 接收
    # 端口（默认 39539）错开，否则两者抢占同一端口，Warudo 收不到数据。
    try:
        relay_port = int(load_config().get("vmc", {}).get("relay_port", 39540))
    except Exception:
        relay_port = 39540
    disp = dispatcher.Dispatcher()
    disp.set_default_handler(handle_vmc_osc)
    try:
        server = osc_server.BlockingOSCUDPServer(("0.0.0.0", relay_port), disp)
    except OSError as e:
        print(f"! VMC 中继监听端口 {relay_port} 失败: {e}")
        return
    print(f"● VMC OSC Server listening on port {relay_port} (UDP)")
    server.serve_forever()

@app.on_event("startup")
async def startup_vmc():
    global vmc_main_loop
    vmc_main_loop = asyncio.get_event_loop()
    thread = threading.Thread(target=start_vmc_osc_server, daemon=True)
    thread.start()
    print("◉ VMC OSC Relay 已启动")

@app.websocket("/ws/vmc")
async def websocket_vmc_relay(websocket: WebSocket):
    await vmc_manager.connect(websocket)
    key = id(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            # 网页 VRM 会回报自己的状态（模型是否加载、缺哪些表情/动作），给 /api/avatar/status 用
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("type") == "viewer_status":
                status = {k: msg.get(k) for k in ("page", "model", "model_loaded", "error", "expressions",
                                                  "missing_expressions", "missing_visemes", "mouth_mode",
                                                  "animations_failed", "animation", "libs_ok")}
                status["updated"] = datetime.now().isoformat(timespec="seconds")
                viewer_status[key] = status
    except WebSocketDisconnect:
        pass
    finally:
        vmc_manager.disconnect(websocket)
        viewer_status.pop(key, None)


viewer_status: dict = {}

# ============================================================
# Minecraft 桥接 WebSocket 和连接管理
# ============================================================
from core.minecraft_hub import MinecraftHub


def _minecraft_config() -> dict:
    try:
        return (load_config() or {}).get("minecraft", {}) or {}
    except Exception:
        return {}


# 中转：Node 桥接器用 ?role=bridge 连接，Python 适配器用 ?role=adapter 连接，消息双向转发
mc_hub = MinecraftHub(config_provider=_minecraft_config)


@app.websocket("/ws/minecraft")
async def websocket_minecraft(websocket: WebSocket):
    await websocket.accept()
    await mc_hub.handle(websocket, websocket.query_params.get("role", "bridge"))

# ============================================================
# 虚拟形象控制 API
# ============================================================
avatar_state = {
    "expression": "neutral",
    "mouth_open": 0.0,
    "is_talking": False,
    "position_x": 0,
    "position_y": 0,
    "scale": 1.0,
    "animation": "idle"
}

@app.post("/api/avatar/control")
async def set_avatar_control(request: Request):
    global avatar_state
    data = await request.json()
    if "expression" in data:
        avatar_state["expression"] = data["expression"]
    if "mouth_open" in data:
        avatar_state["mouth_open"] = max(0.0, min(1.0, float(data["mouth_open"])))
    if "is_talking" in data:
        avatar_state["is_talking"] = data["is_talking"]
    if "position_x" in data:
        avatar_state["position_x"] = data["position_x"]
    if "position_y" in data:
        avatar_state["position_y"] = data["position_y"]
    if "scale" in data:
        avatar_state["scale"] = data["scale"]
    if "animation" in data:
        avatar_state["animation"] = data["animation"]
    # 推送给浏览器 VRM 页面（旧版只改了内存里的状态，页面从不读取，动作切换无效）
    if "animation" in data:
        await vmc_manager.broadcast({"type": "animation", "name": str(data["animation"])})
    if "expression" in data:
        try:
            weight = float(data.get("weight", 1.0))
        except (TypeError, ValueError):
            weight = 1.0
        try:
            # 走 AgentManager：同时驱动 Warudo（VMC）和网页，名字统一规范化
            from plugins.agent_plugin import agent
            agent._apply_expression(str(data["expression"]), weight)
        except Exception:
            await vmc_manager.broadcast({"type": "expression", "name": str(data["expression"]), "weight": weight})
    if "mouth_open" in data:
        await vmc_manager.broadcast({"type": "lipsync", "weights": {"aa": avatar_state["mouth_open"]}})
    return {"status": "ok"}


# 动作 ID → .vrma 文件。可在 agents.yaml 的 vrm.animations 覆盖/追加，例如：
#   vrm:
#     animations:
#       greet: {file: static/vrm/greet.vrma, loop: false}
DEFAULT_ANIMATIONS = {
    "idle":   {"file": "static/vrm/idle_loop.vrma", "loop": True},
    "greet":  {"file": "static/vrm/1.vrma", "loop": False},
    "dance1": {"file": "static/vrm/わんだふるぷりきゅあ！++FUN☆FUN☆わんだふるDAYS!.vrma", "loop": False},
    "dance2": {"file": "static/vrm/パイパイ仮面でどうかしらん？.vrma", "loop": False},
    "kami":   {"file": "static/vrm/VRSuya_Loli_Kami_Requiem.vrma", "loop": False},
    "doodle": {"file": "static/vrm/VRSuya_Doodle_Dance.vrma", "loop": False},
}


def _avatar_settings() -> dict:
    from core.avatar_settings import load_avatar_settings
    try:
        cfg = load_config() or {}
    except Exception:
        cfg = {}
    return load_avatar_settings(cfg)


def _animation_table(vrm_cfg: dict = None) -> dict:
    """
    动作 ID → {url, loop} 或 {procedural, loop}。
    文件不存在 / 路径不合法时，若该 ID 配了程序化替代（vrm.procedural_fallback）则返回替代动作，
    网页会用程序生成的挥手、点头、摇摆等动作顶上；没有替代的 ID 不会出现在列表里。
    """
    vrm_cfg = vrm_cfg if vrm_cfg is not None else _avatar_settings()["vrm"]
    table = {k: dict(v) for k, v in DEFAULT_ANIMATIONS.items()}
    for k, v in (vrm_cfg.get("animations") or {}).items():
        if isinstance(v, str):
            v = {"file": v}
        if isinstance(v, dict) and (v.get("file") or v.get("procedural")):
            table[str(k)] = {**table.get(str(k), {}), **v}
    fallback = vrm_cfg.get("procedural_fallback") or {}
    for pid in ("wave", "nod", "shake", "think"):
        table.setdefault(pid, {"procedural": pid, "loop": pid == "think"})
    out = {}
    for k, v in table.items():
        loop = bool(v.get("loop", k == "idle"))
        f = str(v.get("file") or "").replace("\\", "/").lstrip("/")
        if f and f.startswith("static/") and ".." not in f and Path(f).is_file():
            out[k] = {"url": "/" + quote(f), "loop": loop, "fallback": fallback.get(k)}
        elif v.get("procedural") or fallback.get(k):
            out[k] = {"procedural": v.get("procedural") or fallback.get(k), "loop": loop,
                      "missing_file": f or None}
    return out


@app.get("/api/avatar/animations")
async def get_avatar_animations():
    return _animation_table()


# ---------- 浏览器端口型：TTS 音频临时托管 ----------
# lipsync.web_mode: browser 时，服务端每念一段就把音频放在这里，VRM 页面下载后用 Web Audio 做五元音分析。
TTS_AUDIO_TTL = 120.0
TTS_AUDIO_MAX = 8
tts_audio_store: "OrderedDict[str, tuple]" = OrderedDict()


def register_tts_audio(data: bytes, mime: str = "audio/mpeg") -> str:
    """登记一段 TTS 音频，返回网页可访问的地址。只保留最近几段，过期自动清理"""
    now = time.time()
    for k in [k for k, v in tts_audio_store.items() if now - v[2] > TTS_AUDIO_TTL]:
        tts_audio_store.pop(k, None)
    while len(tts_audio_store) >= TTS_AUDIO_MAX:
        tts_audio_store.popitem(last=False)
    aid = secrets.token_urlsafe(16)
    tts_audio_store[aid] = (bytes(data), mime, now)
    return "/api/avatar/tts_audio/" + aid


@app.get("/api/avatar/tts_audio/{aid}")
async def get_tts_audio(aid: str):
    item = tts_audio_store.get(aid)
    if not item or time.time() - item[2] > TTS_AUDIO_TTL:
        return JSONResponse({"error": "音频不存在或已过期"}, status_code=404)
    return Response(content=item[0], media_type=item[1], headers={"Cache-Control": "no-store"})


@app.get("/api/avatar/status")
async def get_avatar_status():
    """虚拟形象整体状态：Warudo 发送端、已打开的网页 VRM、动作表、关键配置"""
    st = _avatar_settings()
    agent_status = None
    try:
        from plugins.agent_plugin import agent
        agent_status = agent.avatar_status()
    except Exception as e:
        agent_status = {"error": f"AgentManager 不可用: {e}"}
    from core.avatar_settings import resolve_vrm_model
    anims = _animation_table(st["vrm"])
    return {
        "agent": agent_status,
        "viewers": list(viewer_status.values()),
        "vrm": {"enabled": st["vrm"]["enabled"], "configured_model": st["vrm"]["model_path"],
                "resolved_model": resolve_vrm_model(st["vrm"])},
        "animations": anims,
        "animations_missing_file": sorted(k for k, v in anims.items() if v.get("missing_file")),
        "state": avatar_state,
    }

@app.get("/api/avatar/state")
async def get_avatar_state():
    return avatar_state

# ============================================================
# Minecraft 配置、整合包、命令和状态 API
# ============================================================
@app.get("/api/minecraft/config")
async def get_minecraft_config():
    config = load_config()
    mc = config.get("minecraft", {})
    return {
        "enabled": mc.get("enabled", False),
        "host": mc.get("host", "127.0.0.1"),
        "port": mc.get("port", 25565),
        "username": mc.get("username", "MyBot_AI"),
        "auth": mc.get("auth", "offline")
    }

@app.post("/api/minecraft/config")
async def update_minecraft_config(request: Request):
    data = await request.json()
    config = load_config() or {}
    mc = config.get("minecraft") or {}
    # 只更新表单里的这几项，保留 proactive / proactive_interval 等其它设置
    mc.update({
        "enabled": data.get("enabled", False),
        "host": data.get("host", "127.0.0.1"),
        "port": int(data.get("port", 25565)),
        "username": data.get("username", "MyBot_AI"),
        "auth": data.get("auth", "offline")
    })
    config["minecraft"] = mc
    save_config(config)
    # 推给已连接的桥接器：它会断开当前机器人并用新地址重新进服
    await mc_hub.push_config()
    return {"status": "ok", "bridge_connected": mc_hub.status()["bridge_connected"]}

PACK_DIR = Path("static/minecraft/packs")
PACK_DIR.mkdir(parents=True, exist_ok=True)

@app.post("/api/minecraft/packs")
async def upload_pack(file: UploadFile = File(...)):
    if not file.filename.endswith(".zip"):
        return JSONResponse(status_code=400, content={"error": "只支持 ZIP 格式"})
    safe_name = file.filename.replace(" ", "_")
    save_path = PACK_DIR / safe_name
    try:
        with open(save_path, "wb") as f:
            content = await file.read()
            f.write(content)
        if not zipfile.is_zipfile(save_path):
            save_path.unlink()
            return JSONResponse(status_code=400, content={"error": "无效的 ZIP 文件"})
        return {"status": "ok", "filename": safe_name}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/minecraft/packs")
async def list_packs():
    packs = []
    for f in PACK_DIR.glob("*.zip"):
        packs.append({
            "name": f.name,
            "size": f.stat().st_size,
            "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()
        })
    return packs

@app.delete("/api/minecraft/packs/{filename}")
async def delete_pack(filename: str):
    path = PACK_DIR / filename
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "文件不存在"})
    path.unlink()
    return {"status": "ok"}

@app.post("/api/minecraft/command")
async def send_minecraft_command(request: Request):
    """
    让机器人在服务器里执行一条指令，并返回真实结果：
    - 桥接器没连上 / 机器人不在服务器 / 超时 → success=false 和原因（HTTP 503/504）；
    - 成功 → success=true，output 是执行后 1~2 秒内服务器回给机器人的消息（例如“权限不足”“已传送”）。
    旧版用了 Starlette 不存在的 conn.send(str)，异常被吞掉后照样返回 ok。
    """
    try:
        data = await request.json()
    except Exception:
        data = {}
    command = str((data or {}).get("command", "")).strip().lstrip("/")
    if not command:
        return JSONResponse(status_code=400, content={"success": False, "error": "缺少 command 参数"})
    res = await mc_hub.request({"type": "send_command", "command": command}, timeout=10)
    output = (res.get("data") or {}).get("output", []) if isinstance(res.get("data"), dict) else []
    body = {"success": res["success"], "command": "/" + command, "output": output, "error": res.get("error", "")}
    if res["success"]:
        return body
    code = 504 if "没有回应" in body["error"] else 503
    return JSONResponse(status_code=code, content=body)


@app.get("/api/minecraft/bridge")
async def get_minecraft_bridge_status():
    """中转与桥接器状态：桥接器是否连接、机器人是否在服务器、最近错误"""
    return {**mc_hub.status(), "config": mc_hub.bridge_config()}

# ===== 新增：Minecraft 状态查询 =====
@app.get("/api/minecraft/status")
async def get_minecraft_status():
    """返回 AI 玩家的实时状态（如果适配器已加载）"""
    if not bot:
        return {"error": "Bot not initialized"}
    # 获取 Minecraft 适配器
    mc_adapter = None
    for adapter in bot.adapters:
        if adapter.platform_name == "minecraft_player":
            mc_adapter = adapter
            break
    if not mc_adapter:
        return {"error": "Minecraft 适配器未加载", "bridge": mc_hub.status()}
    # 组装状态：connected 表示“机器人真的在服务器里”，而不只是适配器连上了中转
    state = mc_adapter.ai_state.copy()
    state["nearby_players"] = mc_adapter.nearby_players
    hub = mc_hub.status()
    state["connected"] = hub["bot_online"]
    state["bridge"] = hub
    return state

# ============================================================
# 原有系统 API
# ============================================================
@app.get("/api/providers")
def get_providers():
    return PROVIDERS

@app.get("/api/config")
def get_config():
    return mask_secrets(load_config() or {})

@app.post("/api/config")
async def update_config(request: Request):
    data = await request.json()
    if not isinstance(data, dict):
        return JSONResponse(status_code=400, content={"error": "配置格式错误"})
    try:
        current = load_config() or {}
    except FileNotFoundError:
        current = {}
    save_config(merge_config(current, data))
    return {"status": "ok"}

@app.post("/api/config/reload")
async def reload_config():
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        agent.reload()
        return {"status": "ok"}
    return {"error": "Agent not found"}

@app.get("/api/logs")
def get_logs():
    return log_messages[-100:]

@app.post("/api/logs/clear")
def clear_logs():
    log_messages.clear()
    return {"status": "ok"}

@app.get("/api/status")
def get_status():
    if bot is None:
        return {"error": "Bot not initialized"}
    main_tokens = sub_tokens = 0
    ai_state = {"configured": False, "model": ""}
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        try:
            from plugins.agent_plugin import agent
            if agent:
                main_tokens, sub_tokens = agent.get_token_usage()
                ai_state = {"configured": agent.main_ai is not None,
                            "model": agent.main_ai.model if agent.main_ai else ""}
        except:
            pass
    return {
        "system": bot.get_system_info(),
        "adapters": bot.get_adapters_status(),
        "plugins": bot.get_plugins_info(),
        "stats": stats,
        "ai": ai_state,
        "tokens": {"main_ai": main_tokens, "sub_ai": sub_tokens, "total": main_tokens + sub_tokens}
    }

@app.get("/api/stats")
def get_stats():
    return stats

@app.post("/api/chat")
async def chat_with_bot(request: Request):
    data = await request.json()
    msg = data.get("message", "")
    if not msg:
        return {"reply": "请输入内容~"}
    try:
        from plugins.agent_plugin import agent
        reply = await asyncio.wait_for(
            agent.process_message(msg, user_id="web_console", session_id="web_console"), timeout=75)  # 联网查资料要几轮
        return {"reply": reply}
    except asyncio.TimeoutError:
        return {"reply": "AI 思考太久了，请稍后再试~"}
    except Exception as e:
        return {"reply": f"出错了: {str(e)}"}

# ============================================================
# 插件管理 API
# ============================================================
@app.post("/api/plugins/upload")
async def upload_plugin(file: UploadFile = File(...)):
    if not file.filename.endswith(".zip"):
        return JSONResponse(status_code=400, content={"error": "只支持 ZIP 文件"})
    try:
        contents = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
            tmp.write(contents)
            tmp_path = tmp.name
        plugin_name = None
        with zipfile.ZipFile(tmp_path, "r") as zf:
            for member in zf.namelist():
                if member.startswith("/") or ".." in member:
                    raise ValueError("非法文件路径")
            extract_dir = tempfile.mkdtemp()
            zf.extractall(extract_dir)
            root_files = os.listdir(extract_dir)
            if len(root_files) == 1 and os.path.isdir(os.path.join(extract_dir, root_files[0])):
                source_path = os.path.join(extract_dir, root_files[0])
                plugin_dir = root_files[0]
            else:
                source_path = extract_dir
                plugin_dir = os.path.basename(extract_dir)
            py_files = [f for f in os.listdir(source_path) if f.endswith(".py")]
            if not py_files:
                return JSONResponse(status_code=400, content={"error": "ZIP 中没有 Python 文件"})
            plugin_name = plugin_dir if plugin_dir != os.path.basename(extract_dir) else py_files[0][:-3]
            plugins_dir = os.path.join(os.path.dirname(__file__), "..", "plugins")
            dest = os.path.join(plugins_dir, plugin_name)
            if os.path.exists(dest):
                return JSONResponse(status_code=400, content={"error": f"插件 '{plugin_name}' 已存在"})
            if os.path.isdir(source_path):
                shutil.move(source_path, dest)
            else:
                os.makedirs(dest, exist_ok=True)
                for item in os.listdir(source_path):
                    shutil.move(os.path.join(source_path, item), os.path.join(dest, item))
        os.unlink(tmp_path)
        shutil.rmtree(extract_dir, ignore_errors=True)
        if bot and plugin_name:
            try:
                mod = importlib.import_module(f"plugins.{plugin_name}")
                from core.plugin_manager import Plugin
                bot.plugin_manager.plugins[plugin_name] = Plugin(plugin_name, mod, bot.plugin_manager)
                return {"status": "ok", "plugin": plugin_name, "message": "插件已安装并激活"}
            except Exception as e:
                return {"status": "ok", "plugin": plugin_name, "message": f"插件已安装，激活失败: {e}"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/plugins")
def get_plugins():
    return [{"name": n, "has_commands": bool(p.commands), "has_event_handler": p.has_event_handler,
             "has_schedule": p.schedule_task is not None, "config_schema": p.config_schema, "config": p.config}
            for n, p in bot.plugin_manager.plugins.items()]

@app.get("/api/plugins/{name}/config")
def get_plugin_config(name: str):
    p = bot.plugin_manager.get_plugin(name)
    if not p:
        return JSONResponse(status_code=404, content={"error": "plugin not found"})
    return {"name": name, "config": p.config, "schema": p.config_schema}

@app.post("/api/plugins/{name}/config")
async def save_plugin_config(name: str, request: Request):
    p = bot.plugin_manager.get_plugin(name)
    if not p:
        return JSONResponse(status_code=404, content={"error": "plugin not found"})
    p.save_config(await request.json())
    return {"status": "ok"}

@app.post("/api/plugins/scaffold")
async def scaffold_plugin(request: Request):
    data = await request.json()
    from core.scaffold import create_plugin
    return create_plugin(data.get("name", "my_plugin"), data.get("description", ""))

@app.get("/api/logs/file")
def get_log_file(lines: int = 200):
    try:
        log_path = Path("data/logs/bot.log")
        if not log_path.exists():
            return {"content": "暂无日志文件"}
        with open(log_path, "r", encoding="utf-8") as f:
            return {"content": "".join(f.readlines()[-lines:])}
    except:
        return {"content": "读取失败"}

@app.get("/api/performance")
def get_performance():
    try:
        import psutil
        return {
            "cpu": psutil.cpu_percent(interval=0.3),
            "memory": psutil.virtual_memory().percent,
            "disk": psutil.disk_usage("/").percent,
            "process_memory": round(psutil.Process().memory_info().rss / 1024 / 1024, 1)
        }
    except:
        return {"cpu": 0, "memory": 0, "disk": 0, "process_memory": 0}

@app.get("/api/plugins/export")
def export_plugins():
    if not bot:
        return []
    return [{"name": n, "commands": list(p.commands.keys()) if p.commands else [],
             "has_event_handler": p.has_event_handler, "has_schedule": p.schedule_task is not None,
             "config": p.config} for n, p in bot.plugin_manager.plugins.items()]

@app.post("/api/backup")
def create_backup():
    import shutil
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = Path("backups")
    backup_path.mkdir(exist_ok=True)
    shutil.make_archive(str(backup_path / f"backup_{timestamp}"), "zip", root_dir=".", base_dir=".")
    return {"status": "ok", "file": f"backup_{timestamp}.zip"}

# ============================================================
# 知识库 API
# ============================================================
@app.get("/api/knowledge")
def get_knowledge_list():
    kb_path = Path("data/knowledge")
    kb_path.mkdir(parents=True, exist_ok=True)
    docs = []
    for fname in os.listdir(str(kb_path)):
        if fname.endswith(".json"):
            with open(kb_path / fname, "r", encoding="utf-8") as f:
                doc = json.load(f)
                doc["file"] = fname
                docs.append(doc)
    return docs

@app.post("/api/knowledge")
async def add_knowledge(request: Request):
    data = await request.json()
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()
    tags = data.get("tags", "")
    if not title or not content:
        return JSONResponse(status_code=400, content={"error": "标题和内容不能为空"})
    kb_path = Path("data/knowledge")
    kb_path.mkdir(parents=True, exist_ok=True)
    fname = title.replace("/", "_").replace("\\", "_") + ".json"
    doc = {"title": title, "content": content, "tags": [t.strip() for t in tags.split(",") if t.strip()]}
    with open(kb_path / fname, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    return {"status": "ok"}

@app.delete("/api/knowledge/{fname}")
def delete_knowledge(fname: str):
    kb_path = Path("data/knowledge") / fname
    if kb_path.exists():
        kb_path.unlink()
        return {"status": "ok"}
    return JSONResponse(status_code=404, content={"error": "文件不存在"})

# ============================================================
# 直播 API
# ============================================================
@app.post("/api/live/start")
async def api_start_live(request: Request):
    if not bot:
        return {"error": "Bot not initialized"}
    data = await request.json()
    topic = data.get("topic", "")
    with_stream = data.get("stream", False)
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        msg = await agent.start_live(topic, with_stream=with_stream)
        return {"message": msg}
    return {"error": "Agent not found"}

@app.post("/api/live/stop")
async def api_stop_live():
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        msg = await agent.end_live()
        return {"message": msg}
    return {"error": "Agent not found"}

@app.post("/api/live/switch_sis")
async def api_switch_sis():
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        msg = await agent.live_switch_sis()
        return {"message": msg}
    return {"error": "Agent not found"}

@app.post("/api/live/switch_sister")
async def api_switch_sister():
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        msg = await agent.live_switch_sister()
        return {"message": msg}
    return {"error": "Agent not found"}

@app.get("/api/live/status")
async def api_live_status():
    agent_plugin = bot.plugin_manager.get_plugin("agent_plugin")
    if agent_plugin:
        from plugins.agent_plugin import agent
        return agent.get_live_status()
    return {"status": "offline", "viewers": 0, "likes": 0, "history": []}

# ============================================================
# WebSocket TTS 端点
# ============================================================
@app.websocket("/ws/tts")
async def websocket_tts_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        data = await websocket.receive_text()
        msg = json.loads(data)
        text = msg.get("text", "")
        if not text:
            await websocket.send_text(json.dumps({"error": "缺少文本"}))
            return
        from plugins.agent_plugin import agent
        await agent.start_tts_stream(text, websocket)
    except WebSocketDisconnect:
        print("TTS WebSocket 断开")
    except Exception as e:
        try:
            await websocket.send_text(json.dumps({"error": str(e)}))
        except:
            pass

# ============================================================
# VRM 活皮套
# ============================================================
def _render_vrm_viewer(page_cfg: dict) -> HTMLResponse:
    try:
        with open("static/vrm_viewer.html", "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        return HTMLResponse("<h1>缺少 static/vrm_viewer.html</h1>", status_code=500)
    # 注入页面配置（</ 转义防止提前闭合 script）
    payload = json.dumps(page_cfg, ensure_ascii=False).replace("</", "<\\/")
    return HTMLResponse(html.replace("/*__MYBOT_VRM_CONFIG__*/null", payload))


def _vrm_page_config(for_obs: bool) -> dict:
    from core.avatar_settings import resolve_vrm_model, resolve_libs
    st = _avatar_settings()
    v = st["vrm"]
    model = resolve_vrm_model(v)
    return {
        "modelUrl": ("/" + quote(model)) if model else None,
        "modelMissing": None if model else v.get("model_path"),
        "scale": v["scale"], "xOffset": v["x_offset"], "yOffset": v["y_offset"],
        "transparent": bool(v["background_transparent"]) if for_obs else False,
        "showUi": not for_obs,
        "cameraFov": v["camera_fov"], "cameraPosition": v["camera_position"], "cameraTarget": v["camera_target"],
        "lightIntensity": v["light_intensity"],
        "lookAt": v["look_at"],
        "crossfade": v["crossfade"],
        "idle": v["idle_animation"],
        "proceduralIdle": v["procedural_idle"],
        # 逻辑表情名 → 模型中的表情名，例如 {surprised: "Surprised"}
        "expressionNames": {str(k): str(x) for k, x in (v.get("expression_names") or {}).items()},
        "expressionFallback": v.get("expression_fallback") or {},
        "talkingExpressionScale": v["talking_expression_scale"],
        "relaxOverrides": v["relax_expression_overrides"],
        "jawFallback": v["jaw_fallback"], "jawMaxAngle": v["jaw_max_angle"],
        "blinkInterval": v["blink_interval"], "blinkDuration": v["blink_duration"],
        "visemeAttack": v["viseme_attack_rate"], "visemeRelease": v["viseme_release_rate"], "visemeTimeout": v["viseme_timeout"],
        "exprSwitchSpeed": v["expression_switch_speed"], "exprFadeSpeed": v["expression_fade_speed"],
        "exprHold": st["expression"]["hold"], "exprTail": st["expression"]["tail"],
        "page": "obs" if for_obs else "viewer",
        # 动作标签 / 思考动作
        "actionTags": v.get("action_tags") or {},
        "thinkingAnimation": v.get("thinking_animation") or "",
        # 眨眼 / 视线
        "autoBlink": v["auto_blink"], "doubleBlinkChance": v["double_blink_chance"],
        "saccade": v["saccade"], "saccadeInterval": v["saccade_interval"], "saccadeRange": v["saccade_range"],
        "lookAtSpeed": v["look_at_speed"], "mouseIdleReturn": v["mouse_idle_return"],
        # 浏览器端五元音口型（参数与服务端 lipsync 段共用）
        "lipsync": {
            "mode": st["lipsync"]["web_mode"],
            "volume": v["browser_audio_volume"], "fftSize": v["lipsync_fft_size"],
            "gain": st["lipsync"]["gain"], "minOpen": st["lipsync"]["min_open"],
            "noiseFloorDb": st["lipsync"]["noise_floor_db"], "dynamicRangeDb": st["lipsync"]["dynamic_range_db"],
            "attack": st["lipsync"]["attack"], "release": st["lipsync"]["release"],
            "useVowels": st["lipsync"]["use_vowels"], "formantScale": st["lipsync"]["formant_scale"],
            "vowelSharpness": st["lipsync"]["vowel_sharpness"], "vowelSmoothing": st["lipsync"]["vowel_smoothing"],
        },
    }


def _render_vrm_page(for_obs: bool) -> HTMLResponse:
    from core.avatar_settings import resolve_libs
    st = _avatar_settings()
    libs = resolve_libs(st["vrm"])
    resp = _render_vrm_viewer(_vrm_page_config(for_obs))
    importmap = {"imports": {
        "three": libs["three"], "three/addons/": libs["three_addons"],
        "@pixiv/three-vrm": libs["three_vrm"], "@pixiv/three-vrm-animation": libs["three_vrm_animation"],
    }}
    body = resp.body.decode("utf-8").replace("/*__MYBOT_IMPORTMAP__*/null", json.dumps(importmap))
    return HTMLResponse(body, status_code=resp.status_code)


@app.get("/vrm", response_class=HTMLResponse)
def vrm_display():
    """OBS 浏览器源使用的透明背景 VRM 页面"""
    if not _avatar_settings()["vrm"]["enabled"]:
        return HTMLResponse("<h1>VRM 未启用，请在配置文件或仪表盘中开启（vrm.enabled: true）</h1>"
                            "<p>调试可直接打开 <a href='/vrm-viewer'>/vrm-viewer</a>。</p>")
    return _render_vrm_page(for_obs=True)

# ============================================================
# TTS 测试页面
# ============================================================
@app.get("/tts", response_class=HTMLResponse)
def tts_test_page():
    html = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>TTS 语音合成测试</title>
    <style>
        body {
            background: #0a0a14;
            color: #d4d4e0;
            font-family: 'Segoe UI', sans-serif;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
            margin: 0;
        }
        .card {
            background: rgba(255,255,255,0.05);
            backdrop-filter: blur(12px);
            border-radius: 24px;
            padding: 40px;
            width: 90%;
            max-width: 600px;
            border: 1px solid rgba(255,255,255,0.08);
            box-shadow: 0 20px 60px rgba(0,0,0,0.6);
        }
        h1 {
            font-size: 1.8rem;
            font-weight: 300;
            margin-bottom: 8px;
            color: #a78bfa;
        }
        p.sub {
            color: #8a8aa0;
            margin-bottom: 28px;
        }
        textarea {
            width: 100%;
            padding: 14px;
            background: rgba(0,0,0,0.3);
            border: 1px solid #2a2a40;
            border-radius: 12px;
            color: #fff;
            font-size: 1rem;
            resize: vertical;
            min-height: 100px;
            outline: none;
            transition: border 0.2s;
        }
        textarea:focus {
            border-color: #a78bfa;
        }
        .btn {
            background: #7c3aed;
            border: none;
            color: #fff;
            font-weight: 600;
            padding: 12px 28px;
            border-radius: 40px;
            font-size: 1rem;
            cursor: pointer;
            transition: all 0.2s;
            margin-top: 16px;
            width: 100%;
        }
        .btn:hover {
            background: #6d28d9;
            transform: scale(1.02);
            box-shadow: 0 8px 24px rgba(124,58,237,0.3);
        }
        .btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }
        #status {
            margin-top: 20px;
            font-size: 0.9rem;
            color: #8a8aa0;
            text-align: center;
        }
        #status .ok { color: #34d399; }
        #status .error { color: #f87171; }
        #audio-container {
            margin-top: 20px;
            display: none;
        }
        audio {
            width: 100%;
            border-radius: 12px;
        }
    </style>
</head>
<body>
<div class="card">
    <h1>▣ TTS 语音合成</h1>
    <p class="sub">输入文字，通过 WebSocket 实时合成语音</p>
    <textarea id="textInput" placeholder="输入你想让 AI 说的话...">你好，我是你的虚拟助手，很高兴见到你！</textarea>
    <button class="btn" id="speakBtn">🔊 合成并播放</button>
    <div id="status">│ 等待连接...</div>
    <div id="audio-container">
        <audio id="audioPlayer" controls></audio>
    </div>
</div>
<script>
    const textInput = document.getElementById('textInput');
    const speakBtn = document.getElementById('speakBtn');
    const statusEl = document.getElementById('status');
    const audioContainer = document.getElementById('audio-container');
    const audioPlayer = document.getElementById('audioPlayer');

    let ws = null;
    let isConnected = false;
    let audioChunks = [];

    function connectWebSocket() {
        if (ws && ws.readyState === WebSocket.OPEN) return;
        ws = new WebSocket('ws://' + window.location.host + '/ws/tts');
        ws.binaryType = 'arraybuffer';
        ws.onopen = () => {
            isConnected = true;
            statusEl.innerHTML = '● <span class="ok">WebSocket 已连接，可以合成</span>';
            speakBtn.disabled = false;
        };
        ws.onclose = () => {
            isConnected = false;
            statusEl.innerHTML = '× <span class="error">WebSocket 断开，尝试重连...</span>';
            speakBtn.disabled = true;
            setTimeout(connectWebSocket, 2000);
        };
        ws.onerror = (e) => {
            statusEl.innerHTML = '! <span class="error">WebSocket 错误</span>';
        };
        ws.onmessage = (ev) => {
            if (typeof ev.data === 'string') {
                try {
                    const msg = JSON.parse(ev.data);
                    if (msg.error) {
                        statusEl.innerHTML = '× ' + msg.error;
                        return;
                    }
                    if (msg.status === 'done') {
                        if (audioChunks.length > 0) {
                            const blob = new Blob(audioChunks, { type: 'audio/mpeg' });
                            const url = URL.createObjectURL(blob);
                            audioPlayer.src = url;
                            audioContainer.style.display = 'block';
                            audioPlayer.play();
                            statusEl.innerHTML = '● <span class="ok">播放中...</span>';
                            audioChunks = [];
                        }
                    }
                } catch(e) {
                    console.warn('非 JSON 消息', ev.data);
                }
            } else if (ev.data instanceof ArrayBuffer) {
                audioChunks.push(ev.data);
                statusEl.innerHTML = '│ 接收音频数据... (' + audioChunks.length + ' 块)';
            }
        };
    }

    function speak() {
        const text = textInput.value.trim();
        if (!text) {
            statusEl.innerHTML = '! 请输入文字';
            return;
        }
        if (!isConnected) {
            statusEl.innerHTML = '│ WebSocket 未连接，请稍候...';
            return;
        }
        audioChunks = [];
        audioContainer.style.display = 'none';
        statusEl.innerHTML = '│ 正在合成...';
        ws.send(JSON.stringify({ text: text }));
    }

    speakBtn.addEventListener('click', speak);
    textInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            speak();
        }
    });

    connectWebSocket();
</script>
</body>
</html>'''
    return HTMLResponse(html)

# ============================================================
# VMC 测试 API
# ============================================================
@app.post("/api/vmc/test")
async def test_vmc_connection(request: Request):
    """
    向 Warudo 连续发送 3 秒：开心表情 + 依次 A/I/U/E/O 口型。
    如果主程序已经有发往同一地址的 VMC 发送端，就直接用它（另开一个发送端会和主发送端互相覆盖，表情一闪就没）。
    注意：UDP 发出去不代表对方收到了，请以 Warudo 画面为准。
    """
    data = await request.json()
    ip = str(data.get("ip", "127.0.0.1")).strip()
    try:
        port = int(data.get("port", 39539))
    except (TypeError, ValueError):
        return {"success": False, "message": "端口必须是数字"}
    from core.vmc_client import VMCClient
    client, temp = None, False
    try:
        try:
            from plugins.agent_plugin import agent
            if agent.vmc is not None and agent.vmc.status()["target"] == f"{ip}:{port}":
                client = agent.vmc
        except Exception:
            client = None
        if client is None:
            vmc_cfg = dict(_avatar_settings()["vmc"])
            vmc_cfg.update({"ip": ip, "port": port})
            client, temp = VMCClient.from_config(vmc_cfg), True
        client.set_expression("happy", 1.0)
        for v in ("aa", "ih", "ou", "ee", "oh"):
            for _ in range(6):
                client.set_visemes({v: 0.8})
                await asyncio.sleep(0.1)
        client.set_visemes({})
        await asyncio.sleep(0.5)
        client.set_expression("neutral", 1.0)
        st = client.status()
        if st.get("send_errors"):
            return {"success": False, "message": f"发送出错 {st['send_errors']} 次：{st['last_error']}，请检查 IP/端口"}
        return {"success": True, "message": f"已向 {ip}:{port} 发送 3 秒开心表情和 A/I/U/E/O 口型，请观察 Warudo 皮套。"
                                             f"没反应请检查 Warudo 的 VMC Receiver 端口和 vmc.blendshape_style"}
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        if temp and client is not None:
            client.close()

@app.get("/vrm-viewer", response_class=HTMLResponse)
def vrm_viewer_page():
    """调试用预览页（带状态面板和动作按钮）"""
    return _render_vrm_page(for_obs=False)

# ============================================================
# 主仪表盘 HTML（专业版）
# ============================================================
DASHBOARD_TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "dashboard.html"

@app.get("/login", response_class=HTMLResponse)
def login_page():
    return HTMLResponse(LOGIN_PAGE.replace("__ERROR__", ""))


@app.post("/login")
async def login_submit(request: Request):
    from urllib.parse import parse_qs
    body = (await request.body()).decode("utf-8", errors="ignore")
    token = (parse_qs(body).get("token") or [""])[0]
    if not verify_login_token(token):
        await asyncio.sleep(1)  # 减缓暴力尝试
        return HTMLResponse(LOGIN_PAGE.replace("__ERROR__", '<div class="err">令牌错误</div>'), status_code=401)
    resp = RedirectResponse("/", status_code=303)
    resp.headers.append("set-cookie", session_cookie_header())
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.headers.append("set-cookie", session_cookie_header(clear=True))
    return resp


CONSOLE_INDEX = Path("static/console/index.html")


@app.get("/", response_class=HTMLResponse)
def dashboard():
    # FIELD HUD 控制台（PR #3）
    return HTMLResponse(DASHBOARD_TEMPLATE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})


@app.get("/console", response_class=HTMLResponse)
def dashboard_console():
    # 陪伴 / 工作双模式控制台（PR #2，Live2D 占位槽），作为备用入口保留
    try:
        return HTMLResponse(CONSOLE_INDEX.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})
    except FileNotFoundError:
        return RedirectResponse("/", status_code=303)


@app.get("/classic")
def dashboard_classic():
    # 旧版内嵌页面已移除，保留地址避免书签失效
    return RedirectResponse("/", status_code=303)

# ============================================================
# 启动入口
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

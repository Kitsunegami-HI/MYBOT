# adapters/minecraft_player_adapter.py
import asyncio
import json
import websockets
from core.adapter import Adapter
from core.event import PrivateMessageEvent, EventType

class MinecraftPlayerAdapter(Adapter):
    def __init__(self, ws_url="ws://127.0.0.1:8000/ws/minecraft"):
        super().__init__(platform_name="minecraft_player")
        self.ws_url = ws_url
        self.websocket = None
        self.agent = None  # 由外部注入 AgentManager

        # AI 自身状态
        self.ai_state = {
            "username": "MyBot_AI",
            "position": (0, 0, 0),
            "yaw": 0.0,
            "pitch": 0.0,
            "health": 20,
            "food": 20,
            "game_mode": "survival",
            "inventory": [],
            "equipment": {}
        }
        self.nearby_players = []

    async def start(self):
        print(f"⛏️ Minecraft 适配器启动，连接 {self.ws_url.split('?', 1)[0]} ...")
        while True:
            try:
                async with websockets.connect(self.ws_url) as ws:
                    self.websocket = ws
                    print("✅ Minecraft WebSocket 已连接")
                    async for raw_msg in ws:
                        data = json.loads(raw_msg)
                        await self._handle_game_event(data)
            except Exception as e:
                print(f"❌ Minecraft 连接断开: {e}，5秒后重连...")
                await asyncio.sleep(5)

    async def _handle_game_event(self, data):
        evt = data.get('type')
        if evt == 'chat':
            username = data.get('username')
            message = data.get('message')
            if username == self.ai_state.get('username'):
                return
            event = PrivateMessageEvent(
                type=EventType.MESSAGE_PRIVATE,
                platform=self.platform_name,
                user_id=username,
                user_name=username,
                message=message,
                adapter=self
            )
            await self._emit_event(event)

        elif evt == 'player_joined':
            username = data.get('username')
            if self.agent and self.agent.behavior_config.get('proactive', False):
                asyncio.create_task(self._auto_greet(username))

        elif evt == 'player_left':
            username = data.get('username')
            self.nearby_players = [p for p in self.nearby_players if p['name'] != username]

        elif evt == 'ai_position':
            pos = data.get('position', [0,0,0])
            self.ai_state['position'] = tuple(pos)
            self.ai_state['yaw'] = data.get('yaw', 0)
            self.ai_state['pitch'] = data.get('pitch', 0)

        elif evt == 'nearby_players':
            self.nearby_players = data.get('players', [])

        elif evt == 'health_update':
            self.ai_state['health'] = data.get('health', 20)
            self.ai_state['food'] = data.get('food', 20)

        elif evt == 'inventory_update':
            self.ai_state['inventory'] = data.get('inventory', [])
            self.ai_state['equipment'] = data.get('equipment', {})

        elif evt == 'gamemode_update':
            self.ai_state['game_mode'] = data.get('gamemode', 'survival')

    async def _auto_greet(self, username):
        if not self.agent:
            return
        resp = await self.agent.main_ai.chat(
            f"新玩家 {username} 加入了游戏，请用一句话欢迎（20字以内）"
        )
        reply = resp.get('content', f'欢迎 {username} 来到我的世界~')
        await self.send_message("public", reply)

    async def send_message(self, target: str, message: str):
        if not self.websocket:
            return
        if target.startswith("player_"):
            player = target[7:]
            payload = {"type": "send_command", "command": f"tell {player} {message}"}
        elif target == "public":
            payload = {"type": "send_chat", "message": message}
        elif target.startswith("command_"):
            cmd = target[8:]
            payload = {"type": "send_command", "command": cmd}
        else:
            payload = {"type": "send_chat", "message": message}
        await self.websocket.send(json.dumps(payload))

    async def send_action(self, action_type: str, **kwargs):
        if not self.websocket:
            return
        payload = {"type": action_type, **kwargs}
        await self.websocket.send(json.dumps(payload))

    async def stop(self):
        if self.websocket:
            await self.websocket.close()
"""
B站直播适配器
监听弹幕 → AI 流式回复 → 驱动皮套表情 + TTS 语音合成
"""

import asyncio
import re
import time
from core.adapter import Adapter
from bilibili_api import live, Credential
from bilibili_api.live import LiveRoom, Danmaku


class BilibiliLiveAdapter(Adapter):
    def __init__(self, room_id: str, cookie: str, uid: str, agent_manager=None):
        super().__init__(platform_name="bilibili_live")
        self.room_id = int(room_id)
        self.uid = uid
        self.cookie_str = cookie
        self.agent = agent_manager
        # 限流控制：每1秒最多调用一次AI判断
        self._last_ai_check_time = 0
        self._ai_check_interval = 1.0  # 改为1秒

        print(f"[B站直播] agent_manager 传入状态: {agent_manager is not None}")

        cookies = self._parse_cookie_string(cookie)
        self.credential = Credential(
            sessdata=cookies.get('SESSDATA', ''),
            buvid3=cookies.get('buvid3', ''),
            bili_jct=cookies.get('bili_jct', ''),
            dedeuserid=cookies.get('DedeUserID', uid)
        )

        self.live_room = LiveRoom(room_display_id=self.room_id, credential=self.credential)
        self._client = None
        self._task = None

    def _parse_cookie_string(self, cookie_str: str) -> dict:
        cookies = {}
        for item in cookie_str.split(';'):
            item = item.strip()
            if '=' in item:
                key, value = item.split('=', 1)
                cookies[key.strip()] = value.strip()
        return cookies

    async def start(self):
        while True:
            print(f"[B站直播] 连接直播间 {self.room_id} ...")
            try:
                self._client = live.LiveDanmaku(self.room_id, credential=self.credential)

                @self._client.on('DANMU_MSG')
                async def on_danmaku(event):
                    info = event['data']['info']
                    user_name = info[2][1]
                    user_id = str(info[2][0])
                    content = info[1]

                    # ===== 过滤 AI 自己的回复（防止循环） =====
                    if content.startswith("[AI]"):
                        print(f"[弹幕] 忽略 AI 自己的回复: {content}")
                        return

                    print("[弹幕] 🎯 收到弹幕事件，开始处理...")
                    print(f"[弹幕] {user_name}: {content}")

                    # ===== 1. 检查 agent 和直播状态 =====
                    if self.agent is None:
                        print("[调试] ❌ self.agent 为 None，无法处理弹幕")
                        return
                    if not self.agent.live_engine.is_live:
                        print("[调试] ❌ 直播未开启，忽略弹幕")
                        return
                    print("[调试] ✅ 直播状态正常")

                    if self.agent.is_user_blocked(user_id):
                        print(f"[调试] ❌ 用户 {user_id} 在黑名单中")
                        return
                    print("[调试] ✅ 用户未屏蔽")

                    # ===== 2. 判断是否值得回答（快速关键词 + AI判断） =====
                    print("[调试] 2. 判断是否值得回答...")
                    if not await self._should_answer_quick(user_name, content):
                        print("[调试] ❌ 不值得回答，忽略")
                        return
                    print("[调试] ✅ 值得回答")

                    # ===== 3. 内容审核（关键词检查） =====
                    print("[调试] 3. 内容审核...")
                    block_keywords = ["色情", "政治", "敏感词", "广告"]
                    warn_keywords = ["擦边", "不礼貌"]
                    if any(kw in content for kw in block_keywords):
                        self.agent.block_user(user_id)
                        await self._send_danmaku(Danmaku(text=f"@{user_name} 违规发言，已被请出直播间"))
                        print("[调试] ❌ 违规，已封禁")
                        return
                    if any(kw in content for kw in warn_keywords):
                        await self._send_danmaku(Danmaku(text=f"@{user_name} 请注意弹幕礼仪喵~"))
                        print("[调试] ⚠️ 警告用户")
                        return
                    print("[调试] ✅ 审核通过")

                    # ===== 4. 调用流式处理 =====
                    print("[调试] 4. 调用 agent.process_message_stream（流式）...")
                    full_reply = ""
                    try:
                        async for chunk in self.agent.process_message_stream(
                            user_message=content,
                            user_id=user_id,
                            at_bot=False,
                            is_group=False,
                            session_id=f"bilibili_live_user{user_id}"
                        ):
                            full_reply += chunk
                            print(f"[流式] {chunk}", end="", flush=True)
                        print()
                        print(f"[调试] 完整回复: {full_reply}")
                    except Exception as e:
                        print(f"[调试] ❌ process_message_stream 异常: {e}")
                        full_reply = ""

                    # ===== 5. 发送回复弹幕（带 [AI] 标记） =====
                    if full_reply:
                        short_reply = f"[AI] {full_reply[:28]}"
                        if len(full_reply) > 28:
                            short_reply += "..."
                        print(f"[调试] 发送弹幕: {short_reply}")
                        await self._send_danmaku(Danmaku(text=short_reply))
                        print("[调试] ✅ 弹幕已发送")
                    else:
                        print("[调试] ❌ 回复为空，未发送弹幕")

                self._task = asyncio.create_task(self._client.connect())
                print("[B站直播] ✅ 弹幕监听已启动")

                while self._task and not self._task.done():
                    await asyncio.sleep(1)

            except Exception as e:
                print(f"[B站直播] 连接异常: {e}")

            print("[B站直播] 连接已断开，将在 10 秒后自动重连...")
            await asyncio.sleep(10)

    # ============================================================
    # 是否值得回答（快速关键词 + AI判断 + 限流1秒）
    # ============================================================
    async def _should_answer_quick(self, user_name: str, content: str) -> bool:
        """快速判断：先关键词匹配，再调用子AI（限流1秒）"""
        
        # ----- 1. 快速关键词匹配（直接回答） -----
        # 互动类关键词 -> 直接回答
        answer_keywords = [
            "亲亲", "抱抱", "贴贴", "么么哒", "爱你", "喜欢", "主播好", 
            "主播", "你好", "嗨", "hi", "hello", "在吗", "喵", "晚安",
            "早安", "下午好", "晚上好", "来了", "报道", "签到"
        ]
        # 这些关键词直接忽略（刷屏类）
        ignore_keywords = ["111", "222", "666", "刷屏", "重复"]
        for kw in ignore_keywords:
            if kw in content:
                print(f"[_should_answer] ❌ 忽略关键词: {kw}")
                return False
        for kw in answer_keywords:
            if kw in content.lower():
                print(f"[_should_answer] ✅ 关键词命中: {kw}，直接回答")
                return True

        # ----- 2. 短弹幕直接忽略（小于3个字） -----
        if len(content.strip()) < 3:
            print("[_should_answer] ❌ 弹幕太短，忽略")
            return False

        # ----- 3. 纯符号、纯数字、纯表情忽略 -----
        if re.match(r'^[\d\s\W]+$', content):
            print("[_should_answer] ❌ 纯符号/数字，忽略")
            return False

        # ----- 4. 调用子AI判断（限流控制：1秒） -----
        now = time.time()
        if now - self._last_ai_check_time < self._ai_check_interval:
            print("[_should_answer] ⏳ 限流中（1秒内），默认回答")
            return True  # 限流期间默认回答

        self._last_ai_check_time = now
        try:
            return await self._should_answer_with_ai(user_name, content)
        except Exception as e:
            print(f"[_should_answer] ❌ AI判断异常: {e}，默认回答")
            return True

    async def _should_answer_with_ai(self, user_name: str, content: str) -> bool:
        """调用子AI判断是否值得回答"""
        if not self.agent or not self.agent.sub_ai:
            return True

        # 获取最近的弹幕上下文（最多10条）
        history = self.agent.live_engine.chat_history
        recent_danmakus = [
            h['content'] for h in history[-10:]
            if h.get('role') == 'viewer'
        ]
        recent_str = "\n".join([f"- {d}" for d in recent_danmakus]) if recent_danmakus else "（无最近弹幕）"

        prompt = (
            f"你是直播间的审核管家。观众 {user_name} 发了一条弹幕：「{content}」。\n"
            f"最近直播间的弹幕记录如下：\n{recent_str}\n\n"
            "请判断这条弹幕是否值得主播回答。\n"
            "- 如果是无意义的刷屏、重复内容、纯符号、纯数字、或者与当前话题完全无关的骚扰信息，回复 IGNORE\n"
            "- 如果是有意义的提问、互动、赞美、正常聊天、问候等，回复 ANSWER\n"
            "只回复一个单词：IGNORE 或 ANSWER"
        )
        result = await self.agent.sub_ai.chat(prompt)
        answer = result["content"].strip().upper()
        print(f"[_should_answer] AI判断: {answer}")
        return "ANSWER" in answer

    # ============================================================
    # 发送弹幕
    # ============================================================
    async def _send_danmaku(self, danmaku: Danmaku):
        try:
            await self.live_room.send_danmaku(danmaku)
            print(f"[发送弹幕] ✅ 成功: {danmaku.text}")
        except Exception as e:
            print(f"[发送弹幕] ❌ 失败: {e}")

    async def send_message(self, target: str, message: str):
        pass

    async def stop(self):
        if self._task:
            self._task.cancel()
        if self._client:
            await self._client.disconnect()
        print("[B站直播] 已断开")
import subprocess
import os
import tempfile
import asyncio
from typing import Optional


class Streamer:
    def __init__(self, config: dict):
        live_cfg = config.get("live", {})
        self.enabled = live_cfg.get("enabled", False)
        self.rtmp_url = live_cfg.get("rtmp_url", "")          # B站推流地址
        self.rtmp_key = live_cfg.get("rtmp_key", "")          # B站推流密钥
        self.ffmpeg_path = live_cfg.get("ffmpeg_path", "ffmpeg")
        self.video_source = live_cfg.get("video_source", "")  # 视频源（本地画面/图片/屏幕捕获）
        self.audio_source = live_cfg.get("audio_source", "")  # 音频源（TTS输出或麦克风）
        self.process: Optional[subprocess.Popen] = None
        self.running = False

    def reload_config(self, config: dict):
        live_cfg = config.get("live", {})
        self.enabled = live_cfg.get("enabled", False)
        self.rtmp_url = live_cfg.get("rtmp_url", "")
        self.rtmp_key = live_cfg.get("rtmp_key", "")
        self.ffmpeg_path = live_cfg.get("ffmpeg_path", "ffmpeg")
        self.video_source = live_cfg.get("video_source", "")
        self.audio_source = live_cfg.get("audio_source", "")

    def start(self) -> bool:
        if not self.enabled or not self.rtmp_url or not self.rtmp_key:
            print("[推流] 推流地址或密钥未配置")
            return False

        full_url = f"{self.rtmp_url}{self.rtmp_key}"
        cmd = [
            self.ffmpeg_path,
            "-re",
            "-f", "lavfi",
            "-i", f"color=c=0x1a1a2e:s=1280x720:r=30",  # 默认深色背景
            "-vf", "drawtext=text='MyBot Live':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-b:v", "2500k",
            "-maxrate", "2500k",
            "-bufsize", "5000k",
            "-pix_fmt", "yuv420p",
            "-g", "60",
            "-f", "flv",
            full_url
        ]

        try:
            self.process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.running = True
            print("[推流] 已开始推流")
            return True
        except Exception as e:
            print(f"[推流] 启动失败: {e}")
            return False

    def stop(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
            self.running = False
            print("[推流] 已停止推流")
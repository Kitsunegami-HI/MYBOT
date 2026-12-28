"""让 bot 感知所在电脑的工具。只有管理员能用；文件只限共享文件夹，不提供命令执行。"""
import platform
import time
from datetime import datetime
from pathlib import Path

from . import tool_settings as settings

PROJECT = Path(__file__).resolve().parent.parent
MAX_FILE_BYTES = 10 * 1024 * 1024
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log", ".yaml", ".yml", ".ini", ".html", ".xml",
                 ".py", ".js", ".ts", ".css", ".java", ".c", ".cpp", ".h", ".srt"}


def shared_root() -> Path:
    root = Path(str(settings.top("shared_dir", "data/shared"))).expanduser()
    root = (root if root.is_absolute() else PROJECT / root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _inside(path: str) -> tuple:
    root = shared_root()
    target = (root / str(path or ".")).resolve()     # resolve 之后再比较，软链接也跑不出去
    if target != root and root not in target.parents:
        raise ValueError("只能访问共享文件夹里的内容")
    return root, target


def system_status() -> str:
    try:
        import psutil
    except ImportError:
        return "失败：缺少依赖 psutil，请运行 pip install -r requirements.txt"
    gb = 1024 ** 3
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(PROJECT))
    lines = [f"系统：{platform.system()} {platform.release()}",
             f"CPU：{psutil.cpu_percent(interval=0.3)}%（{psutil.cpu_count()} 线程）",
             f"内存：已用 {memory.percent}%，剩余 {memory.available / gb:.1f} GB / 共 {memory.total / gb:.1f} GB",
             f"磁盘：已用 {disk.percent}%，剩余 {disk.free / gb:.1f} GB",
             f"已开机：{(time.time() - psutil.boot_time()) / 3600:.1f} 小时"]
    battery = getattr(psutil, "sensors_battery", lambda: None)()
    if battery:
        lines.append(f"电量：{battery.percent:.0f}%（{'充电中' if battery.power_plugged else '用电池'}）")
    return "\n".join(lines)


def list_files(path: str = "") -> str:
    try:
        root, target = _inside(path)
        if not target.is_dir():
            return "失败：没有这个文件夹"
        items = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name))
        rows = [f"{p.relative_to(root).as_posix()}{'/' if p.is_dir() else f'（{p.stat().st_size} 字节）'}"
                for p in items[:100] if not p.is_symlink()]
    except (OSError, ValueError) as error:
        return f"失败：{error if type(error) is ValueError else type(error).__name__}"
    return "共享文件夹内容：\n" + "\n".join(rows) if rows else "共享文件夹是空的"


def read_file(path: str) -> str:
    try:
        root, target = _inside(path)
        if not target.is_file():
            return "失败：没有这个文件，可以先用 list_files 看看有什么"
        if target.stat().st_size > MAX_FILE_BYTES:
            return "失败：文件超过 10 MB"
        suffix = target.suffix.lower()
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return "失败：读 PDF 需要 pypdf，请运行 pip install -r requirements.txt"
            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(target)).pages[:30])
        elif suffix == ".docx":
            try:
                from docx import Document
            except ImportError:
                return "失败：读 Word 需要 python-docx，请运行 pip install -r requirements.txt"
            text = "\n".join(p.text for p in Document(str(target)).paragraphs)
        elif suffix in TEXT_SUFFIXES:
            raw = target.read_bytes()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("gb18030", "replace")
        else:
            return f"失败：不支持读取 {suffix or '无后缀'} 文件"
        name = target.relative_to(root).as_posix()
    except ValueError as error:
        return f"失败：{error}"
    except Exception as error:
        return f"失败：文件读不了（{type(error).__name__}）"
    if not text.strip():
        return "失败：文件里没有文字（可能是扫描件）"
    limit = settings.number("read_file", "max_chars", 8000, 500, 30000)
    return f"文件内容\n文件名：{name}\n\n{text[:limit]}" + ("\n（内容较长，后面已截断）" if len(text) > limit else "")


def save_note(content: str) -> str:
    content = str(content or "").strip()[:4000]
    if not content:
        return "失败：笔记内容为空"
    now = datetime.now()
    try:
        _, target = _inside(f"notes/{now:%Y-%m-%d}.md")
        target.parent.mkdir(exist_ok=True)
        with open(target, "a", encoding="utf-8") as f:
            f.write(f"- {now:%H:%M} {content}\n")
    except (OSError, ValueError) as error:
        return f"失败：笔记没写进去（{type(error).__name__}）"
    return f"已记到共享文件夹的 notes/{now:%Y-%m-%d}.md"

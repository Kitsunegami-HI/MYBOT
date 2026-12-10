"""Unity Web build discovery and HTTP headers for compressed browser assets."""
import json
from pathlib import Path

from fastapi.staticfiles import StaticFiles


BUILD_ROOT = Path(__file__).resolve().parent.parent / "static" / "unity-work"


def unity_build_status(root: Path = BUILD_ROOT) -> dict:
    unavailable = {"ready": False, "engine": "basic"}
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        files = {}
        for name in ("loader", "data", "framework", "code"):
            value = manifest[name]
            if not isinstance(value, str) or not value.startswith("Build/"):
                return unavailable
            target = (root / value).resolve()
            if root.resolve() not in target.parents or not target.is_file() or not target.stat().st_size:
                return unavailable
            files[name] = "/static/unity-work/" + value
        return {"ready": True, "engine": "unity", "files": files,
                "version": str(manifest.get("version", "local"))[:80]}
    except (OSError, ValueError, KeyError, TypeError):
        return unavailable


class UnityWebStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 206, 304) and path.endswith(".gz"):
            response.headers["Content-Encoding"] = "gzip"
            response.headers["Cache-Control"] = "no-cache"
            if path.endswith(".wasm.gz"):
                response.headers["Content-Type"] = "application/wasm"
            elif path.endswith(".js.gz"):
                response.headers["Content-Type"] = "application/javascript"
            else:
                response.headers["Content-Type"] = "application/octet-stream"
        return response

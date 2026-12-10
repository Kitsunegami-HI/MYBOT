"""Publish a complete local Unity Web build to the scene-discovery endpoint."""
import hashlib
import json
from pathlib import Path


def finalize(root: Path) -> dict:
    patterns = {"loader": "*.loader.js", "data": "*.data.gz",
                "framework": "*.framework.js.gz", "code": "*.wasm.gz"}
    result = {}
    digest = hashlib.sha256()
    for name, pattern in patterns.items():
        matches = list((root / "Build").glob(pattern))
        if len(matches) != 1 or not matches[0].stat().st_size:
            raise RuntimeError(f"Expected one non-empty {pattern}; found {len(matches)}")
        file = matches[0]
        result[name] = file.relative_to(root).as_posix()
        digest.update(file.name.encode())
        with file.open("rb") as content:
            for block in iter(lambda: content.read(1024 * 1024), b""):
                digest.update(block)
    result["version"] = digest.hexdigest()[:16]
    target = root / "manifest.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
    temporary.replace(target)
    return result


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent / "static" / "unity-work"
    print(json.dumps(finalize(root), ensure_ascii=False, indent=2))

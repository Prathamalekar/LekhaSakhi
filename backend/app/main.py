from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# The Dockerfile copies the built screens to /app/static.
STATIC_DIR = (Path(__file__).resolve().parent.parent / "static").resolve()

app = FastAPI(title="LekhaSakhi")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Keep this route LAST: it serves the screens and falls back to index.html.
@app.get("/{full_path:path}", include_in_schema=False)
def screens(full_path: str) -> FileResponse:
    if full_path.startswith("api/") or not STATIC_DIR.is_dir():
        raise HTTPException(status_code=404)
    file = (STATIC_DIR / full_path).resolve()
    if file.is_file() and file.is_relative_to(STATIC_DIR):
        return FileResponse(file)
    return FileResponse(STATIC_DIR / "index.html")
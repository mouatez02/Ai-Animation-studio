from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.api.routes import router

settings = get_settings()
settings.media_dir.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(router, prefix="/api/v1")
app.mount(\n    "/media",\n    StaticFiles(directory=str(settings.media_dir.resolve()), follow_symlink=False),\n    name="media",\n)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-animation-studio"}

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.core.config import get_settings
from app.api.routes import router

settings = get_settings()
settings.media_dir.mkdir(parents=True, exist_ok=True)
app = FastAPI(title=settings.app_name, version='0.1.0')
app.include_router(router, prefix='/api/v1')
app.mount('/media', StaticFiles(directory=str(settings.media_dir)), name='media')

@app.get('/health')
def health():
    return {'status': 'ok'}

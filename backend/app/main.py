from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import init_db
from .routers import animais, clima, dataset, previsoes, producao, rebanho


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Previsão de produção de leite", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])

for r in (animais.router, producao.router, rebanho.router, clima.router, previsoes.router, dataset.router):
    app.include_router(r, prefix="/api")


@app.get("/api/saude")
def saude():
    return {"status": "ok"}


Path(settings.fotos_dir).mkdir(parents=True, exist_ok=True)
app.mount("/fotos", StaticFiles(directory=settings.fotos_dir), name="fotos")

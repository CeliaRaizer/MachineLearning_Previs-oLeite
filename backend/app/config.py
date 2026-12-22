"""Configuração da aplicação, lida de variáveis de ambiente (veja .env.example)."""
import os
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./leite.db")
    timezone: str = os.getenv("TZ", "America/Sao_Paulo")
    # Coordenadas da propriedade (usadas na API Open-Meteo).
    latitude: float = float(os.getenv("LATITUDE", "-27.00"))
    longitude: float = float(os.getenv("LONGITUDE", "-51.15"))
    # Parâmetros reprodutivos (Seção 3.3 do projeto: gestação de 282 dias, secagem 60 dias antes do parto).
    gestacao_dias: int = int(os.getenv("GESTACAO_DIAS", "282"))
    secagem_dias_antes_parto: int = int(os.getenv("SECAGEM_DIAS_ANTES_PARTO", "60"))
    recem_parida_dias: int = int(os.getenv("RECEM_PARIDA_DIAS", "30"))
    # Intervalo entre registros (coleta do leite).
    dias_por_periodo: int = int(os.getenv("DIAS_POR_PERIODO", "2"))
    preco_litro_padrao: float = float(os.getenv("PRECO_LITRO_PADRAO", "2.45"))
    fotos_dir: str = os.getenv("FOTOS_DIR", "./fotos")
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080")


settings = Settings()


def hoje() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def agora() -> datetime:
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)

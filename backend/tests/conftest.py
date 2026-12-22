import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="leite-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/teste.db"
os.environ["FOTOS_DIR"] = f"{_tmp}/fotos"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.importacao import planilha  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services import clima  # noqa: E402

ORIGINAL_BUSCAR = clima._buscar  # guardado antes de o autouse trocar por uma função que falha

PLANILHA = Path(__file__).resolve().parents[2] / "dados" / "Dados_da_producao.xlsx"
precisa_planilha = pytest.mark.skipif(not PLANILHA.exists(), reason="planilha de dados não encontrada em dados/")


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    """Nenhum teste chama a Open-Meteo de verdade."""
    def _falha(*a, **k):
        raise clima.ClimaIndisponivel("sem internet nos testes")
    monkeypatch.setattr(clima, "_buscar", _falha)


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def client_importado(db):
    planilha.gravar(db, planilha.ler_planilha(PLANILHA))
    with TestClient(app) as c:
        yield c

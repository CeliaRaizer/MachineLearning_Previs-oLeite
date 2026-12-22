from datetime import date, datetime, timedelta

import httpx
import pytest

from app.config import hoje, settings
from app.models import DadoClimatico
from app.services import clima

from .conftest import ORIGINAL_BUSCAR

pytestmark = pytest.mark.usefixtures("db")

RESPOSTA = {"daily": {
    "time": ["2026-05-01", "2026-05-02", "2026-05-03"],
    "temperature_2m_max": [28.0, 22.5, None],
    "temperature_2m_min": [14.0, 10.5, None],
    "precipitation_sum": [0.0, 5.5, None]}}


def _cliente(corpo, status=200):
    chamadas = []

    def handler(request: httpx.Request):
        chamadas.append(request)
        return httpx.Response(status, json=corpo)
    return httpx.Client(transport=httpx.MockTransport(handler)), chamadas


def test_parse_da_resposta_open_meteo():
    cli, chamadas = _cliente(RESPOSTA)
    dias = ORIGINAL_BUSCAR(clima.URL_ARQUIVO, {"start_date": "2026-05-01", "end_date": "2026-05-03"}, cli)
    assert [d.data for d in dias] == [date(2026, 5, 1), date(2026, 5, 2)]  # dia sem temperatura é ignorado
    assert dias[0].tmedia == 21.0           # (28 + 14) / 2, mesma definição da planilha do produtor
    assert dias[1].precip == 5.5
    q = chamadas[0].url.params
    assert q["latitude"] == str(settings.latitude) and "precipitation_sum" in q["daily"]
    assert q["start_date"] == "2026-05-01"


def test_erro_http_vira_clima_indisponivel():
    cli, _ = _cliente({"reason": "x"}, status=500)
    with pytest.raises(clima.ClimaIndisponivel):
        ORIGINAL_BUSCAR(clima.URL_PREVISAO, {}, cli)


def test_resposta_sem_campo_daily_vira_clima_indisponivel():
    cli, _ = _cliente({"error": True})
    with pytest.raises(clima.ClimaIndisponivel):
        ORIGINAL_BUSCAR(clima.URL_PREVISAO, {}, cli)


def test_gravar_atualiza_sem_duplicar(db):
    clima._gravar(db, [clima.DiaClima(date(2026, 5, 1), 20, 10, 1.0), clima.DiaClima(date(2026, 5, 2), 22, 12, None)],
                  "observado", None)
    clima._gravar(db, [clima.DiaClima(date(2026, 5, 1), 21, 11, 2.0)], "observado", None)
    linhas = db.query(DadoClimatico).filter_by(tipo_dado="observado").order_by(DadoClimatico.data_referencia).all()
    assert len(linhas) == 2
    assert linhas[0].temperatura_media == 16.0 and linhas[0].precipitacao == 2.0


def test_melhor_dia_prefere_observado_e_previsao_mais_recente(db):
    d = date(2026, 5, 1)
    clima._gravar(db, [clima.DiaClima(d, 30, 20, 0)], "previsao", datetime(2026, 4, 28, 6))
    clima._gravar(db, [clima.DiaClima(d, 31, 21, 0)], "previsao", datetime(2026, 4, 30, 6))
    assert clima.melhor_dia(db, d).temperatura_media == 26.0      # a emissão mais recente
    clima._gravar(db, [clima.DiaClima(d, 25, 15, 0)], "observado", None)
    assert clima.melhor_dia(db, d).tipo_dado == "observado"
    assert clima.mapa_melhor(db, d, d)[d].temperatura_media == 20.0


def test_garantir_nao_levanta_erro_sem_internet(db):
    assert clima.garantir(db, hoje() - timedelta(days=30), hoje() - timedelta(days=29)) is False


def test_garantir_busca_e_grava_quando_ha_lacuna(db, monkeypatch):
    ontem = hoje() - timedelta(days=2)
    chamadas = []

    def falso(ini, fim, client=None):
        chamadas.append((ini, fim))
        return [clima.DiaClima(ontem, 20, 10, 0.0)]
    monkeypatch.setattr(clima, "buscar_arquivo", falso)
    monkeypatch.setattr(clima, "buscar_previsao", lambda *a, **k: [clima.DiaClima(ontem, 20, 10, 0.0)])
    assert clima.garantir(db, ontem, ontem) is True
    assert clima.melhor_dia(db, ontem).temperatura_media == 15.0

"""Cliente da API Open-Meteo (https://open-meteo.com) e persistência dos dados climáticos.

Três fontes, guardadas em `dado_climatico.tipo_dado`:
  * 'observado'          -> API de arquivo (ERA5) e dias recentes da API de previsão
  * 'previsao'           -> previsão do tempo, com data de emissão
  * 'previsao_arquivada' -> previsões antigas ("Historical Forecast API"), usadas na avaliação
                            retrospectiva do TCC
  * 'planilha'           -> temperaturas anotadas pelo produtor (importadas da planilha)
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import agora, hoje, settings
from ..models import DadoClimatico

URL_PREVISAO = "https://api.open-meteo.com/v1/forecast"
URL_ARQUIVO = "https://archive-api.open-meteo.com/v1/archive"
URL_PREVISAO_ARQUIVADA = "https://historical-forecast-api.open-meteo.com/v1/forecast"
DIARIO = "temperature_2m_max,temperature_2m_min,precipitation_sum"
ATRASO_ARQUIVO_DIAS = 6  # a API de arquivo só cobre datas até ~5 dias atrás
PRIORIDADE = ["observado", "planilha", "previsao_arquivada", "previsao"]


class ClimaIndisponivel(Exception):
    pass


@dataclass
class DiaClima:
    data: date
    tmax: float
    tmin: float
    precip: float | None

    @property
    def tmedia(self) -> float:
        return round((self.tmax + self.tmin) / 2, 2)  # mesma definição usada na planilha do produtor


def _buscar(url: str, params: dict, client: httpx.Client | None = None) -> list[DiaClima]:
    base = {"latitude": settings.latitude, "longitude": settings.longitude,
            "daily": DIARIO, "timezone": settings.timezone}
    base.update(params)
    try:
        if client is None:
            with httpx.Client(timeout=15) as c:
                r = c.get(url, params=base)
        else:
            r = client.get(url, params=base)
        r.raise_for_status()
        d = r.json()["daily"]
    except (httpx.HTTPError, KeyError, ValueError) as e:
        raise ClimaIndisponivel(f"Falha ao consultar Open-Meteo: {e}") from e
    dias = []
    for t, mx, mn, pr in zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"], d["precipitation_sum"]):
        if mx is None or mn is None:
            continue
        dias.append(DiaClima(date.fromisoformat(t), float(mx), float(mn), None if pr is None else float(pr)))
    return dias


def buscar_arquivo(ini: date, fim: date, client=None) -> list[DiaClima]:
    return _buscar(URL_ARQUIVO, {"start_date": ini.isoformat(), "end_date": fim.isoformat()}, client)


def buscar_previsao(dias_passados: int = 7, dias_futuros: int = 16, client=None) -> list[DiaClima]:
    return _buscar(URL_PREVISAO, {"past_days": min(dias_passados, 92),
                                  "forecast_days": min(dias_futuros, 16)}, client)


def buscar_previsao_arquivada(ini: date, fim: date, client=None) -> list[DiaClima]:
    return _buscar(URL_PREVISAO_ARQUIVADA, {"start_date": ini.isoformat(), "end_date": fim.isoformat()}, client)


def _gravar(db: Session, dias: list[DiaClima], tipo: str, emissao: datetime | None) -> int:
    """Insere ou atualiza (uma linha por dia/tipo; previsões: uma por dia de emissão)."""
    n = 0
    for dia in dias:
        q = select(DadoClimatico).where(DadoClimatico.data_referencia == dia.data,
                                        DadoClimatico.tipo_dado == tipo)
        if tipo == "previsao" and emissao is not None:
            ini = datetime.combine(emissao.date(), datetime.min.time())
            q = q.where(DadoClimatico.data_emissao >= ini,
                        DadoClimatico.data_emissao < ini + timedelta(days=1))
        linha = db.execute(q).scalars().first()
        if linha is None:
            linha = DadoClimatico(data_referencia=dia.data, tipo_dado=tipo)
            db.add(linha)
        linha.data_emissao = emissao
        linha.temperatura_max, linha.temperatura_min = dia.tmax, dia.tmin
        linha.temperatura_media = dia.tmedia
        linha.precipitacao = dia.precip
        n += 1
    db.commit()
    return n


def sincronizar_observado(db: Session, ini: date, fim: date, client=None) -> int:
    """Clima já ocorrido entre ini e fim (arquivo para o passado distante, previsão API para os últimos dias)."""
    limite = hoje() - timedelta(days=ATRASO_ARQUIVO_DIAS)
    n = 0
    if ini <= limite:
        n += _gravar(db, buscar_arquivo(ini, min(fim, limite), client), "observado", None)
    if fim > limite:
        recentes = buscar_previsao(dias_passados=ATRASO_ARQUIVO_DIAS + 8, dias_futuros=1, client=client)
        passados = [d for d in recentes if max(ini, limite + timedelta(days=1)) <= d.data < hoje()]
        n += _gravar(db, passados, "observado", None)
    return n


def sincronizar_previsao(db: Session, client=None) -> int:
    dias = [d for d in buscar_previsao(0, 16, client) if d.data >= hoje()]
    return _gravar(db, dias, "previsao", agora())


def sincronizar_previsao_arquivada(db: Session, ini: date, fim: date, client=None) -> int:
    return _gravar(db, buscar_previsao_arquivada(ini, fim, client), "previsao_arquivada", None)


def melhor_dia(db: Session, d: date) -> DadoClimatico | None:
    """Melhor dado disponível para o dia (observado > planilha > previsão arquivada > previsão mais recente)."""
    linhas = db.execute(select(DadoClimatico).where(DadoClimatico.data_referencia == d)).scalars().all()
    if not linhas:
        return None
    return sorted(linhas, key=lambda x: (PRIORIDADE.index(x.tipo_dado) if x.tipo_dado in PRIORIDADE else 99,
                                         -(x.data_emissao.timestamp() if x.data_emissao else 0)))[0]


def garantir(db: Session, ini: date, fim: date, client=None) -> bool:
    """Tenta preencher lacunas de clima entre ini e fim. Nunca levanta erro (devolve False se não deu)."""
    faltando = [ini + timedelta(days=i) for i in range((fim - ini).days + 1)
                if melhor_dia(db, ini + timedelta(days=i)) is None]
    if not faltando:
        return True
    try:
        passado = [d for d in faltando if d < hoje()]
        if passado:
            sincronizar_observado(db, min(passado), max(passado), client)
        if any(d >= hoje() for d in faltando):
            sincronizar_previsao(db, client)
        return True
    except ClimaIndisponivel:
        return False


def mapa_melhor(db: Session, ini: date, fim: date) -> dict[date, DadoClimatico]:
    """{dia: melhor dado climático} para o intervalo, em uma única consulta."""
    linhas = db.execute(select(DadoClimatico).where(DadoClimatico.data_referencia >= ini,
                                                    DadoClimatico.data_referencia <= fim)).scalars().all()
    por_dia: dict[date, list[DadoClimatico]] = {}
    for x in linhas:
        por_dia.setdefault(x.data_referencia, []).append(x)
    chave = lambda x: (PRIORIDADE.index(x.tipo_dado) if x.tipo_dado in PRIORIDADE else 99,  # noqa: E731
                       -(x.data_emissao.timestamp() if x.data_emissao else 0))
    return {d: sorted(v, key=chave)[0] for d, v in por_dia.items()}

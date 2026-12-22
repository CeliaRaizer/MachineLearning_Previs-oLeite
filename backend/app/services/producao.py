"""Regras do registro de produção (RF03): sugestões automáticas e conversões."""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import hoje, settings
from ..domain import reproducao as rep
from ..models import Evento, Producao
from . import clima as clima_svc
from . import rebanho

TIPOS_DOENCA = ("mastite", "doenca")


def _soma_eventos(db: Session, tipos, ini: date, fim: date) -> int:
    q = select(func.coalesce(func.sum(Evento.quantidade), 0)).where(
        Evento.tipo_evento.in_(tipos), Evento.data_inicio <= fim,
        func.coalesce(Evento.data_fim, Evento.data_inicio) >= ini)
    return int(db.execute(q).scalar() or 0)


def totais_do_periodo(db: Session, p: Producao) -> dict:
    """Descartes e doenças já gravados para esse período (vindos dos eventos ligados a ele)."""
    desc = [e for e in p.eventos if e.tipo_evento == "descarte"]
    return {
        "descartando": sum(e.quantidade for e in desc),
        "motivo_descarte": "; ".join(sorted({e.descricao for e in desc if e.descricao})) or None,
        "casos_doenca": sum(e.quantidade for e in p.eventos if e.tipo_evento in TIPOS_DOENCA),
    }


def sincronizar_eventos(db: Session, p: Producao, descartando: int, motivo: str | None, doenca: int) -> None:
    """Mantém os eventos agregados (sem animal) do período iguais ao que foi informado."""
    for e in list(p.eventos):
        if e.numero_brinco is None and e.tipo_evento in ("descarte", *TIPOS_DOENCA):
            p.eventos.remove(e)
    if descartando:
        p.eventos.append(Evento(tipo_evento="descarte", data_inicio=p.data_inicio, data_fim=p.data_fim,
                                descricao=motivo, quantidade=descartando))
    if doenca:
        p.eventos.append(Evento(tipo_evento="mastite", data_inicio=p.data_inicio, data_fim=p.data_fim,
                                descricao="mastite", quantidade=doenca))


def clima_do_periodo(db: Session, ini: date, fim: date) -> dict:
    d1, d2 = clima_svc.melhor_dia(db, ini), clima_svc.melhor_dia(db, fim)
    dias = [ini + timedelta(days=i) for i in range((fim - ini).days + 1)]
    mm = [c.precipitacao for c in (clima_svc.melhor_dia(db, d) for d in dias)
          if c is not None and c.precipitacao is not None]
    return {"temp_dia1": d1.temperatura_media if d1 else None,
            "temp_dia2": d2.temperatura_media if d2 else None,
            "chuva_mm": round(sum(mm), 1) if mm else None}


def proximo_periodo(db: Session) -> tuple[date, date] | None:
    ult = db.execute(select(Producao).order_by(Producao.data_fim.desc()).limit(1)).scalars().first()
    if ult is None:
        return None
    dias = max((ult.data_fim - ult.data_inicio).days + 1, 1)
    ini = ult.data_fim + timedelta(days=1)
    return ini, ini + timedelta(days=dias - 1)


def sugerir(db: Session, ini: date, fim: date, buscar_clima: bool = True) -> dict:
    """Valores automáticos do formulário de registro (campos 'Automático' do protótipo)."""
    manejos = rebanho.carregar_manejos(db)
    comp = rebanho.composicao(db, ini, manejos)
    descartando = _soma_eventos(db, ("descarte",), ini, fim)
    motivos = db.execute(select(Evento.descricao).where(
        Evento.tipo_evento == "descarte", Evento.data_inicio <= fim,
        func.coalesce(Evento.data_fim, Evento.data_inicio) >= ini)).scalars().all()
    disponivel = clima_svc.garantir(db, ini, fim) if buscar_clima else True
    c = clima_do_periodo(db, ini, fim)
    ult = db.execute(select(Producao).order_by(Producao.data_fim.desc()).limit(1)).scalars().first()
    prox = proximo_periodo(db)
    return {
        "vacas_lactacao": comp["vacas_lactacao"],
        "recem_paridas": rep.recem_paridas(manejos, fim, rebanho.PARAMS),  # 30 dias contados até a data final
        "descartando": descartando,
        "motivo_descarte": "; ".join(sorted({m for m in motivos if m})) or None,
        "casos_doenca": _soma_eventos(db, TIPOS_DOENCA, ini, fim),
        "vacas_entrega": max(comp["vacas_lactacao"] - descartando, 0),
        "vacas_holandesas": comp["holandesas"], "vacas_jersey": comp["jersey"],
        "novilhas_primeira_cria": comp["novilhas_primeira_cria"],
        **c,
        "clima_disponivel": disponivel and c["temp_dia1"] is not None,
        "alimentacao": ult.alimentacao if ult else None,
        "proximo_inicio": prox[0] if prox else None,
        "proximo_fim": prox[1] if prox else None,
    }

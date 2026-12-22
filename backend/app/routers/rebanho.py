from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import hoje
from ..database import get_db
from ..domain import reproducao as rep
from ..models import Animal, Producao
from ..services.rebanho import PARAMS, carregar_manejos

router = APIRouter(prefix="/rebanho", tags=["rebanho"])


@router.get("/resumo")
def resumo(db: Session = Depends(get_db)):
    ref = hoje()
    manejos = carregar_manejos(db)
    sits = {b: rep.situacao(ev, ref, PARAMS) for b, ev in manejos.items()}
    em_lact = sum(s.em_lactacao for s in sits.values())
    gestantes = sum(s.prenhez is not None for s in sits.values())
    proximos = sum(1 for s in sits.values() if s.prenhez and ref <= s.prenhez.parto_previsto <= ref + timedelta(days=30))
    pend = sum(len(rep.pendencias(ev, ref, PARAMS)) for ev in manejos.values())
    ultimo = db.execute(select(Producao).order_by(Producao.data_fim.desc()).limit(1)).scalars().first()
    return {
        "data": ref, "animais": len(manejos), "em_lactacao": em_lact, "secas": len(manejos) - em_lact,
        "gestantes": gestantes, "partos_proximos_30_dias": proximos, "pendencias": pend,
        "ultimo_registro": ultimo.data_fim if ultimo else None,
    }


@router.get("/projecao")
def projecao(dias: int = Query(30, ge=1, le=120), origem: date | None = None, db: Session = Depends(get_db)):
    """Vacas em lactação previstas para cada dia depois da origem (padrão: último registro de produção)."""
    if origem is None:
        ultimo = db.execute(select(Producao.data_fim).order_by(Producao.data_fim.desc()).limit(1)).scalar()
        origem = ultimo or hoje()
    manejos = carregar_manejos(db)
    serie = rep.serie_lactacao(manejos, origem, dias, PARAMS)
    return {"origem": origem, "hoje_calculado": rep.contar_lactacao(manejos, origem, origem, PARAMS),
            "serie": [{"data": origem + timedelta(days=i + 1), "vacas": v} for i, v in enumerate(serie)]}


@router.get("/pendencias")
def pendencias(db: Session = Depends(get_db)):
    ref = hoje()
    nomes = {a.numero_brinco: a.nome for a in db.execute(select(Animal)).scalars()}
    out = []
    for brinco, ev in carregar_manejos(db).items():
        for p in rep.pendencias(ev, ref, PARAMS):
            out.append({"numero_brinco": brinco, "nome": nomes.get(brinco), **p})
    return sorted(out, key=lambda x: x["data_prevista"])

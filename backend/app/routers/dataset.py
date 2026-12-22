"""Exportação da base de modelagem (uma linha por período de produção)."""
import csv
import io
from datetime import timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..domain import reproducao as rep
from ..models import Producao
from ..services import clima as clima_svc
from ..services.producao import totais_do_periodo
from ..services.rebanho import PARAMS, carregar_manejos

router = APIRouter(prefix="/dataset", tags=["dataset"])

COLUNAS = ["data_inicio", "data_fim", "dias", "litros", "litros_dia", "vacas_lactacao", "vacas_lactacao_calculada",
           "origem_vacas", "vacas_entrega", "descartando", "casos_doenca", "recem_paridas", "recem_paridas_calculada",
           "vacas_holandesas", "vacas_jersey", "novilhas_primeira_cria", "temp_dia1", "temp_dia2", "temp_media",
           "chuva_mm", "chuva_observada", "chuva_detalhe", "alimentacao"]


@router.get("/producao.csv")
def exportar(db: Session = Depends(get_db)):
    prods = list(db.execute(select(Producao).options(selectinload(Producao.eventos))
                            .order_by(Producao.data_inicio)).scalars())
    manejos = carregar_manejos(db)
    mapa = (clima_svc.mapa_melhor(db, prods[0].data_inicio, prods[-1].data_fim) if prods else {})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLUNAS)
    for p in prods:
        dias = (p.data_fim - p.data_inicio).days + 1
        t = totais_do_periodo(db, p)
        c1, c2 = mapa.get(p.data_inicio), mapa.get(p.data_fim)
        t1 = c1.temperatura_media if c1 else None
        t2 = c2.temperatura_media if c2 else None
        mm = [mapa[d].precipitacao for d in (p.data_inicio + timedelta(days=i) for i in range(dias))
              if d in mapa and mapa[d].precipitacao is not None]
        w.writerow([
            p.data_inicio, p.data_fim, dias, p.volume_leite, round(p.volume_leite / dias, 3), p.vacas_lactacao,
            rep.contar_lactacao(manejos, p.data_inicio, p.data_inicio, PARAMS), p.origem_vacas, p.vacas_entrega,
            t["descartando"], t["casos_doenca"], p.recem_paridas, rep.recem_paridas(manejos, p.data_fim, PARAMS),
            p.vacas_holandesas, p.vacas_jersey, p.novilhas_primeira_cria, t1, t2,
            round((t1 + t2) / 2, 2) if t1 is not None and t2 is not None else None,
            round(sum(mm), 1) if mm else None, p.chuva_observada, p.chuva_detalhe, p.alimentacao])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="producao_leite.csv"'})

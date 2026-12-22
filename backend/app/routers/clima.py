from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import DadoClimatico
from ..services import clima as svc

router = APIRouter(prefix="/clima", tags=["clima"])


class SincronizarPedido(BaseModel):
    tipo: Literal["observado", "previsao", "previsao_arquivada"]
    inicio: date | None = None
    fim: date | None = None


@router.get("")
def listar(inicio: date, fim: date, db: Session = Depends(get_db)):
    linhas = db.execute(select(DadoClimatico).where(DadoClimatico.data_referencia >= inicio,
                                                    DadoClimatico.data_referencia <= fim)
                        .order_by(DadoClimatico.data_referencia, DadoClimatico.tipo_dado)).scalars()
    return [{"data": c.data_referencia, "tipo": c.tipo_dado, "emissao": c.data_emissao,
             "temperatura_media": c.temperatura_media, "temperatura_min": c.temperatura_min,
             "temperatura_max": c.temperatura_max, "precipitacao": c.precipitacao} for c in linhas]


@router.post("/sincronizar")
def sincronizar(p: SincronizarPedido, db: Session = Depends(get_db)):
    """Busca clima na Open-Meteo e grava. 'observado' e 'previsao_arquivada' exigem início e fim."""
    try:
        if p.tipo == "previsao":
            n = svc.sincronizar_previsao(db)
        else:
            if not (p.inicio and p.fim):
                raise HTTPException(422, "Informe início e fim.")
            if p.tipo == "observado":
                n = svc.sincronizar_observado(db, p.inicio, p.fim)
            else:
                n = svc.sincronizar_previsao_arquivada(db, p.inicio, p.fim)
    except svc.ClimaIndisponivel as e:
        raise HTTPException(503, str(e)) from e
    return {"dias_gravados": n}

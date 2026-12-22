from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import hoje
from ..database import get_db
from ..models import Producao
from ..schemas import ProducaoIn, ProducaoOut, SugestaoOut
from ..services import clima as clima_svc
from ..services import producao as svc

router = APIRouter(prefix="/producao", tags=["produção"])

_AGREGADOS = {"descartando", "motivo_descarte", "casos_doenca"}


def _out(p: Producao, mapa_clima: dict) -> ProducaoOut:
    dias = (p.data_fim - p.data_inicio).days + 1
    c1, c2 = mapa_clima.get(p.data_inicio), mapa_clima.get(p.data_fim)
    mm = [mapa_clima[d].precipitacao for d in (p.data_inicio + timedelta(days=i) for i in range(dias))
          if d in mapa_clima and mapa_clima[d].precipitacao is not None]
    base = {c: getattr(p, c) for c in ProducaoIn.model_fields if c not in _AGREGADOS}
    return ProducaoOut(
        **base, **svc.totais_do_periodo(None, p), id_producao=p.id_producao,
        litros_por_dia=round(p.volume_leite / dias, 2),
        litros_por_vaca_dia=round(p.volume_leite / dias / p.vacas_lactacao, 2) if p.vacas_lactacao else None,
        temp_dia1=c1.temperatura_media if c1 else None, temp_dia2=c2.temperatura_media if c2 else None,
        chuva_mm=round(sum(mm), 1) if mm else None)


def _saidas(db: Session, registros: list[Producao]) -> list[ProducaoOut]:
    if not registros:
        return []
    mapa = clima_svc.mapa_melhor(db, min(r.data_inicio for r in registros), max(r.data_fim for r in registros))
    return [_out(r, mapa) for r in registros]


def _checar_sobreposicao(db: Session, dados: ProducaoIn, ignorar_id: int | None = None) -> None:
    q = select(Producao).where(Producao.data_inicio <= dados.data_fim, Producao.data_fim >= dados.data_inicio)
    for outro in db.execute(q).scalars():
        if outro.id_producao != ignorar_id:
            raise HTTPException(409, f"O período se sobrepõe ao registro de {outro.data_inicio:%d/%m/%Y} a {outro.data_fim:%d/%m/%Y}.")


@router.get("", response_model=list[ProducaoOut])
def listar(inicio: date | None = None, fim: date | None = None, limite: int = Query(400, le=2000),
           ordem: str = Query("desc", pattern="^(asc|desc)$"), db: Session = Depends(get_db)):
    q = select(Producao).options(selectinload(Producao.eventos))
    if inicio:
        q = q.where(Producao.data_inicio >= inicio)
    if fim:
        q = q.where(Producao.data_fim <= fim)
    q = q.order_by(Producao.data_inicio.desc() if ordem == "desc" else Producao.data_inicio).limit(limite)
    return _saidas(db, list(db.execute(q).scalars()))


@router.get("/sugestao", response_model=SugestaoOut)
def sugestao(data_inicio: date | None = None, data_fim: date | None = None, db: Session = Depends(get_db)):
    """Valores automáticos para o formulário de registro (rebanho, descartes, clima)."""
    if data_inicio is None:
        prox = svc.proximo_periodo(db)
        data_inicio, data_fim = prox if prox else (hoje() - timedelta(days=1), hoje())
    data_fim = data_fim or data_inicio
    if data_fim < data_inicio:
        raise HTTPException(422, "A data final não pode ser anterior à inicial.")
    return svc.sugerir(db, data_inicio, data_fim)


@router.get("/{id_producao}", response_model=ProducaoOut)
def detalhar(id_producao: int, db: Session = Depends(get_db)):
    p = db.get(Producao, id_producao)
    if p is None:
        raise HTTPException(404, "Registro não encontrado.")
    return _saidas(db, [p])[0]


@router.post("", response_model=ProducaoOut, status_code=201)
def criar(dados: ProducaoIn, db: Session = Depends(get_db)):
    _checar_sobreposicao(db, dados)
    campos = dados.model_dump(exclude=_AGREGADOS)
    p = Producao(**campos)
    db.add(p)
    svc.sincronizar_eventos(db, p, dados.descartando, dados.motivo_descarte, dados.casos_doenca)
    db.commit()
    return _saidas(db, [p])[0]


@router.put("/{id_producao}", response_model=ProducaoOut)
def atualizar(id_producao: int, dados: ProducaoIn, db: Session = Depends(get_db)):
    p = db.get(Producao, id_producao)
    if p is None:
        raise HTTPException(404, "Registro não encontrado.")
    _checar_sobreposicao(db, dados, ignorar_id=id_producao)
    for k, v in dados.model_dump(exclude=_AGREGADOS).items():
        setattr(p, k, v)
    svc.sincronizar_eventos(db, p, dados.descartando, dados.motivo_descarte, dados.casos_doenca)
    db.commit()
    return _saidas(db, [p])[0]


@router.delete("/{id_producao}", status_code=204)
def excluir(id_producao: int, db: Session = Depends(get_db)):
    p = db.get(Producao, id_producao)
    if p is None:
        raise HTTPException(404, "Registro não encontrado.")
    db.delete(p)
    db.commit()

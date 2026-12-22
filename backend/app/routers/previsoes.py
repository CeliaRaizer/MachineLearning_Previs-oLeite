from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import agora, settings
from ..database import get_db
from ..domain.previsao import BaselineVacaProjetada, Registro, receita_bruta
from ..models import DadoClimatico, Previsao, PrevisaoClima, Producao
from ..schemas import PrevisaoOut, PrevisaoPedido
from ..services import clima as clima_svc
from ..services.rebanho import PARAMS, carregar_manejos

router = APIRouter(prefix="/previsoes", tags=["previsões"])

# Ponto de troca do modelo: quando houver um modelo de ML treinado e validado, implemente a
# interface `Previsor` (app/domain/previsao.py) e aponte `previsor_ativo()` para ele.
def previsor_ativo() -> BaselineVacaProjetada:
    return BaselineVacaProjetada(n_ref=7, ajustar_ao_registrado=True, parametros=PARAMS)


def _registros(db: Session) -> tuple[list[Registro], Producao]:
    prods = list(db.execute(select(Producao).order_by(Producao.data_inicio)).scalars())
    if not prods:
        raise HTTPException(409, "Cadastre pelo menos um período de produção antes de gerar previsões.")
    regs = [Registro(p.data_inicio, p.data_fim, float(p.volume_leite), p.vacas_lactacao) for p in prods]
    return regs, prods[-1]


def _gerar(db: Session, pedido: PrevisaoPedido) -> tuple[PrevisaoOut, list[int]]:
    regs, ultimo = _registros(db)
    res = previsor_ativo().prever(regs, carregar_manejos(db), pedido.horizonte_dias)
    # Clima previsto para o horizonte (guardado para auditoria; o baseline ainda não o usa).
    ids_clima: list[int] = []
    ini, fim = res.origem + timedelta(days=1), res.origem + timedelta(days=pedido.horizonte_dias)
    clima_svc.garantir(db, ini, fim)
    for d, c in clima_svc.mapa_melhor(db, ini, fim).items():
        if c.tipo_dado in ("previsao", "previsao_arquivada"):
            ids_clima.append(c.id_clima)
    p = pedido.preco_litro
    out = PrevisaoOut(
        id_producao_origem=ultimo.id_producao, origem=res.origem, horizonte_dias=res.horizonte, modelo=res.modelo,
        media_diaria_prevista=res.media_diaria, volume_previsto=res.volume,
        faixa_minima=res.faixa_min, faixa_maxima=res.faixa_max, faixa_base=res.faixa_base,
        preco_litro=p, receita_estimada=receita_bruta(res.volume, p),
        receita_minima=receita_bruta(res.faixa_min, p), receita_maxima=receita_bruta(res.faixa_max, p),
        vacas_lactacao_media_projetada=res.vacas_media, litros_por_vaca_dia=res.base_litros_vaca_dia,
        serie=[{"data": s["data"], "litros": s["litros"], "vacas": s["vacas"]} for s in res.serie],
        clima_usado=len(ids_clima))
    return out, ids_clima


@router.post("/simular", response_model=PrevisaoOut)
def simular(pedido: PrevisaoPedido, db: Session = Depends(get_db)):
    """Calcula a previsão sem gravar (usada pela tela enquanto o produtor ajusta os parâmetros)."""
    try:
        return _gerar(db, pedido)[0]
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.post("", response_model=PrevisaoOut, status_code=201)
def salvar(pedido: PrevisaoPedido, db: Session = Depends(get_db)):
    try:
        out, ids_clima = _gerar(db, pedido)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    prev = Previsao(
        id_producao_origem=out.id_producao_origem, data_geracao=agora(), horizonte_dias=out.horizonte_dias,
        media_diaria_prevista=out.media_diaria_prevista, volume_previsto=out.volume_previsto,
        faixa_minima=out.faixa_minima, faixa_maxima=out.faixa_maxima, preco_litro=out.preco_litro,
        receita_estimada=out.receita_estimada, modelo=out.modelo,
        vacas_lactacao_media_projetada=out.vacas_lactacao_media_projetada,
        clima=[PrevisaoClima(id_clima=i) for i in ids_clima])
    db.add(prev)
    db.commit()
    out.id_previsao, out.data_geracao = prev.id_previsao, prev.data_geracao
    return out


@router.get("", response_model=list[PrevisaoOut])
def listar(limite: int = 50, db: Session = Depends(get_db)):
    """Previsões salvas, da mais recente para a mais antiga (sem a série diária)."""
    out = []
    for p in db.execute(select(Previsao).order_by(Previsao.data_geracao.desc()).limit(limite)).scalars():
        origem = db.get(Producao, p.id_producao_origem)
        f = lambda v: round(v * p.preco_litro, 2)  # noqa: E731
        out.append(PrevisaoOut(
            id_previsao=p.id_previsao, id_producao_origem=p.id_producao_origem,
            origem=origem.data_fim if origem else p.data_geracao.date(), data_geracao=p.data_geracao,
            horizonte_dias=p.horizonte_dias, modelo=p.modelo, media_diaria_prevista=p.media_diaria_prevista,
            volume_previsto=p.volume_previsto, faixa_minima=p.faixa_minima, faixa_maxima=p.faixa_maxima,
            preco_litro=p.preco_litro, receita_estimada=p.receita_estimada,
            receita_minima=f(p.faixa_minima), receita_maxima=f(p.faixa_maxima),
            vacas_lactacao_media_projetada=p.vacas_lactacao_media_projetada, clima_usado=len(p.clima)))
    return out


@router.delete("/{id_previsao}", status_code=204)
def excluir(id_previsao: int, db: Session = Depends(get_db)):
    p = db.get(Previsao, id_previsao)
    if p is None:
        raise HTTPException(404, "Previsão não encontrada.")
    db.delete(p)
    db.commit()

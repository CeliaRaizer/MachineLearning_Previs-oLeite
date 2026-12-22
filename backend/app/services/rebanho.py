"""Ligação entre o banco de dados e as regras de manejo."""
from datetime import date
from typing import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..domain import reproducao as rep
from ..models import Animal, ManejoReprodutivo

PARAMS = rep.Parametros(settings.gestacao_dias, settings.secagem_dias_antes_parto, settings.recem_parida_dias)


def carregar_manejos(db: Session, apenas_ativos: bool = True) -> dict[str, list[rep.Manejo]]:
    """{numero_brinco: [Manejo, ...]} (animais sem manejo aparecem com lista vazia)."""
    q = select(Animal.numero_brinco)
    if apenas_ativos:
        q = q.where(Animal.ativo.is_(True))
    out: dict[str, list[rep.Manejo]] = {b: [] for b in db.execute(q).scalars()}
    for m in db.execute(select(ManejoReprodutivo)).scalars():
        if m.numero_brinco in out:
            out[m.numero_brinco].append(rep.Manejo(m.data_manejo, m.tipo_manejo))
    return out


def composicao(db: Session, ref: date, manejos: Mapping[str, list[rep.Manejo]] | None = None) -> dict:
    """Vacas em lactação em `ref`, por raça e categoria."""
    manejos = manejos if manejos is not None else carregar_manejos(db)
    animais = {a.numero_brinco: a for a in db.execute(select(Animal)).scalars()}
    total = holandesas = jersey = novilhas = 0
    for brinco, ev in manejos.items():
        if not rep.situacao(ev, ref, PARAMS).em_lactacao:
            continue
        total += 1
        a = animais[brinco]
        raca = (a.raca or "").lower()
        holandesas += raca.startswith("holand")
        jersey += raca.startswith("jers")
        novilhas += (a.categoria or "").lower().startswith("novilha")
    return {"vacas_lactacao": total, "holandesas": holandesas, "jersey": jersey, "novilhas_primeira_cria": novilhas}

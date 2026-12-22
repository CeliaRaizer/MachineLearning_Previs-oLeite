"""Previsão da produção de leite.

Este módulo traz o método de referência (baseline) "produção por vaca ajustada pelo rebanho
projetado" do projeto (Seção 3.4, item iii) e a interface `Previsor`, que é o ponto de
encaixe para o modelo de ML escolhido depois da avaliação (RL, RF ou XGBoost).

Enquanto não houver modelo treinado, a tela de previsão usa o baseline e o campo `modelo`
da resposta deixa isso explícito.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean
from typing import Mapping, Protocol, Sequence

from .reproducao import PARAMETROS, Manejo, Parametros, contar_lactacao, serie_lactacao


@dataclass(frozen=True)
class Registro:
    """Visão mínima de um período de produção (independente do banco)."""
    data_inicio: date
    data_fim: date
    litros: float
    vacas_lactacao: int | None

    @property
    def dias(self) -> int:
        return (self.data_fim - self.data_inicio).days + 1

    @property
    def litros_dia(self) -> float:
        return self.litros / self.dias


@dataclass
class ResultadoPrevisao:
    modelo: str
    origem: date
    horizonte: int
    media_diaria: float
    volume: float
    faixa_min: float
    faixa_max: float
    faixa_base: str
    vacas_media: float
    base_litros_vaca_dia: float
    serie: list[dict] = field(default_factory=list)  # [{data, litros, vacas}]


class Previsor(Protocol):
    nome: str

    def prever(self, registros: Sequence[Registro], animais: Mapping[str, Sequence[Manejo]],
               horizonte: int) -> "ResultadoPrevisao": ...


def litros_por_vaca_dia(registros: Sequence[Registro], n: int) -> float | None:
    uteis = [r for r in registros if r.vacas_lactacao]
    uteis = uteis[-n:]
    if not uteis:
        return None
    return mean(r.litros_dia / r.vacas_lactacao for r in uteis)


class BaselineVacaProjetada:
    """litros/vaca/dia (média dos últimos N registros) x vacas em lactação projetadas.

    `ajustar_ao_registrado=True` soma ao número registrado no último período a variação
    esperada (partos e secagens previstos), em vez de usar a contagem bruta calculada
    pelos manejos. Isso protege contra animais que não estão cadastrados.
    """
    nome = "baseline_vaca_projetada"

    def __init__(self, n_ref: int = 7, ajustar_ao_registrado: bool = True,
                 parametros: Parametros = PARAMETROS):
        self.n_ref = n_ref
        self.ajustar = ajustar_ao_registrado
        self.p = parametros

    def _vacas(self, registros, animais, origem, horizonte) -> list[int]:
        proj = serie_lactacao(animais, origem, horizonte, self.p)
        ultimo = registros[-1]
        if self.ajustar and ultimo.vacas_lactacao is not None:
            base = contar_lactacao(animais, origem, origem, self.p)
            delta = ultimo.vacas_lactacao - base
            return [max(v + delta, 0) for v in proj]
        return proj

    def prever(self, registros, animais, horizonte, com_faixa: bool = True) -> ResultadoPrevisao:
        if not registros:
            raise ValueError("Não há registros de produção para gerar a previsão.")
        registros = sorted(registros, key=lambda r: r.data_fim)
        origem = registros[-1].data_fim
        lvd = litros_por_vaca_dia(registros, self.n_ref)
        if lvd is None:
            raise ValueError("Os registros não informam o número de vacas em lactação.")
        vacas = self._vacas(registros, animais, origem, horizonte)
        serie = [{"data": origem + timedelta(days=i + 1), "litros": round(lvd * v, 1), "vacas": v}
                 for i, v in enumerate(vacas)]
        volume = sum(s["litros"] for s in serie)
        media = volume / horizonte
        if com_faixa:
            q, base = faixa_relativa(registros, animais, horizonte, self, origem)
        else:
            q, base = 0.0, ""
        return ResultadoPrevisao(
            modelo=self.nome, origem=origem, horizonte=horizonte,
            media_diaria=round(media, 2), volume=round(volume, 1),
            faixa_min=round(volume * (1 - q), 1), faixa_max=round(volume * (1 + q), 1),
            faixa_base=base, vacas_media=round(mean(vacas), 2),
            base_litros_vaca_dia=round(lvd, 3), serie=serie)


def _media_observada(registros: Sequence[Registro], ini: date, fim: date) -> float | None:
    """Produção média diária observada entre ini e fim.

    Como os períodos têm 2 dias, um horizonte ímpar (7, 15) não fecha exatamente; aceita-se
    faltar 1 dia nas pontas, e a média é calculada sobre os dias efetivamente cobertos.
    """
    cobertos = [r for r in registros if r.data_inicio >= ini and r.data_fim <= fim]
    dias = sum(r.dias for r in cobertos)
    if dias == 0 or dias < (fim - ini).days:
        return None
    return sum(r.litros for r in cobertos) / dias


def faixa_relativa(registros: Sequence[Registro], animais, horizonte: int,
                   previsor: BaselineVacaProjetada, origem_atual: date,
                   max_origens: int = 90, minimo: int = 8) -> tuple[float, str]:
    """Erro percentual (quantil 80%) do mesmo método em origens passadas (origem móvel).

    É a forma provisória de calcular a faixa indicativa; o TCC prevê defini-la a partir dos
    erros da validação do modelo final.
    """
    erros = []
    ordenados = sorted(registros, key=lambda r: r.data_fim)
    for i in range(len(ordenados) - 1, 2, -1):
        hist = ordenados[:i]
        origem = hist[-1].data_fim
        if origem >= origem_atual:
            continue
        real = _media_observada(ordenados, origem + timedelta(days=1), origem + timedelta(days=horizonte))
        if real is None:
            continue
        try:
            prev = previsor.prever(hist, animais, horizonte, com_faixa=False)
        except ValueError:
            continue
        erros.append(abs(prev.media_diaria - real) / real)
        if len(erros) >= max_origens:
            break
    if len(erros) < minimo:
        return 0.10, f"padrão de ±10% (poucos dados para medir o erro: {len(erros)} janelas)"
    erros.sort()
    q = max(erros[int(0.8 * (len(erros) - 1))], 0.03)
    return q, f"erro percentual (quantil 80%) em {len(erros)} janelas passadas"


def receita_bruta(volume_litros: float, preco_litro: float) -> float:
    """RF05: receita bruta = volume previsto x preço do litro."""
    return round(volume_litros * preco_litro, 2)

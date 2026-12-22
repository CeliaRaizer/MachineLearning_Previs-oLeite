"""Regras do manejo reprodutivo (sem dependência de banco de dados).

Tudo aqui é função pura sobre listas de manejos, o que facilita testar e reutilizar
na avaliação retrospectiva do TCC ("origem" = data em que a previsão é feita; só
manejos com data <= origem são considerados conhecidos).

Convenções (validadas com a planilha da propriedade):
  * a vaca entra em lactação no dia do parto (data_parto <= data_referencia);
  * a vaca é considerada seca a partir do dia seguinte à secagem
    (ela ainda é ordenhada no dia registrado como secagem);
  * prenhez presumida: última inseminação/monta sem parto, aborto ou cio depois dela;
  * parto previsto = inseminação + 282 dias; secagem prevista = parto previsto - 60 dias.
"""
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Iterable, Mapping, Sequence

PARTO = "Parto"
SECAGEM = "Secagem"
INSEMINACAO = "Inseminação"
MONTA = "Monta natural"
CIO = "Cio"
ABORTO = "Aborto"
INDUCAO = "Indução de lactação"
DIAGNOSTICO = "Diagnóstico de prenhez"

TIPOS_MANEJO = (INSEMINACAO, MONTA, CIO, DIAGNOSTICO, PARTO, ABORTO, SECAGEM, INDUCAO)

_INICIO_LACTACAO = (PARTO, INDUCAO)
_COBERTURAS = (INSEMINACAO, MONTA)
_FIM_PRENHEZ = (PARTO, ABORTO, CIO)


def _chave(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem.lower().split())


_SINONIMOS = {
    "parto": PARTO, "criou": PARTO,
    "secagem": SECAGEM, "seca": SECAGEM,
    "inseminacao": INSEMINACAO, "inseminada": INSEMINACAO,
    "monta natural": MONTA, "monta": MONTA,
    "cio": CIO,
    "aborto": ABORTO,
    "inducao de lactacao": INDUCAO, "inducao": INDUCAO,
    "prenha": DIAGNOSTICO, "diagnostico de prenhez": DIAGNOSTICO,
}


def normalizar_tipo(texto: str) -> str:
    """Converte variações de escrita ('parto', 'inseminada', 'seca'...) no nome padrão."""
    try:
        return _SINONIMOS[_chave(texto)]
    except KeyError:
        raise ValueError(f"Tipo de manejo desconhecido: {texto!r}. Use um de: {', '.join(TIPOS_MANEJO)}") from None


@dataclass(frozen=True)
class Parametros:
    gestacao_dias: int = 282
    secagem_antes_parto: int = 60
    recem_parida_dias: int = 30


PARAMETROS = Parametros()


@dataclass(frozen=True)
class Manejo:
    data: date
    tipo: str


@dataclass(frozen=True)
class Prenhez:
    inseminacao: date
    parto_previsto: date
    secagem_prevista: date
    dias_gestacao: int
    vencida: bool  # parto previsto já passou e não há parto registrado


@dataclass(frozen=True)
class Situacao:
    em_lactacao: bool
    inicio_lactacao: date | None
    dias_em_lactacao: int | None
    ultimo_parto: date | None
    ultima_secagem: date | None
    prenhez: Prenhez | None


def _ultimo(manejos: Iterable[Manejo], tipos: Sequence[str]) -> date | None:
    datas = [m.data for m in manejos if m.tipo in tipos]
    return max(datas) if datas else None


def lactando(inicio: date | None, secagem: date | None, ref: date) -> bool:
    """Está em lactação em `ref`, dado o último início de lactação e a última secagem?"""
    if inicio is None or inicio > ref:
        return False
    seca = secagem is not None and secagem >= inicio and secagem < ref
    return not seca


def prenhez(manejos: Sequence[Manejo], ref: date, p: Parametros = PARAMETROS) -> Prenhez | None:
    conhecidos = [m for m in manejos if m.data <= ref]
    cobertura = _ultimo(conhecidos, _COBERTURAS)
    if cobertura is None:
        return None
    fim = _ultimo(conhecidos, _FIM_PRENHEZ)
    if fim is not None and fim >= cobertura:
        return None
    parto = cobertura + timedelta(days=p.gestacao_dias)
    return Prenhez(
        inseminacao=cobertura,
        parto_previsto=parto,
        secagem_prevista=parto - timedelta(days=p.secagem_antes_parto),
        dias_gestacao=(ref - cobertura).days,
        vencida=parto < ref,
    )


def situacao(manejos: Sequence[Manejo], ref: date, p: Parametros = PARAMETROS) -> Situacao:
    """Situação reprodutiva em `ref`, usando só manejos com data <= ref."""
    conhecidos = [m for m in manejos if m.data <= ref]
    inicio = _ultimo(conhecidos, _INICIO_LACTACAO)
    secagem = _ultimo(conhecidos, (SECAGEM,))
    lact = lactando(inicio, secagem, ref)
    return Situacao(
        em_lactacao=lact,
        inicio_lactacao=inicio if lact else None,
        dias_em_lactacao=(ref - inicio).days if lact and inicio else None,
        ultimo_parto=_ultimo(conhecidos, (PARTO,)),
        ultima_secagem=secagem,
        prenhez=prenhez(conhecidos, ref, p),
    )


def projetar_lactacao(manejos: Sequence[Manejo], origem: date,
                      p: Parametros = PARAMETROS) -> Callable[[date], bool]:
    """Devolve f(alvo) -> a vaca estará em lactação em `alvo`?

    Só usa manejos com data <= origem. Para datas depois da origem, acrescenta a secagem e o
    parto *previstos* a partir da última inseminação conhecida. Previsões que já ficaram para
    trás da origem (parto previsto vencido, sem registro) não são aplicadas: nesse caso a vaca
    fica como está até alguém registrar o manejo (veja `pendencias`).
    """
    conhecidos = [m for m in manejos if m.data <= origem]
    inicio = _ultimo(conhecidos, _INICIO_LACTACAO)
    secagem = _ultimo(conhecidos, (SECAGEM,))
    futuros: list[tuple[date, str]] = []
    pr = prenhez(conhecidos, origem, p)
    if pr is not None:
        if pr.secagem_prevista > origem:
            futuros.append((pr.secagem_prevista, "S"))
        if pr.parto_previsto > origem:
            futuros.append((pr.parto_previsto, "P"))
    futuros.sort()

    def em_lactacao(alvo: date) -> bool:
        ini, sec = inicio, secagem
        if alvo <= origem:
            # passado/presente: só os manejos conhecidos até o próprio alvo
            return situacao(conhecidos, alvo, p).em_lactacao
        for d, tipo in futuros:
            if d > alvo:
                break
            if tipo == "S":
                sec = d
            else:
                ini = d
        return lactando(ini, sec, alvo)

    return em_lactacao


def contar_lactacao(animais: Mapping[str, Sequence[Manejo]], origem: date, alvo: date,
                    p: Parametros = PARAMETROS) -> int:
    return sum(1 for ev in animais.values() if projetar_lactacao(ev, origem, p)(alvo))


def serie_lactacao(animais: Mapping[str, Sequence[Manejo]], origem: date, dias: int,
                   p: Parametros = PARAMETROS) -> list[int]:
    """Vacas em lactação previstas para cada um dos `dias` dias depois da origem."""
    funcs = [projetar_lactacao(ev, origem, p) for ev in animais.values()]
    out = []
    for i in range(1, dias + 1):
        alvo = origem + timedelta(days=i)
        out.append(sum(1 for f in funcs if f(alvo)))
    return out


def recem_paridas(animais: Mapping[str, Sequence[Manejo]], ref: date,
                  p: Parametros = PARAMETROS) -> int:
    """Vacas com parto nos últimos `recem_parida_dias` dias (inclusive o dia de `ref`)."""
    n = 0
    for ev in animais.values():
        parto = _ultimo([m for m in ev if m.data <= ref], (PARTO,))
        if parto is not None and (ref - parto).days <= p.recem_parida_dias:
            n += 1
    return n


def pendencias(manejos: Sequence[Manejo], ref: date, p: Parametros = PARAMETROS) -> list[dict]:
    """Manejos que deveriam ter acontecido pelas previsões, mas não foram registrados."""
    s = situacao(manejos, ref, p)
    out: list[dict] = []
    pr = s.prenhez
    if pr is None:
        return out
    if pr.vencida:
        out.append({"tipo": "parto", "data_prevista": pr.parto_previsto,
                    "mensagem": "Parto previsto já passou e não há parto registrado."})
    elif s.em_lactacao and pr.secagem_prevista < ref:
        out.append({"tipo": "secagem", "data_prevista": pr.secagem_prevista,
                    "mensagem": "Secagem prevista já passou e a vaca segue em lactação."})
    return out

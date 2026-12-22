"""Importa a planilha do produtor (Dados_da_producao.xlsx) para o banco.

Uso (dentro do contêiner do backend):
    python -m app.importacao.planilha /dados/Dados_da_producao.xlsx            # importa
    python -m app.importacao.planilha /dados/Dados_da_producao.xlsx --simular  # só mostra o que faria
    python -m app.importacao.planilha /dados/Dados_da_producao.xlsx --limpar   # apaga e reimporta

O que é lido:
  * abas de animais (as que têm "Lactação" na coluna G): brinco, raça, lactação, nascimento
    e a lista de manejos (inseminação, parto, secagem, cio, aborto...);
  * 'Planilha4' (jan a 06/08/2026): produção com vacas em lactação reconstituídas;
  * 'Planilha1' (a partir de 07/08/2026): produção registrada, com descartes, mastite,
    temperaturas, chuva, composição do rebanho e alimentação.
Tudo o que parece estranho vira aviso no final; nada é descartado em silêncio.
"""
import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from ..config import hoje
from ..domain import reproducao as rep

# Correções de digitação evidentes, aplicadas (e informadas) na importação.
# chave: (aba, tipo, data como está na planilha) -> data corrigida
CORRECOES = {
    ("32-282662", rep.INSEMINACAO, date(2026, 12, 24)): date(2025, 12, 24),
}


@dataclass
class ManejoImp:
    data: date
    tipo: str
    observacao: str | None = None


@dataclass
class AnimalImp:
    aba: str
    numero_brinco: str
    nome: str | None
    raca: str
    categoria: str
    numero_lactacoes: int
    data_nascimento: date | None
    observacao: str | None
    manejos: list[ManejoImp] = field(default_factory=list)


@dataclass
class ProducaoImp:
    data_inicio: date
    data_fim: date
    litros: float
    vacas_lactacao: int
    origem_vacas: str
    vacas_entrega: int | None = None
    recem_paridas: int | None = None
    descartando: int = 0
    motivo_descarte: str | None = None
    casos_doenca: int = 0
    temp_dia1: float | None = None
    temp_dia2: float | None = None
    chuva_observada: bool | None = None
    chuva_detalhe: str | None = None
    holandesas: int | None = None
    jersey: int | None = None
    novilhas: int | None = None
    alimentacao: str | None = None


@dataclass
class Dados:
    animais: list[AnimalImp] = field(default_factory=list)
    producao: list[ProducaoImp] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


# ----------------------------------------------------------------------------- animais
def _dia(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    return v if isinstance(v, date) else None


def _brinco(aba: str, valor_id) -> tuple[str, str | None]:
    """(numero_brinco, nº local). O prefixo 'NN-' das abas é um número de ordem da propriedade."""
    if re.fullmatch(r"\d+", aba.strip()):
        return aba.strip(), None
    m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", aba.strip())
    if m:
        return m.group(2), m.group(1)
    if isinstance(valor_id, (int, float)) and not isinstance(valor_id, bool):
        return str(int(valor_id)), None
    return aba.strip(), None


def _ler_animal(ws, aba: str, avisos: list[str], aplicar_correcoes: bool) -> AnimalImp | None:
    cel = {(c.row, c.column): c.value for row in ws.iter_rows() for c in row if c.value is not None}
    G, H = 7, 8

    raca = linha_raca = None
    for (r, c), v in sorted(cel.items()):
        if c == G and isinstance(v, str) and re.match(r"(holand|jers)", v.strip(), re.I):
            raca = "Jersey" if v.strip().lower().startswith("jers") else "Holandês"
            linha_raca = r
            break
    if raca is None:
        return None
    valor_id = cel.get((linha_raca, H))
    brinco, ordem = _brinco(aba, valor_id)

    lactacao, nascimento = 0, None
    for (r, c), v in cel.items():
        if c == G and isinstance(v, str):
            t = v.strip().lower()
            if t.startswith("lacta") and isinstance(cel.get((r, H)), (int, float)):
                lactacao = int(cel[(r, H)])
            elif t.startswith("data de nasc"):
                nascimento = _dia(cel.get((r, H)))

    obs = [f"Aba da planilha: '{aba}'."]
    nome = None
    if ordem:
        obs.append(f"Nº de ordem: {ordem}.")
    if (isinstance(valor_id, str) and valor_id.strip() and valor_id.strip().lower() != "t"
            and valor_id.strip() != aba.strip()):
        nome = valor_id.strip()
    if cel.get((6, G)) == "Moto":
        nome = "Moto"
    if isinstance(cel.get((6, G)), str) and cel[(6, G)].strip().lower() == "protocolo":
        obs.append(f"Protocolo: {cel.get((6, H))}.")

    # --- manejos: (1) lista "data | tipo" e (2) campos do cabeçalho (Parto, Inseminada, Secagem...)
    da_lista: list[ManejoImp] = []
    for (r, c), v in sorted(cel.items()):
        d = _dia(v)
        direita = cel.get((r, c + 1))
        if d is None or not isinstance(direita, str):
            continue
        try:
            tipo = rep.normalizar_tipo(direita)
        except ValueError:
            avisos.append(f"[{aba}] texto ao lado de uma data não reconhecido como manejo: {direita!r} ({d})")
            continue
        obs_m = "prenha" if tipo == rep.DIAGNOSTICO else None
        da_lista.append(ManejoImp(d, tipo, obs_m))

    manejos = list(da_lista)
    for (r, c), v in sorted(cel.items()):
        if c != G or not isinstance(v, str):
            continue
        d = _dia(cel.get((r, H)))
        if d is None or v.strip().lower() not in ("parto", "secagem", "inseminada", "aborto", "seca"):
            continue
        tipo = rep.normalizar_tipo(v)
        if any(m.data == d and m.tipo == tipo for m in da_lista):
            continue
        mesmo_tipo = [m for m in da_lista if m.tipo == tipo and abs((m.data - d).days) <= 3]
        if mesmo_tipo:
            avisos.append(f"[{aba}] {tipo}: cabeçalho diz {d:%d/%m/%Y}, lista diz {mesmo_tipo[0].data:%d/%m/%Y}; usada a da lista.")
            continue
        mesma_data = [m for m in da_lista if m.data == d]
        if mesma_data and tipo == rep.PARTO and mesma_data[0].tipo == rep.INDUCAO:
            continue  # lactação induzida: o tipo correto é o da lista
        if mesma_data:
            avisos.append(f"[{aba}] em {d:%d/%m/%Y} a lista diz '{mesma_data[0].tipo}' e o cabeçalho diz '{tipo}'; importados os dois, confira.")
        manejos.append(ManejoImp(d, tipo))

    final: list[ManejoImp] = []
    for m in sorted(manejos, key=lambda x: (x.data, x.tipo)):
        chave = (aba, m.tipo, m.data)
        if aplicar_correcoes and chave in CORRECOES:
            nova = CORRECOES[chave]
            avisos.append(f"[{aba}] {m.tipo} em {m.data:%d/%m/%Y} corrigida para {nova:%d/%m/%Y} (provável erro de digitação do ano).")
            m = ManejoImp(nova, m.tipo, f"Planilha dizia {m.data:%d/%m/%Y}; corrigido na importação.")
        elif m.data > hoje():
            avisos.append(f"[{aba}] {m.tipo} com data futura ({m.data:%d/%m/%Y}); confira se não é erro de digitação.")
        if m.tipo not in (rep.DIAGNOSTICO,) and nascimento and m.data < nascimento:
            avisos.append(f"[{aba}] {m.tipo} em {m.data:%d/%m/%Y} é anterior ao nascimento.")
        final.append(m)

    partos = [m for m in final if m.tipo in (rep.PARTO, rep.INDUCAO)]
    categoria = "Vaca" if lactacao >= 2 else ("Novilha 1ª cria" if partos else "Novilha")
    return AnimalImp(aba, brinco, nome, raca, categoria, lactacao, nascimento, " ".join(obs), final)


# --------------------------------------------------------------------------- produção
def _int(v) -> int | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    m = re.match(r"\s*(\d+)", str(v))
    return int(m.group(1)) if m else None


def _chuva(v) -> tuple[bool | None, str | None]:
    if v is None:
        return None, None
    t = str(v).strip()
    low = t.lower()
    if low.startswith("sim"):
        return True, (t if "(" in t else None)
    if low.startswith(("não", "nao")):
        return False, None
    return None, t


def _producao_p4(ws) -> list[ProducaoImp]:
    out = []
    for r in list(ws.iter_rows(values_only=True))[1:]:
        if r[0] is None or r[4] != "reconstituida":
            continue
        out.append(ProducaoImp(_dia(r[0]), _dia(r[1]), float(r[2]), int(r[3]), "reconstituida",
                               recem_paridas=_int(r[6])))
    return out


def _producao_p1(ws, avisos: list[str]) -> list[ProducaoImp]:
    linhas = list(ws.iter_rows(values_only=True))
    ini = next(i for i, r in enumerate(linhas) if r[0] == "Data inicio")
    out = []
    for r in linhas[ini + 1:]:
        if not isinstance(r[0], datetime) or not isinstance(r[1], datetime):
            continue  # fim da tabela / tabela auxiliar abaixo
        if r[2] is None:
            continue  # período ainda sem leite informado (só clima)
        choveu, detalhe = _chuva(r[11])
        out.append(ProducaoImp(
            _dia(r[0]), _dia(r[1]), float(r[2]), int(r[3]), "registrada",
            vacas_entrega=_int(r[4]), recem_paridas=_int(r[10]),
            descartando=_int(r[5]) or 0, motivo_descarte=(str(r[6]).strip() if r[6] else None),
            casos_doenca=_int(r[7]) or 0,
            temp_dia1=round(float(r[8]), 2) if isinstance(r[8], (int, float)) else None,
            temp_dia2=round(float(r[9]), 2) if isinstance(r[9], (int, float)) else None,
            chuva_observada=choveu, chuva_detalhe=detalhe,
            holandesas=_int(r[12]), jersey=_int(r[13]), novilhas=_int(r[14]),
            alimentacao=(str(r[15]).strip() if r[15] else None)))
    return out


def ler_planilha(caminho: str | Path, aplicar_correcoes: bool = True) -> Dados:
    dados = Dados()
    wb_f = load_workbook(caminho)  # fórmulas (para as abas de animais)
    wb_v = load_workbook(caminho, data_only=True)  # valores em cache (clima é fórmula na Planilha1)
    usados: set[str] = set()
    for aba in wb_f.sheetnames:
        a = _ler_animal(wb_f[aba], aba, dados.avisos, aplicar_correcoes)
        if a is None:
            continue
        if a.numero_brinco in usados:
            dados.avisos.append(f"[{aba}] brinco {a.numero_brinco!r} repetido; aba ignorada.")
            continue
        usados.add(a.numero_brinco)
        dados.animais.append(a)

    recon = _producao_p4(wb_v["Planilha4"])
    reg = _producao_p1(wb_v["Planilha1"], dados.avisos)
    vistos = {p.data_inicio for p in reg}
    dados.producao = [p for p in recon if p.data_inicio not in vistos] + reg
    dados.producao.sort(key=lambda p: p.data_inicio)
    for a, b in zip(dados.producao, dados.producao[1:]):
        if b.data_inicio != a.data_fim + timedelta(days=1):
            dados.avisos.append(f"Lacuna/sobreposição entre {a.data_fim:%d/%m/%Y} e {b.data_inicio:%d/%m/%Y}.")
    return dados


# ----------------------------------------------------------------------------- banco
def gravar(db, dados: Dados, limpar: bool = False) -> dict:
    from ..models import (Animal, DadoClimatico, Evento, ManejoReprodutivo, Previsao,
                          PrevisaoClima, Producao)

    if limpar:
        for tabela in (PrevisaoClima, Previsao, Evento, ManejoReprodutivo, Producao, Animal):
            db.query(tabela).delete()
        db.query(DadoClimatico).filter(DadoClimatico.tipo_dado == "planilha").delete()
        db.commit()
    elif db.query(Animal).count() or db.query(Producao).count():
        raise RuntimeError("O banco já tem dados. Use --limpar para apagar e reimportar.")

    for a in dados.animais:
        db.add(Animal(numero_brinco=a.numero_brinco, nome=a.nome, raca=a.raca, categoria=a.categoria,
                      numero_lactacoes=a.numero_lactacoes, data_nascimento=a.data_nascimento,
                      observacao=a.observacao, ativo=True,
                      manejos=[ManejoReprodutivo(tipo_manejo=m.tipo, data_manejo=m.data, observacao=m.observacao)
                               for m in a.manejos]))
    db.flush()

    n_eventos = 0
    clima: dict[date, float] = {}
    for p in dados.producao:
        prod = Producao(
            data_inicio=p.data_inicio, data_fim=p.data_fim, volume_leite=p.litros,
            vacas_lactacao=p.vacas_lactacao, vacas_entrega=p.vacas_entrega, recem_paridas=p.recem_paridas,
            alimentacao=p.alimentacao, origem_vacas=p.origem_vacas, vacas_holandesas=p.holandesas,
            vacas_jersey=p.jersey, novilhas_primeira_cria=p.novilhas,
            chuva_observada=p.chuva_observada, chuva_detalhe=p.chuva_detalhe)
        if p.descartando:
            prod.eventos.append(Evento(tipo_evento="descarte", data_inicio=p.data_inicio, data_fim=p.data_fim,
                                       descricao=p.motivo_descarte, quantidade=p.descartando))
        if p.casos_doenca:
            prod.eventos.append(Evento(tipo_evento="mastite", data_inicio=p.data_inicio, data_fim=p.data_fim,
                                       descricao="mastite", quantidade=p.casos_doenca))
        n_eventos += len(prod.eventos)
        db.add(prod)
        if p.temp_dia1 is not None:
            clima[p.data_inicio] = p.temp_dia1
        if p.temp_dia2 is not None:
            clima[p.data_fim] = p.temp_dia2
    for d, t in sorted(clima.items()):
        db.add(DadoClimatico(data_referencia=d, tipo_dado="planilha", temperatura_media=t))
    db.commit()
    return {"animais": len(dados.animais), "manejos": sum(len(a.manejos) for a in dados.animais),
            "periodos_producao": len(dados.producao), "eventos": n_eventos, "dias_de_clima": len(clima)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo")
    ap.add_argument("--limpar", action="store_true", help="apaga animais, produção e previsões antes de importar")
    ap.add_argument("--simular", action="store_true", help="só lê e mostra o resumo, sem gravar")
    ap.add_argument("--sem-correcoes", action="store_true", help="não aplica as correções de digitação conhecidas")
    args = ap.parse_args(argv)

    dados = ler_planilha(args.arquivo, aplicar_correcoes=not args.sem_correcoes)
    print(f"Lidos: {len(dados.animais)} animais, {sum(len(a.manejos) for a in dados.animais)} manejos, "
          f"{len(dados.producao)} períodos de produção "
          f"({dados.producao[0].data_inicio:%d/%m/%Y} a {dados.producao[-1].data_fim:%d/%m/%Y}).")
    if not args.simular:
        from ..database import SessionLocal, init_db
        init_db()
        with SessionLocal() as db:
            print("Gravado:", gravar(db, dados, limpar=args.limpar))
    if dados.avisos:
        print(f"\n{len(dados.avisos)} aviso(s) para conferir:")
        for a in dados.avisos:
            print(" -", a)
    return 0


if __name__ == "__main__":
    sys.exit(main())

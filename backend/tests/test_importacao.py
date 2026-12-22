from datetime import date

from app.domain import reproducao as rep
from app.importacao import planilha
from app.models import Animal, DadoClimatico, Evento, ManejoReprodutivo, Producao

from .conftest import PLANILHA, precisa_planilha

pytestmark = precisa_planilha


def _manejos(dados):
    return {a.numero_brinco: [rep.Manejo(m.data, m.tipo) for m in a.manejos] for a in dados.animais}


def test_le_animais_e_producao():
    d = planilha.ler_planilha(PLANILHA)
    assert len(d.animais) == 24
    assert len(d.producao) == 152
    assert d.producao[0].data_inicio == date(2026, 1, 1)
    assert d.producao[-1].data_fim == date(2026, 10, 31)
    assert {a.numero_brinco for a in d.animais} >= {"200335", "089512", "339498", "Jersey preta", "257459"}


def test_periodos_sao_continuos_sem_sobreposicao():
    d = planilha.ler_planilha(PLANILHA)
    assert not [a for a in d.avisos if "Lacuna" in a]


def test_vacas_em_lactacao_em_27_08_batem_com_a_aba_planilha3():
    """Planilha3 lista as vacas em lactação em 27/08/2026 com os dias de lactação de cada uma."""
    esperado = {"200335": 330, "561067": 391, "200333": 29, "555964": 422, "679201": 22, "257452": 171,
                "492314": 168, "495163": 14, "893680": 172, "893799": 321, "Jersey preta": 178,
                "Sem Brinco 2": 225, "S-brinco novilha": 148, "189284": 57}
    ref = date(2026, 8, 27)
    calc = {}
    for b, ev in _manejos(planilha.ler_planilha(PLANILHA)).items():
        s = rep.situacao(ev, ref)
        if s.em_lactacao:
            calc[b] = s.dias_em_lactacao
    assert calc == esperado


def test_contagem_calculada_acompanha_o_registro_do_produtor():
    d = planilha.ler_planilha(PLANILHA)
    man = _manejos(d)
    reg = [p for p in d.producao if p.origem_vacas == "registrada"]
    dif = [abs(rep.contar_lactacao(man, p.data_inicio, p.data_inicio) - p.vacas_lactacao) for p in reg]
    assert max(dif) <= 1
    assert sum(1 for x in dif if x == 0) / len(dif) >= 0.85


def test_recem_paridas_calculadas_reproduzem_a_planilha4():
    d = planilha.ler_planilha(PLANILHA)
    man = _manejos(d)
    recon = [p for p in d.producao if p.origem_vacas == "reconstituida"]
    assert all(rep.recem_paridas(man, p.data_fim) == p.recem_paridas for p in recon)


def test_correcao_do_ano_da_inseminacao_futura_e_avisada():
    d = planilha.ler_planilha(PLANILHA)
    assert any("282662" in a and "corrigida" in a for a in d.avisos)
    a = next(x for x in d.animais if x.numero_brinco == "282662")
    assert date(2025, 12, 24) in [m.data for m in a.manejos]
    d2 = planilha.ler_planilha(PLANILHA, aplicar_correcoes=False)
    assert any("data futura" in x for x in d2.avisos)


def test_gravar_no_banco_e_recusar_segunda_importacao(db):
    d = planilha.ler_planilha(PLANILHA)
    r = planilha.gravar(db, d)
    assert r["animais"] == 24 and r["periodos_producao"] == 152
    assert db.query(Animal).count() == 24
    assert db.query(ManejoReprodutivo).count() == r["manejos"]
    assert db.query(Producao).count() == 152
    assert db.query(DadoClimatico).filter_by(tipo_dado="planilha").count() == r["dias_de_clima"] > 80
    desc = db.query(Evento).filter_by(tipo_evento="descarte").all()
    assert sum(e.quantidade for e in desc) > 0
    try:
        planilha.gravar(db, d)
        assert False, "deveria recusar"
    except RuntimeError:
        pass
    planilha.gravar(db, d, limpar=True)           # reimporta sem duplicar
    assert db.query(Animal).count() == 24 and db.query(Producao).count() == 152

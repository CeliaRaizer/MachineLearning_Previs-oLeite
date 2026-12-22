from datetime import date, timedelta

import pytest

from app.domain import reproducao as rep
from app.domain.reproducao import Manejo

D = date


def test_normalizar_tipo_aceita_variacoes_da_planilha():
    assert rep.normalizar_tipo("parto") == rep.PARTO
    assert rep.normalizar_tipo(" Inseminada ") == rep.INSEMINACAO
    assert rep.normalizar_tipo("inseminacao") == rep.INSEMINACAO
    assert rep.normalizar_tipo("seca") == rep.SECAGEM
    assert rep.normalizar_tipo("Indução de lactação") == rep.INDUCAO
    assert rep.normalizar_tipo("prenha") == rep.DIAGNOSTICO
    with pytest.raises(ValueError):
        rep.normalizar_tipo("vacinação")


def test_lactacao_comeca_no_parto_e_acaba_no_dia_seguinte_a_secagem():
    ev = [Manejo(D(2026, 1, 10), rep.PARTO), Manejo(D(2026, 9, 27), rep.SECAGEM)]
    assert not rep.situacao(ev, D(2026, 1, 9)).em_lactacao
    assert rep.situacao(ev, D(2026, 1, 10)).em_lactacao
    assert rep.situacao(ev, D(2026, 9, 27)).em_lactacao      # ainda ordenhada no dia da secagem
    assert not rep.situacao(ev, D(2026, 9, 28)).em_lactacao
    assert rep.situacao(ev, D(2026, 1, 20)).dias_em_lactacao == 10


def test_novo_parto_apos_secagem_reinicia_lactacao():
    ev = [Manejo(D(2025, 1, 1), rep.PARTO), Manejo(D(2025, 11, 1), rep.SECAGEM), Manejo(D(2026, 1, 5), rep.PARTO)]
    assert not rep.situacao(ev, D(2025, 12, 1)).em_lactacao
    assert rep.situacao(ev, D(2026, 1, 6)).em_lactacao


def test_prenhez_usa_282_dias_e_secagem_60_dias_antes():
    ev = [Manejo(D(2026, 4, 20), rep.INSEMINACAO)]
    pr = rep.prenhez(ev, D(2026, 8, 27))
    assert pr.dias_gestacao == 129                               # confere com a aba '257452' da planilha
    assert pr.parto_previsto == D(2026, 4, 20) + timedelta(days=282)
    assert pr.secagem_prevista == pr.parto_previsto - timedelta(days=60)


def test_cio_ou_aborto_depois_da_inseminacao_cancela_prenhez():
    base = [Manejo(D(2026, 3, 1), rep.INSEMINACAO)]
    assert rep.prenhez(base, D(2026, 6, 1)) is not None
    assert rep.prenhez(base + [Manejo(D(2026, 4, 1), rep.CIO)], D(2026, 6, 1)) is None
    assert rep.prenhez(base + [Manejo(D(2026, 4, 1), rep.ABORTO)], D(2026, 6, 1)) is None
    # uma nova inseminação depois do cio volta a valer
    assert rep.prenhez(base + [Manejo(D(2026, 4, 1), rep.CIO), Manejo(D(2026, 4, 2), rep.INSEMINACAO)], D(2026, 6, 1))


def test_manejo_futuro_nao_e_usado_na_origem():
    ev = [Manejo(D(2026, 1, 1), rep.PARTO), Manejo(D(2026, 6, 1), rep.SECAGEM)]
    assert rep.situacao(ev, D(2026, 3, 1)).em_lactacao       # a secagem ainda não aconteceu na origem
    assert rep.projetar_lactacao(ev, D(2026, 3, 1))(D(2026, 7, 1)) is True


def test_projecao_aplica_secagem_e_parto_previstos():
    # em lactação desde jan/2026, inseminada em 01/05/2026 -> parto 08/02/2027, secagem 10/12/2026
    ev = [Manejo(D(2026, 1, 1), rep.PARTO), Manejo(D(2026, 5, 1), rep.INSEMINACAO)]
    origem = D(2026, 8, 1)
    f = rep.projetar_lactacao(ev, origem)
    pr = rep.prenhez(ev, origem)
    assert f(pr.secagem_prevista) is True
    assert f(pr.secagem_prevista + timedelta(days=1)) is False
    assert f(pr.parto_previsto - timedelta(days=1)) is False
    assert f(pr.parto_previsto) is True


def test_parto_vencido_nao_e_projetado_e_vira_pendencia():
    ev = [Manejo(D(2025, 12, 24), rep.INSEMINACAO)]            # parto previsto em 01/10/2026, sem registro
    ref = D(2026, 12, 10)
    assert rep.prenhez(ev, ref).vencida
    assert rep.projetar_lactacao(ev, ref)(ref + timedelta(days=10)) is False
    p = rep.pendencias(ev, ref)
    assert p and p[0]["tipo"] == "parto"


def test_secagem_vencida_vira_pendencia():
    ev = [Manejo(D(2026, 1, 1), rep.PARTO), Manejo(D(2026, 3, 1), rep.INSEMINACAO)]
    # parto previsto 07/12/2026; secagem prevista 07/10/2026; hoje 01/11/2026, ainda em lactação
    p = rep.pendencias(ev, D(2026, 11, 1))
    assert [x["tipo"] for x in p] == ["secagem"]


def test_recem_paridas_conta_ate_30_dias():
    animais = {"a": [Manejo(D(2026, 10, 1), rep.PARTO)], "b": [Manejo(D(2026, 9, 1), rep.PARTO)]}
    assert rep.recem_paridas(animais, D(2026, 10, 1)) == 2      # b: 30 dias exatos
    assert rep.recem_paridas(animais, D(2026, 10, 2)) == 1


def test_serie_lactacao_tem_um_valor_por_dia():
    animais = {"a": [Manejo(D(2026, 1, 1), rep.PARTO)]}
    assert rep.serie_lactacao(animais, D(2026, 2, 1), 7) == [1] * 7

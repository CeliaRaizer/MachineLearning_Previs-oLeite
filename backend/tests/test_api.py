import io

from app.config import hoje as _hoje
from datetime import date, timedelta

from .conftest import precisa_planilha

ANIMAL = {"numero_brinco": "111111", "nome": "Estrela", "raca": "Holandês", "categoria": "Vaca",
          "numero_lactacoes": 2, "data_nascimento": "2022-02-10"}


# ------------------------------------------------------------------ RF01 / RF02 (sem planilha)
def test_cadastro_de_animal_e_duplicidade(client):
    r = client.post("/api/animais", json=ANIMAL)
    assert r.status_code == 201 and r.json()["situacao"]["em_lactacao"] is False
    assert client.post("/api/animais", json=ANIMAL).status_code == 409
    assert client.post("/api/animais", json={**ANIMAL, "numero_brinco": "a/b"}).status_code == 422
    assert client.get("/api/animais/111111").json()["nome"] == "Estrela"
    assert client.get("/api/animais/999").status_code == 404


def test_atualizar_e_excluir_animal(client):
    client.post("/api/animais", json=ANIMAL)
    r = client.put("/api/animais/111111", json={"nome": "Mimosa", "numero_lactacoes": 3})
    assert r.json()["nome"] == "Mimosa" and r.json()["numero_lactacoes"] == 3
    assert client.delete("/api/animais/111111").status_code == 204
    assert client.get("/api/animais/111111").status_code == 404


def test_manejos_calculam_gestacao_parto_e_secagem(client):
    client.post("/api/animais", json=ANIMAL)
    hoje = _hoje()
    parto = hoje - timedelta(days=100)
    insem = hoje - timedelta(days=40)
    assert client.post("/api/animais/111111/manejos", json={"tipo_manejo": "parto", "data_manejo": str(parto)}).status_code == 201
    r = client.post("/api/animais/111111/manejos", json={"tipo_manejo": "Inseminada", "data_manejo": str(insem)})
    assert r.status_code == 201 and r.json()["tipo_manejo"] == "Inseminação"   # normalizado
    s = client.get("/api/animais/111111").json()["situacao"]
    assert s["em_lactacao"] and s["dias_em_lactacao"] == 100
    assert s["gestante"] and s["dias_gestacao"] == 40
    assert s["parto_previsto"] == str(insem + timedelta(days=282))
    assert s["secagem_prevista"] == str(insem + timedelta(days=222))
    # duplicado e tipo inválido
    assert client.post("/api/animais/111111/manejos", json={"tipo_manejo": "parto", "data_manejo": str(parto)}).status_code == 409
    assert client.post("/api/animais/111111/manejos", json={"tipo_manejo": "vacina", "data_manejo": str(parto)}).status_code == 422
    # editar e excluir
    mid = client.get("/api/animais/111111/manejos").json()[0]["id_manejo"]
    assert client.put(f"/api/manejos/{mid}", json={"tipo_manejo": "cio", "data_manejo": str(insem)}).json()["tipo_manejo"] == "Cio"
    assert client.delete(f"/api/manejos/{mid}").status_code == 204


def test_upload_de_foto(client):
    client.post("/api/animais", json=ANIMAL)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    r = client.post("/api/animais/111111/foto", files={"arquivo": ("f.png", io.BytesIO(png), "image/png")})
    assert r.status_code == 200 and r.json()["foto"].startswith("/fotos/")
    assert client.get(r.json()["foto"]).status_code == 200
    r = client.post("/api/animais/111111/foto", files={"arquivo": ("f.txt", io.BytesIO(b"oi"), "text/plain")})
    assert r.status_code == 415


# ---------------------------------------------------------------- RF03 produção (sem planilha)
def test_registro_de_producao_validacoes_e_eventos(client):
    corpo = {"data_inicio": "2026-11-01", "data_fim": "2026-11-02", "volume_leite": 640, "vacas_lactacao": 19,
             "vacas_entrega": 18, "descartando": 1, "motivo_descarte": "mastite", "casos_doenca": 1}
    r = client.post("/api/producao", json=corpo)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["litros_por_dia"] == 320 and j["litros_por_vaca_dia"] == round(320 / 19, 2)
    assert j["descartando"] == 1 and j["motivo_descarte"] == "mastite" and j["casos_doenca"] == 1
    # sobreposição e datas inválidas
    assert client.post("/api/producao", json={**corpo, "data_inicio": "2026-11-02", "data_fim": "2026-11-03"}).status_code == 409
    assert client.post("/api/producao", json={**corpo, "data_inicio": "2026-11-05", "data_fim": "2026-11-04"}).status_code == 422
    assert client.post("/api/producao", json={**corpo, "data_inicio": "2026-12-01", "data_fim": "2026-12-02", "vacas_entrega": 25}).status_code == 422
    # atualizar: tirar o descarte remove o evento
    r = client.put(f"/api/producao/{j['id_producao']}", json={**corpo, "descartando": 0, "motivo_descarte": None, "casos_doenca": 0})
    assert r.status_code == 200 and r.json()["descartando"] == 0 and r.json()["casos_doenca"] == 0
    assert client.delete(f"/api/producao/{j['id_producao']}").status_code == 204


def test_previsao_sem_producao_pede_cadastro(client):
    r = client.post("/api/previsoes/simular", json={"horizonte_dias": 7, "preco_litro": 2.5})
    assert r.status_code == 409


# --------------------------------------------------------------------- com a planilha real
@precisa_planilha
def test_dados_importados_aparecem_na_api(client_importado):
    c = client_importado
    animais = c.get("/api/animais").json()
    assert len(animais) == 24
    assert all(a["situacao"] is not None for a in animais)
    prod = c.get("/api/producao", params={"ordem": "asc", "limite": 1000}).json()
    assert len(prod) == 152 and prod[0]["data_inicio"] == "2026-01-01"
    p = next(x for x in prod if x["data_inicio"] == "2026-08-09")
    assert p["descartando"] == 1 and p["motivo_descarte"] == "mastite" and p["casos_doenca"] == 1
    assert p["temp_dia1"] == 10.75 and p["chuva_observada"] is False


@precisa_planilha
def test_sugestao_para_o_proximo_periodo(client_importado):
    s = client_importado.get("/api/producao/sugestao").json()
    assert s["proximo_inicio"] == "2026-11-01" and s["proximo_fim"] == "2026-11-02"
    assert 17 <= s["vacas_lactacao"] <= 22
    assert s["vacas_entrega"] == s["vacas_lactacao"] - s["descartando"]
    assert s["vacas_holandesas"] + s["vacas_jersey"] == s["vacas_lactacao"]
    assert s["clima_disponivel"] in (True, False)
    assert s["alimentacao"] is None or isinstance(s["alimentacao"], str)
    r = client_importado.get("/api/producao/sugestao", params={"data_inicio": "2026-08-27", "data_fim": "2026-08-28"})
    assert r.json()["vacas_lactacao"] == 14                       # confere com a Planilha3


@precisa_planilha
def test_previsao_simulada_tem_faixa_e_receita_consistentes(client_importado):
    c = client_importado
    for h in (7, 15, 30):
        r = c.post("/api/previsoes/simular", json={"horizonte_dias": h, "preco_litro": 2.45})
        assert r.status_code == 200, r.text
        j = r.json()
        assert len(j["serie"]) == h and j["modelo"] == "baseline_vaca_projetada"
        assert j["faixa_minima"] < j["volume_previsto"] < j["faixa_maxima"]
        assert abs(j["receita_estimada"] - j["volume_previsto"] * 2.45) < 0.02
        # ordem de grandeza: a propriedade produz ~650-750 L a cada 2 dias no fim de out/2026
        assert 250 < j["media_diaria_prevista"] < 500
        assert j["origem"] == "2026-10-31"
    assert c.get("/api/previsoes").json() == []                  # simular não grava


@precisa_planilha
def test_salvar_e_listar_previsoes(client_importado):
    c = client_importado
    r = c.post("/api/previsoes", json={"horizonte_dias": 15, "preco_litro": 2.45})
    assert r.status_code == 201 and r.json()["id_previsao"]
    lista = c.get("/api/previsoes").json()
    assert len(lista) == 1 and lista[0]["horizonte_dias"] == 15
    assert c.delete(f"/api/previsoes/{lista[0]['id_previsao']}").status_code == 204


@precisa_planilha
def test_rebanho_resumo_projecao_e_pendencias(client_importado):
    c = client_importado
    r = c.get("/api/rebanho/resumo").json()
    assert r["animais"] == 24 and r["em_lactacao"] + r["secas"] == 24
    proj = c.get("/api/rebanho/projecao", params={"dias": 30}).json()
    assert len(proj["serie"]) == 30 and proj["origem"] == "2026-10-31"
    pend = c.get("/api/rebanho/pendencias").json()
    assert any(p["numero_brinco"] == "857766" and p["tipo"] == "parto" for p in pend)


@precisa_planilha
def test_exportar_dataset_csv(client_importado):
    r = client_importado.get("/api/dataset/producao.csv")
    linhas = r.text.strip().splitlines()
    assert r.headers["content-type"].startswith("text/csv")
    assert len(linhas) == 153
    assert linhas[0].startswith("data_inicio,data_fim,dias,litros,litros_dia,vacas_lactacao")
    assert "reconstituida" in linhas[1]


def test_sincronizar_clima_sem_internet_devolve_503(client):
    r = client.post("/api/clima/sincronizar", json={"tipo": "previsao"})
    assert r.status_code == 503
    assert client.post("/api/clima/sincronizar", json={"tipo": "observado"}).status_code == 422

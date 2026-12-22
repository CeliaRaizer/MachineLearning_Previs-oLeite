# Leite — gestão e previsão da produção (TCC)

Sistema web do TCC *Machine Learning aplicado à previsão da produção de leite em uma propriedade rural*:
cadastro do rebanho e dos manejos reprodutivos, registro da produção a cada coleta, projeção de vacas em
lactação, clima automático (Open-Meteo), previsão de produção e receita bruta, e exportação da base para modelagem.

Stack do projeto: **FastAPI + MySQL + React + Docker Compose** (Quadro 3 do documento).

## O que está pronto

| Requisito | Situação |
|---|---|
| RF01 cadastro de animais (com foto) | ✅ |
| RF02 manejos (inseminação, parto, secagem…) com gestação, parto e secagem previstos | ✅ |
| RF03 registro da produção com campos automáticos (vacas em lactação, recém-paridas, descartes, clima) | ✅ |
| RF04 previsão para 7, 15 e 30 dias | ⚠️ funciona com o **método de referência** (baseline). O modelo de ML entra depois da avaliação — veja "Plugar o modelo de ML" |
| RF05 receita bruta = volume previsto × preço do litro, com faixa | ✅ |
| RF06 chatbot (complementar) | ❌ não incluído, como prevê a Seção 3.7 (só depois do núcleo) |
| RNF01/02 simplicidade e uso no celular | ✅ layout responsivo; foco automático no campo de litros |

Extras úteis ao TCC: **pendências de manejo** (parto/secagem previstos que ninguém registrou),
**previsões salvas** (para comparar depois com o realizado) e **exportação CSV** (`/api/dataset/producao.csv`)
com as variáveis da Seção 3.2.

## Como rodar

```bash
cp .env.example .env          # ajuste senhas e, principalmente, LATITUDE/LONGITUDE da propriedade
docker compose up --build     # sobe MySQL, backend (:8000) e frontend (:8080)
```

Abra http://localhost:8080. A documentação interativa da API fica em http://localhost:8000/docs.

### Importar a planilha

A planilha está em `dados/Dados_da_producao.xlsx`. Com o sistema no ar:

```bash
docker compose exec backend python -m app.importacao.planilha /dados/Dados_da_producao.xlsx --simular   # só mostra
docker compose exec backend python -m app.importacao.planilha /dados/Dados_da_producao.xlsx             # importa
# para refazer do zero: acrescente --limpar
```

Resultado esperado: 24 animais, 109 manejos, 152 períodos de produção (01/01 a 31/10/2026) e 3 avisos.

### Buscar o clima do histórico

Janeiro a 06/08 não tem temperatura na planilha. Depois de subir o sistema, na sua máquina (com internet):

```bash
curl -X POST localhost:8000/api/clima/sincronizar -H 'content-type: application/json' \
     -d '{"tipo":"observado","inicio":"2026-01-01","fim":"2026-12-10"}'
curl -X POST localhost:8000/api/clima/sincronizar -H 'content-type: application/json' \
     -d '{"tipo":"previsao_arquivada","inicio":"2026-01-01","fim":"2026-12-10"}'
```

Guarde também as previsões do tempo de agora em diante (`{"tipo":"previsao"}`; o registro de produção já faz isso
sozinho para os dias que faltam). O DER prevê a data de emissão justamente para a avaliação retrospectiva.

### Sem Docker (desenvolvimento)

```bash
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload                      # usa SQLite (leite.db) se DATABASE_URL não estiver definida
python -m app.importacao.planilha ../dados/Dados_da_producao.xlsx
cd ../frontend && npm install && npm run dev       # http://localhost:5173 (encaminha /api para :8000)
```

### Testes

```bash
cd backend && python -m pytest -q      # 38 testes; usam SQLite e nunca chamam a internet
```

## Decisões que você precisa conhecer

**Regras de manejo** (`backend/app/domain/reproducao.py`), conferidas com a sua planilha:
a vaca entra em lactação no dia do parto e é considerada seca a partir do dia seguinte à secagem; gestação de 282 dias;
secagem 60 dias antes do parto; recém-parida = parto nos últimos 30 dias contados até a **data final** do período.
Com isso, as 14 vacas em lactação em 27/08/2026 (aba `Planilha3`) saem **idênticas**, com os mesmos dias de lactação;
a contagem calculada bate exatamente com o que você registrou em 88% dos períodos de 07/08 a 31/10 e difere no máximo
1 vaca nos demais; e as recém-paridas calculadas reproduzem 109/109 as da `Planilha4`.

**Importação** (abas `Planilha4` para jan–06/08 e `Planilha1` de 07/08 em diante):
- Os 109 períodos de jan–06/08 vêm da `Planilha4` com `origem_vacas = 'reconstituida'` — o número de vacas foi
  reconstituído depois, não registrado na época. A coluna fica no CSV para você decidir como tratar no TCC.
  Nesses períodos só 7% batem exatamente com o calculado pelos manejos (97% em ±1), então há um animal a mais ou a
  menos no histórico antigo.
- O prefixo `NN-` das abas (ex.: `32-282662`) foi tratado como número de ordem; o brinco é o número depois do hífen.
- **3 avisos para você conferir:**
  1. `32-282662`: inseminação em **24/12/2026** (futura). Importada como **24/12/2025**, igual às demais vacas do mesmo lote
     (provável erro de digitação). Para não corrigir: `--sem-correcoes`.
  2. `S-brinco novilha`: em 01/04/2026 a lista diz *Aborto* e o cabeçalho diz *Parto*. Importados os dois, porque a aba
     `Planilha3` mostra a vaca em lactação desde essa data.
  3. `35-286261`: parto em 25/09 (lista) × 26/09 (cabeçalho). Usada a da lista, que bate com a `Planilha3`.
- Descartes e mastite viram registros em `evento` (sem animal, com `quantidade`), porque a planilha só tem a contagem.

**Acréscimos ao DER** (todos opcionais): `animal.observacao/ativo`; `producao.origem_vacas`, composição do rebanho,
`chuva_observada/chuva_detalhe`; `evento.quantidade`; `dado_climatico.temperatura_min/max`; `previsao.modelo`.
Atualize a Figura 5 do documento se mantiver essas colunas.

**Previsão atual (baseline).** Litros por vaca por dia (média dos últimos 7 registros) × vacas em lactação projetadas
pelos manejos (método iii da Seção 3.4). A projeção soma ao último número **registrado** a variação esperada de partos e
secagens, o que protege contra animais fora do cadastro. A faixa vem do erro percentual (quantil 80%) do mesmo método em
até 90 origens passadas; é provisória até haver o erro de validação do modelo final.

## Plugar o modelo de ML

1. Treine e valide fora do sistema com o CSV exportado (um modelo por horizonte, estratégia direta — Seção 3.3).
2. Salve com `joblib` e implemente a interface `Previsor` de `backend/app/domain/previsao.py` (`nome` e
   `prever(registros, animais, horizonte) -> ResultadoPrevisao`), carregando o arquivo ao iniciar.
3. Em `backend/app/routers/previsoes.py`, faça `previsor_ativo()` devolver a sua classe. A tela mostra o nome em `modelo`.
4. Para usar clima previsto como variável, os dados já estão em `dado_climatico` e ligados a cada previsão salva
   (`previsao_clima`).

## O que NÃO foi testado

Foi testado com SQLite e com MariaDB 10.11 (importação, API, previsão e CSV) e a interface foi aberta num Chromium
headless (telas, formulários, 390 px de largura). **Não foi possível testar**: o `docker compose` em si (Dockerfiles,
nginx e imagem `mysql:8.4` não foram executados), e as chamadas reais à **Open-Meteo** (o ambiente de desenvolvimento
não acessa o domínio; o parser foi testado com respostas simuladas). Se algo falhar nesses pontos, mande a mensagem de erro.

## Limitações

- **Não há login.** Foi pensado para um único produtor numa rede local. Não exponha na internet sem acrescentar autenticação.
- As tabelas são criadas na subida (`create_all`); não há migrações. Mudou o modelo? Recrie o banco ou use Alembic.
- Os eventos por animal (doença/descarte de uma vaca específica) existem no banco, mas a tela só registra os totais do período.
- Os testes funcionais da Seção 3.8 (um caso por requisito, em quadro) ainda precisam ser escritos para o documento;
  `backend/tests/test_api.py` é um bom ponto de partida.

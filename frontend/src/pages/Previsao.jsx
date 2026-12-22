import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import BarChart from '../components/BarChart'
import { Aviso, Campo, Cartao, useCarregar } from '../components/ui'
import { fmtData, fmtDiaMes, fmtL, fmtNum, fmtR, somaDias } from '../util'

const HORIZONTES = [7, 15, 30]
const LS = 'leite.preco'

export default function Previsao() {
  const [h, setH] = useState(15)
  const [preco, setPreco] = useState(() => localStorage.getItem(LS) || '2.45')
  const [prev, setPrev] = useState(null)
  const [erro, setErro] = useState(null)
  const [msg, setMsg] = useState(null)
  const recentes = useCarregar(() => api.producao('?limite=7'))
  const salvas = useCarregar(api.previsoes)

  useEffect(() => {
    const p = Number(String(preco).replace(',', '.'))
    if (!(p > 0)) return
    localStorage.setItem(LS, preco)
    let ativo = true
    const t = setTimeout(() => {
      setErro(null)
      api.simular({ horizonte_dias: h, preco_litro: p })
        .then((r) => ativo && setPrev(r)).catch((e) => ativo && (setPrev(null), setErro(e.message)))
    }, 300)
    return () => { ativo = false; clearTimeout(t) }
  }, [h, preco])

  const barras = useMemo(() => {
    const out = []
    ;[...(recentes.dados || [])].reverse().forEach((p) => {
      const dias = (new Date(p.data_fim) - new Date(p.data_inicio)) / 864e5 + 1
      for (let i = 0; i < dias; i++) out.push({ data: somaDias(p.data_inicio, i), valor: p.litros_por_dia })
    })
    const reais = out.slice(-7)
    return [...reais, ...(prev?.serie || []).map((s) => ({ data: s.data, valor: s.litros, previsto: true }))]
  }, [recentes.dados, prev])

  const blocos = useMemo(() => {
    if (!prev) return []
    const p = Number(String(preco).replace(',', '.'))
    const out = []
    for (let i = 0; i < prev.serie.length; i += 5) {
      const fatia = prev.serie.slice(i, i + 5)
      const litros = fatia.reduce((a, x) => a + x.litros, 0)
      out.push({ ini: fatia[0].data, fim: fatia[fatia.length - 1].data, litros, vacas: fatia.reduce((a, x) => a + x.vacas, 0) / fatia.length, receita: litros * p })
    }
    return out
  }, [prev, preco])

  async function salvar() {
    setMsg(null)
    try {
      await api.salvarPrevisao({ horizonte_dias: h, preco_litro: Number(String(preco).replace(',', '.')) })
      setMsg('Previsão salva.'); salvas.recarregar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <>
      <div className="titulo"><h1>Previsão de produção</h1></div>
      <Cartao titulo="Parâmetros">
        <div className="grade g3">
          <div className="campo"><span className="rotulo">Período da previsão</span>
            <div className="seg">{HORIZONTES.map((x) => <button key={x} type="button" className={h === x ? 'on' : ''} onClick={() => setH(x)}>{x} dias</button>)}</div></div>
          <Campo rotulo="Preço do leite (R$/L)"><input inputMode="decimal" value={preco} onChange={(e) => setPreco(e.target.value)} /></Campo>
          <Campo rotulo="Vacas em lactação (média projetada)" auto><input readOnly value={prev ? fmtNum(prev.vacas_lactacao_media_projetada, 1) : ''} /></Campo>
        </div>
      </Cartao>
      <Aviso>{erro}</Aviso><Aviso tipo="ok">{msg}</Aviso>

      {prev && (
        <>
          <div className="kpis">
            <div className="kpi"><span>Produção prevista</span><b>{fmtL(prev.volume_previsto)}</b><small>Faixa: {fmtNum(prev.faixa_minima)} a {fmtL(prev.faixa_maxima)}</small></div>
            <div className="kpi"><span>Média por vaca</span><b>{fmtNum(prev.litros_por_vaca_dia, 1)} L/dia</b><small>Base: últimos 7 registros</small></div>
            <div className="kpi destaque"><span>Receita bruta prevista</span><b>{fmtR(prev.receita_estimada)}</b><small>Faixa: {fmtR(prev.receita_minima)} a {fmtR(prev.receita_maxima)}</small></div>
          </div>

          <Cartao titulo="Produção diária (L)" acoes={<div className="legenda"><i className="real" /> Realizado <i className="prev" /> Previsto</div>}>
            <BarChart bars={barras} />
          </Cartao>

          <Cartao titulo="Detalhamento da previsão" acoes={<button className="btn primario" onClick={salvar}>Salvar esta previsão</button>}>
            <div className="tabela-rolagem">
              <table>
                <thead><tr><th>Período</th><th>Litros previstos</th><th>Vacas em lactação</th><th>Receita bruta</th></tr></thead>
                <tbody>
                  {blocos.map((b) => <tr key={b.ini}><td>{fmtDiaMes(b.ini)} a {fmtDiaMes(b.fim)}</td><td>{fmtL(b.litros)}</td><td>{fmtNum(b.vacas, 1)}</td><td>{fmtR(b.receita)}</td></tr>)}
                  <tr className="total"><td>Total</td><td>{fmtL(prev.volume_previsto)}</td><td>{fmtNum(prev.vacas_lactacao_media_projetada, 1)}</td><td>{fmtR(prev.receita_estimada)}</td></tr>
                </tbody>
              </table>
            </div>
            <p className="ajuda">
              Método: <b>{prev.modelo === 'baseline_vaca_projetada' ? 'produção por vaca × vacas em lactação projetadas (método de referência)' : prev.modelo}</b>.
              Calculada a partir do último registro ({fmtData(prev.origem)}). A faixa usa o {prev.faixa_base}. O clima previsto é guardado com a previsão{prev.clima_usado ? ` (${prev.clima_usado} dias)` : ' (indisponível agora)'}, mas este método ainda não o utiliza.
            </p>
          </Cartao>
        </>
      )}

      <Cartao titulo="Previsões salvas">
        <div className="tabela-rolagem">
          <table>
            <thead><tr><th>Gerada em</th><th>Horizonte</th><th>Litros</th><th>Receita</th><th></th></tr></thead>
            <tbody>
              {(salvas.dados || []).map((p) => (
                <tr key={p.id_previsao}>
                  <td>{fmtData(p.data_geracao?.slice(0, 10))}</td><td>{p.horizonte_dias} dias (a partir de {fmtDiaMes(p.origem)})</td>
                  <td>{fmtL(p.volume_previsto)}</td><td>{fmtR(p.receita_estimada)}</td>
                  <td><button className="link perigo" onClick={async () => { await api.excluirPrevisao(p.id_previsao); salvas.recarregar() }}>excluir</button></td>
                </tr>
              ))}
              {salvas.dados?.length === 0 && <tr><td colSpan="5" className="vazio">Nenhuma previsão salva ainda. Salvar permite comparar depois com o que foi produzido.</td></tr>}
            </tbody>
          </table>
        </div>
      </Cartao>
    </>
  )
}

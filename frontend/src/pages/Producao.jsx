import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import BarChart from '../components/BarChart'
import { Aviso, Campo, Cartao, useCarregar } from '../components/ui'
import { fmtData, fmtDiaMes, fmtL, fmtNum, somaDias } from '../util'

const VAZIO = { data_inicio: '', data_fim: '', volume_leite: '', vacas_lactacao: '', recem_paridas: '', vacas_entrega: '',
  descartando: 0, motivo_descarte: '', casos_doenca: 0, alimentacao: '', chuva_observada: '' }
const MOTIVOS = ['', 'mastite', 'cria', 'mastite e cria', 'protocolo', 'outro']

export default function Producao() {
  const lista = useCarregar(() => api.producao('?limite=60'))
  const [f, setF] = useState(VAZIO)
  const [extra, setExtra] = useState({})        // composição do rebanho (vai junto no registro)
  const [clima, setClima] = useState({})
  const [idEdicao, setIdEdicao] = useState(null)
  const [erro, setErro] = useState(null)
  const [ok, setOk] = useState(null)
  const [salvando, setSalvando] = useState(false)
  const idxReq = useRef(0)

  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }))

  async function aplicarSugestao(ini, fim, { primeira = false } = {}) {
    const n = ++idxReq.current
    try {
      const s = await api.sugestao(ini, fim)
      if (n !== idxReq.current) return
      setF((x) => ({
        ...x,
        ...(primeira ? { data_inicio: s.proximo_inicio, data_fim: s.proximo_fim, alimentacao: s.alimentacao || '' } : {}),
        vacas_lactacao: s.vacas_lactacao, recem_paridas: s.recem_paridas, vacas_entrega: s.vacas_entrega,
        descartando: s.descartando, motivo_descarte: s.motivo_descarte || '', casos_doenca: s.casos_doenca,
      }))
      setExtra({ vacas_holandesas: s.vacas_holandesas, vacas_jersey: s.vacas_jersey, novilhas_primeira_cria: s.novilhas_primeira_cria })
      setClima({ t1: s.temp_dia1, t2: s.temp_dia2, mm: s.chuva_mm, ok: s.clima_disponivel })
    } catch (e) { setErro(e.message) }
  }

  useEffect(() => { aplicarSugestao(null, null, { primeira: true }) }, [])  // eslint-disable-line

  // trocar as datas de um NOVO registro recalcula os campos automáticos
  useEffect(() => {
    if (idEdicao || !f.data_inicio || !f.data_fim || f.data_fim < f.data_inicio) return
    const t = setTimeout(() => aplicarSugestao(f.data_inicio, f.data_fim), 400)
    return () => clearTimeout(t)
  }, [f.data_inicio, f.data_fim, idEdicao])  // eslint-disable-line

  const n = (v) => (v === '' || v == null ? null : Number(v))

  async function salvar(e) {
    e.preventDefault()
    setErro(null); setOk(null); setSalvando(true)
    const corpo = {
      data_inicio: f.data_inicio, data_fim: f.data_fim, volume_leite: n(f.volume_leite), vacas_lactacao: n(f.vacas_lactacao),
      vacas_entrega: n(f.vacas_entrega), recem_paridas: n(f.recem_paridas), alimentacao: f.alimentacao || null,
      descartando: n(f.descartando) || 0, motivo_descarte: f.descartando > 0 ? f.motivo_descarte || null : null,
      casos_doenca: n(f.casos_doenca) || 0,
      chuva_observada: f.chuva_observada === '' ? null : f.chuva_observada === 'sim',
      ...extra,
    }
    try {
      if (idEdicao) await api.atualizarProducao(idEdicao, corpo); else await api.criarProducao(corpo)
      setOk(idEdicao ? 'Registro atualizado.' : 'Registro adicionado.')
      setIdEdicao(null); setF({ ...VAZIO, alimentacao: f.alimentacao })
      lista.recarregar()
      await aplicarSugestao(null, null, { primeira: true })
    } catch (err) { setErro(err.message) }
    setSalvando(false)
  }

  function editar(p) {
    setIdEdicao(p.id_producao); setOk(null); setErro(null)
    setF({ data_inicio: p.data_inicio, data_fim: p.data_fim, volume_leite: p.volume_leite, vacas_lactacao: p.vacas_lactacao,
      recem_paridas: p.recem_paridas ?? '', vacas_entrega: p.vacas_entrega ?? '', descartando: p.descartando,
      motivo_descarte: p.motivo_descarte || '', casos_doenca: p.casos_doenca, alimentacao: p.alimentacao || '',
      chuva_observada: p.chuva_observada == null ? '' : p.chuva_observada ? 'sim' : 'nao' })
    setExtra({ vacas_holandesas: p.vacas_holandesas, vacas_jersey: p.vacas_jersey, novilhas_primeira_cria: p.novilhas_primeira_cria })
    setClima({ t1: p.temp_dia1, t2: p.temp_dia2, mm: p.chuva_mm, ok: p.temp_dia1 != null })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
  function cancelar() { setIdEdicao(null); setF(VAZIO); aplicarSugestao(null, null, { primeira: true }) }
  async function excluir(p) {
    if (!confirm(`Excluir o registro de ${fmtData(p.data_inicio)} a ${fmtData(p.data_fim)}?`)) return
    try { await api.excluirProducao(p.id_producao); lista.recarregar(); if (idEdicao === p.id_producao) cancelar() } catch (e) { setErro(e.message) }
  }

  // barras: litros por dia nos últimos 30 dias
  const barras = []
  ;[...(lista.dados || [])].reverse().forEach((p) => {
    const dias = (new Date(p.data_fim) - new Date(p.data_inicio)) / 864e5 + 1
    for (let i = 0; i < dias; i++) barras.push({ data: somaDias(p.data_inicio, i), valor: p.litros_por_dia })
  })

  const auto = <em className="auto">Automático</em>
  return (
    <>
      <div className="titulo"><h1>Produção de leite</h1></div>
      <form onSubmit={salvar}>
        <Cartao titulo={idEdicao ? 'Editar registro' : 'Novo registro'}>
          <Aviso>{erro}</Aviso><Aviso tipo="ok">{ok}</Aviso>
          <div className="grade g3">
            <Campo rotulo="Data de início"><input type="date" required value={f.data_inicio} onChange={set('data_inicio')} /></Campo>
            <Campo rotulo="Data final"><input type="date" required value={f.data_fim} min={f.data_inicio} onChange={set('data_fim')} /></Campo>
            <Campo rotulo="Litros de leite"><input type="number" required min="1" step="0.1" inputMode="decimal" autoFocus value={f.volume_leite} onChange={set('volume_leite')} /></Campo>
            <Campo rotulo="Vacas em lactação" auto><input type="number" required min="0" value={f.vacas_lactacao} onChange={set('vacas_lactacao')} /></Campo>
            <Campo rotulo="Recém-paridas" auto><input type="number" min="0" value={f.recem_paridas} onChange={set('recem_paridas')} /></Campo>
            <Campo rotulo="Entregando" auto><input type="number" min="0" value={f.vacas_entrega} onChange={set('vacas_entrega')} /></Campo>
            <Campo rotulo="Descartando" auto><input type="number" min="0" value={f.descartando} onChange={set('descartando')} /></Campo>
            <Campo rotulo="Motivo do descarte"><select disabled={!(Number(f.descartando) > 0)} value={f.motivo_descarte} onChange={set('motivo_descarte')}>{MOTIVOS.map((m) => <option key={m} value={m}>{m || 'Selecione uma opção…'}</option>)}</select></Campo>
            <Campo rotulo="Casos de doença" auto><input type="number" min="0" value={f.casos_doenca} onChange={set('casos_doenca')} /></Campo>
            <Campo rotulo="Temp. média dia 1 (°C)" auto><input readOnly value={clima.t1 ?? ''} placeholder="—" /></Campo>
            <Campo rotulo="Temp. média dia 2 (°C)" auto><input readOnly value={clima.t2 ?? ''} placeholder="—" /></Campo>
            <Campo rotulo="Chuva (mm)" auto><input readOnly value={clima.mm ?? ''} placeholder="—" /></Campo>
            <Campo rotulo="Choveu? (sua anotação)"><select value={f.chuva_observada} onChange={set('chuva_observada')}><option value="">Não informado</option><option value="nao">Não</option><option value="sim">Sim</option></select></Campo>
            <Campo rotulo="Alimentação / observações" className="larga"><input value={f.alimentacao} onChange={set('alimentacao')} placeholder="Ex.: silagem de milho + ração" /></Campo>
          </div>
          {clima.ok === false && <p className="ajuda">Clima indisponível no momento (sem internet?). Salve assim mesmo: dá para buscar depois pela API.</p>}
          <p className="ajuda">Os campos “Automático” são sugeridos pelo sistema a partir dos manejos e das datas; corrija se a realidade for diferente.</p>
          <div className="botoes">
            <button className="btn primario" disabled={salvando}>{salvando ? 'Salvando…' : idEdicao ? 'Salvar alterações' : 'Adicionar registro'}</button>
            {idEdicao && <button type="button" className="btn" onClick={cancelar}>Cancelar</button>}
            {idEdicao && <button type="button" className="btn" onClick={() => aplicarSugestao(f.data_inicio, f.data_fim)}>Recalcular automáticos</button>}
          </div>
        </Cartao>
      </form>

      {barras.length > 0 && <Cartao titulo="Litros por dia (últimos registros)"><BarChart bars={barras.slice(-40)} /></Cartao>}

      <Cartao titulo="Últimos registros">
        <Aviso>{lista.erro}</Aviso>
        <div className="tabela-rolagem">
          <table>
            <thead><tr><th>Período</th><th>Litros</th><th>L/dia</th><th>Lactação</th><th>Entregando</th><th>Descarte</th><th></th></tr></thead>
            <tbody>
              {(lista.dados || []).slice(0, 20).map((p) => (
                <tr key={p.id_producao} className={idEdicao === p.id_producao ? 'sel' : ''}>
                  <td>{fmtDiaMes(p.data_inicio)} a {fmtDiaMes(p.data_fim)}<small className="ano">/{p.data_fim.slice(2, 4)}</small></td>
                  <td>{fmtL(p.volume_leite)}</td><td>{fmtNum(p.litros_por_dia, 0)}</td>
                  <td>{p.vacas_lactacao}{p.origem_vacas === 'reconstituida' && <span title="Número reconstituído depois, não registrado na época">*</span>}</td>
                  <td>{p.vacas_entrega ?? '—'}</td>
                  <td>{p.descartando ? `${p.descartando} vaca(s) · ${p.motivo_descarte || ''}` : '—'}</td>
                  <td className="acoes-linha"><button className="link" onClick={() => editar(p)}>editar</button><button className="link perigo" onClick={() => excluir(p)}>excluir</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="ajuda">* número de vacas reconstituído a partir dos manejos. Mostrando os 20 mais recentes de {lista.dados?.length ?? 0} carregados.</p>
      </Cartao>
    </>
  )
}

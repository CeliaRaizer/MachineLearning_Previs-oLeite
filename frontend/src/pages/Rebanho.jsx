import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Aviso, Cartao, useCarregar } from '../components/ui'
import { emDias, fmtData } from '../util'

// minúsculas e sem acento, para a busca achar "Preta" digitando "preta" ou "PRÊTA"
const normaliza = (t) => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()

export default function Rebanho() {
  const animais = useCarregar(api.animais)
  const resumo = useCarregar(api.resumo)
  const pend = useCarregar(api.pendencias)
  const [filtro, setFiltro] = useState('todas')
  const [busca, setBusca] = useState('')

  const termo = normaliza(busca)
  const todos = animais.dados || []
  const lista = todos
    .filter((a) => (filtro === 'todas' ? true : filtro === 'lactacao' ? a.situacao?.em_lactacao : !a.situacao?.em_lactacao))
    .filter((a) => !termo || normaliza(a.numero_brinco).includes(termo) || normaliza(a.nome).includes(termo))
  const r = resumo.dados

  return (
    <>
      <div className="titulo"><h1>Rebanho</h1><Link className="btn primario" to="/animais/novo">Novo animal</Link></div>
      <Aviso>{animais.erro || resumo.erro}</Aviso>

      {r && (
        <div className="stats">
          <div><b>{r.em_lactacao}</b><span>em lactação</span></div>
          <div><b>{r.secas}</b><span>secas / sem lactação</span></div>
          <div><b>{r.gestantes}</b><span>gestantes (previsão)</span></div>
          <div><b>{r.partos_proximos_30_dias}</b><span>partos em 30 dias</span></div>
        </div>
      )}

      {pend.dados?.length > 0 && (
        <Cartao titulo={`Manejos para conferir (${pend.dados.length})`} className="destaque">
          <p className="ajuda">Pela previsão, esses manejos já deveriam ter acontecido e não estão registrados. Enquanto isso, o rebanho projetado pode ficar errado.</p>
          <ul className="lista">
            {pend.dados.map((p) => (
              <li key={p.numero_brinco + p.tipo}>
                <Link to={`/animais/${encodeURIComponent(p.numero_brinco)}`}>{p.nome || p.numero_brinco}</Link>
                <span>{p.tipo === 'parto' ? 'Parto' : 'Secagem'} previsto(a) para {fmtData(p.data_prevista)} ({emDias(p.data_prevista)})</span>
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      <Cartao titulo="Animais" acoes={
        <div className="chips">
          {[['todas', 'Todas'], ['lactacao', 'Em lactação'], ['secas', 'Secas']].map(([v, t]) =>
            <button key={v} className={filtro === v ? 'on' : ''} onClick={() => setFiltro(v)}>{t}</button>)}
        </div>}>
        <div className="busca">
          <input type="search" value={busca} onChange={(e) => setBusca(e.target.value)}
            placeholder="Buscar por brinco ou nome…" aria-label="Buscar animal por brinco ou nome" />
          {busca && <button type="button" className="link" onClick={() => setBusca('')}>limpar</button>}
          {(busca || filtro !== 'todas') && !animais.carregando && <span className="ajuda">{lista.length} de {todos.length} animais</span>}
        </div>
        {animais.carregando && <p className="ajuda">Carregando…</p>}
        <div className="tabela-rolagem">
          <table>
            <thead><tr><th>Brinco</th><th>Nome</th><th>Raça</th><th>Categoria</th><th>Situação</th><th>Parto previsto</th></tr></thead>
            <tbody>
              {lista.map((a) => (
                <tr key={a.numero_brinco}>
                  <td><Link to={`/animais/${encodeURIComponent(a.numero_brinco)}`}>{a.numero_brinco}</Link></td>
                  <td>{a.nome || '—'}</td><td>{a.raca}</td><td>{a.categoria}</td>
                  <td>{a.situacao?.em_lactacao ? <span className="tag verde">Lactação · {a.situacao.dias_em_lactacao} d</span> : <span className="tag">Seca</span>}</td>
                  <td>{a.situacao?.gestante ? fmtData(a.situacao.parto_previsto) : '—'}</td>
                </tr>
              ))}
              {!lista.length && !animais.carregando && <tr><td colSpan="6" className="vazio">{busca ? `Nenhum animal encontrado para “${busca}”.` : 'Nenhum animal nesta lista.'}</td></tr>}
            </tbody>
          </table>
        </div>
      </Cartao>
    </>
  )
}

import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { Aviso, Campo, Cartao, useCarregar } from '../components/ui'
import { CATEGORIAS, RACAS, TIPOS_MANEJO, emDias, fmtData, hojeISO } from '../util'

function Previsto({ rotulo, valor, extra }) {
  return <div className="previsto"><span>{rotulo}</span><b>{valor}</b>{extra && <small>{extra}</small>}</div>
}

export default function AnimalFicha() {
  const { brinco } = useParams()
  const nav = useNavigate()
  const animal = useCarregar(() => api.animal(brinco), [brinco])
  const manejos = useCarregar(() => api.manejos(brinco), [brinco])
  const [erro, setErro] = useState(null)
  const [editando, setEditando] = useState(false)
  const [ed, setEd] = useState({})
  const vazio = { id: null, tipo_manejo: 'Inseminação', data_manejo: hojeISO(), observacao: '' }
  const [m, setM] = useState(null) // manejo em edição/criação

  const a = animal.dados
  const s = a?.situacao

  async function tentar(fn) {
    setErro(null)
    try { await fn() } catch (e) { setErro(e.message) }
  }
  const salvarAnimal = () => tentar(async () => {
    await api.atualizarAnimal(brinco, { ...ed, numero_lactacoes: Number(ed.numero_lactacoes) || 0, nome: ed.nome || null, data_nascimento: ed.data_nascimento || null })
    setEditando(false); animal.recarregar()
  })
  const salvarManejo = (e) => { e.preventDefault(); tentar(async () => {
    const corpo = { tipo_manejo: m.tipo_manejo, data_manejo: m.data_manejo, observacao: m.observacao || null }
    if (m.id) await api.atualizarManejo(m.id, corpo); else await api.criarManejo(brinco, corpo)
    setM(null); manejos.recarregar(); animal.recarregar()
  }) }
  const excluirManejo = (x) => confirm(`Excluir ${x.tipo_manejo} de ${fmtData(x.data_manejo)}?`) &&
    tentar(async () => { await api.excluirManejo(x.id_manejo); manejos.recarregar(); animal.recarregar() })
  const excluirAnimal = () => confirm(`Excluir ${a.nome || a.numero_brinco} e todos os seus manejos? Isso não pode ser desfeito.`) &&
    tentar(async () => { await api.excluirAnimal(brinco); nav('/rebanho') })
  const novaFoto = (e) => e.target.files[0] && tentar(async () => { await api.enviarFoto(brinco, e.target.files[0]); animal.recarregar() })

  if (animal.erro) return <><Aviso>{animal.erro}</Aviso><Link to="/rebanho">Voltar</Link></>
  if (!a) return <p className="ajuda">Carregando…</p>

  return (
    <>
      <div className="titulo"><h1>{a.nome || a.numero_brinco}</h1><Link className="btn" to="/rebanho">← Rebanho</Link></div>
      <Aviso>{erro}</Aviso>

      <Cartao titulo="Informações" acoes={!editando
        ? <button className="btn" onClick={() => { setEd({ ...a, nome: a.nome || '', data_nascimento: a.data_nascimento || '', observacao: a.observacao || '' }); setEditando(true) }}>Editar animal</button>
        : <><button className="btn primario" onClick={salvarAnimal}>Salvar</button><button className="btn" onClick={() => setEditando(false)}>Cancelar</button></>}>
        <div className="form-animal">
          <label className="foto-box">
            {a.foto ? <img src={a.foto} alt={`Foto de ${a.nome || a.numero_brinco}`} /> : <span>Adicionar foto</span>}
            <input type="file" accept="image/*" hidden onChange={novaFoto} />
          </label>
          {!editando ? (
            <div className="grade leitura">
              <div><span>Nome</span><b>{a.nome || '—'}</b></div><div><span>Brinco</span><b>{a.numero_brinco}</b></div>
              <div><span>Raça</span><b>{a.raca}</b></div><div><span>Categoria</span><b>{a.categoria}</b></div>
              <div><span>Nº de lactações</span><b>{a.numero_lactacoes}</b></div><div><span>Nascimento</span><b>{fmtData(a.data_nascimento)}</b></div>
              {a.observacao && <div className="larga"><span>Observação</span><b>{a.observacao}</b></div>}
            </div>
          ) : (
            <div className="grade">
              <Campo rotulo="Nome"><input value={ed.nome} onChange={(e) => setEd({ ...ed, nome: e.target.value })} /></Campo>
              <Campo rotulo="Raça"><select value={ed.raca} onChange={(e) => setEd({ ...ed, raca: e.target.value })}>{[...new Set([...RACAS, ed.raca])].map((r) => <option key={r}>{r}</option>)}</select></Campo>
              <Campo rotulo="Categoria"><select value={ed.categoria} onChange={(e) => setEd({ ...ed, categoria: e.target.value })}>{[...new Set([...CATEGORIAS, ed.categoria])].map((r) => <option key={r}>{r}</option>)}</select></Campo>
              <Campo rotulo="Nº de lactações"><input type="number" min="0" value={ed.numero_lactacoes} onChange={(e) => setEd({ ...ed, numero_lactacoes: e.target.value })} /></Campo>
              <Campo rotulo="Nascimento"><input type="date" value={ed.data_nascimento} onChange={(e) => setEd({ ...ed, data_nascimento: e.target.value })} /></Campo>
              <Campo rotulo="Observação" className="larga"><input value={ed.observacao} onChange={(e) => setEd({ ...ed, observacao: e.target.value })} /></Campo>
              <Campo rotulo="Ativo no rebanho"><select value={ed.ativo ? 's' : 'n'} onChange={(e) => setEd({ ...ed, ativo: e.target.value === 's' })}><option value="s">Sim</option><option value="n">Não (vendida/descartada)</option></select></Campo>
            </div>
          )}
        </div>
      </Cartao>

      <Cartao titulo="Previsões (calculadas pelos manejos)">
        <div className="previstos">
          <Previsto rotulo="Dias de gestação" valor={s.gestante ? `${s.dias_gestacao} dias` : 'Não gestante'} />
          <Previsto rotulo="Parto previsto" valor={s.gestante ? fmtData(s.parto_previsto) : '—'} extra={s.gestante && emDias(s.parto_previsto)} />
          <Previsto rotulo="Dias em lactação" valor={s.em_lactacao ? `${s.dias_em_lactacao} dias` : 'Seca / sem lactação'} />
          <Previsto rotulo="Secagem prevista" valor={s.gestante ? fmtData(s.secagem_prevista) : '—'} extra={s.gestante && (s.em_lactacao || s.secagem_prevista > hojeISO()) && emDias(s.secagem_prevista)} />
        </div>
        {s.parto_vencido && <Aviso tipo="atencao">O parto previsto ({fmtData(s.parto_previsto)}) já passou e não há parto registrado. Registre o parto ou corrija a inseminação.</Aviso>}
        {s.gestante && <p className="ajuda">Previsões a partir da inseminação de {fmtData(s.inseminacao)} (gestação de 282 dias, secagem 60 dias antes do parto). Há uma margem de incerteza de alguns dias.</p>}
      </Cartao>

      <Cartao titulo="Reprodutivo" acoes={<button className="btn primario" onClick={() => setM({ ...vazio })}>Adicionar novo</button>}>
        {m && (
          <form className="form-manejo" onSubmit={salvarManejo}>
            <Campo rotulo="Tipo de manejo"><select value={m.tipo_manejo} onChange={(e) => setM({ ...m, tipo_manejo: e.target.value })}>{TIPOS_MANEJO.map((t) => <option key={t}>{t}</option>)}</select></Campo>
            <Campo rotulo="Data"><input type="date" required value={m.data_manejo} onChange={(e) => setM({ ...m, data_manejo: e.target.value })} /></Campo>
            <Campo rotulo="Observação"><input value={m.observacao || ''} onChange={(e) => setM({ ...m, observacao: e.target.value })} placeholder="Ex.: prenha, vazia" /></Campo>
            <div className="botoes"><button className="btn primario">Salvar</button><button type="button" className="btn" onClick={() => setM(null)}>Cancelar</button></div>
          </form>
        )}
        <div className="tabela-rolagem">
          <table>
            <thead><tr><th>Data</th><th>Tipo de manejo</th><th>Observação</th><th></th></tr></thead>
            <tbody>
              {(manejos.dados || []).map((x) => (
                <tr key={x.id_manejo}>
                  <td>{fmtData(x.data_manejo)}</td><td>{x.tipo_manejo}</td><td>{x.observacao || '—'}</td>
                  <td className="acoes-linha">
                    <button className="link" onClick={() => setM({ id: x.id_manejo, tipo_manejo: x.tipo_manejo, data_manejo: x.data_manejo, observacao: x.observacao })}>editar</button>
                    <button className="link perigo" onClick={() => excluirManejo(x)}>excluir</button>
                  </td>
                </tr>
              ))}
              {manejos.dados?.length === 0 && <tr><td colSpan="4" className="vazio">Nenhum manejo registrado.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="ajuda">Total: {manejos.dados?.length ?? 0} manejos</p>
      </Cartao>
      <p><button className="link perigo" onClick={excluirAnimal}>Excluir este animal</button></p>
    </>
  )
}

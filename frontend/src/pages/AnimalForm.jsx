import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Aviso, Campo, Cartao } from '../components/ui'
import { CATEGORIAS, RACAS } from '../util'

export default function AnimalForm() {
  const nav = useNavigate()
  const [f, setF] = useState({ numero_brinco: '', nome: '', raca: '', categoria: '', numero_lactacoes: 0, data_nascimento: '' })
  const [foto, setFoto] = useState(null)
  const [erro, setErro] = useState(null)
  const [salvando, setSalvando] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  async function salvar(e) {
    e.preventDefault()
    setErro(null); setSalvando(true)
    try {
      const a = await api.criarAnimal({ ...f, numero_lactacoes: Number(f.numero_lactacoes) || 0,
        nome: f.nome || null, data_nascimento: f.data_nascimento || null })
      if (foto) await api.enviarFoto(a.numero_brinco, foto)
      nav(`/animais/${encodeURIComponent(a.numero_brinco)}`)
    } catch (err) { setErro(err.message); setSalvando(false) }
  }

  return (
    <>
      <div className="titulo"><h1>Novo animal</h1></div>
      <form onSubmit={salvar}>
        <Cartao titulo="Cadastro de animal">
          <Aviso>{erro}</Aviso>
          <div className="form-animal">
            <label className="foto-box">
              {foto ? <img src={URL.createObjectURL(foto)} alt="Pré-visualização" /> : <span>Adicionar foto<br />ou arraste aqui</span>}
              <input type="file" accept="image/*" hidden onChange={(e) => setFoto(e.target.files[0] || null)} />
            </label>
            <div className="grade">
              <Campo rotulo="Nome"><input value={f.nome} onChange={set('nome')} /></Campo>
              <Campo rotulo="Brinco"><input required value={f.numero_brinco} onChange={set('numero_brinco')} /></Campo>
              <Campo rotulo="Raça"><select required value={f.raca} onChange={set('raca')}><option value="">Selecione uma opção…</option>{RACAS.map((r) => <option key={r}>{r}</option>)}</select></Campo>
              <Campo rotulo="Categoria"><select required value={f.categoria} onChange={set('categoria')}><option value="">Selecione uma opção…</option>{CATEGORIAS.map((r) => <option key={r}>{r}</option>)}</select></Campo>
              <Campo rotulo="Nº de lactações"><input type="number" min="0" max="30" value={f.numero_lactacoes} onChange={set('numero_lactacoes')} /></Campo>
              <Campo rotulo="Nascimento"><input type="date" value={f.data_nascimento} onChange={set('data_nascimento')} /></Campo>
            </div>
          </div>
          <div className="botoes">
            <button className="btn primario" disabled={salvando}>{salvando ? 'Salvando…' : 'Cadastrar'}</button>
            <Link className="btn" to="/rebanho">Cancelar</Link>
          </div>
        </Cartao>
        <Cartao titulo="Reprodutivo"><p className="vazio">Salve o animal para começar a registrar inseminações, partos e outros manejos.</p></Cartao>
      </form>
    </>
  )
}

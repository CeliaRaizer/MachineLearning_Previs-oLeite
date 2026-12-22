import { useEffect, useState } from 'react'

export function Campo({ rotulo, auto, children, className = '' }) {
  return (
    <label className={'campo ' + className}>
      <span className="rotulo">{rotulo}{auto && <em className="auto">Automático</em>}</span>
      {children}
    </label>
  )
}

export function Cartao({ titulo, acoes, children, className = '' }) {
  return (
    <section className={'cartao ' + className}>
      {(titulo || acoes) && <header><h2>{titulo}</h2><div className="acoes">{acoes}</div></header>}
      {children}
    </section>
  )
}

export function Aviso({ tipo = 'erro', children }) {
  if (!children) return null
  return <div className={'aviso ' + tipo} role={tipo === 'erro' ? 'alert' : 'status'}>{children}</div>
}

// Carrega dados e guarda erro/carregando; `recarregar()` refaz a busca.
export function useCarregar(fn, deps = []) {
  const [estado, setEstado] = useState({ dados: null, erro: null, carregando: true })
  const [n, setN] = useState(0)
  useEffect(() => {
    let ativo = true
    setEstado((e) => ({ ...e, carregando: true }))
    fn().then((dados) => ativo && setEstado({ dados, erro: null, carregando: false }))
      .catch((erro) => ativo && setEstado({ dados: null, erro: erro.message, carregando: false }))
    return () => { ativo = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n])
  return { ...estado, recarregar: () => setN((x) => x + 1) }
}

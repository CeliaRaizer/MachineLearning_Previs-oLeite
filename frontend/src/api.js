// Cliente fino da API. Erros viram Error(mensagem em português) para exibir na tela.
async function req(path, opts = {}) {
  const headers = opts.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }
  const r = await fetch('/api' + path, { headers, ...opts })
  if (!r.ok) {
    let msg = r.statusText
    try {
      const j = await r.json()
      msg = typeof j.detail === 'string' ? j.detail : (j.detail || []).map((d) => d.msg).join('; ') || msg
    } catch { /* corpo não era JSON */ }
    throw new Error(msg)
  }
  return r.status === 204 ? null : r.json()
}
const json = (method, body) => ({ method, body: JSON.stringify(body) })
const enc = encodeURIComponent

export const api = {
  animais: () => req('/animais'),
  animal: (b) => req(`/animais/${enc(b)}`),
  criarAnimal: (d) => req('/animais', json('POST', d)),
  atualizarAnimal: (b, d) => req(`/animais/${enc(b)}`, json('PUT', d)),
  excluirAnimal: (b) => req(`/animais/${enc(b)}`, { method: 'DELETE' }),
  enviarFoto: (b, arquivo) => { const f = new FormData(); f.append('arquivo', arquivo); return req(`/animais/${enc(b)}/foto`, { method: 'POST', body: f }) },
  manejos: (b) => req(`/animais/${enc(b)}/manejos`),
  criarManejo: (b, d) => req(`/animais/${enc(b)}/manejos`, json('POST', d)),
  atualizarManejo: (id, d) => req(`/manejos/${id}`, json('PUT', d)),
  excluirManejo: (id) => req(`/manejos/${id}`, { method: 'DELETE' }),
  resumo: () => req('/rebanho/resumo'),
  pendencias: () => req('/rebanho/pendencias'),
  producao: (q = '') => req('/producao' + q),
  sugestao: (ini, fim) => req('/producao/sugestao' + (ini ? `?data_inicio=${ini}&data_fim=${fim || ini}` : '')),
  criarProducao: (d) => req('/producao', json('POST', d)),
  atualizarProducao: (id, d) => req(`/producao/${id}`, json('PUT', d)),
  excluirProducao: (id) => req(`/producao/${id}`, { method: 'DELETE' }),
  simular: (d) => req('/previsoes/simular', json('POST', d)),
  salvarPrevisao: (d) => req('/previsoes', json('POST', d)),
  previsoes: () => req('/previsoes'),
  excluirPrevisao: (id) => req(`/previsoes/${id}`, { method: 'DELETE' }),
}

export const fmtData = (iso) => (iso ? iso.split('-').reverse().join('/') : '—')
export const fmtDiaMes = (iso) => (iso ? iso.slice(8, 10) + '/' + iso.slice(5, 7) : '')
export const fmtNum = (v, d = 0) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }))
export const fmtL = (v) => (v == null ? '—' : fmtNum(v, 0) + ' L')
export const fmtR = (v) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }))
export const hojeISO = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'America/Sao_Paulo' })
export const somaDias = (iso, n) => { const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toLocaleDateString('sv-SE') }
export const diasAte = (iso) => Math.round((new Date(iso + 'T12:00:00') - new Date(hojeISO() + 'T12:00:00')) / 864e5)
export const emDias = (iso) => { const n = diasAte(iso); return n === 0 ? 'hoje' : n > 0 ? `em ${n} dias` : `há ${-n} dias` }
export const RACAS = ['Holandês', 'Jersey', 'Outra']
export const CATEGORIAS = ['Vaca', 'Novilha 1ª cria', 'Novilha', 'Bezerra']
export const TIPOS_MANEJO = ['Inseminação', 'Monta natural', 'Cio', 'Diagnóstico de prenhez', 'Parto', 'Aborto', 'Secagem', 'Indução de lactação']

import { fmtDiaMes } from '../util'

// Gráfico de barras simples em SVG. bars: [{ data: 'YYYY-MM-DD', valor, previsto?: bool }]
export default function BarChart({ bars, height = 190 }) {
  if (!bars.length) return null
  const W = 720, padL = 38, padB = 22, padT = 8
  const max = Math.max(...bars.map((b) => b.valor)) * 1.15 || 1
  const passo = (W - padL) / bars.length
  const h = height - padB - padT
  const marcas = [0, max / 2, max].map((v) => Math.round(v / 10) * 10)
  const cadaN = Math.ceil(bars.length / 12)
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="chart" role="img" aria-label="Produção diária realizada e prevista">
      {marcas.map((v) => {
        const y = padT + h - (v / max) * h
        return (
          <g key={v}>
            <line x1={padL} x2={W} y1={y} y2={y} className="grid" />
            <text x={padL - 6} y={y + 4} textAnchor="end" className="tick">{v} L</text>
          </g>
        )
      })}
      {bars.map((b, i) => {
        const bh = (b.valor / max) * h
        const x = padL + i * passo + passo * 0.12
        return (
          <g key={b.data}>
            <title>{`${fmtDiaMes(b.data)}: ${Math.round(b.valor)} L${b.previsto ? ' (previsto)' : ''}`}</title>
            <rect x={x} y={padT + h - bh} width={passo * 0.76} height={bh} rx="2" className={b.previsto ? 'bar prev' : 'bar real'} />
            {i % cadaN === 0 && <text x={x + passo * 0.38} y={height - 6} textAnchor="middle" className="tick">{fmtDiaMes(b.data)}</text>}
          </g>
        )
      })}
    </svg>
  )
}

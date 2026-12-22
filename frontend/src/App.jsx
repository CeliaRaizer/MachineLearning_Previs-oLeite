import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import Rebanho from './pages/Rebanho'
import AnimalForm from './pages/AnimalForm'
import AnimalFicha from './pages/AnimalFicha'
import Producao from './pages/Producao'
import Previsao from './pages/Previsao'

export default function App() {
  return (
    <>
      <header className="topo">
        <div className="topo-in">
          <strong className="marca">Leite</strong>
          <nav>
            <NavLink to="/rebanho">Rebanho</NavLink>
            <NavLink to="/producao">Produção</NavLink>
            <NavLink to="/previsao">Previsão</NavLink>
          </nav>
        </div>
      </header>
      <main className="pagina">
        <Routes>
          <Route path="/" element={<Navigate to="/rebanho" replace />} />
          <Route path="/rebanho" element={<Rebanho />} />
          <Route path="/animais/novo" element={<AnimalForm />} />
          <Route path="/animais/:brinco" element={<AnimalFicha />} />
          <Route path="/producao" element={<Producao />} />
          <Route path="/previsao" element={<Previsao />} />
          <Route path="*" element={<p>Página não encontrada.</p>} />
        </Routes>
      </main>
    </>
  )
}

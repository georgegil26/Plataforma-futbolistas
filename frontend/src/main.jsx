import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { guardarToken, token } from './api'
import Entrar from './paginas/Entrar'
import Jugadores from './paginas/Jugadores'
import Jugador from './paginas/Jugador'
import Evaluacion from './paginas/Evaluacion'
import Diagnostico from './paginas/Diagnostico'
import Plan from './paginas/Plan'
import Ajustes from './paginas/Ajustes'
import './estilos.css'

function Protegida({ children }) {
  const navegar = useNavigate()
  if (!token()) return <Navigate to="/entrar" />
  return (
    <>
      <nav className="barra">
        <span className="marca">⚽ Desarrollo de futbolistas</span>
        <Link to="/">Jugadores</Link>
        <Link to="/ajustes">Ajustes</Link>
        <span className="espacio" />
        <button className="secundario" onClick={() => { guardarToken(null); navegar('/entrar') }}>Salir</button>
      </nav>
      <main className="contenido">{children}</main>
    </>
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/entrar" element={<Entrar />} />
        <Route path="/" element={<Protegida><Jugadores /></Protegida>} />
        <Route path="/jugadores/:id/*" element={<Protegida><Jugador /></Protegida>} />
        <Route path="/evaluaciones/:id" element={<Protegida><Evaluacion /></Protegida>} />
        <Route path="/diagnosticos/:id" element={<Protegida><Diagnostico /></Protegida>} />
        <Route path="/planes/:id" element={<Protegida><Plan /></Protegida>} />
        <Route path="/ajustes" element={<Protegida><Ajustes /></Protegida>} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)

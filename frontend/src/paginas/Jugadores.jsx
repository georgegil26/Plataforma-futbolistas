import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Error, useAccion, useCarga } from '../comun'

export const POSICIONES = ['portero', 'defensa central', 'lateral', 'mediocentro', 'mediapunta', 'extremo', 'delantero']

const VACIO = {
  codigo: '', nombre: '', fecha_nacimiento: '', pierna_dominante: 'der', posicion_principal: 'delantero',
  posiciones_secundarias: '', club: '', categoria: '', anios_experiencia: '', sesiones_semana: 3, objetivos: '',
  estatura_cm: '', peso_kg: '', foto_url: '',
}

export function FormJugador({ inicial = VACIO, alGuardar, texto = 'Guardar' }) {
  const [f, setF] = useState({ ...inicial, posiciones_secundarias: (inicial.posiciones_secundarias || []).join?.(', ') ?? inicial.posiciones_secundarias })
  const { ocupado, error, ejecutar } = useAccion()
  const c = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const enviar = (e) => {
    e.preventDefault()
    const n = (v) => (v === '' || v === null ? null : Number(v))
    ejecutar(() => alGuardar({
      ...f,
      posiciones_secundarias: f.posiciones_secundarias ? f.posiciones_secundarias.split(',').map((s) => s.trim()).filter(Boolean) : [],
      anios_experiencia: n(f.anios_experiencia), sesiones_semana: n(f.sesiones_semana),
      estatura_cm: n(f.estatura_cm), peso_kg: n(f.peso_kg),
      club: f.club || null, categoria: f.categoria || null, objetivos: f.objetivos || null, foto_url: f.foto_url || null,
    }))
  }
  return (
    <form onSubmit={enviar}>
      <div className="rejilla">
        <label>Nombre<input required value={f.nombre} onChange={c('nombre')} /></label>
        <label>Código (el jugador_id de los CSV)<input required value={f.codigo} onChange={c('codigo')} /></label>
        <label>Fecha de nacimiento<input type="date" required value={f.fecha_nacimiento} onChange={c('fecha_nacimiento')} /></label>
        <label>Pierna dominante
          <select value={f.pierna_dominante || ''} onChange={c('pierna_dominante')}>
            <option value="der">Derecha</option><option value="izq">Izquierda</option><option value="ambas">Ambas</option>
          </select>
        </label>
        <label>Posición principal
          <select value={f.posicion_principal} onChange={c('posicion_principal')}>
            {POSICIONES.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
        <label>Posiciones secundarias (separadas por coma)<input value={f.posiciones_secundarias} onChange={c('posiciones_secundarias')} /></label>
        <label>Club<input value={f.club || ''} onChange={c('club')} /></label>
        <label>Categoría<input value={f.categoria || ''} onChange={c('categoria')} placeholder="Sub-16" /></label>
        <label>Años de experiencia<input type="number" min="0" value={f.anios_experiencia ?? ''} onChange={c('anios_experiencia')} /></label>
        <label>Sesiones por semana<input type="number" min="1" max="7" value={f.sesiones_semana ?? ''} onChange={c('sesiones_semana')} /></label>
        {'estatura_cm' in inicial && <>
          <label>Estatura (cm)<input type="number" step="0.1" value={f.estatura_cm} onChange={c('estatura_cm')} /></label>
          <label>Peso (kg)<input type="number" step="0.1" value={f.peso_kg} onChange={c('peso_kg')} /></label>
        </>}
        <label>URL de foto<input value={f.foto_url || ''} onChange={c('foto_url')} /></label>
      </div>
      <label style={{ marginTop: '.75rem' }}>Objetivos del jugador<textarea value={f.objetivos || ''} onChange={c('objetivos')} /></label>
      <Error msg={error} />
      <button disabled={ocupado} style={{ marginTop: '.75rem' }}>{texto}</button>
    </form>
  )
}

export default function Jugadores() {
  const { datos, error } = useCarga(() => api('/api/jugadores'), [])
  const [nuevo, setNuevo] = useState(false)
  const navegar = useNavigate()
  const demo = useAccion()

  return (
    <>
      <div className="fila" style={{ justifyContent: 'space-between' }}>
        <h1>Jugadores</h1>
        <div className="fila">
          <button className="secundario" disabled={demo.ocupado}
            onClick={() => demo.ejecutar(async () => { const r = await api('/api/demo', { metodo: 'POST' }); navegar(`/jugadores/${r.jugador_id}`) })}>
            Cargar jugador de ejemplo
          </button>
          <button onClick={() => setNuevo(!nuevo)}>{nuevo ? 'Cancelar' : 'Nuevo jugador'}</button>
        </div>
      </div>
      <Error msg={error || demo.error} />
      {nuevo && (
        <div className="tarjeta">
          <h2 style={{ marginTop: 0 }}>Nuevo jugador</h2>
          <FormJugador texto="Crear jugador" alGuardar={async (d) => {
            const j = await api('/api/jugadores', { metodo: 'POST', cuerpo: d })
            navegar(`/jugadores/${j.id}`)
          }} />
        </div>
      )}
      <div className="tarjeta">
        {datos && datos.length === 0 && <p>Aún no hay jugadores. Crea uno o carga el jugador de ejemplo para recorrer el flujo.</p>}
        {datos && datos.length > 0 && (
          <table>
            <thead><tr><th>Jugador</th><th>Posición</th><th>Categoría</th><th>Última evaluación</th><th>Plan</th></tr></thead>
            <tbody>
              {datos.map((j) => (
                <tr key={j.id}>
                  <td><Link to={`/jugadores/${j.id}`}>{j.nombre}</Link> {j.es_demo && <span className="chip demo">EJEMPLO</span>}<div className="suave">{j.codigo}</div></td>
                  <td>{j.posicion_principal}</td>
                  <td>{j.categoria || '—'}</td>
                  <td>{j.ultima_evaluacion || '—'}</td>
                  <td>{j.estado_plan || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}

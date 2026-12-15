import { useState } from 'react'
import { Link, NavLink, Route, Routes, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { Error, useAccion, useCarga } from '../comun'
import { FormJugador } from './Jugadores'
import Progreso from './Progreso'

const TIPOS_EV = { inicial: 'Inicial', intermedia: 'Intermedia', final: 'Final', libre: 'Libre' }

function NuevaEvaluacion({ jugador, planes }) {
  const [f, setF] = useState({ tipo: jugador.evaluaciones.length ? 'intermedia' : 'inicial', fecha: new Date().toISOString().slice(0, 10), superficie: 'artificial', condiciones: '', plan_id: planes[0]?.id || '', semana_plan: '' })
  const { ocupado, error, ejecutar } = useAccion()
  const navegar = useNavigate()
  const c = (k) => (e) => setF({ ...f, [k]: e.target.value })
  return (
    <form className="tarjeta" onSubmit={(e) => {
      e.preventDefault()
      ejecutar(async () => {
        const ev = await api(`/api/jugadores/${jugador.id}/evaluaciones`, {
          metodo: 'POST',
          cuerpo: { ...f, plan_id: f.plan_id || null, semana_plan: f.semana_plan === '' ? null : Number(f.semana_plan), condiciones: f.condiciones || null },
        })
        navegar(`/evaluaciones/${ev.id}`)
      })
    }}>
      <h3 style={{ marginTop: 0 }}>Nueva evaluación</h3>
      <div className="fila">
        <label>Tipo<select value={f.tipo} onChange={c('tipo')}>{Object.entries(TIPOS_EV).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Fecha<input type="date" value={f.fecha} onChange={c('fecha')} required /></label>
        <label>Superficie<select value={f.superficie} onChange={c('superficie')}>
          <option value="natural">Césped natural</option><option value="artificial">Césped artificial</option>
          <option value="pista">Pista</option><option value="interior">Interior</option>
        </select></label>
        {planes.length > 0 && <>
          <label>Plan<select value={f.plan_id} onChange={c('plan_id')}><option value="">—</option>{planes.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></label>
          <label>Semana del plan<input type="number" min="0" max="8" value={f.semana_plan} onChange={c('semana_plan')} style={{ width: 90 }} /></label>
        </>}
        <label style={{ flex: 1 }}>Condiciones (viento, temperatura, calzado…)<input value={f.condiciones} onChange={c('condiciones')} /></label>
        <button disabled={ocupado}>Crear</button>
      </div>
      <Error msg={error} />
    </form>
  )
}

function Ficha({ j, recargar }) {
  const [editar, setEditar] = useState(false)
  const ultima = j.antropometria.at(-1)
  return (
    <div className="tarjeta">
      {!editar ? (
        <>
          <div className="rejilla">
            <div><div className="suave">Código</div>{j.codigo}</div>
            <div><div className="suave">Nacimiento</div>{j.fecha_nacimiento}</div>
            <div><div className="suave">Pierna dominante</div>{j.pierna_dominante || '—'}</div>
            <div><div className="suave">Posición</div>{j.posicion_principal}{j.posiciones_secundarias?.length ? ` (también ${j.posiciones_secundarias.join(', ')})` : ''}</div>
            <div><div className="suave">Club · categoría</div>{j.club || '—'} · {j.categoria || '—'}</div>
            <div><div className="suave">Experiencia</div>{j.anios_experiencia ?? '—'} años · {j.sesiones_semana ?? '—'} sesiones/semana</div>
            <div><div className="suave">Estatura · peso</div>{ultima ? `${ultima.estatura_cm ?? '—'} cm · ${ultima.peso_kg ?? '—'} kg (${ultima.fecha})` : '—'}</div>
          </div>
          {j.objetivos && <p><span className="suave">Objetivos: </span>{j.objetivos}</p>}
          <button className="secundario" onClick={() => setEditar(true)}>Editar ficha</button>
        </>
      ) : (
        <FormJugador inicial={j} texto="Guardar cambios" alGuardar={async (d) => {
          await api(`/api/jugadores/${j.id}`, { metodo: 'PUT', cuerpo: d })
          setEditar(false)
          recargar()
        }} />
      )}
    </div>
  )
}

export default function Jugador() {
  const { id } = useParams()
  const { datos: j, error, recargar } = useCarga(() => api(`/api/jugadores/${id}`), [id])
  if (error) return <Error msg={error} />
  if (!j) return <p>Cargando…</p>
  return (
    <>
      <Link to="/">← Jugadores</Link>
      <h1>{j.nombre} {j.es_demo && <span className="chip demo">EJEMPLO · datos ficticios</span>}</h1>
      <div className="suave">{j.posicion_principal} · {j.categoria || 'sin categoría'}</div>
      <nav className="pestanas">
        <NavLink end to={`/jugadores/${id}`} className={({ isActive }) => (isActive ? 'activa' : '')}>Resumen</NavLink>
        <NavLink to={`/jugadores/${id}/progreso`} className={({ isActive }) => (isActive ? 'activa' : '')}>Progreso y comparación</NavLink>
        <NavLink to={`/jugadores/${id}/ficha`} className={({ isActive }) => (isActive ? 'activa' : '')}>Ficha</NavLink>
      </nav>
      <Routes>
        <Route index element={<Resumen j={j} />} />
        <Route path="progreso" element={<Progreso jugador={j} />} />
        <Route path="ficha" element={<Ficha j={j} recargar={recargar} />} />
      </Routes>
    </>
  )
}

function Resumen({ j }) {
  return (
    <>
      <div className="tarjeta">
        <h2 style={{ marginTop: 0 }}>Cómo funciona</h2>
        <ol className="suave" style={{ margin: 0 }}>
          <li>Crea la <b>evaluación inicial</b> e introduce resultados (a mano o importando el CSV de los sensores).</li>
          <li>Genera el <b>diagnóstico</b>: reglas claras + explicación de la IA. Tú confirmas, modificas o rechazas cada punto.</li>
          <li>Crea el <b>plan de 8 semanas</b> con objetivos medibles y registra cada sesión.</li>
          <li>Haz las evaluaciones de control (S2, S4, S6) y la <b>final</b> (S8) y compara.</li>
        </ol>
      </div>
      <h2>Evaluaciones</h2>
      <div className="tarjeta">
        {j.evaluaciones.length === 0 ? <p>Sin evaluaciones todavía.</p> : (
          <table>
            <thead><tr><th>Fecha</th><th>Tipo</th><th>Semana</th><th>Superficie</th><th className="num">Resultados</th><th /></tr></thead>
            <tbody>{j.evaluaciones.map((e) => (
              <tr key={e.id}>
                <td>{e.fecha}</td><td>{TIPOS_EV[e.tipo]}</td><td>{e.semana_plan ?? '—'}</td><td>{e.superficie || '—'}</td>
                <td className="num">{e.n_resultados}</td><td><Link to={`/evaluaciones/${e.id}`}>Abrir</Link></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </div>
      <NuevaEvaluacion jugador={j} planes={j.planes} />
      <h2>Diagnósticos</h2>
      <div className="tarjeta">
        {j.diagnosticos.length === 0 ? <p className="suave">Se generan desde una evaluación.</p> : (
          <table><tbody>{j.diagnosticos.map((d) => (
            <tr key={d.id}><td>{d.creado_en.slice(0, 10)}</td><td>{d.estado}</td><td><Link to={`/diagnosticos/${d.id}`}>Abrir</Link></td></tr>
          ))}</tbody></table>
        )}
      </div>
      <h2>Planes</h2>
      <div className="tarjeta">
        {j.planes.length === 0 ? <p className="suave">Se crean desde un diagnóstico confirmado.</p> : (
          <table><tbody>{j.planes.map((p) => (
            <tr key={p.id}><td>{p.nombre}</td><td>desde {p.fecha_inicio}</td><td>{p.estado}</td><td><Link to={`/planes/${p.id}`}>Abrir</Link></td></tr>
          ))}</tbody></table>
        )}
      </div>
    </>
  )
}

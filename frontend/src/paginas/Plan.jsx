import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Error, num, useAccion, useCarga } from '../comun'

const BLOQUE = { calentamiento: 'Calentamiento', principal: 'Principal', complementario: 'Complementario', vuelta_calma: 'Vuelta a la calma' }

function Sesion({ s, alGuardar }) {
  const [abierta, setAbierta] = useState(false)
  const [f, setF] = useState({ estado: s.estado === 'pendiente' ? 'realizada' : s.estado, rpe: s.rpe ?? '', duracion_min: s.duracion_min ?? '', notas: s.notas || '' })
  const [ejs, setEjs] = useState(s.ejercicios.map((e) => ({ id: e.id, estado: e.estado === 'pendiente' ? 'realizado' : e.estado, resultado_valor: e.resultado_valor ?? '', resultado_unidad: e.resultado_unidad || '', notas: e.notas || '' })))
  const { ocupado, error, ejecutar } = useAccion()
  const n = (v) => (v === '' ? null : Number(v))
  return (
    <div className="sesion">
      <div className="fila" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <div><b>{s.nombre}</b> <span className="suave">· {s.fecha_prevista} · {s.duracion_min} min</span></div>
        <div className="fila" style={{ alignItems: 'center' }}>
          <span className={`estado ${s.estado}`}>{s.estado}{s.rpe !== null ? ` · RPE ${s.rpe}` : ''}</span>
          <button className="secundario" onClick={() => setAbierta(!abierta)}>{abierta ? 'Cerrar' : 'Ver / registrar'}</button>
        </div>
      </div>
      {abierta && (
        <div style={{ marginTop: '.5rem' }}>
          {s.objetivo && <p className="suave">{s.objetivo}</p>}
          <table>
            <thead><tr><th>Bloque</th><th>Ejercicio</th><th>Carga</th><th>Registro</th></tr></thead>
            <tbody>{s.ejercicios.map((e, i) => (
              <tr key={e.id}>
                <td>{BLOQUE[e.bloque]}</td>
                <td><b>{e.nombre}</b><div className="suave">{e.descripcion}</div>{e.criterios && <div className="suave">Criterio: {e.criterios}</div>}</td>
                <td className="suave">{e.series ? `${e.series} × ${e.repeticiones ?? ''}` : ''}{e.duracion_min ? ` ${e.duracion_min} min` : ''}{e.recuperacion_s ? ` · pausa ${e.recuperacion_s} s` : ''}{e.indicador ? <div>{e.indicador}</div> : null}</td>
                <td>
                  <select value={ejs[i].estado} onChange={(ev) => setEjs(ejs.map((x, k) => (k === i ? { ...x, estado: ev.target.value } : x)))}>
                    <option value="realizado">Realizado</option><option value="incompleto">Incompleto</option><option value="pendiente">Pendiente</option>
                  </select>
                  <div className="fila" style={{ marginTop: 4 }}>
                    <input placeholder="valor" style={{ width: 70 }} value={ejs[i].resultado_valor} onChange={(ev) => setEjs(ejs.map((x, k) => (k === i ? { ...x, resultado_valor: ev.target.value } : x)))} />
                    <input placeholder="unidad" style={{ width: 60 }} value={ejs[i].resultado_unidad} onChange={(ev) => setEjs(ejs.map((x, k) => (k === i ? { ...x, resultado_unidad: ev.target.value } : x)))} />
                  </div>
                </td>
              </tr>
            ))}</tbody>
          </table>
          <div className="fila" style={{ marginTop: '.5rem' }}>
            <label>Estado de la sesión<select value={f.estado} onChange={(e) => setF({ ...f, estado: e.target.value })}>
              <option value="realizada">Realizada</option><option value="incompleta">Incompleta</option><option value="cancelada">Cancelada</option><option value="pendiente">Pendiente</option>
            </select></label>
            <label>RPE (0–10)<input type="number" min="0" max="10" value={f.rpe} onChange={(e) => setF({ ...f, rpe: e.target.value })} style={{ width: 80 }} /></label>
            <label>Duración real (min)<input type="number" value={f.duracion_min} onChange={(e) => setF({ ...f, duracion_min: e.target.value })} style={{ width: 90 }} /></label>
            <label style={{ flex: 1 }}>Observaciones<input value={f.notas} onChange={(e) => setF({ ...f, notas: e.target.value })} /></label>
            <button disabled={ocupado} onClick={() => ejecutar(async () => {
              await alGuardar(s.id, { estado: f.estado, rpe: n(f.rpe), duracion_min: n(f.duracion_min), notas: f.notas || null, ejercicios: ejs.map((x) => ({ ...x, resultado_valor: n(x.resultado_valor), resultado_unidad: x.resultado_unidad || null, notas: x.notas || null })) })
              setAbierta(false)
            })}>Guardar registro</button>
          </div>
          <Error msg={error} />
        </div>
      )}
    </div>
  )
}

export default function Plan() {
  const { id } = useParams()
  const { datos: p, error, setDatos } = useCarga(() => api(`/api/planes/${id}`), [id])
  const acc = useAccion()
  if (error) return <Error msg={error} />
  if (!p) return <p>Cargando…</p>
  const cambiarEstado = (estado) => acc.ejecutar(async () => setDatos(await api(`/api/planes/${id}`, { metodo: 'PATCH', cuerpo: { estado } })))
  const c = p.cumplimiento
  return (
    <>
      <Link to={`/jugadores/${p.jugador_id}`}>← Jugador</Link>
      <h1>{p.nombre}</h1>
      <p>{p.objetivo_general}</p>
      <div className="suave">Inicio {p.fecha_inicio} · {p.semanas.length} semanas · {p.sesiones_semana} sesiones por semana · propuesto por {p.generado_por === 'ia' ? 'la IA' : p.generado_por}</div>
      <div className="fila" style={{ margin: '1rem 0' }}>
        <span className={`estado ${p.estado}`}>Estado: {p.estado}</span>
        {p.estado === 'borrador' && <button onClick={() => cambiarEstado('activo')}>Activar plan</button>}
        {p.estado === 'activo' && <button className="secundario" onClick={() => cambiarEstado('terminado')}>Marcar terminado</button>}
        {['borrador', 'activo'].includes(p.estado) && <button className="peligro" onClick={() => cambiarEstado('cancelado')}>Cancelar plan</button>}
      </div>
      <Error msg={acc.error} />

      <div className="tarjeta">
        <h2 style={{ marginTop: 0 }}>Objetivos medibles</h2>
        {p.objetivos.length === 0 ? <p className="suave">Sin objetivos.</p> : (
          <table><thead><tr><th>Prueba</th><th className="num">Inicial</th><th className="num">Objetivo</th><th>Controles</th><th>Descripción</th></tr></thead>
            <tbody>{p.objetivos.map((o) => (
              <tr key={o.id}><td>{o.prueba}</td>
                <td className="num">{o.tipo_dato === 'observacion' ? `nivel ${num(o.valor_inicial)}` : o.aciertos_iniciales !== null ? `${o.aciertos_iniciales}/${o.intentos_iniciales}` : `${num(o.valor_inicial, 3)} ${o.unidad}`}</td>
                <td className="num"><b>{num(o.valor_objetivo, 3)} {o.unidad}</b></td>
                <td className="suave">S{o.semanas_control.join(', S')}</td><td className="suave">{o.descripcion}</td></tr>
            ))}</tbody></table>
        )}
      </div>

      <div className="tarjeta">
        <b>Cumplimiento:</b> {c.realizadas} de {c.total} sesiones realizadas{c.incompletas ? `, ${c.incompletas} incompletas` : ''}{c.canceladas ? `, ${c.canceladas} canceladas` : ''}.
        {p.evaluaciones.length > 0 && <span className="suave"> · Evaluaciones del plan: {p.evaluaciones.map((e) => <Link key={e.id} to={`/evaluaciones/${e.id}`} style={{ marginRight: 6 }}>{e.tipo} {e.fecha}</Link>)}</span>}
      </div>

      {p.semanas.map((s) => (
        <div className="semana" key={s.id}>
          <b>Semana {s.numero}</b> · {s.enfoque}
          {s.sesiones.map((ses) => (
            <Sesion key={ses.id} s={ses} alGuardar={async (sid, cuerpo) => setDatos(await api(`/api/sesiones/${sid}`, { metodo: 'PUT', cuerpo }))} />
          ))}
        </div>
      ))}
    </>
  )
}

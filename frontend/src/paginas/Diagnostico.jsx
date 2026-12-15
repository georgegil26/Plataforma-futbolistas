import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { AREA, CATEGORIA, Categoria, ChipTipo, Error, num, useAccion, useCarga } from '../comun'

function Item({ it, abierto, alDecidir }) {
  const [modo, setModo] = useState(null)
  const [f, setF] = useState({ categoria: it.categoria_entrenador || it.categoria, prioridad: it.prioridad || '', comentario: it.comentario_entrenador || '' })
  const { ocupado, error, ejecutar } = useAccion()
  const decidir = (decision) => ejecutar(async () => {
    await alDecidir(it.id, {
      decision,
      categoria: decision === 'modificado' ? f.categoria : null,
      prioridad: f.prioridad === '' ? null : Number(f.prioridad),
      comentario: f.comentario || null,
    })
    setModo(null)
  })
  const efectiva = it.categoria_entrenador || it.categoria
  return (
    <div className="tarjeta" style={{ opacity: it.decision_entrenador === 'rechazado' ? 0.55 : 1 }}>
      <div className="fila" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <b>{it.prioridad ? `${it.prioridad}. ` : ''}{it.nombre}</b> <span className="suave">· {AREA[it.area]}</span>
        </div>
        <div className="fila" style={{ alignItems: 'center' }}>
          {it.categoria_entrenador && <span className="suave" style={{ textDecoration: 'line-through' }}>{CATEGORIA[it.categoria]}</span>}
          <Categoria c={efectiva} />
          {[...new Set((it.datos || []).map((d) => d.tipo_dato))].map((t) => <ChipTipo key={t} tipo={t} />)}
          {it.decision_entrenador && <span className="estado">{it.decision_entrenador} por el entrenador</span>}
        </div>
      </div>
      {it.datos && <div className="suave">Datos: {it.datos.map((d) => `${d.prueba}: ${d.tipo_dato === 'observacion' ? `nivel ${d.nivel || '—'}${d.intentos ? ` (${d.aciertos}/${d.intentos} situaciones correctas)` : ''}` : d.aciertos !== null ? `${d.aciertos}/${d.intentos}` : `${num(d.valor)} ${d.unidad}`}`).join(' · ')}</div>}
      <div className="suave">Regla: {it.regla}</div>
      {it.explicacion && <p style={{ margin: '.5rem 0' }}>{it.explicacion}</p>}
      {it.hipotesis_ia && <div className="hipotesis"><b>Hipótesis (IA, por comprobar):</b> {it.hipotesis_ia}</div>}
      {it.comentario_entrenador && <p className="suave">Comentario del entrenador: {it.comentario_entrenador}</p>}
      {abierto && (
        <div className="fila" style={{ marginTop: '.5rem' }}>
          <button className="secundario" disabled={ocupado} onClick={() => decidir('confirmado')}>Confirmar</button>
          <button className="secundario" onClick={() => setModo(modo ? null : 'mod')}>Modificar</button>
          <button className="peligro" disabled={ocupado} onClick={() => decidir('rechazado')}>Rechazar</button>
        </div>
      )}
      {modo && (
        <div className="fila" style={{ marginTop: '.5rem' }}>
          <label>Categoría<select value={f.categoria} onChange={(e) => setF({ ...f, categoria: e.target.value })}>
            {Object.entries(CATEGORIA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
          <label>Prioridad<input type="number" min="1" value={f.prioridad} onChange={(e) => setF({ ...f, prioridad: e.target.value })} style={{ width: 80 }} /></label>
          <label style={{ flex: 1 }}>Motivo<input value={f.comentario} onChange={(e) => setF({ ...f, comentario: e.target.value })} /></label>
          <button disabled={ocupado} onClick={() => decidir('modificado')}>Guardar</button>
        </div>
      )}
      <Error msg={error} />
    </div>
  )
}

function Propuesta({ d }) {
  const p = d.propuesta
  if (!p) return null
  return (
    <div className="tarjeta">
      <h2 style={{ marginTop: 0 }}>Propuesta {p.generado_por === 'ia' ? `de la IA (${p.modelo})` : 'por reglas'}</h2>
      {p.resumen && <p>{p.resumen}</p>}
      {p.avisos?.length > 0 && <div className="aviso">Se filtró parte de la propuesta: {p.avisos.join(' ')}</div>}
      <h3>Objetivos propuestos</h3>
      {p.objetivos.length === 0 ? <p className="suave">Sin objetivos: no hay capacidades a mejorar con resultado inicial.</p> : (
        <table><thead><tr><th>Prueba</th><th className="num">Objetivo</th><th>Por qué</th></tr></thead>
          <tbody>{p.objetivos.map((o, i) => <tr key={i}><td>{o.prueba}</td><td className="num">{num(o.valor_objetivo, 3)}</td><td className="suave">{o.justificacion}</td></tr>)}</tbody></table>
      )}
      <h3>{p.plan.nombre}</h3>
      <p className="suave">{p.plan.objetivo_general} · {p.plan.sesiones_semana} sesiones por semana</p>
      <table><thead><tr><th>Semana</th><th>Enfoque</th><th className="num">Sesiones</th><th className="num">Ejercicios</th></tr></thead>
        <tbody>{p.plan.semanas.map((s) => (
          <tr key={s.numero}><td>{s.numero}</td><td>{s.enfoque}</td><td className="num">{s.sesiones.length}</td>
            <td className="num">{s.sesiones.reduce((a, x) => a + x.ejercicios.length, 0)}</td></tr>
        ))}</tbody></table>
    </div>
  )
}

function CrearPlan({ d }) {
  const navegar = useNavigate()
  const lunes = new Date(); lunes.setDate(lunes.getDate() + ((8 - lunes.getDay()) % 7 || 7))
  const [fecha, setFecha] = useState(lunes.toISOString().slice(0, 10))
  const [objs, setObjs] = useState([])
  useEffect(() => { setObjs((d.propuesta?.objetivos || []).map((o) => ({ ...o, activo: true }))) }, [d])
  const { ocupado, error, ejecutar } = useAccion()
  return (
    <div className="tarjeta">
      <h2 style={{ marginTop: 0 }}>Crear el plan de 8 semanas</h2>
      <p className="suave">Ajusta los objetivos antes de crear el plan. Cada objetivo queda atado a la prueba y a su resultado inicial.</p>
      <table><thead><tr><th>Usar</th><th>Prueba</th><th className="num">Valor objetivo</th></tr></thead>
        <tbody>{objs.map((o, i) => (
          <tr key={i}>
            <td><input type="checkbox" checked={o.activo} onChange={(e) => setObjs(objs.map((x, k) => (k === i ? { ...x, activo: e.target.checked } : x)))} /></td>
            <td>{o.prueba}<div className="suave">{o.justificacion}</div></td>
            <td className="num"><input type="number" step="any" value={o.valor_objetivo} style={{ width: 110 }}
              onChange={(e) => setObjs(objs.map((x, k) => (k === i ? { ...x, valor_objetivo: e.target.value } : x)))} /></td>
          </tr>
        ))}</tbody></table>
      <div className="fila" style={{ marginTop: '.75rem' }}>
        <label>Fecha de inicio<input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} /></label>
        <button disabled={ocupado} onClick={() => ejecutar(async () => {
          const plan = await api(`/api/diagnosticos/${d.id}/plan`, {
            metodo: 'POST',
            cuerpo: { fecha_inicio: fecha, objetivos: objs.filter((o) => o.activo).map((o) => ({ prueba: o.prueba, valor_objetivo: Number(o.valor_objetivo), justificacion: o.justificacion })) },
          })
          navegar(`/planes/${plan.id}`)
        })}>Crear plan</button>
      </div>
      <Error msg={error} />
    </div>
  )
}

export default function Diagnostico() {
  const { id } = useParams()
  const { datos: d, error, setDatos } = useCarga(() => api(`/api/diagnosticos/${id}`), [id])
  const acc = useAccion()
  const [verResto, setVerResto] = useState(false)
  if (error) return <Error msg={error} />
  if (!d) return <p>Cargando…</p>
  const abierto = d.estado === 'borrador'
  const decidir = async (itemId, cuerpo) => setDatos(await api(`/api/diagnosticos/${id}/items/${itemId}`, { metodo: 'PUT', cuerpo }))
  const efectiva = (i) => i.categoria_entrenador || i.categoria
  const grupos = [
    ['Prioridades a mejorar', d.items.filter((i) => ['mejora', 'limitante'].includes(efectiva(i)))],
    ['Con margen de mejora', d.items.filter((i) => efectiva(i) === 'potencial')],
    ['Fortalezas', d.items.filter((i) => efectiva(i) === 'fortaleza')],
  ]
  const resto = d.items.filter((i) => ['sin_evaluar', 'sin_referencia'].includes(efectiva(i)))

  return (
    <>
      <Link to={`/jugadores/${d.jugador_id}`}>← Jugador</Link> · <Link to={`/evaluaciones/${d.evaluacion_id}`}>Evaluación</Link>
      <h1>Diagnóstico · {d.estado}</h1>
      {d.revisor && <p className="suave">Revisado por {d.revisor} el {d.revisado_en?.slice(0, 10)}{d.comentario ? `: ${d.comentario}` : ''}</p>}
      <div className="aviso">
        Las categorías salen de reglas explícitas sobre los datos (se muestra la regla en cada punto). La IA solo explica y propone;
        lo que no sale de un dato aparece como <b>hipótesis</b>. Nada vale hasta que el entrenador lo confirma.
      </div>
      {d.error_ia && <div className="aviso">{d.error_ia}</div>}

      {abierto && (
        <div className="fila" style={{ margin: '1rem 0' }}>
          <button disabled={acc.ocupado} onClick={() => acc.ejecutar(async () => setDatos(await api(`/api/diagnosticos/${id}/cerrar`, { metodo: 'POST', cuerpo: { estado: 'confirmado' } })))}>
            Confirmar diagnóstico
          </button>
          <button className="secundario" disabled={acc.ocupado || !d.ia_disponible}
            title={d.ia_disponible ? '' : 'Configura ANTHROPIC_API_KEY en el servidor'}
            onClick={() => acc.ejecutar(async () => setDatos(await api(`/api/diagnosticos/${id}/propuesta`, { metodo: 'POST', cuerpo: { usar_ia: true } })))}>
            {acc.ocupado ? 'Generando…' : 'Rehacer propuesta con IA'}
          </button>
          <button className="secundario" disabled={acc.ocupado}
            onClick={() => acc.ejecutar(async () => setDatos(await api(`/api/diagnosticos/${id}/propuesta`, { metodo: 'POST', cuerpo: { usar_ia: false } })))}>
            Rehacer propuesta por reglas
          </button>
          <button className="peligro" disabled={acc.ocupado} onClick={() => acc.ejecutar(async () => setDatos(await api(`/api/diagnosticos/${id}/cerrar`, { metodo: 'POST', cuerpo: { estado: 'rechazado' } })))}>
            Rechazar diagnóstico
          </button>
        </div>
      )}
      {abierto && <p className="suave">Tras modificar o rechazar puntos, pulsa «Rehacer propuesta» para que objetivos y plan los tengan en cuenta.</p>}
      <Error msg={acc.error} />

      {grupos.map(([titulo, items]) => items.length > 0 && (
        <section key={titulo}>
          <h2>{titulo} ({items.length})</h2>
          {items.map((it) => <Item key={it.id} it={it} abierto={abierto} alDecidir={decidir} />)}
        </section>
      ))}
      <h2>Sin evaluar o sin referencia ({resto.length}) <button className="secundario" onClick={() => setVerResto(!verResto)}>{verResto ? 'Ocultar' : 'Mostrar'}</button></h2>
      <p className="suave">No son debilidades: faltan datos o falta el valor de referencia del entrenador (se define en Ajustes).</p>
      {verResto && resto.map((it) => <Item key={it.id} it={it} abierto={abierto} alDecidir={decidir} />)}

      <Propuesta d={d} />
      {d.estado === 'confirmado' && <CrearPlan d={d} />}
    </>
  )
}

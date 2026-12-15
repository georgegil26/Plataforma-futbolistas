import { useState } from 'react'
import { api } from '../api'
import { ChipTipo, Error, num, useAccion, useCarga, useCatalogo } from '../comun'
import { POSICIONES } from './Jugadores'

function Referencias({ pruebas }) {
  const { datos, recargar } = useCarga(() => api('/api/referencias'), [])
  const [f, setF] = useState({ prueba_id: '', posicion: '', edad_min: '', edad_max: '', umbral_bajo: '', umbral_alto: '', fuente: '' })
  const { ocupado, error, ejecutar } = useAccion()
  const c = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const n = (v) => (v === '' ? null : Number(v))
  const p = pruebas?.find((x) => String(x.id) === f.prueba_id)
  return (
    <div className="tarjeta">
      <h2 style={{ marginTop: 0 }}>Valores de referencia</h2>
      <p className="suave">La app no trae normas inventadas. Para que una medición física salga como «fortaleza» o «a mejorar», define aquí tus umbrales y su fuente. Sin referencia, el diagnóstico la muestra como «sin referencia».</p>
      <table><thead><tr><th>Prueba</th><th>Posición</th><th>Edad</th><th className="num">A mejorar si peor que</th><th className="num">Fortaleza desde</th><th>Fuente</th><th /></tr></thead>
        <tbody>{datos?.map((r) => (
          <tr key={r.id}><td>{r.nombre}</td><td>{r.posicion || 'todas'}</td><td>{r.edad_min ?? '—'}–{r.edad_max ?? '—'}</td>
            <td className="num">{num(r.umbral_bajo, 3)} {r.unidad}</td><td className="num">{num(r.umbral_alto, 3)} {r.unidad}</td><td className="suave">{r.fuente}</td>
            <td><button className="peligro" onClick={async () => { await api(`/api/referencias/${r.id}`, { metodo: 'DELETE' }); recargar() }}>Quitar</button></td></tr>
        ))}</tbody></table>
      <form className="fila" style={{ marginTop: '.75rem' }} onSubmit={(e) => {
        e.preventDefault()
        ejecutar(async () => {
          await api('/api/referencias', { metodo: 'POST', cuerpo: { ...f, prueba_id: Number(f.prueba_id), posicion: f.posicion || null, edad_min: n(f.edad_min), edad_max: n(f.edad_max), umbral_bajo: Number(f.umbral_bajo), umbral_alto: Number(f.umbral_alto) } })
          setF({ ...f, umbral_bajo: '', umbral_alto: '', fuente: '' })
          recargar()
        })
      }}>
        <label>Prueba<select required value={f.prueba_id} onChange={c('prueba_id')}><option value="">Elige…</option>
          {pruebas?.filter((x) => x.tipo_dato === 'instrumental').map((x) => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></label>
        <label>Posición<select value={f.posicion} onChange={c('posicion')}><option value="">Todas</option>{POSICIONES.map((x) => <option key={x}>{x}</option>)}</select></label>
        <label>Edad mín.<input type="number" value={f.edad_min} onChange={c('edad_min')} style={{ width: 70 }} /></label>
        <label>Edad máx.<input type="number" value={f.edad_max} onChange={c('edad_max')} style={{ width: 70 }} /></label>
        <label>A mejorar si peor que {p ? `(${p.unidad})` : ''}<input required type="number" step="any" value={f.umbral_bajo} onChange={c('umbral_bajo')} style={{ width: 110 }} /></label>
        <label>Fortaleza desde<input required type="number" step="any" value={f.umbral_alto} onChange={c('umbral_alto')} style={{ width: 110 }} /></label>
        <label style={{ flex: 1 }}>Fuente<input required value={f.fuente} onChange={c('fuente')} placeholder="criterio del club, estudio…" /></label>
        <button disabled={ocupado}>Añadir</button>
      </form>
      {p && <p className="suave">{p.mayor_es_mejor ? 'En esta prueba más es mejor.' : 'En esta prueba menos es mejor (tiempos): el umbral de fortaleza es más bajo.'}</p>}
      <Error msg={error} />
    </div>
  )
}

function ErroresTipicos({ pruebas, recargar }) {
  const [edit, setEdit] = useState({})
  const { error, ejecutar } = useAccion()
  return (
    <div className="tarjeta">
      <h2 style={{ marginTop: 0 }}>Error típico (cambio mínimo real)</h2>
      <p className="suave">Una mejora menor que el error típico se muestra como «sin cambio claro». Lo ideal es calcularlo con dos evaluaciones en días seguidos (prueba–reprueba).</p>
      <table><thead><tr><th>Prueba</th><th>Tipo</th><th className="num">Error típico</th><th>Fuente</th><th /></tr></thead>
        <tbody>{pruebas?.filter((p) => p.tipo_dato === 'instrumental').map((p) => (
          <tr key={p.id}><td>{p.nombre}</td><td><ChipTipo tipo={p.tipo_dato} /></td>
            <td className="num">{p.error_tipico_org !== null ? `${num(p.error_tipico_org, 3)} ${p.unidad}` : '—'}</td>
            <td className="suave">{p.error_tipico_fuente}</td>
            <td className="fila">
              <input type="number" step="any" placeholder={p.unidad} style={{ width: 90 }} value={edit[p.id] || ''} onChange={(e) => setEdit({ ...edit, [p.id]: e.target.value })} />
              <button className="secundario" disabled={!edit[p.id]} onClick={() => ejecutar(async () => {
                await api(`/api/pruebas/${p.id}/error-tipico`, { metodo: 'PUT', cuerpo: { valor: Number(edit[p.id]), fuente: 'Introducido a mano' } })
                setEdit({ ...edit, [p.id]: '' })
                recargar()
              })}>Fijar</button>
            </td></tr>
        ))}</tbody></table>
      <Error msg={error} />
    </div>
  )
}

function Miembros() {
  const { datos, recargar } = useCarga(() => api('/api/auth/miembros'), [])
  const [f, setF] = useState({ email: '', nombre: '', password_inicial: '', rol: 'entrenador' })
  const { ocupado, error, ejecutar } = useAccion()
  const c = (k) => (e) => setF({ ...f, [k]: e.target.value })
  return (
    <div className="tarjeta">
      <h2 style={{ marginTop: 0 }}>Miembros de la organización</h2>
      <table><tbody>{datos?.map((m) => <tr key={m.id}><td>{m.nombre}</td><td>{m.email}</td><td>{m.rol}</td></tr>)}</tbody></table>
      <form className="fila" style={{ marginTop: '.75rem' }} onSubmit={(e) => { e.preventDefault(); ejecutar(async () => { await api('/api/auth/miembros', { metodo: 'POST', cuerpo: f }); recargar() }) }}>
        <label>Nombre<input required value={f.nombre} onChange={c('nombre')} /></label>
        <label>Correo<input type="email" required value={f.email} onChange={c('email')} /></label>
        <label>Contraseña inicial<input required minLength={8} value={f.password_inicial} onChange={c('password_inicial')} /></label>
        <label>Rol<select value={f.rol} onChange={c('rol')}>{['admin', 'entrenador', 'evaluador', 'padre', 'jugador'].map((r) => <option key={r}>{r}</option>)}</select></label>
        <button disabled={ocupado}>Añadir</button>
      </form>
      <p className="suave">Entrenador y admin deciden diagnósticos y planes; evaluador registra datos; padre y jugador solo consultan.</p>
      <Error msg={error} />
    </div>
  )
}

export default function Ajustes() {
  const { datos: pruebas, recargar } = useCatalogo()
  const { datos: imps } = useCarga(() => api('/api/importaciones'), [])
  return (
    <>
      <h1>Ajustes</h1>
      <Referencias pruebas={pruebas} />
      <ErroresTipicos pruebas={pruebas} recargar={recargar} />
      <Miembros />
      <div className="tarjeta">
        <h2 style={{ marginTop: 0 }}>Importaciones recientes</h2>
        <table><thead><tr><th>Fecha</th><th>Archivo</th><th className="num">Correctas</th><th className="num">Con error</th><th>Por</th></tr></thead>
          <tbody>{imps?.map((i) => <tr key={i.id}><td>{i.importado_en.slice(0, 16).replace('T', ' ')}</td><td>{i.archivo}</td><td className="num">{i.filas_ok}</td><td className="num">{i.filas_error}</td><td>{i.usuario}</td></tr>)}</tbody></table>
      </div>
      <div className="tarjeta">
        <h2 style={{ marginTop: 0 }}>Catálogo de pruebas</h2>
        <table><thead><tr><th>Prueba</th><th>Código CSV</th><th>Tipo</th><th>Métrica principal</th><th>Regla</th></tr></thead>
          <tbody>{pruebas?.map((p) => (
            <tr key={p.id}><td>{p.nombre}<div className="suave">{p.codigo} · v{p.version}</div></td><td>{p.codigo_csv || '—'}{p.lado_csv ? ` (lado ${p.lado_csv})` : ''}</td>
              <td><ChipTipo tipo={p.tipo_dato} /></td><td>{p.metrica_principal} ({p.unidad})</td><td>{p.regla_agregacion || '—'}</td></tr>
          ))}</tbody></table>
      </div>
    </>
  )
}

import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { AREA, ChipTipo, Error, num, useAccion, useCarga, useCatalogo, valorResultado } from '../comun'

function Importar({ evId, alTerminar }) {
  const [archivo, setArchivo] = useState(null)
  const [informe, setInforme] = useState(null)
  const { ocupado, error, ejecutar } = useAccion()
  const enviar = (validar) => ejecutar(async () => {
    const r = await api(`/api/evaluaciones/${evId}/importar?solo_validar=${validar}`, { metodo: 'POST', archivo })
    setInforme(r)
    if (!validar) alTerminar()
  })
  return (
    <div className="tarjeta">
      <h3 style={{ marginTop: 0 }}>Importar CSV de sensores</h3>
      <p className="suave">Formato largo: una fila por intento y métrica (jugador_id, fecha_hora, prueba, protocolo_version, intento, metrica, valor, unidad, lado, dispositivo…). Primero valida: no se guarda nada hasta que pulses Importar.</p>
      <div className="fila">
        <input type="file" accept=".csv,text/csv" onChange={(e) => { setArchivo(e.target.files[0]); setInforme(null) }} />
        <button className="secundario" disabled={!archivo || ocupado} onClick={() => enviar(true)}>Validar</button>
        <button disabled={!archivo || ocupado} onClick={() => enviar(false)}>Importar</button>
      </div>
      <Error msg={error} />
      {informe && (
        <div className={informe.filas_error ? 'aviso' : 'ok'}>
          {informe.solo_validacion ? 'Validación' : 'Importación'}: {informe.filas_ok} filas correctas, {informe.filas_error} con error.
          {informe.filas_error > 0 && !informe.solo_validacion && ' Las filas correctas se guardaron; corrige las demás y vuelve a importar.'}
          {informe.errores.length > 0 && <ul>{informe.errores.map((e, i) => <li key={i}>Fila {e.fila}: {e.error}</li>)}</ul>}
          {informe.avisos?.length > 0 && <ul>{informe.avisos.map((a, i) => <li key={i}>{a}</li>)}</ul>}
        </div>
      )}
    </div>
  )
}

function RegistroManual({ ev, pruebas, alGuardar }) {
  const [tipo, setTipo] = useState('instrumental')
  const lista = (pruebas || []).filter((p) => p.tipo_dato === tipo || (tipo === 'instrumental' && p.tipo_dato === 'conteo' && p.metrica_principal !== 'aciertos'))
  const [pid, setPid] = useState('')
  const [f, setF] = useState({ valores: '', aciertos: '', intentos: '', fecha: ev.fecha, contexto: '7v7', situaciones: '', correctas: '', nivel_rubrica: '', comentario: '', observaciones: '' })
  const { ocupado, error, ejecutar } = useAccion()
  const prueba = lista.find((p) => String(p.id) === pid)
  const c = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const n = (v) => (v === '' ? null : Number(v))

  const enviar = (e) => {
    e.preventDefault()
    ejecutar(async () => {
      if (tipo === 'instrumental') {
        const valores = f.valores.split(/[;\s]+/).filter(Boolean).map((v) => (v === '-' ? null : Number(v.replace(',', '.'))))
        if (valores.some((v) => v !== null && Number.isNaN(v))) throw new Error('Hay valores que no son números.')
        await api(`/api/evaluaciones/${ev.id}/mediciones`, { metodo: 'POST', cuerpo: { prueba_id: prueba.id, valores } })
      } else if (tipo === 'conteo') {
        await api(`/api/evaluaciones/${ev.id}/conteos`, { metodo: 'POST', cuerpo: { prueba_id: prueba.id, aciertos: n(f.aciertos), intentos: n(f.intentos) || prueba.intentos, observaciones: f.observaciones || null } })
      } else {
        await api(`/api/evaluaciones/${ev.id}/observaciones`, { metodo: 'POST', cuerpo: { prueba_id: prueba.id, fecha: f.fecha, contexto: f.contexto, situaciones: n(f.situaciones), correctas: n(f.correctas), nivel_rubrica: n(f.nivel_rubrica), comentario: f.comentario || null } })
      }
      setF({ ...f, valores: '', aciertos: '', situaciones: '', correctas: '', nivel_rubrica: '', comentario: '', observaciones: '' })
      alGuardar()
    })
  }

  return (
    <form className="tarjeta" onSubmit={enviar}>
      <h3 style={{ marginTop: 0 }}>Registrar a mano</h3>
      <div className="fila">
        <label>Tipo de dato
          <select value={tipo} onChange={(e) => { setTipo(e.target.value); setPid('') }}>
            <option value="instrumental">Medición (cronómetro, cinta, sensor)</option>
            <option value="conteo">Conteo de aciertos (técnica)</option>
            <option value="observacion">Observación (táctica y mental)</option>
          </select>
        </label>
        <label style={{ flex: 1 }}>Prueba
          <select value={pid} onChange={(e) => setPid(e.target.value)} required>
            <option value="">Elige…</option>
            {lista.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
          </select>
        </label>
      </div>
      {prueba && <p className="suave"><b>Protocolo v{prueba.version}:</b> {prueba.protocolo}</p>}
      {prueba && tipo === 'instrumental' && (
        <div className="fila">
          <label style={{ flex: 1 }}>Intentos en {prueba.unidad}, separados por espacio ({prueba.intentos || 1} según protocolo; "-" = intento nulo)
            <input value={f.valores} onChange={c('valores')} required placeholder="1.92 1.88 1.90" />
          </label>
          <button disabled={ocupado}>Guardar</button>
        </div>
      )}
      {prueba && tipo === 'conteo' && (
        <div className="fila">
          <label>Aciertos<input type="number" min="0" value={f.aciertos} onChange={c('aciertos')} required style={{ width: 90 }} /></label>
          <label>Intentos<input type="number" value={f.intentos || prueba.intentos || ''} onChange={c('intentos')} style={{ width: 90 }} /></label>
          <label style={{ flex: 1 }}>Notas (quién sirvió, quién defendió, vídeo…)<input value={f.observaciones} onChange={c('observaciones')} /></label>
          <button disabled={ocupado}>Guardar</button>
        </div>
      )}
      {prueba && tipo === 'observacion' && (
        <div className="fila">
          <label>Fecha<input type="date" value={f.fecha} onChange={c('fecha')} /></label>
          <label>Contexto<input value={f.contexto} onChange={c('contexto')} style={{ width: 120 }} /></label>
          <label>Situaciones<input type="number" min="0" value={f.situaciones} onChange={c('situaciones')} style={{ width: 90 }} /></label>
          <label>Correctas<input type="number" min="0" value={f.correctas} onChange={c('correctas')} style={{ width: 90 }} /></label>
          <label>Nivel 1–4
            <select value={f.nivel_rubrica} onChange={c('nivel_rubrica')}>
              <option value="">—</option><option value="1">1 · Inicial</option><option value="2">2 · En desarrollo</option>
              <option value="3">3 · Competente</option><option value="4">4 · Avanzado</option>
            </select>
          </label>
          <label style={{ flex: 1 }}>Comentario<input value={f.comentario} onChange={c('comentario')} /></label>
          <button disabled={ocupado}>Guardar</button>
        </div>
      )}
      <Error msg={error} />
    </form>
  )
}

export default function Evaluacion() {
  const { id } = useParams()
  const { datos: ev, error, recargar } = useCarga(() => api(`/api/evaluaciones/${id}`), [id])
  const { datos: pruebas } = useCatalogo()
  const diag = useAccion()
  const navegar = useNavigate()
  const [verMed, setVerMed] = useState(false)
  if (error) return <Error msg={error} />
  if (!ev) return <p>Cargando…</p>

  const porArea = {}
  ev.resultados.forEach((r) => { (porArea[r.area] ||= []).push(r) })

  return (
    <>
      <Link to={`/jugadores/${ev.jugador_id}`}>← Jugador</Link>
      <h1>Evaluación {ev.tipo} · {ev.fecha}</h1>
      <div className="suave">Superficie: {ev.superficie || 'sin anotar'}{ev.condiciones ? ` · ${ev.condiciones}` : ''}{ev.semana_plan !== null ? ` · semana ${ev.semana_plan}` : ''}</div>

      <div className="fila" style={{ margin: '1rem 0' }}>
        <button disabled={diag.ocupado || ev.resultados.length === 0} onClick={() => diag.ejecutar(async () => {
          const d = await api(`/api/evaluaciones/${id}/diagnostico`, { metodo: 'POST', cuerpo: { usar_ia: true } })
          navegar(`/diagnosticos/${d.id}`)
        })}>{diag.ocupado ? 'Generando diagnóstico… (la IA puede tardar un minuto)' : 'Generar diagnóstico'}</button>
      </div>
      <Error msg={diag.error} />

      <h2>Resultados consolidados</h2>
      <div className="tarjeta">
        {ev.resultados.length === 0 && <p>Sin resultados todavía. Importa el CSV o regístralos a mano.</p>}
        {Object.entries(porArea).map(([area, rs]) => (
          <div key={area}>
            <h3>{AREA[area]}</h3>
            <table>
              <thead><tr><th>Prueba</th><th>Tipo de dato</th><th className="num">Resultado</th><th>Detalle</th><th /></tr></thead>
              <tbody>{rs.map((r) => (
                <tr key={r.id}>
                  <td>{r.prueba_nombre}</td>
                  <td><ChipTipo tipo={r.tipo_dato} /></td>
                  <td className="num"><b>{valorResultado(r)}</b>{r.tipo_dato === 'conteo' && r.intentos ? <div className="suave">{num(r.valor, 1)} %</div> : null}</td>
                  <td className="suave">
                    {r.observaciones}
                    {r.metricas && Object.entries(r.metricas).filter(([k]) => k !== 'derivadas').map(([m, d]) => (
                      <div key={m}>{m}: {d.valores.map((v) => num(v, 3)).join(' · ')} {d.unidad}</div>
                    ))}
                    {r.metricas?.derivadas && <div>Mejor {r.metricas.derivadas.mejor_s} s · media {r.metricas.derivadas.media_s} s · caída {r.metricas.derivadas.caida_pct} %</div>}
                  </td>
                  <td><button className="peligro" onClick={async () => {
                    if (window.confirm('¿Borrar este resultado y sus intentos?')) { await api(`/api/evaluaciones/${id}/resultados/${r.prueba_id}`, { metodo: 'DELETE' }); recargar() }
                  }}>Borrar</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ))}
      </div>

      <Importar evId={id} alTerminar={recargar} />
      <RegistroManual ev={ev} pruebas={pruebas} alGuardar={recargar} />

      <h2>Datos crudos <button className="secundario" onClick={() => setVerMed(!verMed)}>{verMed ? 'Ocultar' : 'Mostrar'}</button></h2>
      {verMed && (
        <div className="tarjeta">
          <p className="suave">Cada intento tal como llegó. Anula un intento (salida falsa, resbalón) y el resultado se recalcula.</p>
          <table>
            <thead><tr><th>Prueba</th><th>Métrica</th><th className="num">Intento</th><th className="num">Valor</th><th>Lado</th><th>Origen</th><th>Válido</th></tr></thead>
            <tbody>{ev.mediciones.map((m) => (
              <tr key={m.id} style={{ opacity: m.valido ? 1 : 0.5 }}>
                <td>{m.codigo}</td><td>{m.metrica}</td><td className="num">{m.intento}</td>
                <td className="num">{num(m.valor, 3)} {m.unidad}</td><td>{m.lado || ''}</td>
                <td className="suave">{m.origen}{m.dispositivo ? ` · ${m.dispositivo}` : ''}</td>
                <td><input type="checkbox" checked={m.valido} onChange={async (e) => { await api(`/api/mediciones/${m.id}?valido=${e.target.checked}`, { metodo: 'PATCH' }); recargar() }} /></td>
              </tr>
            ))}</tbody>
          </table>
          <h3>Observaciones</h3>
          <table>
            <thead><tr><th>Prueba</th><th>Fecha</th><th>Contexto</th><th className="num">Correctas</th><th>Nivel</th><th>Evaluador</th><th>Comentario</th></tr></thead>
            <tbody>{ev.observaciones.map((o) => (
              <tr key={o.id}><td>{o.codigo}</td><td>{o.fecha}</td><td>{o.contexto}</td>
                <td className="num">{o.correctas ?? '—'}/{o.situaciones ?? '—'}</td><td>{o.nivel_rubrica ?? '—'}</td><td>{o.evaluador}</td><td className="suave">{o.comentario}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </>
  )
}

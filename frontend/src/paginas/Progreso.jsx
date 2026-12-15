import { useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { AREA, ChipTipo, Error, num, useCarga, valorResultado, Veredicto } from '../comun'

const SERIE = '#257de0'
const TEXTO_2 = '#5f6670'
const REJILLA = '#e9ecef'

function Grafico({ s, objetivo }) {
  const datos = s.puntos.map((p) => ({ ...p, etiqueta: p.semana !== null ? `S${p.semana}` : p.fecha.slice(5), y: p.valor === null ? null : Number(p.valor) }))
  const unidad = s.tipo_dato === 'observacion' ? 'nivel' : s.unidad
  return (
    <div className="tarjeta" style={{ marginBottom: 0 }}>
      <div className="fila" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <b style={{ fontSize: '.9rem' }}>{s.nombre}</b><ChipTipo tipo={s.tipo_dato} />
      </div>
      <div className="suave">{unidad} · {s.mayor_es_mejor ? 'más es mejor' : 'menos es mejor'}{objetivo ? ` · objetivo ${num(objetivo, 3)}` : ''}</div>
      <div style={{ height: 170 }}>
        <ResponsiveContainer>
          <LineChart data={datos} margin={{ top: 10, right: 16, bottom: 0, left: -10 }}>
            <CartesianGrid stroke={REJILLA} vertical={false} />
            <XAxis dataKey="etiqueta" tick={{ fontSize: 11, fill: TEXTO_2 }} stroke={REJILLA} />
            <YAxis domain={s.tipo_dato === 'observacion' ? [1, 4] : ['auto', 'auto']} allowDecimals={s.tipo_dato !== 'observacion'}
              reversed={!s.mayor_es_mejor} tick={{ fontSize: 11, fill: TEXTO_2 }} stroke={REJILLA} width={50} />
            <Tooltip cursor={{ stroke: TEXTO_2, strokeDasharray: '3 3' }} content={({ active, payload }) => {
              if (!active || !payload?.length) return null
              const p = payload[0].payload
              return <div className="tooltip"><b>{p.tipo} · {p.fecha}</b><br />{p.aciertos !== null ? `${p.aciertos}/${p.intentos} (${num(p.y, 1)} %)` : `${num(p.y, 3)} ${unidad}`}</div>
            }} />
            {objetivo && <ReferenceLine y={Number(objetivo)} stroke={TEXTO_2} strokeDasharray="4 4" label={{ value: 'objetivo', position: 'insideTopRight', fontSize: 10, fill: TEXTO_2 }} />}
            <Line type={s.tipo_dato === 'observacion' ? 'stepAfter' : 'linear'} dataKey="y" stroke={SERIE} strokeWidth={2}
              dot={{ r: 4, fill: SERIE, stroke: '#fff', strokeWidth: 2 }} activeDot={{ r: 6 }} isAnimationActive={false} connectNulls />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {!s.mayor_es_mejor && <div className="suave" style={{ fontSize: '.75rem' }}>Eje invertido: arriba es mejor.</div>}
    </div>
  )
}

export default function Progreso({ jugador }) {
  const evs = jugador.evaluaciones
  const [sel, setSel] = useState({ inicial: '', final: '' })
  const q = new URLSearchParams(Object.entries(sel).filter(([, v]) => v)).toString()
  const { datos: comp, error } = useCarga(() => (evs.length < 2 ? Promise.resolve(null) : api(`/api/jugadores/${jugador.id}/comparacion?${q}`)), [jugador.id, q])
  const { datos: series } = useCarga(() => api(`/api/jugadores/${jugador.id}/series`), [jugador.id])
  const [area, setArea] = useState('todas')
  if (evs.length < 2) return <p>Hacen falta al menos dos evaluaciones para comparar.</p>
  const objetivos = {}
  comp?.objetivos.forEach((o) => { objetivos[o.prueba] = o.objetivo })
  const filas = comp?.filas.filter((f) => area === 'todas' || f.area === area) || []
  const r = comp?.resumen || {}

  return (
    <>
      <div className="fila" style={{ marginBottom: '1rem' }}>
        {['inicial', 'final'].map((k) => (
          <label key={k}>{k === 'inicial' ? 'Comparar desde' : 'hasta'}
            <select value={sel[k] || comp?.[k]?.id || ''} onChange={(e) => setSel({ ...sel, [k]: e.target.value })}>
              {evs.map((e) => <option key={e.id} value={e.id}>{e.tipo} · {e.fecha}</option>)}
            </select>
          </label>
        ))}
        <label>Área
          <select value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="todas">Todas</option>{Object.entries(AREA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </div>
      <Error msg={error} />
      {comp && (
        <>
          {comp.avisos.map((a, i) => <div key={i} className="aviso">{a} Las mediciones físicas no se comparan.</div>)}
          <div className="rejilla" style={{ marginBottom: '1rem' }}>
            <div className="tarjeta" style={{ margin: 0 }}><div className="suave">Mejora clara</div><div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{r.mejora}</div><div className="suave">supera el error típico o ≥ 2 aciertos</div></div>
            <div className="tarjeta" style={{ margin: 0 }}><div className="suave">Sin cambio claro</div><div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{r.sin_cambio_claro}</div><div className="suave">dentro del margen de la prueba</div></div>
            <div className="tarjeta" style={{ margin: 0 }}><div className="suave">Empeora</div><div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{r.empeora}</div></div>
            <div className="tarjeta" style={{ margin: 0 }}><div className="suave">Cambio sin umbral definido</div><div style={{ fontSize: '1.8rem', fontWeight: 700 }}>{(r.mejora_sin_umbral || 0) + (r.empeora_sin_umbral || 0)}</div><div className="suave">falta el error típico (Ajustes)</div></div>
          </div>

          {comp.objetivos.length > 0 && (
            <div className="tarjeta">
              <h2 style={{ marginTop: 0 }}>Objetivos del plan</h2>
              <table><thead><tr><th>Prueba</th><th className="num">Inicial</th><th className="num">Objetivo</th><th className="num">Final</th><th>¿Alcanzado?</th></tr></thead>
                <tbody>{comp.objetivos.map((o, i) => (
                  <tr key={i}><td>{o.prueba}</td><td className="num">{num(o.inicial, 3)} {o.unidad}</td><td className="num">{num(o.objetivo, 3)} {o.unidad}</td><td className="num">{num(o.final, 3)} {o.unidad}</td>
                    <td>{o.alcanzado === null ? '—' : o.alcanzado ? <span className="ver mejora">Sí</span> : <span className="ver empeora">No</span>}</td></tr>
                ))}</tbody></table>
            </div>
          )}

          <div className="tarjeta">
            <h2 style={{ marginTop: 0 }}>{comp.inicial.tipo} ({comp.inicial.fecha}) frente a {comp.final.tipo} ({comp.final.fecha})</h2>
            <table>
              <thead><tr><th>Prueba</th><th>Tipo de dato</th><th className="num">Inicial</th><th className="num">Final</th><th className="num">Diferencia</th><th className="num">% mejora</th><th>Veredicto</th></tr></thead>
              <tbody>{filas.map((f) => (
                <tr key={f.prueba_id}>
                  <td>{f.prueba}<div className="suave">{f.capacidad} · v{f.version}</div></td>
                  <td><ChipTipo tipo={f.tipo_dato} /></td>
                  <td className="num">{valorResultado(f.inicial, f.unidad)}</td>
                  <td className="num">{valorResultado(f.final, f.unidad)}</td>
                  <td className="num">{f.diferencia !== undefined ? num(f.diferencia, 3) : '—'}</td>
                  <td className="num">{f.porcentaje_mejora !== undefined && f.porcentaje_mejora !== null ? `${num(f.porcentaje_mejora, 1)} %` : f.porcentaje !== undefined && f.porcentaje !== null ? `${num(f.porcentaje, 1)} %` : '—'}</td>
                  <td><Veredicto v={f.veredicto} />{f.nota && <div className="suave">{f.nota}</div>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}
      <h2>Evolución por prueba</h2>
      <p className="suave">Cada punto es una evaluación (S0 a S8). La línea discontinua es el objetivo del plan.</p>
      <div className="graficos">
        {series?.filter((s) => (area === 'todas' || s.area === area) && s.puntos.length > 0).map((s) => (
          <Grafico key={s.codigo} s={s} objetivo={objetivos[s.nombre]} />
        ))}
      </div>
    </>
  )
}

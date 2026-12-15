import { useCallback, useEffect, useState } from 'react'
import { api } from './api'

export const TIPO_DATO = {
  instrumental: 'Medición instrumental',
  conteo: 'Conteo de aciertos',
  observacion: 'Observación del entrenador',
  autopercepcion: 'Autopercepción',
}

export const CATEGORIA = {
  fortaleza: 'Fortaleza',
  mejora: 'A mejorar',
  potencial: 'Con margen',
  limitante: 'Limitante',
  sin_evaluar: 'Sin evaluar',
  sin_referencia: 'Sin referencia',
}

export const VEREDICTO = {
  mejora: ['Mejora clara', 'mejora'],
  empeora: ['Empeora', 'empeora'],
  sin_cambio_claro: ['Sin cambio claro', 'otro'],
  sin_cambio: ['Sin cambio', 'otro'],
  mejora_sin_umbral: ['Mejora (sin error típico)', 'otro'],
  empeora_sin_umbral: ['Empeora (sin error típico)', 'otro'],
  cambio_observado: ['Cambio observado', 'otro'],
  no_comparable: ['No comparable', 'empeora'],
  falta_un_dato: ['Falta un dato', 'otro'],
  sin_datos: ['Sin datos', 'otro'],
}

export const AREA = { fisica: 'Física', tecnica: 'Técnica', tactica: 'Táctica', mental: 'Mental' }

export function ChipTipo({ tipo }) {
  return <span className={`chip ${tipo}`}>{TIPO_DATO[tipo] || tipo}</span>
}

export function Categoria({ c }) {
  return <span className={`cat ${c}`}>{CATEGORIA[c] || c}</span>
}

export function Veredicto({ v }) {
  const [txt, clase] = VEREDICTO[v] || [v, 'otro']
  return <span className={`ver ${clase}`}>{txt}</span>
}

export function num(v, dec = 2) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isInteger(n) ? String(n) : n.toFixed(dec).replace(/\.?0+$/, '')
}

export function valorResultado(r, unidad) {
  if (!r) return '—'
  if (r.nivel) return r.nivel
  if (r.aciertos !== null && r.aciertos !== undefined && r.intentos) return `${r.aciertos}/${r.intentos}`
  return `${num(r.valor)} ${unidad || r.unidad || ''}`
}

export function useCarga(fn, deps) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState(null)
  const recargar = useCallback(() => {
    setError(null)
    return fn().then(setDatos).catch((e) => setError(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { recargar() }, [recargar])
  return { datos, error, recargar, setDatos }
}

export function useAccion() {
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState(null)
  const ejecutar = async (fn) => {
    setOcupado(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(e.message)
    } finally {
      setOcupado(false)
    }
  }
  return { ocupado, error, ejecutar, setError }
}

export function Error({ msg }) {
  return msg ? <div className="error">{msg}</div> : null
}

export function useCatalogo() {
  return useCarga(() => api('/api/pruebas'), [])
}

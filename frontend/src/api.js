const BASE = import.meta.env.VITE_API_URL || ''

export function token() {
  return localStorage.getItem('token')
}

export function guardarToken(t) {
  if (t) localStorage.setItem('token', t)
  else localStorage.removeItem('token')
}

export async function api(ruta, { metodo = 'GET', cuerpo, archivo } = {}) {
  const headers = {}
  if (token()) headers.Authorization = `Bearer ${token()}`
  let body
  if (archivo) {
    body = new FormData()
    body.append('archivo', archivo)
  } else if (cuerpo !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(cuerpo)
  }
  const r = await fetch(BASE + ruta, { method: metodo, headers, body })
  if (r.status === 401) {
    guardarToken(null)
    window.location.href = '/entrar'
    throw new Error('Sesión caducada')
  }
  const datos = r.headers.get('content-type')?.includes('json') ? await r.json() : await r.text()
  if (!r.ok) {
    const det = datos?.detail
    throw new Error(typeof det === 'string' ? det : Array.isArray(det) ? det.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join(' · ') : `Error ${r.status}`)
  }
  return datos
}

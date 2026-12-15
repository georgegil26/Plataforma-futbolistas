import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, guardarToken } from '../api'
import { Error, useAccion } from '../comun'

export default function Entrar() {
  const [modo, setModo] = useState('login')
  const [f, setF] = useState({ email: '', password: '', nombre: '', organizacion: '', tipo: 'individual' })
  const { ocupado, error, ejecutar } = useAccion()
  const navegar = useNavigate()
  const cambiar = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const enviar = (e) => {
    e.preventDefault()
    ejecutar(async () => {
      const r = modo === 'login'
        ? await api('/api/auth/login', { metodo: 'POST', cuerpo: { email: f.email, password: f.password } })
        : await api('/api/auth/registro', { metodo: 'POST', cuerpo: f })
      guardarToken(r.token)
      navegar('/')
    })
  }

  return (
    <div className="centrado tarjeta">
      <h1>{modo === 'login' ? 'Entrar' : 'Crear cuenta'}</h1>
      <p className="suave">Evaluación, diagnóstico y plan de 8 semanas para futbolistas.</p>
      <form onSubmit={enviar} style={{ display: 'grid', gap: '.7rem' }}>
        {modo === 'registro' && (
          <>
            <label>Tu nombre<input required value={f.nombre} onChange={cambiar('nombre')} /></label>
            <label>Organización (tu nombre, club o academia)<input required value={f.organizacion} onChange={cambiar('organizacion')} /></label>
            <label>Tipo
              <select value={f.tipo} onChange={cambiar('tipo')}>
                <option value="individual">Entrenador individual</option>
                <option value="club">Club</option>
                <option value="academia">Academia</option>
              </select>
            </label>
          </>
        )}
        <label>Correo<input type="email" required value={f.email} onChange={cambiar('email')} /></label>
        <label>Contraseña{modo === 'registro' && ' (mínimo 8 caracteres)'}
          <input type="password" required minLength={modo === 'registro' ? 8 : 1} value={f.password} onChange={cambiar('password')} />
        </label>
        <Error msg={error} />
        <button disabled={ocupado}>{modo === 'login' ? 'Entrar' : 'Crear cuenta'}</button>
      </form>
      <p className="suave">
        {modo === 'login' ? '¿No tienes cuenta? ' : '¿Ya tienes cuenta? '}
        <a href="#" onClick={(e) => { e.preventDefault(); setModo(modo === 'login' ? 'registro' : 'login') }}>
          {modo === 'login' ? 'Crear una' : 'Entrar'}
        </a>
      </p>
    </div>
  )
}

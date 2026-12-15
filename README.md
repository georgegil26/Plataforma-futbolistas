# Plataforma de evaluación y desarrollo de futbolistas (MVP)

Web app para pasar de una **evaluación inicial** a un **diagnóstico**, un **plan de 8 semanas** con sesiones,
**mediciones de control** y la **comparación inicial frente a final**, con datos medibles.

Principios que el código respeta siempre:

- **Medición instrumental, conteo y observación van separados** (tablas distintas, etiqueta y color distintos en pantalla).
- **La IA no inventa datos.** Las categorías del diagnóstico salen de reglas explícitas; la IA (Claude) solo explica y
  propone objetivos y plan, y su salida se valida: se descartan objetivos sin resultado inicial, en dirección contraria
  a la mejora o ejercicios que no existen en la biblioteca. Lo que no sale de un dato se muestra como **hipótesis**.
- **El entrenador decide.** Cada punto del diagnóstico se confirma, modifica o rechaza; sin diagnóstico confirmado no hay plan.
- **Comparación honesta.** Solo se comparan resultados de la misma prueba y versión de protocolo; con superficie distinta
  la app no calcula la diferencia física; una mejora menor que el error típico es «sin cambio claro»; en conteos de 10
  hace falta una diferencia de 2 aciertos.
- **Lo no evaluado no es una debilidad**: aparece como «sin evaluar» o «sin referencia».
- **Datos de ejemplo marcados**: el jugador de ejemplo es ficticio y lleva la etiqueta EJEMPLO.

## Estructura

```
backend/   FastAPI + psycopg sobre PostgreSQL 16
  app/sql/001_esquema_v1.sql   esquema del paso 1 (21 tablas)
  app/sql/002_mvp.sql          cambios del MVP (referencias, error típico, mapeo CSV, campos de IA)
  app/catalogo.py              capacidades, pruebas (protocolos v1.0), ejercicios base
  app/logica.py                agregación de intentos, consolidación y comparación
  app/reglas.py                diagnóstico por reglas
  app/planificador.py          objetivos y plan por reglas
  app/ia.py                    explicación y plan con Claude (opcional)
  app/importador.py            importación del CSV largo de sensores
  tests/test_flujo.py          prueba de extremo a extremo contra PostgreSQL
frontend/  React (Vite) + Recharts
ejemplos/  CSV de ejemplo (ficticio) en el formato largo
```

## Arrancar con Docker

```bash
cp .env.ejemplo .env      # pon un JWT_SECRET y, si quieres IA, tu ANTHROPIC_API_KEY
docker compose up --build
```

Abre http://localhost:8080, crea una cuenta y pulsa **Cargar jugador de ejemplo** para recorrer el flujo.

## Arrancar en local (desarrollo)

Necesitas Python 3.12+, Node 20+ y PostgreSQL 16.

```bash
# Base de datos
createuser -P futbol          # contraseña: futbol
createdb -O futbol futbol

# API (crea las tablas y el catálogo al arrancar)
cd backend
pip install -r requirements.txt
export DATABASE_URL=postgresql://futbol:futbol@localhost:5432/futbol
export ANTHROPIC_API_KEY=...  # opcional
uvicorn app.main:app --reload --port 8000

# Web (en otra terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173 (redirige /api a :8000)
```

Documentación interactiva de la API: http://localhost:8000/docs

### Pruebas

```bash
createdb -O futbol futbol_test
cd backend && python -m pytest -q
```

## Flujo

1. **Jugador**: ficha con código (el `jugador_id` de los CSV), posición, pierna, experiencia, estatura y peso con fecha.
2. **Evaluación** (inicial, intermedia, final o libre) con superficie y condiciones. Los datos entran de tres formas:
   - **CSV de sensores** (validar primero, luego importar).
   - **Intentos a mano** (cronómetro, cinta): la app aplica la regla de la prueba (mejor, media, media de los 3 mejores…).
   - **Conteos** de técnica (aciertos sobre intentos fijos) y **observaciones** de táctica y mental (situaciones y rúbrica 1–4).
   Cada intento queda guardado y se puede anular (salida falsa) y el resultado se recalcula.
3. **Diagnóstico**: reglas → fortaleza, con margen, a mejorar, sin evaluar o sin referencia, con la regla visible
   y prioridad según la posición. La IA explica y propone. El entrenador confirma, modifica o rechaza.
4. **Plan de 8 semanas**: objetivos atados a una prueba y a su resultado inicial, semanas con enfoque, sesiones con
   ejercicios (calentamiento, principal, complementario, vuelta a la calma). Cada sesión se registra (estado, RPE, notas
   y resultado por ejercicio).
5. **Progreso**: comparación entre dos evaluaciones, objetivos alcanzados y curvas S0–S8 por prueba.

## Ajustes que tiene que hacer el entrenador

- **Valores de referencia** (Ajustes): sin ellos, las mediciones físicas salen como «sin referencia». La app no trae
  normas inventadas; cada referencia guarda su fuente.
- **Error típico** por prueba: se fija a mano o con prueba–reprueba (`POST /api/error-tipico/prueba-reprueba`).
  Sin él, la comparación dice «mejora (sin error típico)».

## Formato del CSV de sensores

UTF-8, coma como separador, punto decimal, fecha ISO 8601 con zona horaria. Una fila por intento y métrica:

| Columna | Obligatoria | Ejemplo |
|---|---|---|
| jugador_id | sí | DEMO-01 |
| fecha_hora | sí | 2026-12-16T10:30:00-05:00 |
| prueba | sí | SPRINT_30, CMJ, REACCION_SIMPLE, T505, SALTO_H, RSA_6x30… |
| protocolo_version | sí | 1.0 |
| intento | sí | 1 |
| metrica | sí | tiempo_0_10, vel_max, altura, tiempo_reaccion… |
| valor | sí | 1.92 |
| unidad | sí | s, ms, cm, km/h, m/s2, kg, % |
| lado | en pruebas por lado | izq / der |
| dispositivo | sí | modelo y número de serie |
| firmware, superficie, condiciones, valido (1/0), notas | no | |

`SPRINT_30` reparte sus métricas: `vel_max` y `tiempo_20_30` van a «velocidad máxima»; `tiempo_0_5`, `tiempo_0_10`
y `acel_max` a «aceleración». El mapeo está en la tabla `prueba` (`codigo_csv`, `lado_csv`, `metricas`).
Si tus sensores exportan otro formato, se añade un traductor en `importador.py`: hace falta un archivo real de cada dispositivo.

## IA

Con `ANTHROPIC_API_KEY` definida, el diagnóstico usa `claude-opus-5-5` (configurable con `IA_MODELO`) con salida
estructurada en JSON y respaldo automático del servidor si el modelo declina. Sin clave, o si la llamada falla,
la app genera la propuesta por reglas y lo dice en pantalla.

-- Organizaciones y usuarios (multiusuario)
CREATE TABLE organizacion (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  nombre      text NOT NULL,
  tipo        text NOT NULL CHECK (tipo IN ('individual','club','academia')),
  creado_en   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE usuario (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email          text NOT NULL UNIQUE,
  nombre         text NOT NULL,
  hash_password  text NOT NULL,
  creado_en      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE membresia (
  organizacion_id uuid NOT NULL REFERENCES organizacion(id) ON DELETE CASCADE,
  usuario_id      uuid NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
  rol             text NOT NULL CHECK (rol IN ('admin','entrenador','evaluador','padre','jugador')),
  PRIMARY KEY (organizacion_id, usuario_id)
);

-- Jugadores
CREATE TABLE jugador (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organizacion_id      uuid NOT NULL REFERENCES organizacion(id),
  codigo               text NOT NULL,              -- jugador_id del CSV
  nombre               text NOT NULL,
  foto_url             text,
  fecha_nacimiento     date NOT NULL,
  pierna_dominante     text CHECK (pierna_dominante IN ('izq','der','ambas')),
  posicion_principal   text NOT NULL,
  posiciones_secundarias text[] NOT NULL DEFAULT '{}',
  club                 text,
  categoria            text,
  anios_experiencia    int,
  sesiones_semana      int,
  objetivos            text,
  creado_en            timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organizacion_id, codigo)
);

-- Estatura y peso cambian: se guardan con fecha
CREATE TABLE antropometria (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  jugador_id  uuid NOT NULL REFERENCES jugador(id) ON DELETE CASCADE,
  fecha       date NOT NULL,
  estatura_cm numeric(5,1),
  peso_kg     numeric(5,1)
);

-- Catálogo de capacidades y pruebas
CREATE TABLE capacidad (
  id     serial PRIMARY KEY,
  area   text NOT NULL CHECK (area IN ('fisica','tecnica','tactica','mental')),
  codigo text NOT NULL UNIQUE,                     -- p. ej. VEL_MAX
  nombre text NOT NULL
);

CREATE TABLE prueba (
  id                 serial PRIMARY KEY,
  capacidad_id       int  NOT NULL REFERENCES capacidad(id),
  codigo             text NOT NULL,                -- p. ej. SPRINT_30
  version            text NOT NULL,                -- versión del protocolo
  nombre             text NOT NULL,
  tipo_dato          text NOT NULL CHECK (tipo_dato IN ('instrumental','conteo','observacion','autopercepcion')),
  protocolo          text NOT NULL,                -- descripción completa
  intentos           int,
  regla_agregacion   text CHECK (regla_agregacion IN ('mejor','media','media_3_mejores','media_sin_peor','unico','suma')),
  metrica_principal  text NOT NULL,
  unidad             text NOT NULL,
  mayor_es_mejor     boolean NOT NULL,             -- tiempo: false; velocidad: true
  error_tipico       numeric,                      -- cambio mínimo real
  activa             boolean NOT NULL DEFAULT true,
  UNIQUE (codigo, version)
);

-- Ejecución de una evaluación (inicial, intermedia, final)
CREATE TABLE evaluacion (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  jugador_id   uuid NOT NULL REFERENCES jugador(id),
  plan_id      uuid,                               -- FK añadida abajo
  tipo         text NOT NULL CHECK (tipo IN ('inicial','intermedia','final','libre')),
  semana_plan  int,
  fecha        date NOT NULL,
  superficie   text,
  condiciones  text,
  evaluador_id uuid REFERENCES usuario(id),
  creado_en    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE dispositivo (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organizacion_id uuid NOT NULL REFERENCES organizacion(id),
  identificador   text NOT NULL,                   -- columna "dispositivo" del CSV
  tipo            text NOT NULL,                   -- sensor, app_reaccion, fotocelulas
  UNIQUE (organizacion_id, identificador)
);

-- Cada intento y cada métrica (equivale a una fila del CSV)
CREATE TABLE medicion (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluacion_id  uuid REFERENCES evaluacion(id) ON DELETE CASCADE,
  jugador_id     uuid NOT NULL REFERENCES jugador(id),
  prueba_id      int  NOT NULL REFERENCES prueba(id),
  fecha_hora     timestamptz NOT NULL,
  intento        int  NOT NULL,
  metrica        text NOT NULL,
  valor          numeric NOT NULL,
  unidad         text NOT NULL,
  lado           text CHECK (lado IN ('izq','der')),
  dispositivo_id uuid REFERENCES dispositivo(id),
  firmware       text,
  valido         boolean NOT NULL DEFAULT true,
  origen         text NOT NULL CHECK (origen IN ('sensor_csv','manual','app')),
  importacion_id uuid,                             -- lote de importación
  notas          text
);

-- Observaciones (táctica, mental): separadas de las mediciones
CREATE TABLE observacion (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluacion_id   uuid REFERENCES evaluacion(id) ON DELETE CASCADE,
  jugador_id      uuid NOT NULL REFERENCES jugador(id),
  prueba_id       int  NOT NULL REFERENCES prueba(id),
  fecha           date NOT NULL,
  contexto        text NOT NULL,                   -- partido, 7v7, entrenamiento
  situaciones     int,                             -- total observadas
  correctas       int,
  nivel_rubrica   int CHECK (nivel_rubrica BETWEEN 1 AND 4),
  evaluador_id    uuid NOT NULL REFERENCES usuario(id),
  evidencia_url   text,
  comentario      text,
  CHECK (correctas IS NULL OR correctas <= situaciones)
);

-- Resultado consolidado por prueba en una evaluación (lo que se compara)
CREATE TABLE resultado (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluacion_id   uuid NOT NULL REFERENCES evaluacion(id) ON DELETE CASCADE,
  prueba_id       int  NOT NULL REFERENCES prueba(id),
  valor           numeric,
  unidad          text,
  aciertos        int,
  intentos        int,
  nivel           text,                             -- etiqueta de desempeño
  tipo_dato       text NOT NULL CHECK (tipo_dato IN ('instrumental','conteo','observacion','autopercepcion')),
  observaciones   text,
  evidencia_url   text,
  UNIQUE (evaluacion_id, prueba_id)
);

-- Diagnóstico: reglas + texto de IA, con revisión del entrenador
CREATE TABLE diagnostico (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  jugador_id     uuid NOT NULL REFERENCES jugador(id),
  evaluacion_id  uuid NOT NULL REFERENCES evaluacion(id),
  estado         text NOT NULL CHECK (estado IN ('borrador','confirmado','rechazado')),
  generado_por   text NOT NULL CHECK (generado_por IN ('reglas','ia','entrenador')),
  modelo_ia      text,
  revisado_por   uuid REFERENCES usuario(id),
  revisado_en    timestamptz,
  creado_en      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE diagnostico_item (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  diagnostico_id  uuid NOT NULL REFERENCES diagnostico(id) ON DELETE CASCADE,
  capacidad_id    int  NOT NULL REFERENCES capacidad(id),
  categoria       text NOT NULL CHECK (categoria IN ('fortaleza','mejora','potencial','limitante','sin_evaluar')),
  prioridad       int,
  base            text NOT NULL CHECK (base IN ('medicion','observacion','hipotesis')),
  explicacion     text,                            -- por qué importa en su posición
  resultado_ids   uuid[] NOT NULL DEFAULT '{}',    -- datos que lo sustentan
  decision_entrenador text CHECK (decision_entrenador IN ('confirmado','modificado','rechazado'))
);

-- Plan de desarrollo
CREATE TABLE plan (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  jugador_id         uuid NOT NULL REFERENCES jugador(id),
  diagnostico_id     uuid REFERENCES diagnostico(id),
  nombre             text NOT NULL,
  objetivo_general   text NOT NULL,
  fecha_inicio       date NOT NULL,
  semanas            int  NOT NULL DEFAULT 8,
  sesiones_semana    int  NOT NULL,
  estado             text NOT NULL CHECK (estado IN ('borrador','activo','terminado','cancelado')),
  creado_por         uuid REFERENCES usuario(id)
);
ALTER TABLE evaluacion ADD FOREIGN KEY (plan_id) REFERENCES plan(id);

-- Objetivos cuantitativos atados a una prueba
CREATE TABLE objetivo (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_id               uuid NOT NULL REFERENCES plan(id) ON DELETE CASCADE,
  prueba_id             int  NOT NULL REFERENCES prueba(id),
  resultado_inicial_id  uuid NOT NULL REFERENCES resultado(id),
  valor_objetivo        numeric NOT NULL,
  semanas_control       int[] NOT NULL DEFAULT '{0,2,4,6,8}',
  descripcion           text
);

CREATE TABLE semana (
  id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_id  uuid NOT NULL REFERENCES plan(id) ON DELETE CASCADE,
  numero   int  NOT NULL CHECK (numero >= 1),
  enfoque  text,
  UNIQUE (plan_id, numero)
);

CREATE TABLE sesion (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  semana_id        uuid NOT NULL REFERENCES semana(id) ON DELETE CASCADE,
  numero           int  NOT NULL,
  nombre           text NOT NULL,
  fecha_prevista   date,
  objetivo         text,
  duracion_min     int,
  estado           text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','realizada','incompleta','cancelada')),
  rpe              int CHECK (rpe BETWEEN 0 AND 10),  -- esfuerzo percibido
  notas            text
);

-- Biblioteca de ejercicios (compartida o propia de la organización)
CREATE TABLE ejercicio (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organizacion_id  uuid REFERENCES organizacion(id),   -- NULL = biblioteca común
  nombre           text NOT NULL,
  descripcion      text NOT NULL,
  capacidad_ids    int[] NOT NULL,
  material         text,
  dificultad       int CHECK (dificultad BETWEEN 1 AND 5),
  criterios        text,                                -- ejecución correcta
  variaciones      text,
  posiciones       text[] NOT NULL DEFAULT '{}',
  edad_minima      int,
  video_url        text
);

CREATE TABLE sesion_ejercicio (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  sesion_id        uuid NOT NULL REFERENCES sesion(id) ON DELETE CASCADE,
  ejercicio_id     uuid NOT NULL REFERENCES ejercicio(id),
  bloque           text NOT NULL CHECK (bloque IN ('calentamiento','principal','complementario','vuelta_calma')),
  orden            int  NOT NULL,
  series           int,
  repeticiones     int,
  duracion_min     int,
  recuperacion_s   int,
  indicador        text,                                -- qué se registra
  estado           text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','realizado','incompleto')),
  resultado_valor  numeric,
  resultado_unidad text,
  notas            text
);

-- Trazabilidad de importaciones de CSV
CREATE TABLE importacion (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organizacion_id  uuid NOT NULL REFERENCES organizacion(id),
  archivo          text NOT NULL,
  filas_ok         int NOT NULL DEFAULT 0,
  filas_error      int NOT NULL DEFAULT 0,
  errores          jsonb,
  importado_por    uuid REFERENCES usuario(id),
  importado_en     timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE medicion ADD FOREIGN KEY (importacion_id) REFERENCES importacion(id);

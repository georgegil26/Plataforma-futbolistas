-- Cambios del MVP sobre el esquema v1 (paso 1)

-- Jugadores de ejemplo: nunca se confunden con datos reales
ALTER TABLE jugador ADD COLUMN es_demo boolean NOT NULL DEFAULT false;

-- Cómo se mapea cada fila del CSV de sensores a una prueba del catálogo
ALTER TABLE prueba ADD COLUMN codigo_csv text;          -- columna "prueba" del CSV
ALTER TABLE prueba ADD COLUMN lado_csv   text CHECK (lado_csv IN ('izq','der'));
ALTER TABLE prueba ADD COLUMN metricas   text[] NOT NULL DEFAULT '{}';  -- vacío = todas las métricas no asignadas
ALTER TABLE prueba ADD COLUMN orden      int NOT NULL DEFAULT 0;

-- Error típico propio de cada organización (prueba–reprueba)
CREATE TABLE error_tipico (
  organizacion_id uuid NOT NULL REFERENCES organizacion(id) ON DELETE CASCADE,
  prueba_id       int  NOT NULL REFERENCES prueba(id),
  valor           numeric NOT NULL CHECK (valor >= 0),
  fuente          text NOT NULL,                  -- cómo se obtuvo
  actualizado_en  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (organizacion_id, prueba_id)
);

-- Valores de referencia que fija el entrenador (la app no trae normas inventadas)
CREATE TABLE referencia (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organizacion_id uuid NOT NULL REFERENCES organizacion(id) ON DELETE CASCADE,
  prueba_id       int  NOT NULL REFERENCES prueba(id),
  posicion        text,                           -- NULL = todas
  edad_min        int,
  edad_max        int,
  umbral_bajo     numeric NOT NULL,               -- peor que esto: a mejorar
  umbral_alto     numeric NOT NULL,               -- mejor que esto: fortaleza
  fuente          text NOT NULL                   -- de dónde sale el valor
);

-- Diagnóstico: texto de IA y decisiones del entrenador
ALTER TABLE diagnostico ADD COLUMN resumen_ia   text;
ALTER TABLE diagnostico ADD COLUMN propuesta    jsonb;      -- objetivos y plan propuestos
ALTER TABLE diagnostico ADD COLUMN error_ia     text;
ALTER TABLE diagnostico ADD COLUMN comentario   text;

ALTER TABLE diagnostico_item DROP CONSTRAINT diagnostico_item_categoria_check;
ALTER TABLE diagnostico_item ADD CONSTRAINT diagnostico_item_categoria_check
  CHECK (categoria IN ('fortaleza','mejora','potencial','limitante','sin_evaluar','sin_referencia'));
ALTER TABLE diagnostico_item ADD COLUMN regla           text;   -- regla que produjo la categoría
ALTER TABLE diagnostico_item ADD COLUMN hipotesis_ia    text;   -- siempre marcada como hipótesis
ALTER TABLE diagnostico_item ADD COLUMN categoria_entrenador text
  CHECK (categoria_entrenador IN ('fortaleza','mejora','potencial','limitante','sin_evaluar','sin_referencia'));
ALTER TABLE diagnostico_item ADD COLUMN comentario_entrenador text;

ALTER TABLE plan ADD COLUMN generado_por text NOT NULL DEFAULT 'entrenador'
  CHECK (generado_por IN ('reglas','ia','entrenador'));

-- La comparación necesita saber qué resultado es de qué evaluación sin pasar por el plan
CREATE INDEX ON medicion (evaluacion_id, prueba_id);
CREATE INDEX ON resultado (evaluacion_id);
CREATE INDEX ON evaluacion (jugador_id, fecha);
CREATE INDEX ON observacion (evaluacion_id, prueba_id);

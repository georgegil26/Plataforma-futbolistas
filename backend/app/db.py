import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import catalogo

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://futbol:futbol@localhost:5432/futbol")
SQL_DIR = Path(__file__).parent / "sql"


def conectar():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def get_db():
    """Dependencia de FastAPI: una transacción por petición."""
    with conectar() as conn:
        yield conn  # psycopg confirma al salir sin error y revierte si hay excepción


def migrar(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migracion (archivo text PRIMARY KEY, "
                 "aplicado_en timestamptz NOT NULL DEFAULT now())")
    hechos = {r["archivo"] for r in conn.execute("SELECT archivo FROM schema_migracion")}
    for f in sorted(SQL_DIR.glob("*.sql")):
        if f.name not in hechos:
            conn.execute(f.read_text())
            conn.execute("INSERT INTO schema_migracion (archivo) VALUES (%s)", (f.name,))
    sembrar_catalogo(conn)
    conn.commit()


def sembrar_catalogo(conn):
    for codigo, area, nombre in catalogo.CAPACIDADES:
        conn.execute("INSERT INTO capacidad (codigo, area, nombre) VALUES (%s,%s,%s) "
                     "ON CONFLICT (codigo) DO UPDATE SET nombre = EXCLUDED.nombre", (codigo, area, nombre))
    caps = {r["codigo"]: r["id"] for r in conn.execute("SELECT id, codigo FROM capacidad")}
    for orden, p in enumerate(catalogo.PRUEBAS):
        conn.execute(
            """INSERT INTO prueba (capacidad_id, codigo, version, nombre, tipo_dato, protocolo, intentos,
                   regla_agregacion, metrica_principal, unidad, mayor_es_mejor, codigo_csv, lado_csv,
                   metricas, orden)
               VALUES (%s,%s,'1.0',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (codigo, version) DO UPDATE SET nombre = EXCLUDED.nombre,
                   protocolo = EXCLUDED.protocolo, codigo_csv = EXCLUDED.codigo_csv,
                   lado_csv = EXCLUDED.lado_csv, metricas = EXCLUDED.metricas, orden = EXCLUDED.orden""",
            (caps[p["capacidad"]], p["codigo"], p["nombre"], p["tipo_dato"], p["protocolo"], p["intentos"],
             p["regla_agregacion"], p["metrica_principal"], p["unidad"], p["mayor_es_mejor"],
             p["codigo_csv"], p["lado_csv"], p["metricas"], orden))
    if conn.execute("SELECT count(*) AS n FROM ejercicio WHERE organizacion_id IS NULL").fetchone()["n"] == 0:
        for nombre, desc, capacidades, material, dif, criterios, edad in catalogo.EJERCICIOS:
            conn.execute(
                "INSERT INTO ejercicio (nombre, descripcion, capacidad_ids, material, dificultad, criterios, "
                "edad_minima) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (nombre, desc, [caps[c] for c in capacidades], material, dif, criterios, edad))


__all__ = ["conectar", "get_db", "migrar", "Jsonb"]

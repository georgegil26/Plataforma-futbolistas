"""Prueba de extremo a extremo contra PostgreSQL real.

Necesita una base vacía en TEST_DATABASE_URL (por defecto postgresql://futbol:futbol@localhost:5432/futbol_test).
"""
import os
import uuid
from datetime import date

import psycopg
import pytest

URL = os.environ.get("TEST_DATABASE_URL", "postgresql://futbol:futbol@localhost:5432/futbol_test")
os.environ["DATABASE_URL"] = URL
os.environ.pop("ANTHROPIC_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.logica import agregar  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def cliente():
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    with TestClient(app) as c:
        yield c


def registrar(cliente, nombre="Entrenador"):
    r = cliente.post("/api/auth/registro", json={"email": f"{uuid.uuid4().hex[:8]}@ejemplo.com", "nombre": nombre,
                                                 "password": "secreto123", "organizacion": f"Org {nombre}"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_agregacion():
    assert agregar([1.9, 1.85, 1.95], "mejor", False) == 1.85
    assert agregar([30, 34, 32, 35, 31], "media_3_mejores", True) == pytest.approx(33.667, 0.001)
    assert agregar([250, 260, 400], "media_sin_peor", False) == 255
    assert agregar([], "mejor", True) is None


def test_flujo_completo(cliente):
    h = registrar(cliente)
    jid = cliente.post("/api/demo", headers=h).json()["jugador_id"]
    j = cliente.get(f"/api/jugadores/{jid}", headers=h).json()
    assert j["es_demo"] is True
    assert [e["tipo"] for e in j["evaluaciones"]] == ["inicial", "intermedia", "final"]
    inicial = j["evaluaciones"][0]["id"]

    ev = cliente.get(f"/api/evaluaciones/{inicial}", headers=h).json()
    codigos = {r["codigo"]: r for r in ev["resultados"]}
    assert {"SPRINT_30", "SPRINT_30_VMAX", "CMJ", "REACCION_SIMPLE", "T505_IZQ", "SALTO_H_DER",
            "CONTROL_ORIENTADO", "OBS_DESMARQUES"} <= set(codigos)
    assert codigos["SPRINT_30"]["tipo_dato"] == "instrumental"
    assert codigos["OBS_DESMARQUES"]["tipo_dato"] == "observacion"
    assert codigos["CONTROL_ORIENTADO"]["aciertos"] == 5

    # Diagnóstico por reglas (sin IA)
    d = cliente.post(f"/api/evaluaciones/{inicial}/diagnostico", json={"usar_ia": True}, headers=h).json()
    assert d["estado"] == "borrador" and "IA no configurada" in d["error_ia"]
    items = {i["capacidad"]: i for i in d["items"]}
    assert items["CONTROL_ORIENTADO"]["categoria"] == "potencial"      # 5/10 = 50 %
    assert items["PASE_CORTO"]["categoria"] == "mejora"                # 4/10 izquierda
    assert items["VEL_MAX"]["categoria"] == "sin_referencia"           # no hay referencia del entrenador
    assert items["POTENCIA_H"]["categoria"] == "mejora"                # asimetría > 10 %
    assert items["RES_AEROBICA"]["categoria"] == "sin_evaluar"
    assert items["DESMARQUES"]["base"] == "observacion"

    # El entrenador sube velocidad máxima a prioridad 1 y rechaza un ítem
    d = cliente.put(f"/api/diagnosticos/{d['id']}/items/{items['VEL_MAX']['id']}", headers=h,
                    json={"decision": "modificado", "categoria": "mejora", "prioridad": 1,
                          "comentario": "Prioridad del jugador"}).json()
    d = cliente.put(f"/api/diagnosticos/{d['id']}/items/{items['PASE_CORTO']['id']}", headers=h,
                    json={"decision": "rechazado"}).json()
    # plan sin confirmar: no se puede
    r = cliente.post(f"/api/diagnosticos/{d['id']}/plan", json={"fecha_inicio": "2026-01-05"}, headers=h)
    assert r.status_code == 409
    d = cliente.post(f"/api/diagnosticos/{d['id']}/propuesta", json={"usar_ia": False}, headers=h).json()
    d = cliente.post(f"/api/diagnosticos/{d['id']}/cerrar", json={"estado": "confirmado"}, headers=h).json()
    assert d["estado"] == "confirmado" and d["revisor"] == "Entrenador"
    prop = d["propuesta"]
    assert prop["generado_por"] == "reglas"
    assert any(o["prueba"] == "SPRINT_30_VMAX" for o in prop["objetivos"])
    assert not any(o["prueba"].startswith("PASE_CORTO") for o in prop["objetivos"])

    plan = cliente.post(f"/api/diagnosticos/{d['id']}/plan", json={"fecha_inicio": "2026-01-05"}, headers=h).json()
    assert len(plan["semanas"]) == 8 and all(len(s["sesiones"]) == 3 for s in plan["semanas"])
    assert plan["objetivos"]
    ses = plan["semanas"][0]["sesiones"][0]
    plan = cliente.put(f"/api/sesiones/{ses['id']}", headers=h, json={
        "estado": "realizada", "rpe": 6, "notas": "Bien",
        "ejercicios": [{"id": e["id"], "estado": "realizado"} for e in ses["ejercicios"]]}).json()
    assert plan["cumplimiento"]["realizadas"] == 1

    comp = cliente.get(f"/api/jugadores/{jid}/comparacion", headers=h).json()
    filas = {f["codigo"]: f for f in comp["filas"]}
    assert comp["inicial"]["tipo"] == "inicial" and comp["final"]["tipo"] == "final"
    assert filas["CONTROL_ORIENTADO"]["veredicto"] == "mejora"           # 5 -> 8
    assert filas["DEFINICION_IZQ"]["veredicto"] == "sin_cambio_claro"    # 3 -> 4
    assert filas["SPRINT_30_VMAX"]["veredicto"] in ("mejora_sin_umbral", "empeora_sin_umbral", "sin_cambio")
    assert filas["OBS_DESMARQUES"]["veredicto"] == "cambio_observado"
    assert comp["objetivos"]

    series = cliente.get(f"/api/jugadores/{jid}/series", headers=h).json()
    assert len(next(s for s in series if s["codigo"] == "CMJ")["puntos"]) == 3


def test_error_tipico_cambia_veredicto(cliente):
    h = registrar(cliente, "ET")
    jid = cliente.post("/api/demo", headers=h).json()["jugador_id"]
    p = next(p for p in cliente.get("/api/pruebas", headers=h).json() if p["codigo"] == "CMJ")
    cliente.put(f"/api/pruebas/{p['id']}/error-tipico", json={"valor": 50, "fuente": "prueba"}, headers=h)
    filas = {f["codigo"]: f for f in cliente.get(f"/api/jugadores/{jid}/comparacion", headers=h).json()["filas"]}
    assert filas["CMJ"]["veredicto"] == "sin_cambio_claro"


def test_importacion_csv_y_errores(cliente):
    h = registrar(cliente, "CSV")
    j = cliente.post("/api/jugadores", headers=h, json={
        "codigo": "J1", "nombre": "Prueba", "fecha_nacimiento": "2010-03-01", "posicion_principal": "extremo"}).json()
    ev = cliente.post(f"/api/jugadores/{j['id']}/evaluaciones", headers=h,
                      json={"tipo": "inicial", "fecha": str(date.today())}).json()
    cab = ("jugador_id,fecha_hora,prueba,protocolo_version,intento,metrica,valor,unidad,lado,dispositivo,firmware,"
           "superficie,condiciones,valido,notas\n")
    filas = [
        "J1,2026-12-16T10:30:00-05:00,SPRINT_30,1.0,1,tiempo_0_10,1.90,s,,S1,,natural,,1,",
        "J1,2026-12-16T10:33:00-05:00,SPRINT_30,1.0,2,tiempo_0_10,1.85,s,,S1,,natural,,1,",
        "J1,2026-12-16T10:36:00-05:00,SPRINT_30,1.0,3,tiempo_0_10,1.70,s,,S1,,natural,,0,salida falsa",
        "J1,2026-12-16T10:33:00-05:00,SPRINT_30,1.0,2,vel_max,\"26,1\",km/h,,S1,,natural,,1,",   # coma decimal
        "J9,2026-12-16T10:33:00-05:00,CMJ,1.0,1,altura,30,cm,,S1,,natural,,1,",                 # jugador inexistente
        "J1,2026-12-16T10:33:00,CMJ,1.0,1,altura,30,cm,,S1,,natural,,1,",                       # sin zona horaria
        "J1,2026-12-16T10:33:00-05:00,T505,1.0,1,tiempo,2.5,s,,S1,,natural,,1,",                # falta lado
        "J1,2026-12-16T10:33:00-05:00,CMJ,1.0,1,altura,0.30,m,,S1,,natural,,1,",                # unidad incorrecta
    ]
    csv = (cab + "\n".join(filas)).encode()
    val = cliente.post(f"/api/evaluaciones/{ev['id']}/importar?solo_validar=true", headers=h,
                       files={"archivo": ("a.csv", csv, "text/csv")}).json()
    assert val["filas_ok"] == 3 and val["filas_error"] == 5
    assert cliente.get(f"/api/evaluaciones/{ev['id']}", headers=h).json()["mediciones"] == []  # validar no guarda
    res = cliente.post(f"/api/evaluaciones/{ev['id']}/importar", headers=h,
                       files={"archivo": ("a.csv", csv, "text/csv")}).json()
    assert res["filas_ok"] == 3
    det = cliente.get(f"/api/evaluaciones/{ev['id']}", headers=h).json()
    sprint = next(r for r in det["resultados"] if r["codigo"] == "SPRINT_30")
    assert sprint["valor"] == 1.85          # el intento anulado (1.70) no cuenta
    assert det["superficie"] == "natural"
    dup = cliente.post(f"/api/evaluaciones/{ev['id']}/importar", headers=h,
                       files={"archivo": ("a.csv", csv, "text/csv")}).json()
    assert dup["filas_ok"] == 0


def test_aislamiento_entre_organizaciones(cliente):
    a, b = registrar(cliente, "A"), registrar(cliente, "B")
    jid = cliente.post("/api/demo", headers=a).json()["jugador_id"]
    assert cliente.get(f"/api/jugadores/{jid}", headers=b).status_code == 404
    assert all(j["id"] != jid for j in cliente.get("/api/jugadores", headers=b).json())

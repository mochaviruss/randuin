"""Tests de GET /api/metricas, la vista de metricas de la EFT (2.3 y prueba 7 de 4.5): con clave devuelve 200 con las metricas que pide el
enunciado (uso por hora, disponibilidad, latencia p50 y p95, errores, version y fecha del modelo) y sin clave devuelve 401. Los numeros
salen de la tabla de predicciones, del estado de las piezas y de los contadores de la API; aqui se comprueba que existan, que sean
coherentes y que reflejen la prediccion que se acaba de hacer (el docente lo mira durante la defensa).

Corren contra una base real (TEST_DB_URL), igual que test_ep3.py, cuyas piezas reutilizan.
"""
import os

import pytest
from fastapi.testclient import TestClient

from test_ep3 import CLAVE, api, entrada, modelo_falso  # noqa: F401  (api es un fixture)


pytestmark = pytest.mark.skipif(not os.getenv("TEST_DB_URL"), reason="sin base de prueba (TEST_DB_URL)")


# --------------------------------------------------------------------------------------------------------------- prueba 7 de la EFT
def test_prueba_7_metricas_sin_clave_da_401(api):
    c, _, _ = api
    for cabeceras in ({}, {"X-API-Key": "clave-equivocada"}, {"X-API-Key": ""}):
        assert c.get("/api/metricas", headers=cabeceras).status_code == 401


def test_prueba_7_metricas_con_clave_da_200_con_todas_las_metricas_de_2_3(api):
    c, _, _ = api
    r = c.get("/api/metricas", headers=CLAVE)
    assert r.status_code == 200
    m = r.json()
    # uso: predicciones por hora de las ultimas 24 horas
    assert len(m["uso_por_hora"]) == 24 and all({"hora", "predicciones"} <= set(h) for h in m["uso_por_hora"])
    # disponibilidad: base, SageMaker, cola y LLM, cada una por separado
    assert set(m["disponibilidad"]["piezas"]) == {"base", "sagemaker", "cola", "llm"}
    assert m["disponibilidad"]["estado"] in ("ok", "degradado", "caido")
    # latencia: p50 y p95 (y p99)
    assert {"p50", "p95", "p99"} <= set(m["latencia_ms"])
    # errores: tasa de errores y de respuestas por la reserva o con el resumen degradado
    assert {"tasa_errores_pct", "errores_5xx", "pct_reserva", "pct_resumen_degradado"} <= set(m["errores"])
    # modelo: version en uso y fecha de entrenamiento
    assert {"version", "entrenado_en"} <= set(m["modelo"])
    # lo que ya mostraba el dashboard del caso sigue ahi
    assert {"evaluadas", "por_decision", "bloqueo_por_dia", "en_cola_de_revision"} <= set(m)


# ------------------------------------------------------------------------------------------------- refleja la prediccion recien hecha
def test_la_vista_refleja_la_prediccion_recien_hecha(api, monkeypatch):
    c, main, _ = api
    monkeypatch.setattr(main, "pedir_al_modelo", modelo_falso(0.95))
    antes = c.get("/api/metricas?horas=24", headers=CLAVE).json()
    r = c.post("/api/predict", json=entrada(), headers=CLAVE)
    assert r.status_code == 200
    despues = c.get("/api/metricas?horas=24", headers=CLAVE).json()
    assert despues["evaluadas"] == antes["evaluadas"] + 1
    assert despues["uso_por_hora"][-1]["predicciones"] == antes["uso_por_hora"][-1]["predicciones"] + 1     # la hora actual es la ultima
    assert despues["errores"]["peticiones_predict"] == antes["errores"]["peticiones_predict"] + 1


def test_el_uso_por_hora_siempre_trae_24_horas_en_orden(api):
    c, _, _ = api
    horas = [h["hora"] for h in c.get("/api/metricas", headers=CLAVE).json()["uso_por_hora"]]
    assert len(horas) == 24 and horas == sorted(horas) and len(set(horas)) == 24


# ------------------------------------------------------------------------------------------------------------------ tasa de errores
def test_un_error_de_servidor_en_predict_sube_la_tasa_de_errores(api, monkeypatch):
    _, main, _ = api

    def falla(*a, **k):
        raise RuntimeError("falla de prueba")

    monkeypatch.setattr(main, "_evaluar", falla)
    cliente = TestClient(main.app, raise_server_exceptions=False)          # para recibir el 500 en vez de la excepcion
    antes = dict(main.CONTADORES)
    assert cliente.post("/api/predict", json=entrada(), headers=CLAVE).status_code == 500
    assert main.CONTADORES["predict_5xx"] == antes["predict_5xx"] + 1
    assert main.CONTADORES["predict"] == antes["predict"] + 1
    m = cliente.get("/api/metricas", headers=CLAVE).json()["errores"]
    assert m["errores_5xx"] >= 1 and m["tasa_errores_pct"] > 0


def test_un_422_cuenta_como_error_de_cliente_y_no_como_error_del_sistema(api):
    c, main, _ = api
    antes = dict(main.CONTADORES)
    assert c.post("/api/predict", json={"usuario_id": "x"}, headers=CLAVE).status_code == 422
    assert main.CONTADORES["predict_4xx"] == antes["predict_4xx"] + 1
    assert main.CONTADORES["predict_5xx"] == antes["predict_5xx"]


def test_los_porcentajes_de_reserva_y_de_resumen_degradado(monkeypatch):
    from app import main
    monkeypatch.setitem(main.CONTADORES, "predict", 200)
    monkeypatch.setitem(main.CONTADORES, "predict_5xx", 3)
    e = main._errores(evaluadas=100, origen={"modelo": 86, "reserva": 14},
                      por_llm={"no_aplica": 60, "listo": 30, "degradado": 10})
    assert e["pct_reserva"] == 14.0
    assert e["pct_resumen_degradado"] == 25.0           # 10 degradados de los 40 que llevaban resumen
    assert e["tasa_errores_pct"] == 1.5                  # 3 de 200
    sin_datos = main._errores(evaluadas=0, origen={}, por_llm={})
    assert sin_datos["pct_reserva"] == 0.0 and sin_datos["pct_resumen_degradado"] == 0.0


# --------------------------------------------------------------------------------------------------------------------------- modelo
@pytest.mark.parametrize("version,esperada", [
    ("randuin-fraude-20261119-172550", "2026-11-19T17:25:50"),
    ("randuin-fraude-20260101-000000", "2026-01-01T00:00:00"),
    ("otro-nombre-sin-fecha", None),
    ("randuin-fraude-20269999-999999", None),            # una fecha imposible no rompe la vista
    (None, None),
])
def test_la_fecha_de_entrenamiento_sale_del_nombre_de_la_version(version, esperada):
    from app import main
    m = main._modelo_en_uso({"sagemaker": {"modelo_version": version}}, None)
    assert m == {"version": version, "entrenado_en": esperada}


def test_sin_respuesta_de_ia_la_version_sale_de_la_ultima_prediccion():
    from app import main
    m = main._modelo_en_uso({"sagemaker": {"estado": "error"}}, "randuin-fraude-20261119-172550")
    assert m["version"] == "randuin-fraude-20261119-172550" and m["entrenado_en"] == "2026-11-19T17:25:50"


def test_metricas_informa_el_estado_del_cortacircuito_de_la_ia(api):
    c, _, _ = api
    circuito = c.get("/api/metricas", headers={"X-API-Key": CLAVE}).json()["circuito_ia"]
    assert circuito["estado"] in ("cerrado", "abierto", "semiabierto")
    assert {"fallas_seguidas", "umbral_fallas", "enfriamiento_s", "aperturas", "llamadas_evitadas"} <= set(circuito)

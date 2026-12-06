"""Prueba 8 de la EFT (4.5) y la 7 contra la URL publica: las pruebas 1 y 3 de EP3 repetidas contra la URL HTTPS por la que el docente comprueba el
sistema (en el Learner Lab, la HTTP API de API Gateway, porque CloudFront esta bloqueado), con el mismo resultado que contra el origen.

    1  POST /api/predict con clave          -> 200, con la decision y la version del modelo
    3  POST /api/predict sin clave          -> 401
    7  GET /api/metricas con y sin clave    -> 200 con las metricas de 2.3, y 401 sin clave
    8  /api/metricas refleja la prediccion recien hecha (lo que mira el docente mientras presentan)

Son pruebas contra el sistema desplegado: se saltan solas si no hay URL. El pipeline las corre despues del deploy (job "deploy" de ci.yml).

    $env:URL_PUBLICA = "https://xxxx.execute-api.us-east-1.amazonaws.com"      # la del sistema
    $env:URL_ORIGEN  = "https://184-197-32-51.sslip.io"                         # opcional: se repite todo contra el origen
    $env:CLAVE_API_PRUEBA = "<la clave de la API>"
    python -m pytest -q pruebas/test_url_publica.py

Solo usa la biblioteca estandar (y pytest): no hace falta instalar nada mas en el ejecutor.
"""
import json
import os
import time
import urllib.error
import urllib.request

import pytest

URL_PUBLICA = os.getenv("URL_PUBLICA", "").rstrip("/")
URL_ORIGEN = os.getenv("URL_ORIGEN", "").rstrip("/")
CLAVE = os.getenv("CLAVE_API_PRUEBA", "")
EXIGIR_HTTPS = os.getenv("EXIGIR_HTTPS", "1") != "0"          # solo se apaga para probar contra un stack local

URLS = [u for u in (URL_PUBLICA, URL_ORIGEN) if u]
pytestmark = pytest.mark.skipif(not URLS or not CLAVE, reason="sin URL_PUBLICA o sin CLAVE_API_PRUEBA: son pruebas contra el sistema desplegado")

# Una compra de la muestra (usuario real de la base), de monto normal: lo que importa es que responda, no la decision.
ENTRADA = {"usuario_id": "KP303245", "dispositivo_id": "D-0101a60a1bd0", "comercio_id": "CM40413",
           "monto": 12000, "moneda": "CLP", "canal": "app", "pais_transaccion": "CL"}


def llamar(url, ruta, metodo="GET", cuerpo=None, clave=None, timeout=40):
    """Devuelve (codigo, json o None). Un error HTTP no es una excepcion: se devuelve su codigo."""
    cabeceras = {"Content-Type": "application/json"}
    if clave:
        cabeceras["X-API-Key"] = clave
    pedido = urllib.request.Request(url + ruta, method=metodo, headers=cabeceras,
                                    data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
    def como_json(datos):
        try:
            return json.loads(datos or b"null")
        except ValueError:                  # /docs devuelve HTML, no JSON
            return None

    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as r:
            return r.status, como_json(r.read())
    except urllib.error.HTTPError as e:
        return e.code, como_json(e.read())


def predecir_con_el_modelo(url):
    """Un endpoint sin servidor que lleva rato sin uso responde la primera vez por la politica de reserva (RNF3): se le da hasta ~40 s
    para despertar. Devuelve la ultima respuesta, que es la del modelo si el endpoint ya esta caliente."""
    codigo, cuerpo = None, None
    for intento in range(5):
        codigo, cuerpo = llamar(url, "/api/predict", "POST", ENTRADA, CLAVE)
        if codigo == 200 and cuerpo.get("origen") == "modelo":
            break
        time.sleep(10)
    return codigo, cuerpo


@pytest.fixture(scope="module", params=URLS, ids=lambda u: "origen" if u == URL_ORIGEN and u != URL_PUBLICA else "url-publica")
def url(request):
    return request.param


def test_la_url_es_https(url):
    if EXIGIR_HTTPS:
        assert url.startswith("https://"), f"el docente comprueba por HTTPS, no por {url}"


# ---------------------------------------------------------------------------------------------------------------- prueba 1, por la URL
def test_prueba_1_predict_con_clave_da_200_con_decision_y_version_del_modelo(url):
    codigo, cuerpo = predecir_con_el_modelo(url)
    assert codigo == 200, cuerpo
    assert cuerpo["decision"] in ("aprobar", "revisar", "bloquear")
    assert cuerpo["origen"] == "modelo", f"el endpoint no despertó a tiempo: decidio {cuerpo['origen']}"
    assert cuerpo["modelo_version"], "la respuesta trae la version del modelo"
    # Una compra normal que se aprueba puede venir sin razones destacadas (el front muestra "Sin razones destacadas"): se exige el campo, no su contenido.
    assert isinstance(cuerpo["razones"], list), "la decision trae el campo de razones"
    assert cuerpo["transaccion_id"].startswith("TX-") and cuerpo["consulta"].endswith(cuerpo["transaccion_id"])


# ---------------------------------------------------------------------------------------------------------------- prueba 3, por la URL
def test_prueba_3_predict_sin_clave_da_401(url):
    for clave in (None, "clave-equivocada"):
        codigo, _ = llamar(url, "/api/predict", "POST", ENTRADA, clave)
        assert codigo == 401, f"con clave={clave!r} respondio {codigo}"


# ------------------------------------------------------------------------------------------------------------- prueba 7, por la URL
def test_prueba_7_metricas_sin_clave_da_401_y_con_clave_da_200(url):
    assert llamar(url, "/api/metricas")[0] == 401
    codigo, m = llamar(url, "/api/metricas", clave=CLAVE)
    assert codigo == 200
    assert len(m["uso_por_hora"]) == 24
    assert set(m["disponibilidad"]["piezas"]) == {"base", "sagemaker", "cola", "llm"}
    assert {"p50", "p95"} <= set(m["latencia_ms"])
    assert {"tasa_errores_pct", "pct_reserva", "pct_resumen_degradado"} <= set(m["errores"])
    assert {"version", "entrenado_en"} <= set(m["modelo"])


def test_las_metricas_reflejan_la_prediccion_recien_hecha(url):
    """Lo que el docente comprueba mientras presentan: hacer una prediccion y ver que /api/metricas la cuenta."""
    antes = llamar(url, "/api/metricas?horas=1", clave=CLAVE)[1]["evaluadas"]
    codigo, _ = llamar(url, "/api/predict", "POST", ENTRADA, CLAVE)
    assert codigo == 200
    despues = llamar(url, "/api/metricas?horas=1", clave=CLAVE)[1]["evaluadas"]
    assert despues >= antes + 1, f"antes {antes}, despues {despues}"


def test_las_rutas_publicas_responden_y_lo_interno_no_se_publica(url):
    assert llamar(url, "/api/health")[0] in (200, 503)            # 503 solo si cae la base
    assert llamar(url, "/docs")[0] == 200
    assert llamar(url, "/interno/predicciones/TX-X/llm")[0] == 404

"""Resume una corrida de Locust en una fila de tabla Markdown (para el Anexo E de la EFT) y, si se pide, agrega lo que ve el servidor.

    python pruebas/resumir_carga.py pruebas/resultados/eft-antes "antes (CB_FALLAS=0)"
    python pruebas/resumir_carga.py pruebas/resultados/eft-despues "despues (cortacircuito)" --url https://xxxx.execute-api.us-east-1.amazonaws.com

El primer argumento es el prefijo de --csv de Locust (lee <prefijo>_stats.csv). Con --url y la variable API_KEY consulta GET /api/metricas?horas=1
y muestra la latencia que midio el dominio, el % de decisiones por la reserva y el estado del cortacircuito. Solo usa la biblioteca estandar.
"""
import argparse
import csv
import json
import os
import urllib.request


def fila_agregada(prefijo: str) -> dict:
    with open(f"{prefijo}_stats.csv", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["Name"] == "Aggregated":
                return fila
    raise SystemExit(f"{prefijo}_stats.csv no tiene la fila Aggregated")


def metricas(url: str, clave: str) -> dict:
    pedido = urllib.request.Request(url.rstrip("/") + "/api/metricas?horas=1", headers={"X-API-Key": clave})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        return json.loads(r.read())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("prefijo")
    p.add_argument("etiqueta")
    p.add_argument("--url")
    a = p.parse_args()
    f = fila_agregada(a.prefijo)
    peticiones, fallas = int(f["Request Count"]), int(f["Failure Count"])
    pct_fallas = 100 * fallas / peticiones if peticiones else 0
    print("| Corrida | Peticiones | Req/s | Fallas | p50 | p95 | p99 | Maximo |")
    print("|---|---|---|---|---|---|---|---|")
    print(f"| {a.etiqueta} | {peticiones} | {float(f['Requests/s']):.1f} | {pct_fallas:.1f} % ({fallas}) | {f['50%']} ms | {f['95%']} ms | "
          f"{f['99%']} ms | {float(f['Max Response Time']):.0f} ms |")
    if a.url:
        clave = os.getenv("API_KEY", "")
        if not clave:
            raise SystemExit("Falta API_KEY para consultar /api/metricas")
        m = metricas(a.url, clave)
        print("\nLo que ve el servidor (ultima hora, /api/metricas):")
        print(f"- decisiones evaluadas: {m['evaluadas']}; latencia del dominio p50 {m['latencia_ms']['p50']} ms, p95 {m['latencia_ms']['p95']} ms, "
              f"p99 {m['latencia_ms']['p99']} ms")
        print(f"- por la reserva: {m['pct_reserva']} %; por origen: {m['por_origen']}")
        if "circuito_ia" in m:
            c = m["circuito_ia"]
            print(f"- cortacircuito: estado {c['estado']}, aperturas {c['aperturas']}, llamadas evitadas {c['llamadas_evitadas']}")


if __name__ == "__main__":
    main()

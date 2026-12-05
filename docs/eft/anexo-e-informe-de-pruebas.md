# Anexo E. Informe de pruebas

> Plantilla con la línea base de la EP3 ya rellenada. Los campos **[MEDIR]** se completan con la sesión de la EC2 (corridas `eft-antes` y `eft-despues`); no se inventa ningún número.

## E.1 Qué se probó y cómo

- **Prueba de carga con Locust, 3 minutos**, contra la **URL pública** del sistema (HTTP API de API Gateway, `https://9awyywwqng.execute-api.us-east-1.amazonaws.com`), no contra el origen, `POST /api/predict` con clave y compras normales de la muestra (no pasan por el LLM, que tiene su propio límite).
- Script: `pruebas/locustfile.py`; se lanza con `pruebas/correr-carga-eft.ps1` y se resume con `pruebas/resumir_carga.py`. CSV y HTML en `pruebas/resultados/`.
- Cliente: un computador en Chile (≈130 ms de ida y vuelta a Virginia, que están dentro de las latencias del cliente). La latencia del dominio, medida en el servidor, sale de `GET /api/metricas`.
- **Objetivo del caso: p99 < 100 ms.**
- Pruebas funcionales contra la URL pública (pruebas 1, 3, 7 y 8 de la EFT): `pruebas/test_url_publica.py`, que corre el pipeline después del deploy.

## E.2 Resultados

Línea base (EP3, contra el origen sslip.io, 3 minutos):

| Corrida | Usuarios | Peticiones | Req/s | Fallas | p50 | p95 | p99 | Máximo |
|---|---|---|---|---|---|---|---|---|
| EP3 sostenida | 40 | 5.898 | 32,9 | 0 % | 180 ms | 260 ms | 420 ms | 850 ms |
| EP3 pico | 110 | 14.007 | 78,2 | 0 % | 320 ms | 760 ms | 950 ms | 1.200 ms |

Servidor en la EP3 (a ~78 req/s): latencia del dominio p99 519 ms y 13,7 % de decisiones por la política de reserva.

EFT, por la URL pública:

| Corrida | Peticiones | Req/s | Fallas | p50 | p95 | p99 | Máximo |
|---|---|---|---|---|---|---|---|
| Antes (sin cortacircuito, CB_FALLAS=0) | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] |
| Después (cortacircuito) | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] | [MEDIR] |

Lo que ve el servidor (`/api/metricas`, última hora): p99 del dominio y % por reserva antes y después: [MEDIR].

## E.3 Lectura

- ¿Se cumple p99 < 100 ms? **[MEDIR: sí / no, y por cuánto]**. En la EP3 no se cumplía: la latencia que ve el cliente suma ≈130 ms de red hasta Virginia, y en el servidor el piso es ≈40 ms de SageMaker sin servidor (`OverheadLatency`), más la cola cuando el endpoint escala.
- Se informa lo que se midió aunque no cumpla; el objetivo se persigue con las optimizaciones de E.4.

## E.4 Optimizaciones (al menos tres, con su costo)

| # | Optimización | Qué ataca | Costo | Estado |
|---|---|---|---|---|
| 1 | **Cortacircuito** hacia el servicio IA (`dominio/app/cortacircuito.py`): tras 5 fallas seguidas no llama a la IA durante 10 s y decide por la reserva al instante | Cada decisión pagaba los 100 ms del timeout cuando el endpoint estaba frío o saturado; con carga eso sube el p99 y retiene conexiones | USD 0 (es código) | **Aplicada**; medida antes y después en E.2 |
| 2 | **Más CPU para la EC2**: de `t3.medium` (2 vCPU) a `t3.xlarge` (4 vCPU) | La EP3 mostró CPU de la EC2 al 73 % con la base y los contenedores en la misma máquina | ≈ USD +90 al mes por instancia (precio por hora on-demand de us-east-1: verificar en la calculadora de AWS); con 1 M de transacciones diarias el caso se dimensiona con 2 × t3.xlarge ≈ USD 360 al mes | **No se aplica**: el profesor exige `t3.medium` para esta entrega. Queda como propuesta para el crecimiento a 1 M diarias |
| 3 | **Mayor concurrencia o capacidad aprovisionada** en el endpoint de SageMaker | El endpoint sin servidor levanta contenedores al subir la carga de golpe (`OverheadLatency` de 5 a 6 s al inicio de cada corrida) | Capacidad aprovisionada cobra todo el mes aunque no haya tráfico: [verificar en la calculadora de AWS]. No se activa un keepalive sin autorización, porque el docente pide mostrar el cold start | Propuesta |
| 4 | **Caché de umbrales y lista negra** en el dominio (hoy son 4 consultas a la base por decisión) | Baja el tiempo del dominio antes de llamar al modelo | USD 0; riesgo: un cambio de umbral o de lista negra tarda hasta el TTL en notarse (se limita a unos segundos y se invalida al hacer `POST /umbrales`) | Propuesta |

## E.5 Conclusión

[MEDIR: una línea con el resultado y qué se haría primero con más presupuesto.]

## E.6 Pruebas funcionales contra la URL pública

| Prueba | Qué comprueba | Resultado |
|---|---|---|
| 1 | `POST /api/predict` con clave → 200 con decisión y versión del modelo | [MEDIR: último workflow verde] |
| 3 | `POST /api/predict` sin clave → 401 | [MEDIR] |
| 7 | `GET /api/metricas` con clave → 200 y sin clave → 401 | [MEDIR] |
| 8 | Las pruebas 1 y 3 repetidas contra la URL pública, en el pipeline después del deploy | [MEDIR] |

# Anexo E. Informe de pruebas

> Mediciones del 6 de diciembre de 2026 contra el sistema desplegado (tag `eft`). Los CSV de Locust están en `pruebas/resultados/eft-antes_*.csv` y `eft-despues_*.csv`; las cifras del servidor salen de la tabla `predicciones` en la ventana exacta de cada corrida.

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
| Antes (sin cortacircuito, CB_FALLAS=0) | 5.717 | 32,1 | 0 % (0) | 200 ms | 280 ms | 400 ms | 763 ms |
| Después (cortacircuito, CB_FALLAS=5) | 5.810 | 32,4 | 0 % (0) | 190 ms | 290 ms | 430 ms | 792 ms |

Lo que ve el servidor (latencia del dominio y decisiones por la reserva, en la ventana de cada corrida):

| Corrida | Decisiones | p50 | p95 | p99 | Por la reserva |
|---|---|---|---|---|---|
| Antes | 5.754 | 49,0 ms | 105,5 ms | 128,1 ms | 7,1 % |
| Después | 5.835 | 48,0 ms | 105,2 ms | 139,8 ms | 12,5 % |

En la corrida "después" el cortacircuito se abrió 9 veces y evitó 349 llamadas al servicio IA.

## E.3 Lectura

- ¿Se cumple p99 < 100 ms? **No.** El p99 del dominio es de 128 ms sin cortacircuito y de 140 ms con él, frente a la meta de 100 ms; el p99 que ve el cliente es de 400 y 430 ms. En la EP3 no se cumplía: la latencia que ve el cliente suma ≈130 ms de red hasta Virginia, y en el servidor el piso es ≈40 ms de SageMaker sin servidor (`OverheadLatency`), más la cola cuando el endpoint escala.
- Se informa lo que se midió aunque no cumpla; el objetivo se persigue con las optimizaciones de E.4.

## E.4 Optimizaciones (al menos tres, con su costo)

| # | Optimización | Qué ataca | Costo | Estado |
|---|---|---|---|---|
| 1 | **Cortacircuito** hacia el servicio IA (`dominio/app/cortacircuito.py`): tras 5 fallas seguidas no llama a la IA durante 10 s y decide por la reserva al instante | Cada decisión pagaba los 100 ms del timeout cuando el endpoint estaba frío o saturado; con carga eso sube el p99 y retiene conexiones | USD 0 (es código) | **Aplicada y medida** (E.2): no mejora el p99 y sube la reserva de 7,1 % a 12,5 %; se deja desactivada |
| 2 | **Más CPU para la EC2**: de `t3.medium` (2 vCPU) a `t3.xlarge` (4 vCPU) | La EP3 mostró CPU de la EC2 al 73 % con la base y los contenedores en la misma máquina | ≈ USD +90 al mes por instancia (precio por hora on-demand de us-east-1: verificar en la calculadora de AWS); con 1 M de transacciones diarias el caso se dimensiona con 2 × t3.xlarge ≈ USD 360 al mes | **No se aplica**: el profesor exige `t3.medium` para esta entrega. Queda como propuesta para el crecimiento a 1 M diarias |
| 3 | **Mayor concurrencia o capacidad aprovisionada** en el endpoint de SageMaker | El endpoint sin servidor levanta contenedores al subir la carga de golpe (`OverheadLatency` de 5 a 6 s al inicio de cada corrida) | Capacidad aprovisionada cobra todo el mes aunque no haya tráfico: [verificar en la calculadora de AWS]. No se activa un keepalive sin autorización, porque el docente pide mostrar el cold start | Propuesta |
| 4 | **Caché de umbrales y lista negra** en el dominio (hoy son 4 consultas a la base por decisión) | Baja el tiempo del dominio antes de llamar al modelo | USD 0; riesgo: un cambio de umbral o de lista negra tarda hasta el TTL en notarse (se limita a unos segundos y se invalida al hacer `POST /umbrales`) | Propuesta |

## E.5 Conclusión

El sistema no falla (0 % de errores en 11.527 peticiones), pero **no cumple p99 < 100 ms**: el dominio queda en 128 ms y el 7,1 % de las decisiones sale por la reserva, porque la invocación a SageMaker sin servidor tiene un p95 de ≈105 ms, por encima del timeout de 100 ms. Con la `t3.medium` exigida y el endpoint sin servidor no hay margen para bajar de ahí con código del dominio. Con más presupuesto, lo primero sería capacidad aprovisionada en el endpoint de SageMaker (opción 3), que elimina el arranque en frío y estabiliza la cola de latencia; después, dar más CPU a la EC2 (opción 2).

**El cortacircuito empeoró el resultado con este patrón de fallas.** Las llamadas que superan los 100 ms son sueltas, no seguidas; cuando justo caen cinco seguidas el circuito se abre y durante 10 s todas las decisiones van por la reserva aunque el modelo habría respondido (reserva de 7,1 % a 12,5 %), y el p99 del dominio no baja. Por eso queda **desactivado** (`CB_FALLAS=0`) en la EC2 de la entrega. Protege contra una caída larga del servicio IA, no contra esta cola en el borde del timeout.

## E.6 Pruebas funcionales contra la URL pública

| Prueba | Qué comprueba | Resultado |
|---|---|---|
| 1 | `POST /api/predict` con clave → 200 con decisión y versión del modelo | Pasa en el workflow del tag `eft` (`pruebas/test_url_publica.py`, captura 04) |
| 3 | `POST /api/predict` sin clave → 401 | Pasa (captura 02) |
| 7 | `GET /api/metricas` con clave → 200 y sin clave → 401 | Pasa en el pipeline y por la vista Métricas (captura 03a) |
| 8 | Las pruebas 1 y 3 repetidas contra la URL pública, en el pipeline después del deploy | Pasa. La primera ejecución falló porque la prueba exigía razones no vacías en una compra aprobada; se corrigió y el workflow del tag quedó verde |

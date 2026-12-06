# Randuin · detección de fraude para Kipu Pagos

ITY1102 Arquitectura de Sistemas IA · Evaluación Final Transversal · Equipo 07
(Ian Villalobos, Maximiliano Rodríguez, George Castillo)

Randuin evalúa cada transacción antes de autorizarla y responde **aprobar**, **revisar** o **bloquear**, con las razones
que explican la decisión y la versión del modelo que la produjo. Un LLM redacta, **después** de decidir y por una cola,
un resumen en lenguaje común para el analista: nunca está en el camino de la decisión.

- **Modelo:** red neuronal de TensorFlow (64-32) servida en un endpoint sin servidor de Amazon SageMaker (`randuin-fraude`).
- **Sistema en la nube (Learner Lab):** una EC2 `t3.medium` con Docker Compose, detrás de una HTTP API de API Gateway
  (CloudFront está bloqueado en el Learner Lab; la evidencia está en `docs/eft/capturas/`).
- **URL pública (HTTPS):** <https://9awyywwqng.execute-api.us-east-1.amazonaws.com> · documentación de la API en `/docs`.
  La clave de la API va en el header `X-API-Key` y está en el Anexo C del informe, no en este repositorio.

## Cómo está armado

```
navegador ─HTTPS─▶ API Gateway ─▶ Caddy (HTTPS, sslip.io) ─▶ gateway (Node: X-API-Key, límite de peticiones)
                                                                  ├─▶ front (nginx)
                                                                  ├─▶ dominio (FastAPI) ─▶ postgres
                                                                  │        │  └─▶ rabbitmq (cola "llm") ─▶ worker ─▶ API de NVIDIA (LLM)
                                                                  │        └─▶ ia ×2 (FastAPI + boto3) ─▶ SageMaker (modelo)
                                                                  └─▶ ia (rutas /api/ia/*)
carga-datos (una sola vez): crea las tablas, inserta los datos tratados y termina
```

| Servicio | Qué hace |
|---|---|
| `caddy` | Termina HTTPS (certificado de Let's Encrypt para `<ip-con-guiones>.sslip.io`). Único con puertos publicados (80 y 443). |
| `gateway` | Única puerta hacia el sistema. Exige `X-API-Key`, limita las peticiones por minuto (429), esconde las rutas `/interno`. |
| `front` | Página para evaluar transacciones, ver la cola de revisión, el dashboard y las métricas de operación. |
| `dominio` | Lista negra, variables, llamada al modelo, umbrales, política de reserva, registro de cada decisión. Único que escribe en la base. |
| `ia` (×2) | Invoca el endpoint de SageMaker con el rol de la EC2 (sin claves de AWS) y devuelve probabilidad, razones y versión. |
| `postgres` | Datos del caso, predicciones y umbrales (con versión, quién los autorizó y por qué). |
| `rabbitmq` | Cola `llm` con su cola de mensajes fallidos. |
| `worker` | Toma de la cola las decisiones en *revisar* o *bloquear*, anonimiza los datos y pide el resumen al LLM, con reintentos y modo degradado. |
| `carga-datos` | Corre una vez y termina. No duplica filas. |

## Cómo decide el dominio (en orden)

1. Valida la entrada (422 si no cumple) y que el usuario exista (404).
2. **Lista negra:** si el dispositivo o el comercio están en ella, *bloquear* sin consultar al modelo.
3. **Variables:** intentos del usuario en la última hora, usuarios del dispositivo, hora en Chile, país y canal.
4. **Modelo**, con un tope de **100 ms** (`IA_TIMEOUT_MS`; el core corta a los 150 ms). Si no responde, **política de reserva**
   (aprueba, salvo muchos intentos o un dispositivo con muchos usuarios, que va a revisión). El origen queda registrado.
5. **Umbrales** vigentes de Riesgo (0,30 revisar · 0,70 bloquear al inicio); cambian sin redesplegar con `POST /umbrales`.
6. Guarda la predicción completa y, si la decisión es *revisar* o *bloquear*, encola el pedido del resumen del LLM.

## Rutas

| Ruta | Para qué | Clave |
|---|---|---|
| `GET /` | el front | no |
| `GET /api/health` | estado de cada pieza (base, SageMaker, cola, LLM) | no |
| `GET /docs` | documentación interactiva de la API (OpenAPI) | no |
| `POST /api/predict` | decisión con razones, versión del modelo y estado del resumen | sí |
| `GET /api/predicciones/{id}` | una decisión y su resumen del LLM | sí |
| `GET /api/revision` | cola de revisión con el resumen de cada caso | sí |
| `GET /api/metricas` | uso por hora, disponibilidad, latencia p50/p95/p99, errores, reserva y modelo en uso | sí |
| `GET`/`POST /api/decision/umbrales` | ver o cambiar umbrales | sí |

Sin clave: **401**. Entrada mal formada: **422** con el detalle (sin devolver el valor recibido).

```powershell
$u = "https://9awyywwqng.execute-api.us-east-1.amazonaws.com"
$cuerpo = '{"usuario_id":"KP303245","dispositivo_id":"D-0101a60a1bd0","comercio_id":"CM40413","monto":180,"moneda":"USD","canal":"web","pais_transaccion":"NG"}'
Invoke-RestMethod "$u/api/predict" -Method Post -Body $cuerpo -ContentType "application/json" -Headers @{"X-API-Key"="<la clave>"}
```

## Levantar el sistema

**En la EC2** (es lo que despliega el pipeline):

```bash
cp .env.example .env     # completar API_KEY, POSTGRES_PASSWORD, RABBITMQ_PASSWORD, DOMINIO y, si se quiere el LLM, NVIDIA_API_KEY
./scripts/desplegar.sh eft        # baja las imágenes ghcr.io/mochaviruss/*:eft y levanta todo
```

`scripts/preparar-ec2.sh` prepara una EC2 nueva (Docker, rol de la instancia, repositorio y `.env` con secretos al azar).

**En tu computador**, sin AWS (el modelo no responde y las decisiones salen por la política de reserva):

```powershell
docker compose -p equipo07 -f compose.yaml -f compose.build.yaml -f compose.local.yaml up -d --build
```

Abrir <http://localhost:8080>. Para apagar: `docker compose -p equipo07 down -v`.

## Pruebas

```bash
pip install -r datos/requirements.txt -r carga-datos/requirements.txt -r dominio/requirements.txt -r worker/requirements-dev.txt
python datos/preparar.py                       # tablas tratadas
python -m pytest -q datos/tests docs/tests
python -m pytest -q dominio/tests carga-datos/tests worker/tests   # dominio y carga-datos necesitan una base: TEST_DB_URL
node gateway/prueba.js && node front/prueba.js
```

- **Contra el sistema desplegado** (pruebas 1, 3, 7 y 8 de la EFT):
  `URL_PUBLICA=... CLAVE_API_PRUEBA=... python -m pytest -q pruebas/test_url_publica.py`.
- **Carga:** `pruebas/locustfile.py`, con `pruebas/correr-carga-eft.ps1` (Locust 3 minutos por la URL pública) y
  `pruebas/resumir_carga.py` para el resumen. Resultados en `pruebas/resultados/`.

## Pipeline (GitHub Actions)

`.github/workflows/ci.yml`: **pruebas** (datos, base real de PostgreSQL, dominio, worker, gateway, front, figuras) →
**imágenes** (cinco servicios, publicadas en GHCR) → **deploy** a la EC2 por SSH, con verificación de `/api/health`,
`/api/predict` sin clave (401) y las pruebas 1 y 3 contra la URL pública. `servicio-ia.yml` construye el servicio de IA.

| Evento | Qué hace |
|---|---|
| Pull request hacia `dev` o `main` | pruebas y build, sin publicar ni desplegar |
| Push a `main` | publica `sha-xxxxxxx` y `latest` y despliega |
| Tag `ep3` o `eft` | publica con ese tag (el que usa `compose.yaml`) y despliega |

Si faltan los secretos de la EC2 (`EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`) o la EC2 está apagada, el deploy se omite con un
aviso en lugar de fallar. Ramas: `feat/<descripción>` → PR a `dev` → PR de `dev` a `main` → tag `eft`.

## Resultados medidos y límites conocidos

- Prueba de carga de 3 minutos con 40 usuarios por la URL pública: 0 % de errores; latencia del dominio p50 49 ms, p95 106 ms,
  **p99 128 ms**; el 7,1 % de las decisiones sale por la reserva. **No se cumple el p99 < 100 ms del caso**: la invocación al
  endpoint sin servidor de SageMaker tiene un p95 de ~105 ms. El detalle y las optimizaciones están en `docs/eft/anexo-e-informe-de-pruebas.md`.
- Se probó un cortacircuito hacia el servicio de IA (`CB_FALLAS`, `CB_ENFRIAMIENTO_S`): empeoró la reserva (de 7,1 % a 12,5 %), por
  lo que queda **desactivado** en la entrega (`CB_FALLAS=0`). Está disponible en `dominio/app/cortacircuito.py`.
- El modelo de lenguaje es el que fija el docente en el foro de la asignatura; mientras no se publique, el `.env.example`
  trae uno provisorio (`NVIDIA_MODEL`).
- Costo estimado en AWS para 200.000 transacciones diarias: unos USD 57 al mes (detalle en `docs/ep3/03-plataforma-costos.md`
  y en el diagrama de despliegue de `docs/c4/`).

## Carpetas

`gateway/` · `front/` · `dominio/` · `servicio-ia/` · `worker/` · `carga-datos/` · `datos/` (crudos, `preparar.py`, tests) ·
`sagemaker/` (entrenamiento y endpoint) · `pruebas/` (Locust y pruebas contra la URL pública) · `scripts/` (despliegue) ·
`postman/` · `notebooks/` · `docs/`

`docs/` contiene `ep3/` (informes de la EP3), `c4/` (los cinco diagramas C4 en `.drawio` y PNG), `bpmn/` (AS-IS y TO-BE),
`eft/` (Anexo E de pruebas, Anexo F de mejora y las capturas del sistema funcionando), `arquitectura/` (figuras en Mermaid)
y `ELECCION-MODELO.md`.

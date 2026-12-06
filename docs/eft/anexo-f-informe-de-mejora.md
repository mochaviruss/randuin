# Anexo F · Informe de mejora empresarial

Equipo 7 · Randuin para Kipu Pagos (caso 3, detección de fraude explicable) · 02-12-2026 · versión 1.0

Los diagramas están en `docs/bpmn/` (`bpmn-as-is-to-be.drawio`, editable en draw.io, y los PNG de `docs/bpmn/png/`). Los nombres de los pasos coinciden con los del modelo C4 (`docs/c4/`) y con lo que corre en la EC2.

---

## 1. El problema

**Cada día el motor de reglas actual bloquea a 460 clientes que no son defraudadores: el 40 % de sus bloqueos son falsos positivos y le cuestan a Kipu Pagos USD 1,16 millones al año, más del doble que el fraude que evita (USD 0,5 millones).**

Además, el motor tarda 210 ms en el percentil 99, y la meta del caso es bajar de 100 ms.

---

## 2. Proceso actual (BPMN AS-IS)

![Figura F1. BPMN AS-IS: la decisión de cada pago con el motor de reglas legado](../bpmn/png/01-bpmn-as-is.png)

*Figura F1. BPMN AS-IS. Tres carriles dentro de Kipu Pagos (Core de Pagos, motor de reglas legado y analista de fraude) y el cliente como participante externo. Fuente: `docs/bpmn/bpmn-as-is-to-be.drawio`, página «AS-IS (hoy)».*

Hoy, cuando un cliente paga con tarjeta, el Core de Pagos pide la decisión al motor de reglas legado (Java). Si ninguna regla marca la compra, el pago se autoriza. Si alguna regla marca, el motor bloquea la transacción y el caso pasa a un analista, que lo revisa a mano. Si el analista confirma el fraude, el bloqueo se mantiene. Si no lo es, libera el pago y llama al cliente, horas después.

Los puntos de dolor, numerados como en la figura:

| N.º | Dolor | Dónde está | Cifra | Por qué cuesta |
|---|---|---|---|---|
| 1 | Reglas fijas | «Evaluar con reglas fijas» | 40 % de los bloqueos son falsos positivos; p99 de 210 ms (meta: menor que 100 ms) | Las reglas no miran el contexto de cada compra y bloquean por señales sueltas |
| 2 | Bloqueo sin razón | «Bloquear la transacción» | 460 clientes legítimos bloqueados al día, sobre 200.000 transacciones diarias | El cliente y el analista reciben un «no» sin explicación |
| 3 | Revisión a ciegas | «Revisar el caso a mano» | 6 analistas, de 08:00 a 22:00, sin prioridad ni razones | Se abren los casos en el orden en que llegan, no por riesgo ni por monto |
| 4 | Cliente bueno que espera | «Liberar el pago y llamar al cliente» | USD 1,16 M al año en falsos positivos | El pago se libera horas después y el cliente reclama o se va |
| 5 | Reglas en el código | «Evaluar con reglas fijas» | Cambiar una regla exige un despliegue | Riesgo no puede ajustar, y nadie puede reconstruir por qué se decidió algo |
| 6 | El sistema no aprende | «Confirmar el bloqueo» y «Liberar el pago» | Ninguna etiqueta vuelve al motor | Cada error se repite al día siguiente |

*Las cifras 1, 2 y 4 son las del caso. Los pasos del proceso (motor, bloqueo, analista) son los del motor legado y la cola de analistas descritos en el caso.*

---

## 3. Proceso con IA (BPMN TO-BE)

![Figura F2. BPMN TO-BE: la decisión de cada pago con Randuin](../bpmn/png/02-bpmn-to-be.png)

*Figura F2. BPMN TO-BE. Cinco carriles dentro de Kipu Pagos (Core de Pagos, Randuin, modelo de IA, analista de fraude y Gerencia de Riesgo) y dos participantes externos (el cliente y la API de NVIDIA). Fuente: `docs/bpmn/bpmn-as-is-to-be.drawio`, página «TO-BE (con Randuin)».*

El proceso de negocio es el mismo (pagar, decidir, autorizar o rechazar, revisar), pero cada dolor del AS-IS recibe una respuesta visible:

| Dolor del AS-IS | Respuesta en el TO-BE |
|---|---|
| 1 · Reglas fijas | «Calcular la probabilidad y las razones»: una red neuronal 64-32 en el endpoint `randuin-fraude` de SageMaker pondera todo el contexto de la compra a la vez. Es el único paso donde decide el modelo |
| 2 · Bloqueo sin razón | Cada decisión sale con hasta 4 razones ordenadas por peso, calculadas con el modelo, y «Registrar decisión, razones y versión del modelo» las guarda |
| 3 · Revisión a ciegas | «Revisar la cola priorizada, con razones y resumen»: la cola ordena por probabilidad × monto, y el LLM agrega un resumen en lenguaje común |
| 4 · Cliente bueno que espera | Menos falsos positivos y una cola priorizada: el pago liberado sale en minutos, no en horas. Si Randuin se cae, el cliente igual recibe respuesta (ver más abajo) |
| 5 · Reglas en el código | «Ajustar los umbrales sin desplegar código»: los umbrales 0,30 y 0,70 viven en la base de datos, con versión, quién los autorizó y el motivo. «Registrar la decisión» deja la traza para el auditor |
| 6 · El sistema no aprende | «Confirmar el bloqueo y etiquetar fraude» y «Liberar el pago y etiquetar legítimo»: cada resolución del analista queda como etiqueta para reentrenar |

### Dónde decide el modelo y dónde actúa el LLM

- **El modelo decide en un solo paso.** «Calcular la probabilidad y las razones» (insignia IA). Antes lo precede una regla dura: si el dispositivo, el comercio o la IP están en la lista negra, Randuin bloquea sin consultar el modelo. Después, «Fijar la decisión con los umbrales» convierte la probabilidad en aprobar, revisar o bloquear.
- **El LLM solo redacta.** «Redactar el resumen en lenguaje común» (insignia LLM) corre en otro participante, la API de NVIDIA, y únicamente después de la decisión, solo para lo que va a revisar o bloquear. Recibe las razones ya calculadas, sin número de tarjeta ni datos personales, y nunca cambia la decisión.

### Qué pasa cuando algo falla

Los caminos de falla salen de temporizadores pegados a su tarea (naranja en la figura):

| Qué falla | Temporizador | Camino alternativo | Qué recibe el cliente |
|---|---|---|---|
| SageMaker no responde (endpoint frío o saturado) | 100 ms en «Calcular la probabilidad y las razones» | «Aplicar la política de reserva (reglas)»: cuenta señales y decide aprobar, revisar o bloquear | Una respuesta, marcada como `origen: reserva` |
| Randuin no responde | 150 ms en «Pedir la decisión a Randuin» | «Usar el motor legado como respaldo» | La decisión del motor legado |
| El LLM no responde | Cuatro intentos fallidos (con espera creciente) en «Pedir el resumen anonimizado y guardarlo» | «Marcar el resumen como degradado» | Nada cambia para el cliente; el analista revisa con las razones |

Ninguna falla detiene un pago. El 150 ms es el corte que el caso fija al core de pagos (RNF3).

### Dónde mantiene el control una persona

| Marca | Dónde | Qué garantiza |
|---|---|---|
| C1 | «Revisar la cola priorizada, con razones y resumen» | Todo lo que el modelo manda a revisar lo resuelve un analista: confirma el bloqueo o libera el pago |
| C2 | «Ajustar los umbrales sin desplegar código» | Los umbrales los fija la Gerencia de Riesgo, no el modelo. Cada cambio queda con versión, autorizante y motivo |
| C3 | «Revisar métricas y falsos positivos cada semana» | Riesgo mira la vista de métricas (`/api/metricas`): porcentaje por reserva, tasa de errores, falsos positivos y resúmenes degradados. Si algo se desvía, vuelve a C2 |

### Qué componente hace cada paso

| Paso del TO-BE | Componente desplegado (nombres del C4) |
|---|---|
| Pedir la decisión a Randuin | Gateway (`gateway`), que exige la clave de API y limita el ritmo |
| Validar la entrada | Microservicio de dominio (`dominio`), con Pydantic: rechaza el número de tarjeta con 422 |
| Bloquear por regla, sin consultar el modelo | `dominio` y base de datos (`postgres`), tabla de lista negra |
| Sumar datos del usuario y del dispositivo | `dominio` y `postgres` |
| Calcular la probabilidad y las razones | Microservicio de IA (`ia`, dos réplicas) y endpoint de SageMaker `randuin-fraude` |
| Aplicar la política de reserva | `dominio` (espera `IA_TIMEOUT_MS` = 100 ms) |
| Fijar la decisión con los umbrales | `dominio`, con los umbrales de la tabla `umbrales` |
| Registrar decisión, razones y versión del modelo | `dominio` y `postgres` |
| Pedir el resumen anonimizado y guardarlo | Cola (`rabbitmq`), worker (`worker`) y API de NVIDIA |
| Revisar la cola priorizada | Front (`front`), pestaña de revisión, que consulta `GET /api/revision` |
| Ajustar los umbrales | `dominio` (`POST /umbrales`, con autorizante y motivo) |
| Revisar métricas | Front, pestaña Métricas, que consulta `GET /api/metricas` |

---

## 4. Indicadores antes y después

### 4.1 La tabla de indicadores

| Indicador | Cómo se mide | Antes (AS-IS) | Meta (TO-BE) | Medido hoy |
|---|---|---|---|---|
| Falsos positivos sobre los bloqueos | Bloqueos que el analista libera, dividido por todos los bloqueos | 40 % (460 al día) | menor que 15 % (unos 122 al día) | Pendiente de producción. En la muestra de prueba el modelo tiene precisión 0,875 y recall 0,933, pero esa muestra tiene 11,2 % de fraude y la producción 0,012 %: no se puede extrapolar |
| Latencia de la decisión, p99 | Locust a través de la URL pública, y `latencia_ms` en `/api/metricas` | 210 ms | menor que 100 ms | No se cumple hoy: en EP3, p99 del dominio de 519 ms a 78 peticiones por segundo en una `t3.medium`. La medición final y las optimizaciones están en el informe de testing (Anexo E) |
| Decisiones por política de reserva | `errores.pct_reserva` de `/api/metricas` | No existía (el motor decide solo) | menor que 2 % | 13,7 % en EP3 bajo carga, por el arranque en frío del endpoint y la CPU de la EC2 |
| Decisiones con razones | Decisiones con `razones` no vacías, sobre el total | 0 % | 100 % | 100 % de las decisiones por modelo; las de reserva y de lista negra indican su origen en el campo `origen` |
| Resumen listo para el analista | Tiempo del LLM y `errores.pct_resumen_degradado` | No existía | p95 menor que 3 s y degradados menores que 5 % | p50 de 1,3 s y p95 de 4,7 s con el modelo provisional de NVIDIA (no cumple el p95 de 3 s; se vuelve a medir con el modelo oficial) |
| Tiempo para cambiar un umbral | Desde que Riesgo decide hasta que rige | Un despliegue de código | Minutos, sin despliegue | Un `POST /umbrales` y rige en la siguiente decisión |
| Cobertura de la revisión | Casos marcados que el analista atiende, ordenados por probabilidad × monto | Sin prioridad | Los de mayor riesgo y monto primero | La cola ya ordena así |

Dos advertencias sobre la tabla:

- **El «después» es una meta hasta que se mida en producción.** Lo medido hoy sale del Learner Lab y de datos de muestra, y lo decimos en la columna aparte.
- **La latencia de la meta no se cumple hoy.** Es el hallazgo de EP3, y el informe de testing propone y mide las optimizaciones.

### 4.2 El impacto en dinero, con el cálculo a la vista

**Supuestos tomados del caso**

- 200.000 transacciones al día.
- 460 falsos positivos al día, que son el 40 % de los bloqueos.
- Los falsos positivos cuestan USD 1.162.600 al año.
- Costo por falso positivo: 1.162.600 ÷ (460 × 365) = **USD 6,92**.
- Meta del caso: falsos positivos bajo 15 % de los bloqueos, sin dejar pasar más fraude.

**Paso 1 · Cuántos bloqueos hay hoy.** Si 460 son el 40 %, los bloqueos son 460 ÷ 0,40 = 1.150 al día, y los bloqueos correctos (fraude real) son 1.150 − 460 = **690 al día**.

**Paso 2 · Cuántos falsos positivos quedan con la meta.** Se mantienen los 690 bloqueos correctos (sin dejar pasar más fraude). Con 15 % de falsos positivos sobre el total de bloqueos: FP = 690 × 0,15 ÷ 0,85 = **122 al día**.

**Paso 3 · Cuánto se ahorra.**

| Concepto | Escenario de la meta | Escenario prudente (la mitad de la mejora) |
|---|---|---|
| Falsos positivos al día | 460 → 122 | 460 → 291 |
| Falsos positivos evitados al día | 338 | 169 |
| Falsos positivos sobre los bloqueos | 15 % | 30 % |
| Ahorro al año (evitados × 365 × USD 6,92) | USD 855.000 | USD 427.000 |
| Ahorro al mes | USD 71.200 | USD 35.600 |

**Paso 4 · Cuánto cuesta la solución.** Con 200.000 transacciones al día, la solución en AWS cuesta **USD 57 al mes**: EC2 `t3.medium` con disco e IP (36,42), API Gateway (6,00), endpoint serverless de SageMaker (9,72), S3 (0,12), CloudWatch (1,06) y LLM de pago (4,00). El cálculo está en el capítulo 8 y en el diagrama de despliegue. Con un millón de transacciones al día y dos `t3.xlarge`, sube a unos USD 360 al mes, muy por debajo del tope del caso de USD 6.000.

**Paso 5 · El neto.**

| Concepto | Escenario de la meta | Escenario prudente |
|---|---|---|
| Ahorro al mes | USD 71.200 | USD 35.600 |
| Costo de la solución al mes | −USD 57 | −USD 57 |
| **Beneficio neto al mes** | **USD 71.143** | **USD 35.543** |

**Inversión y recuperación.** Supuesto del equipo: 240 horas de trabajo (80 por integrante) a USD 25 la hora, es decir, USD 6.000. Se recuperan en 6.000 ÷ 71.143 ≈ 0,08 meses (unos 3 días) en el escenario de la meta, y en 6.000 ÷ 35.543 ≈ 0,17 meses (unos 5 días) en el prudente.

**Qué supuesto mueve más el resultado.** La reducción de falsos positivos: es lo único que no medimos todavía en producción. Si solo se lograra el 10 % de la mejora, el ahorro sería de unos USD 7.100 al mes, que sigue siendo mayor que el costo. El punto de equilibrio son **8 falsos positivos evitados al mes** (57 ÷ 6,92), menos de uno cada tres días.

**Lo que no se cuenta.** No se suma ningún ahorro por fraude evitado, aunque el modelo detecta el 93,3 % del fraude en la muestra: el caso pide no dejar pasar más fraude, no ganar más. El ahorro por falsos positivos tampoco es utilidad de la empresa: es el costo que le atribuye el caso a cada cliente bueno bloqueado (USD 6,92). Y no se cuenta el tiempo ahorrado a los analistas.

---

## 5. Riesgos del cambio para la operación y cómo se controlan

| N.º | Riesgo | Qué podría pasar | Control | Relación |
|---|---|---|---|---|
| R1 | Más falsos positivos en producción que en la muestra | La muestra tiene 11,2 % de fraude y la producción 0,012 %: con el mismo modelo, el porcentaje de falsos positivos puede ser mucho mayor | Riesgo sube el umbral de bloqueo sin desplegar (C2); modo sombra antes de decidir (el motor legado sigue decidiendo mientras Randuin solo compara); revisión semanal (C3) | Cap. 11, riesgo del modelo |
| R2 | Decisiones por reserva en vez de por el modelo | El arranque en frío del endpoint (6 a 11,5 s) y la CPU de la EC2 hicieron que el 13,7 % de las decisiones saliera por reserva | La política de reserva evita que se caiga un pago; se vigila `pct_reserva`; las optimizaciones del informe de testing la reducen | Cap. 10, RNF1 y RNF3 |
| R3 | Los analistas no alcanzan | El caso estima 2,4 % de transacciones a revisión: unos 4.800 casos al día para 6 analistas, unos 800 cada uno | La cola ordena por probabilidad × monto, y el resumen acorta cada revisión (C1); si la cola crece, Riesgo sube el umbral de revisión (C2) | Cap. 11, riesgo operativo |
| R4 | El LLM redacta algo incorrecto o filtra datos | Un resumen que contradice las razones, o con un dato personal | El LLM solo recibe razones ya calculadas y sin datos personales, y nunca decide; el resumen se marca como generado; el analista contrasta con las razones (C1) | Cap. 8, seguridad |
| R5 | La API de NVIDIA no responde | Los resúmenes no llegan | Camino «resumen degradado»; la cola guarda los pedidos fallidos en una cola de reserva; el analista trabaja con las razones | Cap. 10, RNF3 |
| R6 | La EC2 es un solo punto de falla | Si se cae, no hay decisiones de Randuin | A 150 ms el core usa el motor legado, que sigue encendido. En producción se propone un balanceador y dos zonas (capítulo 9) | Cap. 7 y 9 |
| R7 | El modelo se envejece o aprende un sesgo | Solo se entrenó con transacciones revisadas, y el fraude cambia | Las etiquetas de los analistas alimentan el reentrenamiento; cada decisión guarda la versión del modelo, y `/api/metricas` muestra la versión en uso | Cap. 11, deuda técnica |
| R8 | Un cambio de umbral sin control | Se bloquean clientes buenos por un ajuste mal pensado | `POST /umbrales` exige quién autoriza y el motivo, y guarda cada versión; solo Gerencia de Riesgo cambia los umbrales (C2) | Cap. 8, seguridad |
| R9 | Resistencia de los analistas al cambio | No confían en las razones o en el resumen | Cada decisión trae sus razones y la versión del modelo; el analista siempre tiene la última palabra (C1); se capacita con casos reales antes de pasar de modo sombra a decisión | Cap. 11 |

**Cómo se conecta con los objetivos de la empresa.** El caso pide bajar los falsos positivos sin dejar pasar más fraude, decidir en menos de 100 ms y poder explicar cada decisión. El TO-BE ataca cada uno: el modelo reduce los bloqueos injustos (dolor 1 y 2), la reserva y el respaldo protegen la latencia y la continuidad (dolor 4), y las razones, la traza y las etiquetas dan explicación y aprendizaje (dolores 5 y 6). La persona conserva el control donde un error cuesta más: aprobar un bloqueo (C1), cambiar un umbral (C2) y vigilar el sistema (C3).

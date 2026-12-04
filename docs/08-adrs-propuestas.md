# ADRs propuestas

Estas ADRs complementan las decisiones ya registradas en `docs/02-SDD.md`. Deben promoverse a ADR formal cuando el equipo apruebe el alcance tecnico.

## SDD-ADR-016 Versiones base del stack

- Frontend: Node.js 22 LTS (mínimo 22.12 por Vite 7 y transformación TypeScript), pnpm 10, React 19, TypeScript 5.8, Vite 7.
- Backend: Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic.
- Pruebas: Pytest, Playwright, Ruff, MyPy, Vitest.
- Infraestructura local: Docker Compose con PostgreSQL 16 y Redis 7.

Justificacion: fija reproducibilidad sin introducir dependencias de negocio prematuras.

## SDD-ADR-017 Contratos compartidos por JSON Schema

Los contratos entre apps, API, gateway y workers se versionaran en `packages/contracts/schemas`.

Reglas:

- todo contrato publico incluye `schema_version`,
- los cambios incompatibles crean version nueva,
- las pruebas de contrato validan ejemplos deterministas,
- los adaptadores externos traducen hacia el modelo canonico.

## SDD-ADR-018 Health checks y readiness

Cada servicio expone:

- `GET /health/live`: proceso vivo,
- `GET /health/ready`: dependencias minimas disponibles,
- `GET /health/version`: version, commit y entorno.

Fase 0 implementa health sin dominio. Fases posteriores agregan dependencias reales.

## SDD-ADR-019 Gateway Windows instalable

El gateway local se implementara como servicio instalable para Windows con:

- SQLite WAL,
- outbox/inbox persistente,
- spool persistente de impresion,
- WebSocket local,
- logs JSON,
- actualizacion controlada y rollback.

El gateway no se despliega en Easypanel.

## SDD-ADR-020 Modelo inicial de errores

Los errores de negocio usaran codigos estables:

- `VALIDATION_ERROR`,
- `PERMISSION_DENIED`,
- `STATE_TRANSITION_DENIED`,
- `IDEMPOTENCY_CONFLICT`,
- `OFFLINE_CONFLICT`,
- `EXTERNAL_PROVIDER_UNAVAILABLE`,
- `AUDIT_REQUIRED`.

Los controladores HTTP solo traducen errores; no contienen reglas de dominio.

## SDD-ADR-021 Auditoria append-only

La auditoria se modela como eventos append-only con:

- actor,
- alcance,
- accion,
- entidad,
- antes/despues cuando aplique,
- correlation id,
- causation id,
- timestamp UTC.

No se elimina auditoria para simplificar pruebas o migraciones.

## SDD-ADR-022 Services como limites logicos iniciales

El directorio `services/` representa limites de dominio y pruebas, no procesos desplegables independientes durante fase 0 y fase 1.

Esto preserva monolito modular y evita un big bang de microservicios.

## SDD-ADR-023 Propuesta — transición reversible a perfiles acumulativos

**Estado: aprobada el 2026-08-10.** Alternativas evaluadas: (A) mapear cada rol semilla explícitamente a un
perfil nuevo y requerir decisión para Administrador corporativo; (B) convertir Administrador
corporativo automáticamente en Dueño; (C) conservar permisos efectivos y presentar nuevos perfiles
sólo como plantillas. Se recomienda A con dry-run, tabla de mapeo, reporte de diferencias,
aprobación por organización y downgrade que restaure asignaciones. B queda descartada porque concede
todo/todas las sucursales sin decisión individual verificable. PCO-001 siembra perfiles/permisos y
registro de mapeo, pero no asigna Dueño automáticamente ni altera permisos legacy de Cajero.

El registro conserva ciclos históricos append-only: sólo puede existir un mapping activo
`pending|mapped` por usuario/perfil; los `reversed` anteriores coexisten. La concesión
`organization_all_permissions` es un invariante estructural de `scope=organization`: no se borra,
reduce por permisos ni convierte a branch. Renombrar no modifica autoridad y exige al mismo nivel de
autoridad; `access.organization.all_branches` ordinario no sustituye el grant.

El bootstrap inicial queda fuera de Alembic y HTTP: es un comando interno idempotente que sólo acepta
organización, actor operacional, procedencia y la configuración explícita de los dos usuarios
confirmados. La validación de ambos usuarios/rol/conflictos precede cualquier inserción. El mapeo pasa
por `PENDING -> MAPPED -> REVERSED`, guarda snapshot mínimo sin PII y sólo añade/retira la asignación
destino creada por él; no elimina historial ni convierte por nombre o automáticamente a un legacy.

## SDD-ADR-024 Aprobada — identidad y versiones de conceptos de caja

**Estado: aprobada por el Dueño de producto para PCO-002 el 2026-08-11 mediante la instrucción
“Sí, adelante”.** No sustituye ni revoca otro ADR. Se separa la identidad corporativa con código
inmutable de sus versiones publicadas. La alternativa de sobrescribir una sola fila se descarta
porque pierde la configuración histórica que los movimientos de PCO-003 deberán congelar. La
alternativa de activar el ledger en la misma entrega se descarta para conservar un incremento
reversible sin escrituras financieras.

Cada mutación se registra en una tabla de comandos con clave idempotente organizacional, hash del
payload canónico y resultado estable. Archivar conserva identidad/versiones y sólo la excluye de la
proyección efectiva. El downgrade de esquema sólo elimina tablas vacías; si existe historia queda
bloqueado y el rollback de aplicación desactiva rutas conservando datos.

La aprobación autoriza especificación e implementación aislada de PCO-002; no autoriza PCO-003,
commit, push, despliegue, migración productiva ni modificación de datos reales. La implementación
queda a cargo de Terra y sólo cambia de `Disenado` después de evidencia técnica auditada por Sol.

## SDD-ADR-025 Aprobada — ledger de caja compatible y compensatorio

**Estado: aprobada por el Dueño de producto para PCO-003 el 2026-08-11 mediante la instrucción
“Adelante con el PCO-003 completamente”.** No sustituye ni revoca `SDD-ADR-024`: consume el catálogo
versionado que ese ADR dejó como precondición y conserva identidad e historia de conceptos.

PCO-003 amplía en sitio la tabla legacy `cash_movements` sin reescribir ni borrar sus filas. Los
movimientos nuevos conservan importe positivo en centavos, tipo persistido `deposit|withdrawal`,
snapshot de la versión efectiva del concepto para comandos manuales, referencia, evidencias opacas,
actor, turno, sucursal, procedencia e identidad de compensación. Las filas legacy `withdrawal` y
`cash_reversal` continúan legibles; la proyección Python interpreta `cash_reversal` como entrada
compensatoria y no lo duplica. La alternativa de crear un segundo ledger se descarta porque dividiría
la fuente financiera y duplicaría compras; la alternativa de normalizar destructivamente la historia
legacy se descarta porque impediría una reversión verificable.

Una tabla de comandos separada aplica idempotencia por `(organization_id, idempotency_key)` y guarda
hash canónico y resultado estable. La clave técnica de la fila legacy puede ser un derivado SHA-256,
pero nunca sustituye la identidad de comando ni se expone como autoridad. La compensación crea un
movimiento opuesto, exacto y único; no actualiza ni elimina el original. El efectivo esperado se
calcula sólo en Python como fondo inicial más pagos `cash` confirmados más depósitos menos retiros,
incluidas compras y compensaciones exactamente una vez.

La aprobación autoriza especificación, implementación aislada por Terra, auditoría iterativa por Sol
y, sólo después de todos los gates verdes, commit, PR/merge y push. No autoriza despliegue,
`alembic upgrade` productivo, datos reales, PCO-004+, corte final, cierre operativo nuevo ni
sincronización offline. El edge gateway permanece fail-closed para movimientos manuales hasta PCO-008.

## SDD-ADR-026 Aprobada — cierre operativo, turno de cobro y snapshots de ventas

**Estado: aprobada por el Dueño de producto para PCO-004 el 2026-08-12 mediante la instrucción
“Adelante autorizado, bajo las mismas condiciones y requerimientos”.** Extiende, no sustituye,
`SDD-ADR-025`: cierre, movimientos, compras cash y pagos comparten la frontera transaccional del
turno, mientras corte final permanece en PCO-006.

Se elige un cierre append-only separado en `cash_shift_closures`, con estado
`OPEN -> CLOSING -> OPERATIVELY_CLOSED`, actor y resumen autoritativo congelado. Apertura/cierre usan
un command log idempotente. El cierre canónico recibe turno por ruta y body vacío; contado, esperado,
diferencia y cualquier autoridad afirmada por el navegador se rechazan. `cash_shift_cuts` conserva
historia legacy, pero PCO-004 no vuelve a escribirlo. El alias `/cash-shifts/close` falla cerrado ante
el payload anterior de contado para impedir que un cliente desactualizado fabrique diferencias.

Se elige atribuir cada pago al turno `OPEN` de la caja que efectivamente confirma el cobro.
`orders.cash_shift_id` conserva el turno de captura y `payments.cash_shift_id` el turno de cobro. La
alternativa de reutilizar el turno de captura se descarta porque un pago diferido puede ocurrir tras
su cierre; la alternativa de permitir pagos sin turno se descarta porque rompe efectivo esperado,
responsabilidad por caja y resumen congelado. Si pago y cierre compiten, sólo el ganador del guard
confirma; el perdedor falla sin escritura parcial.

Se eligen snapshots append-only de operación y línea al confirmar pago, más familia congelada al
crear/enmendar la línea. El backfill legacy desde producto-categoría se marca
`legacy_catalog_backfill`; no se presenta como verdad histórica perfecta. Impuesto, descuento o
cortesía sin fuente quedan desconocidos. Cada indicador devuelve centavos conocidos y número de
operaciones desconocidas. Se descarta consultar catálogo vigente, aplicar una tasa de IVA asumida o
inferir cortesía por diferencia, porque cualquiera reescribiría la historia. Todos los agregados y
conteos viven en Python; React sólo presenta DTOs.

La superficie canónica del monitor vive en POS `/sales-monitor`, protegida por
`reports.sales.read`. No duplica el placeholder Admin ni introduce estación, impresión,
Excel/descarga o formato de nota de consumo. La revisión `0038` es aditiva y lineal desde `0037`; el
downgrade sólo retira backfill sin historia nueva y se bloquea cuando existe cierre, comando o
snapshot capturado.

La aprobación autoriza documentación, pruebas RED, implementación aislada por Terra Alto, auditoría
iterativa por Sol y, con todos los gates verdes, commit, PR/merge, despliegue, migración y canary
controlado de PCO-004. No autoriza cierre de un turno comercial real: el canary debe usar una caja QA
dedicada o detenerse para autorización específica. Tampoco autoriza corte final, reapertura, offline,
PCO-005+ ni cálculo fiscal no definido.

## SDD-ADR-027 Aprobada — reapertura mediante corrección enlazada y compensatoria

**Estado: aprobada por el Dueño de producto el 2026-08-14 mediante la instrucción exacta
“Apruebo SDD-ADR-027 y el paquete PCO-005B”.** La aprobación autoriza propagación documental,
implementación y pruebas R3 en una tarea aislada de Terra, y auditoría iterativa de Sol. No autoriza
commit/merge/push del código resultante, despliegue, migración, configuración ni datos productivos;
esos gates conservan autorización separada.

PCO-005A demostró que solicitud y decisión pueden operar sin alterar el pedido protegido. Para
PCO-005B se propone que `APPROVED -> APPLIED` no reabra ni reescriba el pedido, pago, snapshot de
venta, turno o corte original. En su lugar, crea una corrección enlazada, append-only y versionada,
cuya imagen deseada de líneas y plan de compensación son aprobados de forma exacta por Dueño antes
de ejecutarse atómicamente.

La corrección calcula en backend Python, con enteros de centavos y snapshots históricos, la
diferencia financiera y de componentes. El pago original permanece `CONFIRMED`. Una diferencia
positiva genera un cargo adicional confirmado en un turno vigente; una diferencia negativa genera
un reembolso enlazado. Efectivo crea el movimiento compensatorio correspondiente en el turno actual;
tarjeta o transferencia requieren método y evidencia de confirmación manual mientras no exista un
adaptador de proveedor. Ninguna operación histórica cambia de turno ni se libera de un corte.

Para producción, una reducción de una línea `PENDING` cancela la tarea y libera sólo su reserva; una
línea `IN_PROGRESS` bloquea la aplicación para evitar una clasificación ambigua; una reducción de
una línea `COMPLETED` exige por cantidad afectada la clasificación explícita `waste|recovery`. La
merma conserva el consumo y agrega evidencia; la recuperación crea movimiento positivo enlazado.
Toda cantidad agregada crea una reserva y una tarea nueva. La corrección no consulta recetas o
precios actuales para reconstruir lo histórico: la imagen original usa snapshots y las adiciones
usan el catálogo/receta vigentes como una operación nueva identificable.

Alternativas descartadas en la propuesta: cambiar el total del pedido cerrado dejando el pago
original apuntando a un total distinto; borrar o editar el pago; revertir snapshots; reasignar la
venta al turno actual; y permitir una corrección con producción `IN_PROGRESS`. Una alternativa más
estrecha, permitir sólo correcciones de total idéntico y producción `PENDING`, reduce riesgo pero no
completa el requerimiento de modificación de cuentas pagadas.

La transición de propuesta a aprobada habilita especificación, RED e implementación aislada.
`/apply` conserva `order_reopen_policy_pending` en `main` y en producción hasta que la implementación
PCO-005B supere auditoría, publicación, migración y canary mediante sus gates independientes.

## SDD-ADR-028 Aprobada — identidad offline limitada y reconciliación atómica

**Estado: aprobada por el Dueño de producto el 2026-08-15 mediante “Apruebo SDD-ADR-028 y el paquete
PCO-008”.** El alcance es exclusivamente `cash.movement.create.v1` para depósitos y retiros manuales
ya gobernados por PCO-003. Pedidos, pagos, compras, compensaciones, apertura/cierre, cortes, KDS,
impresión e inventario permanecen fail-closed fuera de la allowlist.

El transporte usa una credencial técnica rotatoria ligada a organización, sucursal y dispositivo; el
actor usa un grant offline firmado, emitido desde una sesión vigente, ligado a los mismos bindings y
con duración máxima de dos horas. El gateway no recibe la clave de sesión ni puede afirmar permisos.
Al reconciliar, PostgreSQL vuelve a resolver actor activo, permiso exacto, alcance, turno `OPEN`,
concepto efectivo e idempotencia.

El outbox transita `PENDING_SYNC -> SYNCING -> CONFIRMED|CONFLICT`. Los fallos de transporte regresan
a pendiente con backoff; una denegación estable queda visible como conflicto y nunca genera
compensación automática. Movimiento, command log, inbox, evento, auditoría y checkpoint por sucursal
se confirman en una sola transacción. El checkpoint usa una fila serializada, no `max()+1` sin lock.

## SDD-ADR-029 Aprobada — Ed25519 y runtime local del gateway

**Estado: aprobada por el Dueño de producto el 2026-08-15 mediante “Apruebo SDD-ADR-029 y el paquete
PCO-008R”.** El grant se firma con Ed25519: la clave privada vive sólo en la API central y el gateway
recibe únicamente un llavero público versionado por `kid`. Firma, versión, ventana, capability y todos
los bindings fallan cerrados. Se aprueba `cryptography` como dependencia crítica acotada.

El runtime escucha sólo en loopback, usa CORS de origen exacto, SQLite WAL versionado, transporte TLS
verificado sin redirects/proxy ambiental y timeouts finitos. Configuración, credencial y SQLite se
separan; credenciales/grants nunca aparecen en logs o respuestas. Instalación real, provisión real,
despliegue, migración productiva y rollout siguen requiriendo autorización separada.

## Reserva de numeración PCO-008/008R

`SDD-ADR-028` y `SDD-ADR-029` están aprobadas en el paquete local PCO-008/008R, pero sus artefactos
aún no pertenecen a `main`. `PCO-008P` debe trasplantarlas sin renumerarlas antes de declarar
trazabilidad completa. Esta reserva no declara publicado, integrado ni desplegado ese paquete.

## SDD-ADR-030 Aprobada — frontera operacional default-deny y artefactos sensibles

**Estado: aprobada por el Dueño de producto el 2026-08-19 mediante la instrucción exacta
“Apruebo SDD-ADR-030, SDD-ADR-031 y los paquetes SEC-001A, OPS-WAVE-001R, MOB-ORD-001 y PCO-008P
para implementación y pruebas aisladas por Terra, con auditoría posterior de Sol”.**

Se propone exigir identidad humana o de dispositivo, capacidad granular y alcance backend en todas
las rutas operacionales de seed, KDS, sync e impresión; mover seeds a comandos internos idempotentes;
y separar `QUEUED/CLAIMED/FAILED` del acuse autoritativo `PRINTED`. Se propone además bloquear en CI
bases, respaldos y secretos, y conservar sólo fixtures sintéticos.

La decisión de código no autoriza por sí misma cambiar la visibilidad del repositorio, rotar
credenciales, reescribir historia Git ni eliminar copias remotas. Esas operaciones se ejecutarán como
contención `SEC-001B`, con inventario, responsables, respaldo, ventana y autorización humana propia.

Consecuencias: rompe clientes anónimos existentes y exige rollout coordinado de credenciales de
dispositivo; reduce superficie de escalación y evita estados de impresión falsos. La especificación
completa, alternativas y rollback están en SDD §39.1/39.4.

## SDD-ADR-031 Aprobada — ingreso público canónico y confirmaciones veraces

**Estado: aprobada por el Dueño de producto el 2026-08-19 con la misma instrucción registrada en
SDD-ADR-030.**

Se propone persistir una `PublicOrderIntent` idempotente, resuelta por clave pública de sucursal y
validada/calculada en Python, antes de mostrar éxito. La aceptación autenticada reutiliza el dominio
canónico de pedidos y nunca crea o escoge un turno de caja. Redis limita escrituras públicas; una
indisponibilidad de control, configuración o persistencia falla cerrada. WhatsApp queda como
proyección posterior al commit mediante adaptador configurable.

Consecuencias: el flujo pasa de mejor esfuerzo a resultado consultable y puede exigir un paso de
revisión operacional; elimina folios simulados y divergencia de totales, a costa de una migración
aditiva, nuevos estados y una UI de error/resultado incierto. La especificación completa,
alternativas y rollback están en SDD §39.2/39.4.

## SDD-ADR-034 Aprobada — IA administrativa propone y Python conserva autoridad

**Estado: aprobada por el Dueño de producto el 2026-08-29 mediante la instrucción de implementar el
plan del asistente administrativo con Terra medio y auditoría posterior.** La autorización cubre
especificación, código y pruebas locales. No autoriza clave, envío de datos real, configuración,
despliegue, migración o canary productivo.

Se adopta un adaptador de proveedor únicamente backend y default-off. El modelo recibe contexto
allowlist mínimo y produce JSON estricto; no recibe SQL, credenciales ni puertos de escritura. La
salida se persiste sólo después de validación Python como una propuesta de una acción, con estado,
fingerprint, expiración, fuentes y evidencia humana. La aceptación explícita revalida identidad,
permiso, versión e idempotencia y llama el servicio canónico; por tanto el LLM nunca constituye
autoridad de producto, receta, insumo, modificador, dinero o inventario.

Se descartan acceso directo del modelo a la base, tool-calling de mutación, aplicar al terminar la
conversación, change sets multiacción con commits parciales, confiar en permisos del cliente y
persistir prompts/transcripts. La contrapartida es una configuración compuesta por pasos revisables;
se acepta para preservar atomicidad, reversibilidad y auditoría del MVP.

## SDD-ADR-035 — dominio compartido y protocolo explícito de pedidos offline

Decisión técnica de ORD-OFF-001 dentro de la implementación autorizada por el usuario: reutilizar
el paquete Python interno de dominio/API en el gateway, con sesiones SQLite y contexto explícito
de catálogo/identidad/tiempo. No duplicar reglas monetarias o de inventario en TypeScript ni confiar
en filas calculadas por un cliente. La dependencia es interna al monorepo; su empaquetado debe
instalarse y probarse junto al gateway. No se agrega un proveedor externo ni dependencia crítica nueva.

PCO-008 conserva su contrato cash y límites actuales. Pedidos usa contratos/grants independientes,
bundle inmutable central y replay determinista transaccional según SDD47. En modo local, el gateway
es el destino único de comandos del pedido incluso conectado. Se rechaza el fallback automático de
una escritura ambigua a otro servidor. Un conflicto conserva evidencia y exige resolución explícita.

LAN sólo se habilita por configuración TLS explícita. La decisión autoriza código y pruebas aisladas;
no instala servicios/certificados ni modifica sucursales o producción.

## SDD-ADR-036 Aceptada — comando atómico de configuración de producto

**Estado: aceptada el 2026-09-23.** La decisión fue autorizada por la responsable del producto al
elegir la opción 2: aplicar únicamente los cambios importantes documentados dentro del marco de
referencia. La aceptación autoriza este incremento de código y pruebas, no despliegue ni migración
productiva.

Para `ADMIN-PROD-001` se propone sustituir la secuencia del navegador “guardar producto y después
asignar subgrupo” por un comando Python versionado, idempotente y transaccional. El comando conserva
como autoridades separadas pero coordinadas el producto, la versión de precio y la asignación
canónica de subgrupo. La receta y la composición permanecen versionadas mediante sus propios
contratos y no se incrustan en esta escritura.

La decisión usa IDs estables para categoría/subgrupo y códigos canónicos para estación; las etiquetas
humanas sólo pertenecen a presentación. Una tabla de comandos conserva hash y resultado para
recuperar confirmaciones perdidas. La actualización exige la versión observada del producto. Helpers
internos dejan de confirmar transacciones parciales cuando participan en esta orquestación.

Se descartan:

- mantener dos peticiones y compensar desde React, porque una caída deja configuración parcial;
- ampliar el payload actual y seguir ignorando campos desconocidos, porque fabrica éxito;
- guardar toda la ficha en una columna JSON, porque debilita contratos, consultas e historia;
- incluir receta en el mismo comando, porque su versionado, permiso y alcance son distintos;
- generar una clave aleatoria en el navegador, porque no garantiza unicidad ni trazabilidad.

Consecuencias: requiere una migración aditiva para evidencia idempotente, refactor de límites de
transacción y transición coordinada de frontend/API. A cambio, elimina guardados parciales, permite
replay verificable y hace que cada control editable corresponda a persistencia canónica. La
especificación completa, compatibilidad y pruebas adversariales están en SDD §48. Esta ADR no
autoriza migración, despliegue, configuración ni modificación de datos productivos.

## SDD-ADR-037 Aceptada para implementación local — workspace compartido, previews Python y comandos recuperables

**Estado: aceptada para código y pruebas locales el 2026-09-30** por la instrucción posterior
“proceed”. Se mantiene autorización separada para migración productiva, release, configuración
y datos productivos.

SR-WORKSPACE-001 diseña editor presentacional compartido y DTOs estrictos, con funciones puras Python
reutilizadas por preview y escritores. No duplica fórmulas de cantidad/costo en React. Creación de
compra y copia completa usan evidencia durable de comando, reautorización de replay y transacciones
atómicas. Confirmar/cancelar reutiliza dominio; alta de catálogo no recibe inventario.

Se descartan cálculo JavaScript provisional, guardado parcial por fila, documentos temporales para
totales, sustitución implícita de proveedor y clonación legacy de componentes. Unique de folio no
recupera respuestas perdidas. Tampoco se importa semántica fiscal/culinaria del software de referencia.

Consecuencias: nuevas rutas/DTOs, refactor focal de transacciones y posible migración aditiva de
comandos, sin dependencia externa crítica. Editor depende de backend compatible; sin preview online
no inventa importes. Rollout conserva clientes vigentes y bloquea nuevas funciones hasta tener sus
dependencias. Rollback preserva ledger, snapshots y evidencia. Detalles en SDD §51 y plan.

## SDD-ADR-038 Aceptada — excepción explícita de catálogo en compra urgente

**Estado: aceptada para código y pruebas locales el 2026-10-03.** La solicitud de producto autoriza
la excepción visible; migración, despliegue y datos productivos conservan autorización separada.

La compra mantiene un proveedor real en cabecera. Sólo una casilla explícita y motivo obligatorio
permiten seleccionar una presentación activa asociada a otro proveedor como referencia canónica de
insumo, empaque y conversión. El servidor congela ambos proveedores y el motivo en el snapshot de
línea, calcula con Python/`Decimal` y audita el conteo. La confirmación no cambia precio ni historial
de la presentación ajena. Se descartan fallback automático, alta silenciosa, duplicar presentación
y recibir contra un insumo libre, porque rompen trazabilidad o equivalencias.

## SDD-ADR-039 Aceptada — apariencia del catálogo POS por sucursal

**Estado: aceptada para código y pruebas locales el 2026-10-03.** Se agrega un booleano de sucursal
con default compatible `true`, expuesto por la sesión canónica y escrito sólo con `admin.manage`.
La preferencia afecta exclusivamente visuales del área central; la barra superior conserva iconos.
Se descartan `localStorage` y preferencia por usuario porque producirían una experiencia distinta
sin control administrativo y sin auditoría. La migración productiva requiere autorización separada.

## SDD-ADR-040 Aceptada para diseño — alcance de configuración separado y movilidad POS explícita

**Estado: aceptada para especificación y plan el 2026-10-10.** No autoriza código, migración,
configuración, despliegue ni datos productivos; esos pasos siguen el paquete R3 BRANCH-SCOPE-001.

Se separa `configuration_scope` de `active_branch`. Admin comienza en alcance organización y exige
scope discriminado en cada escritura; la configuración central se hereda y las diferencias locales
usan tablas de excepción/versionado del dominio, nunca copias de entidades. POS mantiene una
sucursal activa concreta. Cajero y Cajero jefe quedan fijos; Supervisor y Administrador reciben una
concesión persistida `organization_branch_workspaces`, y Dueño reutiliza su autoridad organizacional.
La movilidad exige además `pos.branch.select`; Cajero, Cajero jefe y Líder permanecen fijos, de modo
que ni el nombre del rol ni el cliente amplían
alcance o permisos.

Cambiar de sucursal es un comando idempotente revalidado por backend y bloqueado por turno abierto,
resultado incierto, grant offline o reconciliación pendiente. Reasignar personal es otro comando,
con `staff.branch.reassign`, versión optimista, locks y auditoría; no se confunde selección temporal
con cambio de adscripción. Cada operación operativa scoped exige un workspace opaco único y vigente ligado a
actor, sucursal y versión; `GET /auth/session` sólo hidrata y `POST /auth/branch-selections` es la única
transición. Las concesiones offline se registran en una autoridad común y su emisión comparte lock
con selección/reasignación. Presentaciones conservan identidad/base corporativa, mientras costos,
preferencia e historial de compra efectivos se aíslan por sucursal. Las migraciones son aditivas y
forward-only, con activación default-off y rollback por drenado que preserva historia.

Se descartan: usar un único selector para configuración y operación, porque mezcla autoridades;
inferir “todas” de `branch_id` ausente o de la primera sucursal, porque fabrica alcance; convertir
Supervisor/Administrador en Dueño o conceder permisos por etiqueta, porque escala privilegios;
clonar catálogos por sucursal, porque diverge identidad e historia; permitir cambio offline, porque
no puede revalidarse; y actualizar directamente `user_roles` desde UI, porque omite locks,
idempotencia, bloqueadores y auditoría.

## SDD-ADR-043 Aceptada para implementación local — comandos fiscales y evidencia final

La autorización del paquete AUD-2026-10-13 y D02 incorporan facturación directa mediante adaptador,
limitada a pedidos pagados por completo y no cancelados. FISCAL-001, SDD §62, gobierna permisos
propios, emisor por razón social, snapshot fiscal exacto, relaciones completas e intenciones
durables. El worker libera la transacción antes de red y recupera incertidumbre con la misma
identidad externa. UUID y estados finales necesitan evidencia final, nunca fallback local.

Se descartan emisión síncrona sin intención persistida, permisos heredados de orders.read,
IVA/datos fiscales inventados, mock implícito ante configuración ausente y cancelación final al
recibir una mera solicitud pendiente. Son necesarios schema aditivo, recuperación, proyecciones
sin secretos y pruebas de fallos/concurrencia. No introduce una dependencia crítica nueva: conserva
Facturapi detrás del adaptador. Sandbox, configuración, migración y emisión productiva requieren
autorización separada; el contrato especificado aún no acredita los gates runtime F02..F04.

F02 separa el registro organizacional legacy de identidades explícitas por razón social y revisiones
append-only cifradas con AES-256-GCM, usando `cryptography` ya declarada. AAD liga organización,
configuración y versión; keyring/clave activa son explícitos, sin fallback a la clave de sesión.
Documentos nuevos retienen la revisión del emisor; una rotación no cambia su origen histórico.
Las migraciones no copian claves ni inventan asignaciones para documentos antiguos. Se descarta
sobrescribir el registro legacy o guardar claves por emisor en texto plano porque rompe identidad,
historia y separación de secretos. La provisión/rotación productiva conserva autorización separada.

La lectura fiscal corporativa se autoriza sobre el recurso de la organización sin exigir un
workspace operativo. La historia de una sucursal inactiva requiere `invoicing.read` corporativo o
una asignación directa a esa sucursal con el permiso; la movilidad del workspace sólo se extiende
a sucursales activas. Estas excepciones de lectura no conceden emisión, preparación ni cancelación.
SDD §62.1 conserva la autoridad del contrato; el ingreso y la UI sin sucursal activa siguen pendientes.

## SDD-ADR-048 Aceptada como especificación — corte ciego sin autoridad financiera implícita

Decisión canónica en [SDD §71](02-SDD.md#71-corte-ciego-001--contrato-aprobado-de-corte-ciego),
derivada de CC-D01..12 aprobadas y PRD-FR-289..300. Extiende UserCashCut preservando
estados, snapshots, exclusividad de operaciones y compensaciones. Separa declaración,
conciliación por medio, completitud offline y custodia; permite finalizar con pendientes
externos explícitos, pero nunca con operaciones locales desconocidas. Proyección operativa
ciega separada de lectura financiera Dueño/delegado y corrección exclusiva Dueño.

Se descartan herencia nominal de autoridad, ocultamiento sólo visual, edición del original
y finalización simultánea local/central. No introduce dependencias. Requiere diseño técnico
aditivo, pruebas de autorización/concurrencia/recuperación y transición entre turnos por
sucursal antes de habilitar. Aceptar la especificación no autoriza implementar ni desplegar.

Detalle técnico de ADR-048 cerrado en F1-02: [permisos y lecturas financieras](02-SDD-corte-ciego-fase-1.md).
Concesión humana separada de roles/capabilities técnicas, registro aditivo, proyecciones
v2 y revocación revalidada. Inventario y pruebas previstas vinculados en §71.14; no
implica código, migración ejecutada ni activación.

## SDD-ADR-050 Aceptada para implementación local — Pagos mixtos atómicos con N métodos y regla SAT

Decisión canónica en [SDD §73](02-SDD.md#73-mixed-pay-001--pagos-mixtos-atómicos-con-n-métodos-y-regla-sat), derivada de `PRD-FR-305..308`.
Se adopta un modelo de grupo de liquidación atómico sobre `payments` mediante las columnas
aditivas `settlement_group_id` y `leg_index` (entero `>= 0`, con constraint de grupo en
tramos `leg_index > 0`), sustituyendo `uq_payments_confirmed_order` por los índices únicos
parciales `uq_payments_confirmed_order_primary` (`order_id WHERE status = 'CONFIRMED' AND leg_index = 0`)
y `uq_payments_confirmed_order_leg` (`order_id, leg_index WHERE status = 'CONFIRMED'`), más
`ix_payments_settlement_group`. El tramo primario (`leg_index = 0`) concentra las llaves
foráneas de `sales_operation_snapshots`, `delivery_sale_snapshots`, `payment_commands`,
`order_payment_adjustments` y la evidencia `operational_intents`, evitando duplicar ventas,
entregas o ingresos mientras cada tramo conserva su fila inmutable en `payments` para caja,
cortes, conciliación por medio y cálculo SAT `FormaPago`.

Se descartan tres alternativas: (1) pagos parciales secuenciales con estado `PARTIALLY_PAID`,
porque introducen saldos abiertos vulnerables a cancelaciones, descuentos o cortes de turno
inconclusos; (2) serializar el desglose dentro de un arreglo JSON en una sola fila de
`payments`, porque rompe consultas SQL del libro de caja, corte ciego y conciliación por
medio; y (3) emitir múltiples `sales_operation_snapshots` por pedido, porque duplica ventas
e importes netos en reportes y P&L. No introduce dependencias nuevas; conserva paridad
determinista `_id()` offline para pagos simples y requiere migración `0110_mixed_payments_atomic`
con preflight de duplicados y bloqueo de downgrade ante historia mixta.

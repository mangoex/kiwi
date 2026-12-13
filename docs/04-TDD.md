# TDD — Test-Driven Development Strategy

CORTE-CIEGO-001: [estrategia de verificación](04-TDD-corte-ciego.md),
TDD-TS-157..160 y TDD-TC-450..465. Definida, no ejecutada como comportamiento.

## 1. Objetivo

Definir cómo se construirá cada comportamiento mediante pruebas primero, con cobertura de dominio, infraestructura, sincronización e interfaces.

## 2. Ciclo obligatorio

1. Elegir requisito y escenario BDD.
2. Escribir prueba fallida.
3. Implementar la mínima solución.
4. Refactorizar.
5. Ejecutar regresión.
6. Actualizar trazabilidad.
7. Confirmar observabilidad y manejo de error.

## 3. Pirámide de pruebas

### 3.1 Unitarias
Para reglas puras:

- costeo,
- conversiones,
- máquinas de estado,
- permisos,
- cálculo de caja,
- selección de lotes,
- validación de recetas,
- normalización de pedidos,
- exportación canónica.

### 3.2 Integración
Para:

- PostgreSQL,
- SQLite,
- Redis,
- migraciones,
- repositorios,
- outbox/inbox,
- jobs,
- XML,
- archivos,
- impresión simulada.

Los fixtures que crean tablas PostgreSQL desde los modelos copian `MetaData` antes de emitir DDL;
`test_fixture_metadata.py` verifica que la clave foránea de intención aceptada sigue presente en
SQLite después. Los tests de migración histórica se separan del runtime actual: una revisión no
soportada debe fallar cerrada, mientras las carreras del dominio se ejecutan sobre el head vigente.
La secuencia incluye `test_agent_stock_thresholds.py` con `GROKBOT_TEST_POSTGRES_URL` antes de
las guardas de metadatos y la regresión de FK de `test_public_order_intents.py`: un fixture que
parametriza ambos dialectos debe conservar las restricciones SQLite aunque su archivo no termine
en `_postgres.py`.

### 3.3 Contrato
Para:

- API central,
- gateway,
- frontends,
- marketplaces,
- WhatsApp,
- rutas,
- CONTPAQi adapters.

### 3.4 End-to-end
Para flujos críticos:

- venta completa,
- offline y reconexión,
- cocina,
- caja,
- compra,
- lote,
- reparto,
- exportación.

### 3.5 Caos y resiliencia
Para:

- pérdida de internet,
- duplicación de mensajes,
- reinicio de gateway,
- caída de Redis,
- impresora no disponible,
- proveedor externo lento,
- reintentos,
- restauración de backup.

## 4. Suites

### TDD-TS-001 Costing
Casos:

- costo de receta simple,
- costo multinivel,
- costo con merma,
- costo por lote,
- costo estándar versionado,
- promedio ponderado,
- redondeos,
- inventario negativo,
- devolución,
- transferencia,
- ciclo rechazado.

### TDD-TS-002 Inventory Ledger
Casos:

- entrada,
- reserva,
- consumo,
- liberación,
- merma,
- reversión,
- conteo,
- traspaso,
- concurrencia,
- idempotencia.

### TDD-TS-003 Order State Machine
Casos:

- flujo ideal a domicilio (DRAFT a CLOSED),
- flujo ideal para recoger (READY a DELIVERED),
- cancelación desde estados previos a entrega,
- transiciones inválidas,
- estados alternos terminales (REJECTED, FAILED, RETURNED),
- cierre,
- reapertura,
- permisos,
- eventos generados.

### TDD-TS-004 Sync Engine
Casos:

- operación offline,
- reintento,
- duplicado,
- orden de eventos,
- checkpoint,
- reinicio,
- conflicto,
- dos cajas,
- lag,
- pérdida parcial de respuesta.

### TDD-TS-005 Cash
Casos:

- apertura,
- movimiento,
- corte parcial,
- arqueo,
- diferencia,
- cierre,
- reapertura,
- compensación de pago.

### TDD-TS-006 Production
Casos:

- tareas por estación,
- finalización conjunta,
- reapertura,
- incidencia,
- consumo,
- impresión.

### TDD-TS-007 Purchasing
Casos:

- XML válido,
- XML duplicado,
- receptor incorrecto,
- concepto no mapeado,
- recepción,
- cuenta por pagar,
- pago parcial,
- devolución.

### TDD-TS-008 Delivery
Casos:

- zona válida,
- zona inválida,
- geocodificación,
- agrupación,
- capacidad,
- ventanas,
- proveedor caído,
- despacho manual,
- liquidación.

### TDD-TS-009 Integrations
Casos:

- webhook válido,
- firma inválida,
- duplicado,
- producto no mapeado,
- confirmación,
- cancelación,
- rate limit,
- DLQ.

### TDD-TS-010 Exports
Casos:

- factura individual,
- global,
- separación por razón social,
- doble exportación,
- reexportación,
- redondeos,
- layout configurable,
- conciliación.

### TDD-TS-011 Printing
Casos:

- trabajo exitoso,
- impresora desconectada,
- reintento,
- duplicado,
- reimpresión autorizada,
- cambio de impresora,
- spooler reiniciado.

### TDD-TS-012 Security
Casos:

- RBAC,
- scope por sucursal,
- escalación,
- sesión expirada,
- rate limit,
- auditoría,
- secreto ausente.

## 5. Casos críticos detallados

### TDD-TC-001 Idempotencia de pedido externo

Given una clave idempotente ya procesada  
When se recibe el mismo comando  
Then se retorna el resultado original  
And no se insertan nuevas líneas, pagos ni eventos.

### TDD-TC-002 Reconexión después de confirmación perdida

Given la nube procesó el comando  
And el gateway no recibió respuesta  
When el gateway reintenta  
Then la nube reconoce la clave  
And retorna la confirmación existente  
And no duplica el pedido.

### TDD-TC-003 Dos cajas offline

Given dos cajas crean pedidos durante desconexión  
When ambas sincronizan  
Then sus UUID son distintos  
And sus folios locales no colisionan  
And ambos pedidos se conservan.

### TDD-TC-004 Consumo por receta versionada

Given un pedido usa receta versión 3  
And la receta vigente cambia a versión 4  
When se confirma producción del pedido original  
Then el consumo usa versión 3.

### TDD-TC-005 Cancelación posterior

Given existe consumo confirmado  
When se cancela  
Then no se borra el consumo  
And se genera merma o recuperación compensatoria.

### TDD-TC-006 Cierre de caja inmutable

Given un turno cerrado  
When un usuario intenta editar un movimiento previo  
Then la operación falla  
And se requiere reapertura o compensación auditada.

### TDD-TC-007 Exportación duplicada

Given un ticket pertenece a un lote confirmado  
When se intenta agregarlo a otro lote  
Then el sistema rechaza la operación.

## 6. Property-based testing

Aplicar a:

- conversiones de unidad,
- grafos de recetas,
- costo promedio,
- reservas y consumos,
- suma de pagos,
- redondeos,
- secuencias de sincronización,
- invariantes de caja.

Invariantes:

- ningún movimiento desaparece,
- existencia final = suma de movimientos,
- total de pagos = total cobrado,
- una receta válida no contiene ciclos,
- reintentar comando idempotente no cambia el estado,
- un ticket confirmado pertenece como máximo a un lote activo.

## 7. Mutation testing

Aplicar inicialmente a:

- costeo,
- inventario,
- caja,
- sincronización,
- exportaciones.

Meta inicial: mutation score mayor a 70% en módulos críticos.

## 8. Cobertura

No usar cobertura como única métrica.

Mínimos:

- dominio crítico: 90% branches,
- adaptadores: 80%,
- frontend operativo: 80% en lógica y componentes críticos,
- escenarios BDD críticos: 100% automatizados.

## 9. Datos de prueba

- Factories deterministas.
- Reloj inyectable.
- UUID predecible en tests.
- Zonas horarias explícitas.
- Fixtures por sucursal.
- Catálogos versionados.
- XML sintéticos sin datos reales.
- Direcciones de prueba.
- Impresoras simuladas.

## 10. Entornos

- Local.
- CI.
- Staging.
- Piloto.
- Producción.

Cada entorno debe tener configuración propia y secretos separados.

## 11. CI gates

Un pull request no puede integrarse si falla:

- lint,
- type check,
- unit tests,
- integration tests afectadas,
- contract tests,
- migraciones,
- seguridad de dependencias,
- trazabilidad documental,
- cobertura mínima.

La suite autoritativa completa se ejecuta una sola vez en `pull_request`. El workflow verifica además
el whitespace del diff real contra `origin/${{ github.base_ref }}`; no sustituye esa comprobación por
un árbol de trabajo limpio. `main` permanece protegido por checks requeridos y no ejecuta un segundo
ciclo completo post-merge. Despliegue y verificación productiva son gates separados.

La seguridad de dependencias usa un único `dependency-review` sobre el delta del pull request y
rechaza vulnerabilidades nuevas de severidad alta o crítica. La acción se fija a un SHA revisado para
no ejecutar código remoto mutable por etiqueta. Este gate requiere que GitHub Dependency Review esté
disponible para el repositorio; un check ausente, omitido o no habilitado no cuenta como aprobación y
no se sustituye agregando scanners redundantes al checkout local.

## 12. Pruebas de desempeño

Escenarios:

- 500 pedidos por hora por sucursal.
- 15 cajas activas.
- ráfaga de webhooks duplicados.
- 2 horas offline.
- 10,000 comandos pendientes.
- 500 trabajos de impresión.
- 1,000 SKUs.
- recetas de 10 niveles.
- optimización de 100 pedidos y 30 repartidores.
- exportación de 50,000 líneas.

## 13. Pruebas de recuperación

- restaurar PostgreSQL,
- restaurar gateway,
- reconstruir proyecciones,
- reproducir outbox,
- recuperar archivos,
- rotar secretos,
- desplegar rollback.

## 14. Definition of Done técnica

- prueba escrita antes del cambio,
- escenario BDD satisfecho,
- migración probada,
- observabilidad,
- auditoría,
- error manejado,
- rollback,
- documentación,
- trazabilidad.

## 15. Integridad del harness

### TDD-TS-061 Identificadores y matriz de trazabilidad

Casos:

- extraer definiciones formales sin confundir menciones históricas;
- rechazar requisitos, features, escenarios, suites y casos definidos más de una vez;
- rechazar escenarios sin una etiqueta `BDD-SC-xxx` propia;
- exigir exactamente una fila de matriz por requisito PRD;
- rechazar referencias TDD en la columna BDD y referencias BDD en la columna TDD;
- rechazar referencias de matriz sin definición;
- rechazar escenarios BDD y suites TDD formales que no estén relacionados en la matriz;
- aceptar únicamente los estados declarados por la matriz.

### TDD-TC-056 El gate falla ante una colisión documental

Given un conjunto sintético de documentos con un escenario duplicado, otro sin identificador o una
referencia TDD dentro de la columna BDD
When el validador de trazabilidad analiza sus definiciones y filas
Then informa la ambigüedad concreta y el gate falla antes de integrar el cambio.

### TDD-TS-102 Quality ratchet del pull request

Casos:

- analizar sólo adiciones de archivos Python, TypeScript y JavaScript en el diff `base...head`;
- rechazar `type: ignore`, `noqa`, `pragma: no cover`, `@ts-ignore`, `@ts-nocheck`,
  `eslint-disable` y pruebas marcadas como omitidas o esperadamente fallidas;
- ignorar deuda histórica que no aparece como línea añadida;
- aceptar únicamente una excepción local con `quality-ratchet: allow -- <razón>` no vacía;
- producir hallazgos deterministas con ruta, línea y categoría sin repetir el código fuente;
- fallar cerrado si Git no puede resolver o comparar la base.

### TDD-TC-220 El ratchet distingue una adición degradante de deuda histórica

Given diffs sintéticos con silenciamientos nuevos, excepciones justificadas, deuda no añadida y una
base Git inválida
When el quality ratchet analiza las adiciones o intenta obtener el diff
Then bloquea sólo la degradación nueva no justificada, redacta su salida y falla cerrado cuando no
puede demostrar qué cambió.


## Regresiones de auditoría AUD-2026-09

Refuerza PRD-NFR-012, PRD-FR-223/227 y BDD-SC-344/347 sin ampliar alcance:
- `test_audit_money_public_regressions.py`: importes 19.99/0.29 y medio centavo; lectura pública sin alta de claves.
- `test_mobile_web_order_flow.mjs`: error de envío sin generación de referencia ni enlace alternativo en carrito.
- Tipado: preservar rechazos terminales y atomicidad; sin exclusiones ni silenciamientos nuevos.
- CI: inventario de pruebas frontend/browser y validación de sección e identificadores de matriz.

## TDD-TS-120 Análisis asistido de recetas

Cobertura existente de PRD-FR-088: `apps/api/tests/test_recipe_ai_parsing.py` y
`test_recipe_ai_endpoint.py`. La referencia sustituye el identificador no canónico RECIPE-AI.

## TDD-TS-121 Campos extendidos de proveedores

Cobertura existente PRD-FR-091/092: `apps/api/tests/test_supplier_extended_fields.py`.
Sustituye el identificador no canónico SUPPLIER-EXT.

## TDD-TS-122 Importación y sincronización del catálogo

Cobertura existente PRD-FR-093/095/096: `apps/api/tests/test_real_catalog_loader.py` y
`test_insumos_and_presentations_sync.py`. Sustituye el identificador no canónico CATALOG-REAL.

## TDD-TS-150 Captura y visualización con dos decimales

PRD-NFR-012; SDD-ADR-010; BDD-SC-720..722. En recetas, automatizar el formato decimal exacto y
la validación manual en `tests/frontend/test_recipe_product_flow.mjs`, y el recorrido real del
editor en `tests/browser/test_recipe_product_flow.mjs`: valores recibidos con seis decimales,
guardado sin edición, modificación explícita, errores de captura y preview sin redondear. La
extensión a las demás interfaces permanece pendiente; trazabilidad sólo comprueba integridad documental.

### TDD-TC-420 Captura manual limitada a dos decimales

Probar campos representativos de costo, precio e inventario: aceptar `12`, `12.5` y `12.50`;
rechazar escritura o pegado de `12.345`, mostrar error y comprobar cero envíos. Conservar las
validaciones de signo, rango y obligatoriedad propias de cada campo.

### TDD-TC-421 Formato decimal sin pérdida del valor original

Comprobar `12` -> `12.00`, `12.5` -> `12.50` y `12.345678` -> `12.35`, incluyendo empates
`12.345` -> `12.35` y negativos cuando el contrato los permita. Abrir, enfocar y guardar sin editar
debe conservar `12.345678` en el comando o dejar el campo sin modificación; editar a `12.34` debe
enviar exactamente ese nuevo valor. Verificar que los cálculos usan el valor original, que APIs y
persistencia retienen su precisión y que conteos/identificadores no reciben formato decimal.
Ejecutar pruebas semánticas y typecheck focales al implementar cada interfaz.

## TDD-TS-161 Combos seleccionables con productos configurables

PRD-FR-245/262; SDD §48.7; BDD-SC-797..801. Automatizar contrato de Admin, cotización y aceptación
central, snapshot histórico, precio e inventario exactos, tareas multiestación, KDS, catálogo SQLite
y recorrido POS con modificadores hijos.

### TDD-TC-468 Selección y cálculo autoritativo del producto hijo

Crear un set compartido con `product_component`, elegir un hijo con grupos requeridos y comprobar que
sin selecciones hijas falla cerrado; con ellas, cotización y pedido coinciden, el precio propio del hijo
no se suma y receta/modificadores quedan congelados. En POS, elegir el hijo sustituye las opciones del
grupo por una cuadrícula táctil de sus modificadores ordinarios; las tarjetas superiores del padre
regresan a las opciones de Ensalada o Baguette sin perder selecciones ni alterar el payload
`component_modifiers`.

### TDD-TC-469 Producción, offline y profundidad máxima

Comprobar tarea por componente en su estación, KDS con sólo sus instrucciones, paridad del gateway
SQLite y rechazo atómico de un hijo que contenga otra opción `product_component`.
La regresión de configuración por producto en `test_platform_api.py` también debe permitir editar
grupos ordinarios de un hijo ya seleccionado por otro producto; intentar agregarle una segunda
profundidad debe conservar la versión y los grupos previamente guardados.

### TDD-TC-470 Componente interno sin precio independiente

Retirar el `price_version` del producto hijo, conservar producto activo y receta efectiva, y comprobar
que la proyección POS mantiene la opción, carga sus grupos y permite cotizar y aceptar usando sólo el
precio del padre y los recargos autoritativos. Una baja de disponibilidad o receta debe seguir
ocultando y rechazando el componente.

### TDD-TC-471 Gestión completa del set compartido

Renombrar con versión e idempotencia, rechazar una versión obsoleta y archivar el set completo en una
transacción. Comprobar ausencia posterior en Admin/POS, estados archivados, auditoría, replay estable,
historia intacta y reutilización del nombre visible.

## TDD-TS-166 Hub de movimientos, bloqueo de compra sin nota, fondo retenido e impresión de cierre

### TDD-TC-513 Bloqueo de retiro manual con concepto de compra en efectivo

Verificar en `apps/api/tests/test_cash_hub_retained_fund_and_print_report.py` que `_create_cash_movement`
rechaza con `cash_purchase_requires_document` los retiros manuales cuyo concepto corresponda a compra en
efectivo (`COMPRAS EN EFECTIVO`, `CASH_PURCHASE`, `SUPPLY_PURCHASE`), permitiendo retiros manuales
regulares y confirmaciones vía `confirm_purchase_document`.

### TDD-TC-514 Fondo retenido en corte por usuario y sugerencia de apertura

Verificar validación de `retained_fund_cents` (`0 <= retained_fund_cents <= counted_cash_cents`),
proyección de `withdrawn_cash_cents`, y que `GET /api/v1/cash/shifts/current` devuelva
`suggested_opening_cash_cents` del último corte `FINALIZED` de la misma sucursal y caja.

### TDD-TC-515 Resumen de impresión de corte sólo en FINALIZED

Verificar que `GET /api/v1/cash/user-cuts/{id}/print-summary` rechaza cortes `DRAFT` y `COUNTED`
con `cash_cut_not_finalized` (`CORTE-CIEGO-001`), y en `FINALIZED` devuelve el desglose exacto de
pagos por método (incluyendo mixtos), gastos en efectivo, compras en efectivo, retiros manuales,
compras a crédito informativas y arqueo con fondo retenido/retirado.

### TDD-TC-516 Formateo térmico 42 columnas del reporte de cierre

Verificar en `tests/frontend/test_thermal_receipt_printing.mjs` que `formatCashCutTicket` genera un
ticket legible de <= 42 columnas con métodos de pago, movimientos, compras a crédito informativas,
fondo que se deja y efectivo retirado.

## TDD-TS-167 Flujo guiado de pedidos, CRM global y cortesía de cumpleaños

PRD-FR-315..322; SDD §75; BDD-FEAT-164 / BDD-SC-847..856. Suite principal en
`apps/api/tests/test_pos_order_crm_flow.py`, concurrencia/migración PostgreSQL en
`apps/api/tests/test_pos_order_crm_flow_postgres.py`, y contratos frontend/impresión en
`tests/frontend/test_pos_order_crm_flow.mjs`, `tests/frontend/test_pos_cashier_capture.mjs` y
`tests/frontend/test_thermal_receipt_printing.mjs`.

### TDD-TC-517 Unicidad de celular, regla de cumpleaños sin celular y lookup multisucursal

Verificar rechazo `customer_phone_already_exists` ante teléfonos duplicados al crear, editar o
reactivar; rechazo `customer_birthday_requires_phone` al capturar cumpleaños sin celular; y búsqueda
compartida vía `GET /api/v1/pos/customers/lookup` desde una sucursal distinta conservando intacto
el aislamiento por `origin_branch_id` de `GET /api/v2/customers` y guardas de `CORTE-CIEGO-001`.

### TDD-TC-518 Edición inline en POS y consentimiento de promociones

Verificar `PUT /api/v1/customers/{id}/pos-profile` para actualizar nombre, cumpleaños y
`marketing_opt_in`/`privacy_notice_accepted_at` con permiso `orders.create` desde cualquier sucursal,
exigiendo `customers.manage` si intenta cambiar un teléfono con identidad móvil vinculada.

### TDD-TC-519 Domicilio ágil y dirección temporal sólo para este pedido

Verificar captura de domicilio con únicamente `alias`, `street`, `exterior_number` y `neighborhood`
prellenando ciudad/municipio/estado de la sucursal; rechazo de `delivery_address_id` +
`delivery_address_override` simultáneos; y congelado en `delivery_address_snapshot` (`one_off: true`)
sin insertar filas en `customer_addresses`.

### TDD-TC-520 Método previsto y cambio exclusivo en domicilio; Para recoger sin pregunta previa

Verificar `delivery_cash_tender` / `delivery_cash_tender_cents` (cálculo exacto de cambio, rechazo si
`< total_cents` o >2 decimales o fuera de domicilio/efectivo); creación de `takeout` sin método
previsto; y `showsCheckoutPaymentMethods` en frontend + líneas `CANTIDAD A RECIBIR`/`CAMBIO REPARTIDOR`
en ticket térmico.

### TDD-TC-521 Pedidos programados integrados y hora aproximada de recolección

Verificar `estimated_pickup_time` (`HH:MM`) exclusivo en `takeout` no programado y reflejo en
`OrderDetailV2` y formato térmico (`PASA APROX.`); y reutilización del teléfono del cliente en pedidos
`SCHEDULED`.

### TDD-TC-522 Invariantes de inventario en las tres modalidades

Verificar que `delivery`, `takeout` y `dine-in` reservan inventario al confirmar (`SALE_RESERVATION`),
no descuentan en borradores `En espera` ni `SCHEDULED`, y devuelven o merman al cancelar según tareas.

### TDD-TC-523 Política de cumpleaños, redención única anual y reversión por cancelación

Verificar CRUD de `organization_birthday_policies`, ventanas `day`/`week`/`month` (incluyendo 29/02 y
cruce de año), tipos `percent`/`fixed`/`courtesy`/`product`, no acumulación con ajuste manual, bloqueo
de segundo uso anual (`birthday_courtesy_already_redeemed`), bloqueo en `delete_customer`, manejo en
`merge_customers` y liberación del beneficio al cancelar la orden (`REVERSED`).

### TDD-TC-524 Reporte mensual de cumpleañeros JSON/CSV y permisos

Verificar `GET /api/v1/customers/birthdays` con filtro de mes y `marketing_opt_in`, neutralización de
inyección de fórmulas en CSV y rechazo `403` para usuarios sin autorización.

### TDD-TC-525 Historial reciente en POS y repetir pedido con disponibilidad actual

Verificar `GET /api/v1/customers/{id}/recent-orders` con límite acotado, sin fuga financiera agregada,
marcación de `available_in_branch` y mapeo de carrito en frontend recalculando precios vigentes.

### TDD-TC-526 Migración 0113, bloqueo offline de cortesía y concurrencia PostgreSQL

Verificar roundtrip `upgrade`/`downgrade` de `0113_pos_order_crm_flow` y bloqueo de `downgrade` con
redenciones existentes; rechazo `birthday_courtesy_requires_online` en `edge-gateway`; y carreras
concurrentes en PostgreSQL para unicidad de celular y redención única anual de cumpleaños.

# SDD — Software Design Document

## 1. Objetivo

Definir la arquitectura, componentes, límites, modelo de datos, sincronización y decisiones técnicas que implementan el PRD.

## 2. Principios de diseño

1. Dominio primero.
2. Monolito modular inicial.
3. Integraciones por adaptadores.
4. Offline como capacidad de dominio, no como caché.
5. Eventos y comandos idempotentes.
6. Datos financieros e inventariables inmutables.
7. Versionado de catálogos sensibles.
8. Observabilidad desde la primera entrega.
9. Despliegue reproducible.
10. Evolución gradual hacia servicios separados solo cuando exista necesidad operativa.

## 3. Arquitectura lógica

```text
Clientes web
├── Admin
├── POS
├── KDS
└── Despacho

Gateway local
├── API local
├── SQLite
├── Sync engine
├── Print service
└── WebSocket hub

Nube
├── API central
├── PostgreSQL
├── Redis
├── Worker
├── Integraciones
├── Route adapter
├── Export adapter
└── Observabilidad
```

## 4. Decisiones arquitectónicas

### SDD-ADR-001 Monorepo
Se utilizará monorepo para compartir contratos, tipos, fixtures, UI y herramientas.

### SDD-ADR-002 Frontend
React + TypeScript + Vite para POS, KDS y administración.

### SDD-ADR-003 Backend
Python + FastAPI, con Pydantic y tipado estricto.

### SDD-ADR-004 Base central
PostgreSQL como fuente transaccional principal.

### SDD-ADR-005 Base local
SQLite en modo WAL dentro del gateway de sucursal.

### SDD-ADR-006 Cache y coordinación
Redis para locks, rate limiting, cache, jobs y coordinación no durable.

### SDD-ADR-007 Monolito modular
Un backend desplegable con módulos bien definidos en la primera etapa. No microservicios prematuros.

### SDD-ADR-008 Sincronización
Outbox/inbox, command log, idempotency keys y checkpoints por sucursal.

### SDD-ADR-009 Inventario
Ledger de movimientos; existencia calculada y materializada para lectura.

### SDD-ADR-010 Dinero y cantidades
`Decimal` en Python y tipos exactos en PostgreSQL.

#### Política de captura y visualización de dos decimales

PRD-NFR-012 limita a dos decimales la captura manual de magnitudes decimales de negocio y exige
dos decimales en su presentación, incluidos costos, precios y cantidades de inventario. La captura
acepta enteros o uno/dos decimales; una entrada con más decimales muestra un error y bloquea el
envío, sin truncarla ni redondearla silenciosamente. El formato añade ceros al mostrar, por ejemplo
`12` como `12.00` y `12.5` como `12.50`.

Para presentar valores con mayor precisión se aplica `ROUND_HALF_UP` a `0.01` sobre su representación
decimal exacta: `12.345678` se muestra como `12.35`, manteniendo el valor original. El formato no es
autoridad de cálculo ni se reutiliza para totales, conversiones, valuación o persistencia.

El formulario conserva por separado el valor exacto recibido y el texto visible: abrir, enfocar o
guardar sin modificar el campo conserva el original; sólo una modificación explícita válida genera
un nuevo valor capturado. Si el campo cambia, se envía el valor ingresado conforme al contrato
exacto existente. El formato no altera APIs, escala de columnas, centavos, precisión interna de seis
decimales, historial, payloads externos ni sincronización. Identificadores, conteos enteros, fechas
y valores técnicos ajenos a magnitudes de negocio conservan su representación propia.
RECIPES-DEC-001 aplica esta política en `RecipeManager`, compartido por Productos y Recetas:
`recipeDecimal.ts` formatea cadenas mediante enteros exactos y los campos `*_input` conservan
el texto capturado separado del valor del comando. Sólo esos campos manualmente editados se
validan contra el límite de dos decimales; los valores cargados o propuestos por IA conservan
su precisión original. El foco no modifica valores y el blur sólo formatea el texto visible.
Los errores de captura bloquean preview y guardado; los metadatos de UI no se serializan.
En los modales compartidos de compras, `purchaseDraft.ts` formatea únicamente la presentación con
enteros exactos y conserva los valores recibidos para preview/comandos. `manualInputs` identifica
capturas explícitas; errores de más de dos decimales bloquean preview y guardado, sin redondear.
`PurchaseDecimalField` sólo formatea el texto al desenfocar; foco y guardado sin cambios preservan
el original, también después de recuperar la sesión. Los metadatos manuales no integran el payload.
La extensión a las demás interfaces permanece pendiente.

### SDD-ADR-011 Impresión
Agente Windows local con spooler, ESC/POS opcional y colas persistentes.

### SDD-ADR-012 Rutas
Puerto interno `RouteOptimizationProvider` con adaptadores externos.

### SDD-ADR-013 CONTPAQi
Modelo canónico y adaptadores de exportación.

### SDD-ADR-014 Eventos
Eventos de dominio internos y eventos de integración separados.

### SDD-ADR-015 Autorización
RBAC con alcance de organización, razón social y sucursal.

Permisos operativos mínimos para fase POS/caja:

- `admin.manage`: administrar usuarios, roles y permisos.
- `catalog.manage`: administrar sucursales, almacenes, productos, categorías y recetas.
- `inventory.adjust`: registrar ajustes administrativos de inventario.
- `orders.cancel`: cancelar pedidos y clasificar cancelaciones producidas.
- `cash.shift.read`: consultar turnos y resumen de caja en el baseline; para la
  política CORTE-CIEGO-001 la lectura operativa no concede el resumen financiero (§71.1).
- `cash.shift.open`: abrir turno de caja.
- `cash.shift.close`: cierre operativo; no concede finalizar UserCashCut ni leer
  resultados financieros. La separación de §38.2.7 se precisa en §71.3.
- `orders.read`: consultar pedidos.
- `orders.create`: crear pedidos desde POS.
- `payments.read`: consultar pagos.
- `payments.confirm`: confirmar pagos.
- `dashboard.read`: consultar indicadores operativos.
- `pos.operate`: entrar a la aplicación POS.
- `purchases.read`: consultar compras de la sucursal.
- `purchases.manage`: registrar y confirmar compras directas de la sucursal.
- `cash.withdraw`: registrar retiros autorizados de efectivo.
- `inventory.read`: consultar existencias y kardex de la sucursal.
- `inventory.waste`: registrar mermas reales autorizadas.
- `inventory.transfer.send`: iniciar y confirmar envíos entre sucursales.
- `inventory.transfer.receive`: confirmar recepción y diferencias de un traspaso.
- `inventory.count.capture`: abrir, capturar y enviar conteos físicos ciegos.
- `inventory.count.review`: consultar fotografía, costos, diferencias e historial de conteos.
- `inventory.count.approve`: aprobar ajustes, cerrar y cancelar conteos.
- `inventory.count`: permiso heredado que, durante la transición, equivale a las tres capacidades
  anteriores para no retirar autoridad a roles personalizados existentes.
- `production.manage`: crear y confirmar lotes de producción de elaborados.
- `audit.read`: consultar auditoría sin alterar operaciones.
- `branch.admin.access`: entrar al centro administrativo operativo de la sucursal.
- `branch.staff.read`: consultar el personal asignado a la sucursal.
- `catalog.branch.manage`: modificar únicamente disponibilidad y excepciones de catálogo para una sucursal autorizada.

Los roles semilla deben asignarse por permisos, no por comparaciones de nombre en UI. `Administrador corporativo` recibe todos los permisos. `Cajero` recibe `pos.operate`, lectura/apertura/cierre de caja, creación/lectura de pedidos y confirmación de pagos en su sucursal asignada. Por compatibilidad operacional, un rol legacy llamado `Caja` debe recibir el mismo perfil de permisos que `Cajero` hasta que los datos productivos sean normalizados. Los endpoints sensibles deben resolver actor desde `Authorization: Bearer <token>` o `X-Actor-User-Id` solo para pruebas/herramientas internas. Si falta actor en una acción sensible, la API debe rechazar la operación; no se debe asumir el administrador semilla.

Admin y POS usan las mismas entidades centrales para productos, categorías, insumos, sucursales y
usuarios. `branch_product_availability` es únicamente una excepción por sucursal: un registro ausente
hereda disponibilidad central y un registro `false` la deshabilita. La consulta administrativa usa
unión exterior con el precio vigente para no perder productos incompletos; POS sólo presenta productos
activos, disponibles y con precio vigente positivo.

`branch_product_digital_visibility` conserva, de forma separada, las exclusiones del menú digital
público por sucursal y producto. La ausencia de fila significa `show_in_digital_menu=true`; sólo una
exclusión explícita persiste `is_visible=false`. Esta tabla no modifica vendibilidad, disponibilidad,
precio ni la proyección POS. `GET /branch-administration/catalog/products` expone el valor efectivo y
`PUT /branch-administration/catalog/products/{product_id}/digital-menu-visibility` acepta
exclusivamente `{"visible": boolean}` con `catalog.branch.manage`, alcance de sucursal y auditoría.
Marcarlo visible elimina la excepción y restablece el default. El catálogo público excluye esos IDs y
la captura pública vuelve a validarlos para impedir pedidos desde cachés obsoletos; el POS continúa
usando la proyección vendible canónica. Si el catálogo público no puede cargarse, el cliente móvil no
inventa un catálogo de respaldo que pudiera reexponer productos ocultos.

La administración presenta estas funciones en la entrada independiente **Disponibilidad** del hub
Catálogo y Menú, no al final del editor corporativo de Productos. Una cuenta organizacional inicia
en **Todas las sucursales** y sólo cambia a una sucursal mediante el selector explícito; una cuenta
restringida conserva su única sucursal autorizada. El control de visibilidad actualiza su estado
visual de forma optimista y lo revierte si el comando falla. La web móvil solicita el catálogo sin
caché y lo vuelve a consultar al recuperar foco o visibilidad, de modo que una pestaña abierta deje
de presentar un producto ocultado sin confundir esa preferencia con la disponibilidad del POS.

Una cuenta con alcance organizacional puede consultar un resumen de los productos en todas las
sucursales activas autorizadas. El resumen informa estados `all`, `none` o `mixed` y cantidades
aplicables, disponibles y visibles; los productos de alcance local sólo consideran su sucursal de
origen. Los comandos `all-active` de disponibilidad y visibilidad exigen alcance organizacional,
prevalidan todas las sucursales antes de escribir, bloquean sus filas en orden estable y confirman un
único commit. Cada efecto conserva auditoría por sucursal con `request_scope=all_active`. Una falla
revierte el comando completo. La operación sólo materializa excepciones en las sucursales activas del
momento; una sucursal creada posteriormente hereda disponibilidad central y visibilidad digital.
La operación debe permitir responder: (1) qué producto y cuántas sucursales aplicables cambió el
comando, mediante `affected_branch_count`, `branch_ids` y las auditorías acotadas; (2) si una falla
de almacenamiento dejó efectos parciales, mediante el error estable, la ausencia de auditorías del
comando revertido y la siguiente lectura agregada; y (3) cuál fue el estado final ante comandos
concurrentes, mediante el bloqueo ordenado y el resumen posterior, sin registrar nombres sensibles.

El contexto operativo de sucursal se persiste con una selección canónica compartida por Admin y POS.
Una cuenta sin `pos.branch.select` no puede sustituir su asignación localmente. Una cuenta con esa
capacidad puede elegir entre sucursales autorizadas; todos los módulos que consultan compras,
proveedores, costos, producción, mermas, traspasos, conteos, recetas o modificadores deben resolver
esa misma selección. El alcance de configuración corporativa se mantiene separado conforme a §58.

El centro administrativo accesible desde el shell POS distingue entre administración corporativa y
administración operativa por sucursal. La administración corporativa se protege con `admin.manage` o
`catalog.manage`; la administración operativa de sucursal se protege con `branch.admin.access`,
`branch.staff.read` y `catalog.branch.manage`. Su elemento de navegación y su ruta se protegen por
permisos; ocultar el enlace no reemplaza el guard de ruta.

Deuda técnica: `is_superadmin` se determina actualmente por comparación del correo electrónico del
usuario (`mangoex@gmail.com`) en `authenticate_user`. Esta regla se conserva por compatibilidad de
firma del token y perfil de login, pero la fuente operativa de autoridad son los permisos y roles
persistidos en la base de datos, resueltos en backend mediante `require_permission` y
`authorize_branch_scope`. No se debe confiar en `is_superadmin` emitido desde el cliente como regla
de autorización.

`Supervisor de sucursal` recibe los permisos de Cajero más lectura de inventario, compras,
retiros, mermas, envío de traspasos y conteos, aplicados siempre a la sucursal activa autorizada.
Además recibe
`branch.admin.access`, `branch.staff.read`, `catalog.branch.manage` y `production.manage`, que le
permiten operar la administración de su sucursal sin equivaler a administrador corporativo; no
recibe `admin.manage` ni `catalog.manage`. `Receptor de traspaso` recibe lectura de inventario y
recepción de traspasos. `Auditor` recibe consultas de dashboard, inventario, pagos, pedidos,
compras y auditoría, sin permisos de mutación.

### SDD-ADR-016 Unidad de negocio

La jerarquía persistida es `organization -> legal_entity -> business_unit -> branch -> warehouse`.
`business_units` pertenece a una organización y una razón social, tiene código único por
organización y tipo `restaurant`, `bakery`, `production` u `other`. La validación de `unit_type`
se realiza en el dominio; no se crean registros productivos automáticamente. `branches.business_unit_id` es obligatorio después de
la migración de datos. Se conserva temporalmente `branches.legal_entity_id` como referencia
desnormalizada para compatibilidad y se valida que coincida con la razón social de la unidad.

Cada sucursal conserva exactamente un almacén: el alta de sucursal lo crea en la misma transacción y
`warehouses.branch_id` impide registrar un segundo almacén para esa sucursal. Una organización con
varias sucursales sí tiene varios almacenes, uno por sucursal. La consulta administrativa debe aplicar
el alcance de sucursal autorizado y devolver tanto almacenes activos como inactivos para permitir su
diagnóstico; no puede proyectar campos que no existan en el modelo. Mientras una sucursal esté activa,
su único almacén no puede inactivarse. Primero debe cerrarse la sucursal mediante el flujo autorizado,
sin borrar movimientos ni existencias históricas.

El dialogo de login es unico. Tras autenticar, el cliente debe identificar permisos y dirigir al usuario administrativo al Admin y al usuario de caja al POS. Si el usuario tiene sucursal asignada, el cliente debe configurar esa sucursal en POS y usar `CAJA-01` como caja predeterminada cuando no exista un identificador local.

## 5. Módulos de dominio

### 5.1 Identity and Access
Usuarios, roles, permisos, sesiones, dispositivos y auditoría.

La capa HTTP centraliza autenticación en una dependencia reutilizable que:

1. valida token de sesión,
2. obtiene actor activo,
3. resuelve permisos,
4. aplica alcance de sucursal cuando el comando recibe `branch_id`,
5. registra auditoría `authorization.denied` cuando rechaza una acción sensible.

### 5.2 Organization
Organización, razones sociales, sucursales, almacenes y ubicaciones.

### 5.3 Catalog
Productos, variantes, combos, modificadores, precios, horarios y mapeos externos.

### 5.4 Orders
Pedidos, líneas, eventos, estados, pagos previstos y cancelaciones.

Los pedidos creados por POS se aceptan solo si el actor tiene `orders.create`, tiene alcance sobre la
sucursal solicitada y existe un turno abierto para la caja. El total persistido por el backend es la
fuente de verdad para el cobro. `POST /api/v1/orders` exige `Idempotency-Key`; PostgreSQL conserva
organización, sucursal, actor, hash canónico de la intención, pedido y respuesta estable. El replay
revalida actor, permiso y alcance antes de consultar la respuesta. Clave con actor, alcance, caja,
cliente, entrega, pago previsto, conductor o líneas distintos falla `order_create_idempotency_conflict`.
La fila de comando se confirma en la misma transacción que pedido, reservas, tareas, eventos y
auditoría. SQLite reserva la escritura antes de leer folio/outbox y PostgreSQL toma un advisory lock
transaccional derivado de organización y clave antes de buscar o crear el comando; así dos misses
concurrentes no exponen conflicto de folio ni una excepción de unicidad. El POS conserva la misma
clave durante un resultado incierto, bloquea doble submit y sólo
genera otra cuando cambia la intención o existe una respuesta definitiva.
`order_create_commands.response_snapshot` conserva únicamente la parte técnica estable de la
respuesta: no duplica `owner_name`, identificadores/snapshots de cliente o domicilio, nombres de
repartidor ni notas libres de línea. Un replay rehidrata esos campos exclusivamente desde las filas
históricas inmutables del pedido, sus líneas y su asignación; si falta una fuente, falla cerrado con
`order_create_replay_incomplete` en vez de devolver una respuesta parcial.
Antes de crear, POS guarda en `sessionStorage` sólo sucursal, caja, método y UUIDs de pedido/pago;
no persiste carrito, nombre, cliente, domicilio, notas ni el fingerprint de la intención. Tras una
recarga, `POST /orders/recover` recibe cuerpo vacío y la clave original, vuelve a autenticar actor,
permiso y alcance y resuelve la respuesta desde el command log. Si el pedido existía, POS confirma
el pago con su clave original; si no existe, informa que puede recapturarse. Un error incierto
conserva la intención técnica, y logout la elimina.

### 5.4.1 Customer directory

`Customer` conserva identidad interna y datos generales. `CustomerPhone`, `CustomerAddress` y
`CustomerTaxProfile` son entidades separadas. Los teléfonos mexicanos se guardan como valor
capturado y valor normalizado E.164; la búsqueda puede devolver varias coincidencias y nunca hace
merge automático. Las direcciones no tienen un límite por cliente.

`Order` guarda `customer_id` como referencia opcional y snapshots JSON de cliente y dirección.
El snapshot se construye dentro de la misma transacción que acepta el pedido. Para `delivery`, la
dirección debe pertenecer al cliente seleccionado. Cambiar o desactivar el directorio no modifica
el snapshot. El gateway debe transportar IDs y snapshots en el comando idempotente.

### 5.5 Production
Tareas por estación, KDS, tiempos, incidencias y finalización.

### 5.6 Cash
Turnos, movimientos, arqueos, cortes, reaperturas y depósitos.

Abrir y cerrar turnos requiere permisos `cash.shift.open` y `cash.shift.close`; consultar turno o resumen requiere `cash.shift.read`. La auditoría de apertura/cierre debe guardar el usuario real que ejecutó la acción y la sucursal afectada.

El pago confirmado conserva un `method` normalizado. Las ventas nuevas del POS usan `cash`,
`debit_card`, `credit_card` o `transfer`; `card` se acepta sólo por compatibilidad histórica. Débito y
crédito permanecen separados en el pago, el evento `PAYMENT_CONFIRMED` y la auditoría. El cálculo de
efectivo esperado sólo suma pagos cuyo método sea `cash`.

`POST /api/v1/orders/{order_id}/payments` publica y exige `Idempotency-Key`. Python calcula una
huella canónica de organización, actor, pedido, importe, método normalizado y caja. La misma clave e
intención devuelve el resultado persistido después de reautorizar al actor, aun si la respuesta
original se perdió; cualquier diferencia falla `payment_idempotency_conflict`. El comando, pago,
snapshot de venta, líneas históricas, evento, trabajos/intentos de impresión y auditoría se confirman
en una sola transacción. El POS conserva la clave del pago junto con la intención de checkout hasta
recibir resultado definitivo y bloquea el doble envío mientras la petición está en curso.

### 5.7 Inventory
Artículos, unidades, conversiones, lotes, movimientos, reservas y conteos.

`WasteReason` es catálogo central configurable y `WasteRecord` es un documento con estados `draft`,
`confirmed`, `reversed` o `cancelled`. El borrador no genera movimiento. `confirm` bloquea la política
de existencia negativa, toma el costo promedio vigente y crea un único `WASTE_REAL` negativo mediante
idempotency key. El documento conserva cantidad, costo, etapa, motivo, evidencia, fecha efectiva,
capturista y autorizador. `reverse` no edita el original: crea `WASTE_REVERSAL` positivo con
`reversal_of_id`, restaura la cantidad en el estado de costo sin recalcular su promedio y exige motivo.
Merma de receta y cancelación producida permanecen como categorías distintas para reporte.

`InventoryTransfer` separa origen y destino y contiene `InventoryTransferLine`. El documento es el
sublibro de inventario en tránsito: al pasar de `draft` a `sent`, cada línea congela cantidad y costo
promedio de origen, crea `TRANSFER_OUT` y reduce el estado de costo de origen. No existe entrada
automática. Un usuario con alcance en destino confirma cantidades por línea; el servicio crea
`TRANSFER_IN` solo por lo recibido y calcula el nuevo promedio ponderado del destino usando el costo
congelado. `sent = received + difference`; una diferencia exige motivo y queda valorizada en la línea.
Enviar y recibir son comandos idempotentes independientes. Un borrador puede cancelarse sin
movimientos; un envío no se cancela ni se edita y debe concluir por recepción normal o con diferencia.

`PhysicalCountSession` usa estados `counting`, `submitted`, `approved`, `closed` o `cancelled` y
contiene una línea por artículo incluido. Al abrir, el servidor fija la fecha y congela alcance por
grupos o artículos, cantidad teórica, costo promedio y valor; durante `counting`, la proyección de
captura oculta esos valores para mantener conteo ciego. Cada línea conserva cantidad física,
capturista y fecha. `PhysicalCountLineEntry` conserva cada entrada en unidad base o presentación,
incluyendo identidad y nombre de la presentación, unidad comercial, rendimiento a unidad base,
cantidad original y cantidad convertida como snapshots inmutables. El total de entradas, calculado
con `Decimal` en backend, es la cantidad física autoritativa de la línea. `submit` exige todas las
líneas capturadas, calcula `snapshot_difference = counted - theoretical_snapshot` y revela la
conciliación sólo a quien tenga `inventory.count.review`, sin mover inventario. `approve` requiere
`inventory.count.approve` e idempotency key; vuelve a leer el ledger y calcula
`adjustment = counted - current_ledger_quantity`, de modo que compras, ventas o traspasos posteriores
a la fotografía no sean sobrescritos. Cada ajuste no cero crea `COUNT_ADJUSTMENT` con costo promedio
vigente y actualiza el estado de costo sin recalcular su costo unitario. `close` inmoviliza el reporte.
Un conteo activo por sucursal evita fotografías competidoras; solo `counting` puede cancelarse. La
primera versión POS requiere conectividad para abrir, guardar y enviar; no usa caché como sustituto
de la sincronización transaccional. Un índice único parcial por sucursal protege los estados activos
`counting/submitted/approved`; captura, envío, cancelación y aprobación combinan bloqueo de la sesión
con compare-and-set de estado/versión para conservar el mismo orden en PostgreSQL y SQLite. En
PostgreSQL la aprobación se ejecuta con aislamiento `SERIALIZABLE`: una compra, merma, transferencia
o consumo concurrente no debe intercalarse entre la lectura y el ajuste. Para incluir a escritores
heredados que aún usan `READ COMMITTED`, la aprobación adquiere primero los advisory locks de sus
insumos en orden estable y después un bloqueo transaccional `SHARE ROW EXCLUSIVE` sobre movimientos
y estados de costo, en ese orden; es deliberadamente global y breve porque aprobar es infrecuente.
Todo escritor que recalcula estado adquiere, antes de cualquier lectura o escritura de inventario,
el conjunto completo de advisory locks transaccionales por
organización/sucursal/almacén/insumo, sin duplicados y ordenado por insumo. La lectura
`_physical_inventory_quantity` repite el lock individual como defensa en profundidad; así una compra
no puede conservar un cálculo previo al conteo y sobrescribirlo después, y dos operaciones con varios
insumos no invierten el orden de bloqueo. Los escritores que sólo agregan deltas quedan cubiertos por
el lock de tabla durante la aprobación. Un conflicto serializable provoca reintento seguro con la
misma clave, en vez de aceptar dos fotografías incompatibles. La lista
operativa devuelve por defecto las 50 sesiones más recientes y acepta un límite explícito entre 1 y
200 para impedir que el historial crezca sin cota. El downgrade se admite en una instalación sin uso;
si ya existen entradas o alcance congelado, se bloquea para no borrar evidencia y el rollback
operativo debe volver al binario anterior conservando el esquema 0074 hasta una migración
compensatoria autorizada. La operación debe poder responder: ¿cuántos conteos quedan
abandonados antes del envío?, ¿qué guardados fallan por versión concurrente?, ¿cuánto tarda un
conteo desde apertura hasta envío? y ¿qué actor aprobó el ajuste? Estado y timestamps del documento,
el código estable `physical_count_capture_conflict` y la auditoría de creación/captura/envío/
aprobación permiten construir esas señales sin registrar cantidades ni notas en logs generales.

### 5.8 Recipes and Costing
Recetas, versiones, subrecetas, explosión, costo estándar y promedio.

Una receta tiene tipo `sale` cuando produce un producto vendible y `production` cuando produce un
artículo elaborado. Sus componentes siempre apuntan a artículos inventariables; un elaborado puede
ser componente, pero la activación valida que el grafo sea acíclico. La cantidad bruta persistida se
calcula con `net / (1 - waste_rate)` usando `Decimal`.

`RecipeCostCalculation` conserva sucursal, versión, costos y desglose. Recalcular costo no modifica
pedidos históricos. `OrderLineConsumptionSnapshot` congela receta, componentes brutos, costos y
modificadores efectivos al aceptar el pedido.

Los modificadores se modelan como `ModifierGroup` ligado al producto y `ModifierOption`. La opción
declara un efecto de dominio (`remove`, `add`, `substitute`, `quantity`, `variant`, `instruction`),
artículo afectado/reemplazo y cantidades exactas. `BranchModifierOption` solo sobreescribe habilitación
y precio, sin copiar el catálogo. Al aceptar una línea, el servicio valida mínimo/máximo, resuelve la
configuración de sucursal, calcula precio y componentes finales, y persiste ambos en la línea y en
`OrderLineConsumptionSnapshot`. Reserva, consumo y cancelación leen ese snapshot. KDS recibe el texto
congelado; `instruction` se audita pero no produce movimiento.

El formulario corporativo convierte el precio adicional desde texto MXN a centavos mediante el
parser decimal exacto compartido; no usa `float` ni redondeo. La creación espera la promesa real de
la mutación HTTP antes de cerrar el formulario. Un rechazo conserva los datos capturados y muestra
el mensaje del servidor, mientras una respuesta exitosa invalida y recarga el catálogo central.

`PATCH /modifier-groups/{id}` y `PATCH /modifier-options/{id}` modifican únicamente el catálogo
vigente con `catalog.manage`; pedidos aceptados conservan el snapshot anterior. Los `DELETE` homólogos
son retiros lógicos auditados: archivar un grupo archiva sus opciones activas en la misma transacción,
y archivar una opción falla si las opciones restantes no cubren el mínimo del grupo. Altas y
renombres de grupos serializan el namespace con bloqueo de producto antes del grupo; las mutaciones
de opciones bloquean y revalidan grupo antes de opción, mientras el retiro completo bloquea el grupo
antes de archivar sus opciones. `GET /products/{id}/modifier-groups` exige
`catalog.manage` y devuelve el catálogo central completo, sin ocultar opciones deshabilitadas ni
aplicar sobreprecios de una sucursal. Toda escritura limita organización y registra auditoría
corporativa con `branch_id=null`. Los nombres archivados conservan su identidad y una recreación
homónima falla con conflicto estable, no con error de base de datos. Opciones de comentarios o
ingredientes adicionales responden `modifier_catalog_managed_elsewhere` porque su ciclo de vida
pertenece a sus catálogos canónicos; nunca se borran físicamente filas históricas.

### 5.9 Batch Production
Órdenes, consumo de lotes, rendimiento, merma y lote resultante.

Confirmar `ProductionBatch` crea `PRODUCTION_INPUT` por componente y `PRODUCTION_OUTPUT` para el
elaborado. El costo unitario del elaborado es el costo real total consumido dividido entre el
rendimiento real. La receta de venta que usa ese elaborado descarga únicamente el elaborado; nunca
vuelve a explotar sus materias primas. Confirmación y reintentos usan idempotency key.

### 5.10 Purchasing
Proveedores, recepciones, XML, equivalencias, cuentas por pagar y pagos.

`Supplier` es catálogo central. `SupplierContact` separa contactos operativos; `SupplierBranchTerms`
define disponibilidad y condiciones particulares por sucursal. `PurchasePresentation` relaciona
proveedor, artículo inventariable y unidad comercial con un rendimiento exacto en la unidad base.

Los campos monetarios, cantidades, porcentajes y conversiones usan `NUMERIC`/`Decimal`. Caja,
bolsa, paquete o frasco no definen conversión universal: la conversión vive en cada presentación.
El costo informativo por unidad base es `precio_neto / contenido_aprovechable`. Editar precio crea
`SupplierPriceHistory`, pero no escribe costo promedio ni movimientos de inventario. Sólo una
recepción confirmada puede producir esos efectos.

`PurchaseDocument` se captura en borrador con renglones snapshot de presentación y conversión.
Confirmar se ejecuta en una transacción: valida idempotencia, recalcula totales, crea
`PURCHASE_RECEIPT`, actualiza `InventoryCostState` y opcionalmente crea `CashMovement(WITHDRAWAL)`
con motivo `SUPPLY_PURCHASE`. Compra y retiro se enlazan uno a uno; consultar cualquiera permite
conciliar el otro. La cantidad recibida se registra como `Decimal`.

Política base aprobada para este incremento:

- costo inventariable de línea = subtotal menos descuento;
- impuestos permanecen separados y no incrementan costo promedio;
- flete y gastos adicionales deben ser cero hasta definir su distribución;
- existencia cero usa directamente el costo de la entrada;
- existencia negativa produce `negative_inventory_cost_policy_required` y no confirma parcialmente;
- una cancelación confirmada genera movimientos `PURCHASE_REVERSAL` y `CASH_REVERSAL` referenciados;
- las operaciones usan idempotency key y no se resuelven con última escritura gana.

### 5.11 Delivery (PRD-FR-210 y PRD-FR-211)
Zonas, direcciones, repartidores, rutas, asignaciones y liquidación.

`Driver` es un registro corporativo asignado a una sucursal y separado de `User`: estar en el
catálogo no concede acceso al sistema. Conserva `name`, `license_number`, `motorcycle_plate`,
`branch_id`, `phone`, `address`, `emergency_contact_name`, `status`, timestamps y organización.
La API administrativa devuelve también `branch_name`.

El catálogo usa `admin.manage`. Crear y editar exige que la sucursal pertenezca a la organización y
esté activa. Los campos solicitados se recortan y no se aceptan vacíos. La acción eliminar es una
desactivación lógica para preservar futuras referencias de rutas, entregas y liquidaciones. Los
eventos de auditoría registran identificador, sucursal, acción y nombres de campos modificados; no
repiten teléfono, domicilio, licencia ni placas en el payload.

`DeliveryAssignment` se crea durante `create_local_order`, dentro de la aceptación autenticada de
una intención pública o mediante la primera asignación explícita de un pedido `delivery` ya
aceptado y todavía no despachado. `driver_id` es opcional al crear o aceptar; si se proporciona, el
repartidor debe estar activo y pertenecer a la misma sucursal autorizada del pedido. En la misma
transacción, la lectura del repartidor adquiere bloqueo de fila antes de congelar
`driver_name_snapshot`,
`customer_name_snapshot`, `delivery_address_snapshot`, `order_total_cents`, `currency`,
`line_count`, `item_quantity`, `assigned_by` y `assigned_at`. La tabla tiene una asignación por
pedido y no se actualiza ni elimina. `PUT /orders/{order_id}/delivery-assignment` es idempotente por
estado: repetir el mismo `driver_id` devuelve la asignación existente, mientras otro repartidor,
un pedido no delivery, un estado despachado/terminal o un conductor no disponible falla cerrado.
Una futura reasignación requerirá un evento compensatorio.

El comando idempotente de aceptación pública persiste sólo el `id` de la asignación dentro de su
resultado; no duplica nombres, domicilio, cliente, actor ni identificador del conductor. Tanto la
primera respuesta como el replay rehidratan esos campos desde `DeliveryAssignment`, que conserva el
snapshot inmutable autoritativo.

`GET /delivery/drivers/available?branch_id=...` usa `orders.create`, valida alcance y sólo devuelve
repartidores activos de esa sucursal. El modal de cobro consume esa lectura únicamente cuando el
tipo ya seleccionado es `delivery`; no vuelve a renderizar controles para cambiar tipo de pedido.
Pedidos reutiliza la misma lectura para seleccionar al aceptar una intención pública o recuperar un
pedido aceptado sin asignación. La aceptación y su asignación son atómicas; la recuperación bloquea
el pedido y el repartidor validado, crea una sola fila, un evento `DRIVER_ASSIGNED` y auditoría sin
duplicar PII. Una baja o cambio concurrente del conductor gana antes del bloqueo y hace fallar la
asignación, o espera a que la asignación atómica termine; nunca confirma contra una lectura obsoleta.
Para conservar paridad con preparación, cancelación y despacho, la recuperación respeta el orden
global de bloqueos: fence de sucursal, pedido y finalmente repartidor.
El administrador consulta `GET /drivers/{driver_id}/deliveries`, protegido por `admin.manage`, para
ver folio, cliente, total, cantidades, sucursal, estado y fecha sin recalcular historia.

Preguntas operativas: ¿qué actor y flujo (`pos_create`, `public_acceptance` u `order_recovery`)
crearon la primera asignación?, respondida por `delivery.driver_assigned` y `DRIVER_ASSIGNED`; ¿un
pedido web delivery permanece sin asignación antes del despacho?, respondida por la proyección de
detalle y cuentas; ¿un reintento duplicó historia o intentó reemplazar al conductor?, respondida por
la unicidad por pedido, el único evento/auditoría y los códigos `delivery_assignment_conflict` o
`delivery_assignment_state_invalid`. Los payloads conservan IDs, fuente y conteos, no teléfono,
domicilio ni notas del cliente.

### 5.12 Integrations (Channel Hub & Marketplaces)

El subsistema de integraciones implementa un **Hub Omnicanal Desacoplado** basado en el patrón **Adaptador** (`PRD-FR-147`). El núcleo de dominio desconoce las particularidades de Uber Eats, DiDi Food o Rappi; interactúa exclusivamente a través de la interfaz canónica `IOrderChannelAdapter`.

#### Componentes Principales:
1. **`channel_integrations`**: Configuración por proveedor (`UBER_EATS`, `DIDI_FOOD`, `RAPPI`), credenciales (`client_id`, `client_secret`, `webhook_secret`), entorno (`sandbox` / `production`), reglas de auto-aceptación (`auto_accept: boolean`), tiempo de preparación por defecto (`default_prep_time_minutes`) y switch global de habilitación.
2. **`channel_store_mappings`**: Enrutamiento relacional entre el `Store UUID` del marketplace y el `branch_id` interno de RestaurantOS.
3. **`channel_product_mappings`**: Mapeo entre el identificador/SKU externo del producto y el `product_id` interno para consumo exacto de recetas y stock.
4. **`integration_webhook_logs`**: Almacén inmutable de auditoría para cada webhook recibido (payload crudo, firma, IP de origen, timestamps y resultado de procesamiento).
5. **`channel_orders_meta`**: Extensión 1:1 de `orders` para almacenar metadatos de marketplace (ID de orden externa, folio de recogida para repartidor `uber_display_id`, comensal, estado en plataforma y hora estimada de recogida).

La sesión canónica proyecta `pos_modules` de forma fail-closed para gobernar tanto la navegación
como el acceso directo a rutas del POS. Un canal sólo se considera disponible cuando su integración
global está habilitada y existe un `channel_store_mapping` activo para la sucursal efectiva; la
facturación sólo se publica cuando su configuración está habilitada. Una ausencia o respuesta
incompleta no habilita módulos por inferencia del cliente.

#### Protocolo de Recepción de Webhooks Uber Eats (`orders.notification`):
- **Verificación Criptográfica:** El webhook entrante valida el encabezado `X-Uber-Signature` mediante HMAC-SHA256 con el `webhook_secret`. Peticiones no firmadas o alteradas se rechazan con `401 Unauthorized`.
- **SLA de Respuesta:** Responde `HTTP 200 OK` en < 2 segundos y delega la descarga y normalización del pedido al worker/asíncrono (`PRD-FR-141`).
- **Idempotencia:** Registros duplicados con el mismo `event_id` o `order_id` retornan `200 OK` sin duplicar comandas ni reservas de inventario.
- **Sincronización de Estados de Cocina:**
  - Aceptación: Invocación de `POST /v2/eats/orders/{order_id}/accept_pos_order`.
  - Preparación terminada en KDS/POS: Invocación de `POST /v2/eats/orders/{order_id}/ready_for_pickup` para alertar al repartidor de Uber Eats.
  - Rechazo por falta de stock: Invocación de `POST /v2/eats/orders/{order_id}/deny_pos_order` con código `OUT_OF_ITEM`.

### 5.13 Exports
Modelo canónico, lotes, layouts, validación y conciliación.

### 5.14 Sync
Comandos locales, eventos remotos, checkpoints, conflictos y reintentos.

## 6. Modelo de datos principal

Entidades centrales:

- `organizations`
- `legal_entities`
- `branches`
- `warehouses`
- `warehouse_locations`
- `users`
- `roles`
- `permissions`
- `devices`
- `registers`
- `stations`
- `printers`
- `products`
- `product_variants`
- `modifiers`
- `combos`
- `price_versions`
- `external_product_mappings`
- `customers`
- `customer_addresses`
- `orders`
- `order_lines`
- `order_events`
- `production_tasks`
- `payments`
- `cash_shifts`
- `cash_movements`
- `inventory_items`
- `units`
- `unit_conversions`
- `inventory_lots`
- `inventory_reservations`
- `inventory_movements`
- `recipe_versions`
- `recipe_components`
- `production_batches`
- `production_batch_inputs`
- `suppliers`
- `supplier_product_mappings`
- `purchase_receipts`
- `purchase_receipt_lines`
- `supplier_invoices`
- `accounts_payable`
- `supplier_payments`
- `delivery_zones`
- `drivers`
- `delivery_routes`
- `delivery_route_stops`
- `integration_messages`
- `sync_commands`
- `sync_events`
- `export_batches`
- `audit_events`

Todas las tablas operativas deberán incluir, según corresponda:

- `id` UUID o UUIDv7.
- `organization_id`.
- `branch_id`.
- `created_at`.
- `updated_at`.
- `created_by`.
- `version`.
- `source_device_id`.
- `correlation_id`.
- `causation_id`.

## 7. Máquinas de estado

### 7.1 Pedido

```text
DRAFT
→ ACCEPTED
→ SENT_TO_PRODUCTION
→ IN_PRODUCTION
→ READY
→ IN_DELIVERY
→ DELIVERED
→ CLOSED
```

Estados alternos:

- `CANCELLED`
- `REJECTED`
- `FAILED`
- `RETURNED`

Cada transición tendrá:

- actor permitido,
- precondiciones,
- evento,
- efecto en inventario,
- efecto en pago,
- efecto en producción,
- efecto en entrega,
- auditoría.

### 7.2 Tarea de producción

```text
PENDING → IN_PROGRESS → COMPLETED
```

Alternos:

- `BLOCKED`
- `CANCELLED`
- `REOPENED`

### 7.3 Turno de caja

```text
OPEN → CLOSING → OPERATIVELY_CLOSED
```

ADR-026 y §38 gobiernan el flujo vigente; CLOSED con cash_shift_cuts FINAL se conserva sólo
como historia legacy. COUNTING, REOPENED y VOIDED no son transiciones autorizadas del flujo vigente.

### 7.4 Entrega

```text
UNASSIGNED
→ ASSIGNED
→ WAITING_PRODUCTION
→ READY_FOR_DISPATCH
→ IN_ROUTE
→ DELIVERED
→ SETTLED
```

Alternos:

- `FAILED`
- `RETURNED`
- `CANCELLED`

## 8. Inventario

### 8.1 Ledger

Tipos iniciales:

- `OPENING_BALANCE`
- `PURCHASE_RECEIPT`
- `PRODUCTION_INPUT`
- `PRODUCTION_OUTPUT`
- `SALE_RESERVATION`
- `SALE_CONSUMPTION`
- `RESERVATION_RELEASE`
- `WASTE`
- `TRANSFER_OUT`
- `TRANSFER_IN`
- `COUNT_ADJUSTMENT`
- `SUPPLIER_RETURN`
- `CUSTOMER_RETURN`
- `RECOVERY`

Los movimientos no se editan. Se revierten con nuevos movimientos.

### 8.2 Reserva

Al aceptar pedido:

1. Resolver receta vigente.
2. Explotar componentes.
3. Normalizar unidades.
4. Seleccionar lotes según política FEFO/FIFO configurable.
5. Crear reservas.
6. Permitir advertencia o bloqueo según política de stock.

Al confirmar preparación:

1. Consumir reservas.
2. Crear movimientos de consumo.
3. Liberar sobrantes.
4. Registrar diferencias.

## 9. Costeo

### 9.1 Costo promedio

```text
nuevo_promedio =
(valor_existencia_anterior + valor_entrada)
/
(cantidad_anterior + cantidad_entrada)
```

Debe manejar:

- cantidades cero,
- devoluciones,
- ajustes,
- transferencias,
- moneda,
- redondeo definido,
- trazabilidad por movimiento.

### 9.2 Costo estándar

- Versionado por producto o receta.
- Vigencia.
- Simulación sin afectar histórico.
- Comparación estándar vs real.

### 9.3 Recursividad

El grafo de recetas debe ser acíclico. Se validará con:

- detección de ciclo antes de guardar,
- consulta recursiva,
- límite de profundidad defensivo,
- pruebas property-based.

## 10. Sincronización offline

### 10.1 Flujo local

1. El POS envía comando al gateway.
2. El gateway valida y persiste localmente.
3. Se genera evento local.
4. Se actualizan POS/KDS por WebSocket local.
5. El comando entra a outbox.
6. Cuando hay conectividad, se envía a nube.
7. La nube valida idempotencia.
8. La nube confirma y asigna checkpoint.
9. El gateway marca comando confirmado.
10. El gateway descarga eventos remotos pendientes.

### 10.2 Conflictos

- Pedidos y pagos: append-only.
- Catálogo: nube prevalece.
- Configuración: nube prevalece.
- Turnos: autoridad por caja.
- Inventario: movimientos reconciliados.
- Clientes: merge explícito.
- Impresiones: idempotencia por `print_job_id`.
- Exportaciones: solo nube.

### 10.3 Identificadores

- UUIDv7.
- Folio humano compuesto por sucursal, caja y secuencia local.
- Clave idempotente por comando.
- Checkpoint monotónico por sucursal.

### 10.4 Contrato local de replay

El gateway valida el sobre cash completo de `command-envelope.schema.json` antes de persistirlo.
Rechaza propiedades adicionales, UUID o `date-time` inválidos, versiones no soportadas, payload vacío
y cualquier `command_type` distinto de `cash.movement.create.v1`. El contrato exacto exige actor,
`accepted_at`, grant offline y el payload PCO-003; no admite correlación, causación ni extensiones.

La intención idempotente local se deriva de organización, sucursal, dispositivo, actor, tipo y payload
canónico. Reutilizar `idempotency_key` o identidad de comando con otra intención devuelve un conflicto
estable; un reintento técnico conserva el sobre original y la inserción concurrente idéntica se
normaliza a la misma fila sin exponer la violación de unicidad de SQLite.

La reconciliación PostgreSQL central implementa únicamente `cash.movement.create.v1`: revalida
credencial técnica, grant, alcance, permiso, turno y concepto, y confirma movimiento, command log,
inbox, evento, auditoría y checkpoint de forma atómica. Todo otro tipo permanece **fail-closed**; la
persistencia local por sí sola no demuestra continuidad end-to-end ni autorización central.

## 11. Impresión

Componentes:

- `PrintJob`
- `PrinterProfile`
- `Template`
- `SpoolerAdapter`
- `EscPosAdapter`
- `PrintRetryPolicy`

Estados:

```text
PENDING → PRINTING → PRINTED
```

Alternos:

- `FAILED`
- `RETRYING`
- `CANCELLED`

Cada reimpresión debe indicar motivo y usuario.

## 12. Integraciones

Cada adaptador debe implementar:

- autenticación,
- recepción,
- normalización,
- idempotencia,
- mapeo de productos,
- confirmación,
- rechazo,
- cancelación,
- health check,
- métricas,
- rate limiting,
- reintentos,
- DLQ.

## 13. Rutas

Interfaz:

```python
class RouteOptimizationProvider:
    def optimize(request: OptimizationRequest) -> OptimizationResult: ...
    def geocode(address: Address) -> GeoPoint: ...
    def estimate_route(route: RouteRequest) -> RouteEstimate: ...
```

El resultado debe incluir:

- asignaciones,
- secuencia,
- ETAs,
- costos,
- pedidos no asignados,
- restricciones violadas,
- explicación básica.

Siempre debe existir operación manual.

## 14. Exportaciones

Modelo canónico:

- issuer,
- branch,
- customer,
- document,
- lines,
- taxes,
- payments,
- global_invoice_batch,
- control.

El adaptador define layout, columnas, catálogos y validaciones.

## 15. Seguridad

- TLS.
- Tokens de corta duración.
- Refresh tokens protegidos.
- RBAC.
- Scope por sucursal.
- Secrets en Easypanel.
- Hash seguro de contraseñas.
- Auditoría.
- Rate limiting.
- Sanitización de archivos XML.
- Validación de firmas y UUID fiscal cuando aplique.
- Políticas de retención.

## 16. Easypanel y Hostinger

Servicios mínimos:

- `api`
- `worker`
- `postgres`
- `redis`
- `object-storage` o proveedor externo
- `reverse-proxy`
- `monitoring`
- `backup-job`

Recomendaciones:

- PostgreSQL en volumen dedicado.
- Backups fuera de la VPS.
- Separar secretos por ambiente.
- Staging y producción.
- Health checks.
- Migraciones controladas.
- Rollback documentado.
- No desplegar gateway Windows en Easypanel; se instala en cada sucursal.

## 17. Observabilidad

- Logs JSON.
- Correlation IDs.
- Métricas por módulo.
- Trazas.
- Panel por sucursal.
- Estado de gateway.
- Lag de sincronización.
- Errores de impresión.
- Pedidos externos fallidos.
- Rutas sin asignar.
- Diferencias de caja.
- Exportaciones rechazadas.

## 18. Riesgos técnicos

- `RISK-001`: Pérdida total de conectividad externa.
- `RISK-002`: Impresoras incompatibles.
- `RISK-003`: APIs de marketplaces limitadas.
- `RISK-004`: Layouts variables de CONTPAQi.
- `RISK-005`: Complejidad de sincronización.
- `RISK-006`: Recetas históricas inconsistentes.
- `RISK-007`: Direcciones no geocodificables.
- `RISK-008`: Optimización costosa o lenta.
- `RISK-009`: Despliegue en una sola VPS.
- `RISK-010`: Cambios fiscales.

## 19. Repositorio

```text
apps/
  api/
  worker/
  edge-gateway/
  pos-web/
  admin-web/
  kds-web/
packages/
  contracts/
  ui/
  domain-types/
  test-fixtures/
docs/
infra/
tests/
```

La integridad documental forma parte del gate de arquitectura. Los analizadores deben distinguir
definiciones formales de menciones históricas y comprobar como mínimo:

- una sola definición de cada requisito, feature, escenario, suite y caso;
- exactamente un `BDD-SC-xxx` inmediatamente antes de cada `Scenario` o `Scenario Outline`;
- una sola fila de matriz por requisito definido en el PRD;
- ausencia de referencias TDD en la columna BDD y de referencias BDD en la columna TDD;
- existencia de cada escenario, suite o caso referenciado por la matriz;
- referencia desde la matriz para cada escenario BDD y suite TDD formalmente definidos;
- estados de matriz limitados al vocabulario documentado.

Las menciones en reportes históricos no crean definiciones. Una prueba de mera presencia global de
texto no satisface este gate porque no detecta colisiones ni referencias ubicadas en la columna
incorrecta.

El quality ratchet de `PRD-NFR-010` se ejecuta en el job que ya obtiene la base del pull request. Un
script Python recibe `--base` y `--head`, solicita a Git un diff unificado sin contexto y analiza sólo
líneas añadidas en fuentes Python, TypeScript y JavaScript. Detecta silenciamientos de tipos, lint o
cobertura y desactivaciones explícitas de pruebas. Una excepción se mantiene en la misma línea con
`quality-ratchet: allow -- <razón>` para quedar visible en el diff y la revisión; no existe allowlist
paralela. Un fallo al resolver la base bloquea el gate. La salida se limita a ruta, línea y categoría,
sin reproducir código o valores, y la deuda histórica que no aparece como adición queda fuera del
análisis. El verificador comparte el job de política del repositorio y no crea otra ejecución de la
suite.

## 20. Criterio de aceptación del diseño

El SDD se considera implementable cuando:

- todas las entidades críticas tienen propietario de dominio,
- las transiciones están definidas,
- existe estrategia offline,
- existe modelo de errores,
- existen contratos de integración,
- las pruebas pueden mapearse a requisitos,
- el despliegue es reproducible,
- no hay dependencia directa del dominio con proveedores externos.

## 21. Gate frontend de integración continua

El gate de frontend valida, en integración continua, cualquier cambio en Admin, POS, KDS o paquetes TypeScript compartidos. Cumple `PRD-NFR-016`.

Stack y pasos obligatorios del gate:

- Node.js 22.
- pnpm 10, con la versión determinada exclusivamente por `packageManager` en `package.json` (`pnpm@10.0.0`); el workflow no declara una versión paralela.
- instalación con `pnpm install --frozen-lockfile`.
- TypeScript sin emitir archivos mediante `pnpm typecheck` (`pnpm -r typecheck`).
- build de Admin (`@restaurantos/admin-web`).
- build de POS (`@restaurantos/pos-web`).
- build de KDS (`@restaurantos/kds-web`).
- la suite autoritativa completa se ejecuta una sola vez en `pull_request`; `main` sólo puede integrarse por PR protegido con checks requeridos.
- despliegue y verificación productiva son gates separados del gate de integración continua.
- los dos contenedores API abren Uvicorn directamente; el proceso web no ejecuta Alembic ni DDL
  desde lifespan. Las migraciones son un paso operativo separado, autorizado y verificado antes
  de promover API/worker; si fallan, se detiene la promoción conforme al runbook.
- ningún build depende de secretos.
- las aplicaciones compilan contra los paquetes compartidos del monorepo mediante el protocolo `workspace:`.

No se introduce otro gestor de paquetes.

## 22. Capacidad de identificadores de revisión Alembic

Cumple `PRD-NFR-017`. La tabla `alembic_version.version_num` limitaba la longitud del identificador de revisión, impidiendo registrar revisiones con nombres descriptivos largos.

- `alembic_version.version_num` usa `VARCHAR(128)` en PostgreSQL, ampliado por una migración puente antes de la primera revisión cuyo identificador supera 32 caracteres.
- La expansión ocurre antes de la primera revisión mayor a 32 caracteres, para que la cadena pueda avanzar desde una base productiva detenida en `0013_pos_cash_rbac_permissions`.
- PostgreSQL usa DDL transaccional, por lo que la expansión es atómica y reversible.
- SQLite no requiere alteración porque no impone el límite de longitud declarado, pero conserva la misma cadena de revisiones.
- Las futuras revisiones no pueden superar 128 caracteres.
- No se permite resolver este problema con `alembic stamp`; la cadena debe avanzar con una migración real.
- No se modifica información de negocio.

El adaptador Alembic preserva la URL SQLAlchemy recibida por el driver. Sólo al escribirla en
`Config.set_main_option("sqlalchemy.url", ...)` duplica `%` a `%%`, porque ConfigParser interpreta
el porcentaje como interpolación. Al recuperar el valor desde `Config`, éste vuelve a ser idéntico
al URL lógico original, incluidos sockets codificados (`%2F`) y credenciales URL-encoded. El URL no
se registra ni se imprime.

## 23. Backend de administración operativa por sucursal

El backend distingue autoridad corporativa de operación administrativa local. Los permisos
`branch.admin.access`, `branch.staff.read` y `catalog.branch.manage` se asignan al perfil canónico
`Supervisor de sucursal` sin concederle `admin.manage` ni `catalog.manage`. BRANCH-SCOPE-001 mantiene
esos límites y añade movilidad explícita de contexto conforme a §58; no cambia la autoridad
corporativa. `Cajero` y el rol legacy `Caja` no reciben esos permisos.

Contratos:

- `GET /api/v1/auth/session` reconstruye usuario, roles, permisos efectivos, sucursales permitidas
  y sucursal activa desde PostgreSQL. Sólo admite token Bearer; no confía en roles o permisos del
  cliente.
- `GET /api/v1/branch-administration/context` devuelve sucursal, unidad de negocio, razón social y
  almacén autorizados.
- `GET /api/v1/branch-administration/staff` devuelve únicamente usuarios con asignación a la
  sucursal autorizada y nunca credenciales.
- `GET /api/v1/branch-administration/catalog/products` conserva el catálogo central y calcula
  precio vigente, disponibilidad efectiva, fuente de disponibilidad y condición vendible.
- `PUT /api/v1/branch-administration/catalog/products/{product_id}/availability` sólo crea,
  actualiza o elimina la excepción en `branch_product_availability`; `inherit` elimina la excepción
  local y registra auditoría.

Las lecturas de productos POS, inventario, kardex, recetas, sucursales, unidades de negocio,
usuarios, roles, permisos y almacenes requieren actor. Una petición sin autenticación recibe 401;
un actor autenticado sin permiso o fuera de alcance recibe 403. Para cuentas de sucursal, omitir
`branch_id` resuelve la sucursal activa. Enviarlo explícitamente sólo permite sustituirla cuando la
sesión posee `pos.branch.select`, el destino está autorizado y el cambio seguro de §58 fue confirmado.
Las consultas de inventario incluyen todos los insumos centrales con existencia cero cuando no hay
movimientos, pero fijan almacén, movimientos y costo a la sucursal autorizada.

Las mutaciones de disponibilidad producen `branch_product_availability.updated` y los rechazos
sensibles producen `authorization.denied` en la auditoría. Estos eventos son la señal operacional
estructurada de BA-001 para logs y métricas por acción y sucursal; la plataforma de observabilidad
general continúa definida en la sección 17.

### 23.1 Recuperación de sesión administrativa ante 401

El cliente API captura la credencial efectiva y generación de sesión antes de cada petición. Un
login exitoso o invalidación vigente avanza esa generación, incluso si se repite el valor del token.
Sólo un 401 de una petición protegida que aún corresponde a ambos limpia los tokens y notifica a los
suscriptores de sesión. No transporta tokens en eventos/logs, no invalida una credencial nueva por
una respuesta tardía y no confunde el rechazo de login ni un 403 con expiración de la sesión.
Admin escucha la invalidación dentro de su router: antes de desmontar toma snapshots de compras y
copias activas sólo en memoria; luego cancela/limpia consultas, retira el perfil local y sustituye
la ruta por `/admin/login` una sola vez, con aviso de reautenticación. La nueva sesión recibe otro
QueryClient: callbacks tardíos de mutaciones pueden completar en su cliente original sin contaminar
el caché nuevo ni ocultar un 200 ya confirmado. Lecturas de sucursal y perfil del layout se cancelan
al desmontar para impedir escrituras tardías del contexto anterior.
Snapshots se recuperan por actor/sucursal canónicos (compras) o actor/producto (copia); otra cuenta
no accede a esa captura. Una creación/copia en vuelo vuelve como incierta, conservando exactamente
clave, payload y fingerprint/versiones. No se guardan tokens ni borradores en almacenamiento
persistente. La restauración tolera inicializadores dobles de StrictMode y elimina el snapshot sólo
después de montar; cierre forzado/recarga completa siguen siendo límite explícito de la memoria.
Su política de consultas no reintenta 401/403; mantiene los reintentos acotados para fallos transitorios.
El cliente compartido no impone navegación global a POS/KDS ni cambia su autoridad/offline.

Preguntas operativas: ¿el 401 corresponde a la credencial vigente o a una petición anterior?,
¿tras volver a iniciar sesión carga el catálogo sin repetir 401? La clasificación de respuesta y
la navegación visible permiten distinguir ambos recorridos; los logs HTTP existentes acreditan
401/200 sin emitir credenciales. No se agrega telemetría con tokens o perfiles.

## 24. Frontend de administración operativa por sucursal

El frontend de administración operativa por sucursal vive dentro de la aplicación POS (no en
`admin-web`) y permite al Supervisor de sucursal administrar su sucursal sin abandonar el layout
del POS ni entrar al administrador corporativo. Cumple los contratos backend definidos en la
sección 23.

Fuente canónica de sesión:

- Al iniciar el POS, el cliente conserva únicamente el token como credencial y llama a
  `GET /api/v1/auth/session` para obtener usuario, roles, permisos, alcance y `active_branch`
  desde PostgreSQL.
- El frontend no confía en el objeto `user` recibido por query string, ni en `is_superadmin`,
  ni en roles o permisos guardados en `localStorage`. Las decisiones de autorización se toman
  exclusivamente a partir de la sesión canónica.
- Para una sesión sin `pos.branch.select`, el `active_branch.id` reemplaza cualquier `branch_id`
  local y no se renderiza un selector.
- Para una sesión con `pos.branch.select`, el selector se limita a `allowed_branch_ids`. El cambio
  usa exclusivamente `POST /api/v1/auth/branch-selections` y sólo actualiza contexto cuando la
  respuesta confirma el mismo `active_branch.id`, un `branch_workspace_context` nuevo y ausencia de
  bloqueadores de §58. `GET /api/v1/auth/session` sólo hidrata; su variante legacy con `branch_id`
  responde `branch_selection_requires_command`. Si falla, se conserva la sesión canónica anterior y
  ninguna operación usa la selección pendiente.
- El parámetro legacy `user` de la URL se elimina y no se usa como autoridad.
- Admin nunca construye una URL con token de sesión o perfil. Antes de abrir POS solicita mediante
  Bearer un `pos_handoff_code` aleatorio; PostgreSQL conserva únicamente su SHA-256, usuario, destino,
  expiración máxima de 60 segundos y consumo. El navegador transporta el código de un solo uso en el
  fragmento `#handoff=...`, lo elimina con `history.replaceState` antes de cualquier petición y lo
  canjea por `POST /api/v1/auth/pos-handoffs/exchange`. El canje es atómico, auditable y falla ante
  ausencia, expiración, consumo previo o usuario inactivo. Ningún log o auditoría conserva código o
  token completo.

Guardas por permiso:

- Entrada al POS: permiso efectivo `pos.operate`.
- Menú y centro de Administración: `branch.admin.access`.
- Consulta de personal: `branch.staff.read`.
- Cambio de disponibilidad: `catalog.branch.manage`.
- Un usuario sin `branch.admin.access` no ve el menú Administración; si escribe la ruta
  directamente, recibe una vista de acceso denegado o es redirigido a `/pos/pos`.

Rutas internas (dentro de `PosLayout`, bajo `basename="/pos"`):

- `/pos/administration` — centro de tarjetas.
- `/pos/administration/products` — productos y disponibilidad.
- `/pos/administration/staff` — personal de sucursal.
- `/pos/administration/branch` — sucursal activa.

BA-002 habilitó inicialmente productos, insumos, contexto de sucursal y personal. Ese estado queda
registrado como antecedente histórico: BA-003, definido en la sección 25, reemplaza las tarjetas
diferidas por ocho accesos operativos y retira del POS los accesos de identidad corporativa
(sucursales, usuarios y roles).

Manejo de errores:

- 401: limpiar tokens y redirigir una sola vez a `/admin/login`.
- 403: pantalla "Tu cuenta no tiene acceso a esta operación", sin bucle.
- Error de red/503: error recuperable con botón Reintentar.
- No se usa `alert()` para errores normales.

Prohibiciones:

- Ninguna tarjeta o enlace del centro de administración puede redirigir a `/admin` ni usar
  `window.location` hacia módulos administrativos corporativos.
- No se duplican componentes completos de `admin-web`.
- No se determina autoridad comparando nombres de rol ni leyendo permisos del navegador.

## 25. BA-003 — módulos operativos dentro de la administración POS (antecedente)

La decisión de mantener módulos administrativos locales de las secciones 24 y 25 queda
sustituida por la sección 25.1. Sus contratos de dominio, auditoría y permisos permanecen vigentes.

BA-003 amplía el centro administrativo de sucursal sin convertir al Supervisor en administrador
corporativo. El elemento **Administración** permanece en `PosLayout` y depende exclusivamente de
`branch.admin.access` obtenido de la sesión canónica. No se habilita por nombre de rol, correo ni
datos de `localStorage`.

El centro muestra ocho tarjetas operativas con el mismo sistema visual del POS:

- Productos y recetas — `/pos/administration/products`;
- Insumos — `/pos/inventory`;
- Proveedores — `/pos/administration/suppliers`;
- Compras — `/pos/administration/purchases`;
- Producción — `/pos/administration/production`;
- Mermas — `/pos/administration/waste`;
- Traspasos — `/pos/administration/transfers`;
- Conteos físicos — `/pos/administration/counts`.

No existen tarjetas ni rutas locales para Sucursales, Usuarios o Roles. El contexto de sucursal ya
visible en el encabezado sustituye una pantalla separada de administración de sucursal. Las nuevas
rutas se renderizan dentro de `PosLayout`, conservan el regreso al centro y no redirigen a
`admin-web`.

Guardas por ruta:

- Proveedores y Compras: `purchases.read`;
- Producción: `production.manage`;
- Mermas: `inventory.waste`;
- Traspasos: `inventory.transfer.send`;
- Conteos físicos operativos: `inventory.count.capture`, accesibles directamente desde el POS sin
  requerir `branch.admin.access`.
- Revisión de conteos: `inventory.count.review`; aprobación, cierre y cancelación:
  `inventory.count.approve`.

Las vistas consultan los contratos operativos existentes con el `active_branch.id` canónico. En
este incremento, Proveedores es consulta del catálogo central autorizado y las demás vistas ofrecen
un resumen operativo de la sucursal; no duplican formularios corporativos ni conceden mutaciones de
catálogo central. Las operaciones sensibles continúan en incrementos específicos y en todos los
casos el backend vuelve a aplicar permiso, alcance, idempotencia y auditoría.

La migración `0024_branch_admin_scope` es requisito operacional: después de desplegarla, el
Supervisor debe iniciar una sesión nueva para que `GET /api/v1/auth/session` incluya
`branch.admin.access`. Si producción permanece en `0023_physical_counts`, ocultar Administración es
el comportamiento seguro esperado; nunca se corrige omitiendo la guarda frontend.

## 25.1. Administración única desde POS

Las secciones 24 y 25 son antecedentes sustituidos: POS conserva un lanzador y sus rutas antiguas
redirigen a destinos internos predefinidos de Admin. Checador, monitor e históricos conservan sus
implementaciones POS. `packages/api-client/src/adminAccess.ts` define la política compartida de
módulos, hubs y rutas. Consulta y comandos se separan por `admin_capabilities` de `/auth/session`.
La proyección utiliza la comprobación del servidor, incluyendo compatibilidad de permisos,
alcance de roles y autoridad organizacional persistida; no cambia concesiones existentes.

Admin revalida identidad y sucursal antes de montar páginas. Sólo una respuesta que confirme la
sucursal solicitada publica contexto; las solicitudes dependientes de sucursal lo incluyen
explícitamente. Cambiar contexto cancela consultas y desmonta formularios anteriores. Una
sucursal URL no autorizada produce rechazo, nunca selección automática de otra sucursal.
Las páginas centrales contienen disponibilidad local mediante los contratos existentes.
Al reenfocar la misma sesión, el formulario permanece montado e inerte mientras se revalida.
Si la autoridad no cambió se conserva su captura; si cambia o no puede confirmarse, se desmonta
y se aísla el cache anterior. Cambiar sucursal en Admin no escribe la preferencia de sucursal del POS.

En mismo origen se comparte la sesión existente: navegación interna con `branch_id`, sin tokens
en URL. Volver a caja usa un destino POS fijo y guardas vigentes; las capturas se recuperan por
usuario/sucursal/caja. Desarrollo prueba con proxy de mismo origen. Admin requiere conexión y no
incorpora nuevos comandos offline. Mermas/Traspasos traducen denegaciones a 403 dentro del manejo
canónico. No hay migraciones: comandos, auditorías e historial permanecen; reversibilidad por Git.
Preguntas operativas y señales: `implementation-plans/POS-ADMIN-UNIFICATION.md`.

La sesión incluye `allowed_branches` (id, nombre, código, estado), limitada a `allowed_branch_ids`,
para mostrar selección autorizada sin consultar la administración de sucursales. Producción
consulta `/recipes?branch_id=...` con su permiso y alcance actuales. Traspasos consulta
`/inventory/transfer-destinations?branch_id=...`, autorizado por `inventory.transfer.send` en el
origen: devuelve sólo id/nombre/código/estado de destinos activos de la misma organización,
exactamente los destinos que ya admite crear un traspaso; no habilita administrar sucursales.
No se cambian las validaciones ni estados de los comandos.
Recetas filtra versiones globales y de la sucursal solicitada; sin parámetro conserva el
contexto predeterminado explícito, sin convertir un rol organizacional de consulta en acceso
de producción a todas las sucursales.

Al salir del POS se conserva un contexto de regreso usuario/sucursal en sessionStorage; es una
preferencia de navegación, nunca autorización. Admin sólo lo usa si corresponde al usuario y a
una sucursal permitida. El POS vuelve a validar alcance y pos.operate. Regresa a la caja original
aun si Admin consultó otra sucursal, preservando captura y configuración del gateway. Con gateway
y conexión, sólo las capacidades de navegación administrativa vienen de la sesión central del
mismo usuario/sucursal; la autoridad operativa offline conserva su contrato firmado. Sin conexión,
la navegación administrativa queda cerrada. Las guardas cubren clicks y Back/Forward del navegador;
la salida del documento pide confirmación del navegador si existe operación incierta o guardado fallido.

## 26. DATA-001 — importación trazable de catálogos heredados por sucursal

La importación de archivos heredados no escribe directamente en tablas operativas desde Excel.
Un adaptador local convierte cada fila a un contrato JSON normalizado y la API registra primero un
`legacy_import_batch` y sus `legacy_import_records`. El par sucursal, sistema origen y checksum de
manifiesto identifica el lote; el par lote, tipo y clave origen identifica cada fila. Ambos son
idempotentes.

Alcance canónico:

- Productos, categorías e insumos importados pertenecen a la organización. `catalog_scope` queda
  en `organization` y `source_branch_id` queda nulo; seleccionar una sucursal no cambia el conjunto
  del catálogo, sólo disponibilidad, existencias y operación local.
- El administrador corporativo edita el catálogo compartido. Un Supervisor sólo puede administrar
  la excepción de disponibilidad de su sucursal y no puede alterar identidad, categoría, precio o
  estación del catálogo central.
- `customers.origin_branch_id` gobierna el directorio local; los clientes centrales con origen nulo
  siguen siendo compartidos.

Política de materialización:

- Clientes: nombre y clave origen se materializan; la dirección libre se conserva en el registro de
  importación hasta que un administrador la estructure. No se inventan calle, colonia o número.
- Insumos: se materializan con unidad normalizada y categoría heredada. Último costo y costo promedio
  permanecen como referencia del registro importado; no crean movimientos ni alteran costos.
- Productos: categoría, SKU, nombre y precio se conservan. Un adaptador aprobado puede normalizar
  la comilla inicial del SKU y asignar estación mediante la política determinista de DATA-003; si
  no satisface esa política, queda rechazado o `needs_review`. Sólo `active`, con precio vigente
  positivo y disponible, puede aparecer en POS.
- Presentaciones: sin proveedor quedan `needs_review` y no crean `purchase_presentations`.
- Recetas: sin componentes, cantidades, unidad y rendimiento quedan `needs_review`; no crean recetas.

El directorio de clientes expone búsqueda paginada (`q`, `limit`, `offset`) y devuelve
`items`, `total`, `limit` y `offset`. Teléfonos, direcciones, perfil fiscal y resumen de pedidos se
obtienen mediante consultas agrupadas para la página, nunca mediante una consulta por cliente.

La UI administrativa muestra lote, fuente, conteos y razones de revisión. Los ajustes canónicos
continúan usando los contratos de productos e insumos y producen auditoría. El Supervisor puede
modificar únicamente disponibilidad de su sucursal mediante `catalog.branch.manage`; no puede editar
identidad, categoría, precio, estación ni alcance del catálogo compartido.
El centro POS muestra al Supervisor un resumen sin datos personales de las entidades importadas y
sus conteos; el detalle crudo y la conciliación permanecen reservados al administrador corporativo.

Los Excel y cualquier exportación con datos personales son insumos operativos privados: no se
commitean, no se incluyen en imágenes y no se imprimen en logs. El cargador transmite chunks
normalizados por TLS usando una cuenta corporativa autorizada.

## 27. DATA-002 — bandeja accionable de revisión de importaciones

La revisión corporativa no debe presentar una lista técnica homogénea sin contexto. Cada lote
expone un `entity_summary` por tipo y estado; el endpoint de registros acepta `entity_type`, además
de estado, límite y desplazamiento. Esto permite que el cliente consulte una cola acotada sin
cargar las 793 filas ni confundir presentaciones, productos y recetas.

La UI separa los pendientes en tres flujos:

- Producto: muestra nombre y SKU, explica que debe asignarse estación, validarse categoría y precio,
  y activarse mediante el editor canónico de Productos. Nunca activa en lote sin una decisión de
  estación.
- Presentación: muestra nombre, SKU, unidad y rendimiento heredados; dirige a Proveedores para crear
  o vincular una presentación real. No inventa proveedor ni convierte el costo heredado en costo
  operativo.
- Receta: muestra nombre y SKU y dirige al editor de receta del producto. Componentes, cantidades,
  unidades y rendimiento deben ser capturados antes de considerar resuelto el pendiente.

Cada flujo ofrece instrucciones visibles, búsqueda local sobre la página, paginación del servidor
y un enlace de trabajo. El catálogo de Productos acepta `?search=<sku>` para abrir la lista ya
filtrada. La bandeja sigue siendo una vista de conciliación: las mutaciones se realizan mediante los
contratos canónicos existentes, que conservan permisos, alcance y auditoría.

## 28. POS-UX-001 — experiencia operativa en español

El POS debe ser operativa y visualmente íntegro en español de México para cajeros y supervisores.
Los códigos internos (`dine-in`, `takeout`, `delivery`, `ingredient`, `active`) permanecen estables
en el dominio, pero sus etiquetas visibles se traducen (`En sucursal`, `Para llevar`, `A domicilio`,
`Insumo`, `Activo`).

Búsqueda remota y paginada de clientes:

- El checkout no precarga clientes al iniciar; consulta al completar un teléfono mexicano válido,
  con debounce aproximado de 300 ms y cancelación de solicitudes anteriores (`AbortController`).
- La búsqueda del checkout es exacta por teléfono capturado o normalizado y no fusiona clientes
  por coincidencia telefónica. El directorio administrativo conserva su búsqueda paginada `q` por
  nombre, correo o teléfono.

Conservación independiente del cliente seleccionado:

- El cliente seleccionado se guarda en estado independiente de los resultados de búsqueda.
- Al cambiar la búsqueda o limpiar resultados, el cliente seleccionado se conserva.
- Al cambiar de cliente, el domicilio anterior se limpia.

Domicilios estructurados y referencia heredada:

- Para clientes importados, `legacy_import_records.normalized_payload["legacy_address"]` se expone
  como `legacy_address_reference` en el read model paginado de clientes.
- El texto heredado se muestra como "Domicilio heredado por confirmar"; puede copiarse al campo
  Referencias, pero no se convierte en domicilio operativo ni se divide automáticamente.
- Sólo se devuelven `customer_addresses` con `status == "active"`.

Creación de domicilio dentro del checkout:

- El formulario usa `POST /customers/{customer_id}/addresses` con los campos estructurados de México.
- Después de guardar, el domicilio se selecciona automáticamente y el checkout permanece abierto.
- Un pedido a domicilio exige cliente y domicilio activo perteneciente a ese cliente.

Sucursal obtenida de `session.active_branch`:

- Catálogo, búsqueda de clientes, inventario, creación de pedidos y domicilios usan
  `session.active_branch.id` de la sesión canónica.
- `pos_register_id` puede seguir siendo configuración local de la caja.

Inventario teórico derivado del ledger:

- La pantalla de Inventario consulta únicamente `GET /inventory/stock?branch_id={active_branch.id}`.
- La existencia teórica distingue positivo (verde), cero (neutro) y negativo (rojo con advertencia).

Ausencia de controles ficticios:

- No se muestran botones sin implementación (`Tables`, `Discount`, `Save Bill`, `Voucher`).
- No se agregan reglas, descuentos, mesas ni funciones que no existan en el dominio.

Privacidad del domicilio heredado:

- No se devuelve `raw_payload` de `legacy_import_records`; sólo `legacy_address_reference`.
- No se imprimen domicilios en logs ni se exponen referencias de otra sucursal.

## 29. POS-CUST-001 — identificación telefónica y alta durante el checkout

El checkout identifica clientes mediante un teléfono mexicano válido. La interfaz conserva el
valor capturado, elimina caracteres de presentación para validar 10 dígitos nacionales o 12 con
prefijo `52`, y sólo entonces consulta `GET /customers` con `phone`, `branch_id` y `limit`. No usa
`q` para buscar por nombre o correo durante el cobro.

El backend normaliza el teléfono con la regla existente y devuelve una página. El teléfono no es
una llave única: si existen coincidencias múltiples, cada cliente conserva su identidad y se
presenta como una opción separada con nombre, teléfono capturado y cantidad de domicilios activos.

Si la respuesta exacta queda vacía, el POS ofrece un formulario corto para nombre y correo
opcional. `POST /customers` recibe la sucursal canónica y el teléfono ya capturado como teléfono
primario. La operación usa `orders.create`, produce `customer.created`, mantiene el carrito y
selecciona el nuevo cliente. No se permite el alta mientras el teléfono sea incompleto o inválido.

El modal permite confirmar el tipo de pedido sin depender de controles ocultos detrás de él. Al
elegir `delivery`, muestra todos los domicilios activos del cliente mediante opciones legibles. Si
no hay domicilios, o se necesita otro, el formulario estructurado permanece dentro del checkout y
selecciona el registro creado.

La fuente heredada de Constitución sólo declara `CLAVE`, `NOMBRE` y `DIRECCION`. Por tanto:

- `CLAVE` se conserva como evidencia de origen y no se materializa como teléfono;
- no se inventan teléfonos para los clientes importados;
- un cliente heredado sin teléfono requiere captura humana posterior antes de poder localizarse
por teléfono en el checkout.

## 30. POS-VAR-001 — variaciones preestablecidas

> Para escrituras nuevas, el catálogo corporativo y sus relaciones se rigen por la sección 34.1.
> Este diseño por grupo de producto permanece sólo como compatibilidad e historial.

**Norma vigente POS-VAR-003.** La presentación anterior de esta sección queda sustituida por
**Comentarios del pedido** en administración y por el modal `Personaliza {producto}`. Las notas
son `preset_instruction`: no cambian precio, receta, inventario ni costo. Los términos visuales
"Variaciones y cambios" de este texto son únicamente contexto histórico de POS-VAR-001.

Las variaciones preestablecidas reutilizan `modifier_groups`, `modifier_options` y
`branch_modifier_options`; no introducen tablas ni un motor paralelo. Cada producto que tenga al
menos una nota posee un grupo estable, visible y activo llamado **Variaciones y cambios**, opcional
(`minimum_selections=0`) y con máximo igual al número de notas activas del grupo. Las notas usan
`effect_type=preset_instruction` dentro de la columna VARCHAR existente.

El nombre visible del grupo no identifica por sí solo un grupo de presets. Antes de reutilizarlo,
el backend exige que sea opcional, tenga mínimo cero y que todas sus opciones sean
`preset_instruction`. Si un grupo homónimo contiene una opción avanzada o cardinalidad incompatible,
el alta rechaza `variation_group_conflict` sin mutar grupo, cardinalidad ni opciones existentes.
Sólo un grupo previamente verificado puede sincronizar su máximo con las notas preset activas.

El alta fuerza en servidor `price_delta_cents=0`, `inventory_effect=false`,
`affected_item_id=null`, `replacement_item_id=null`, `remove_quantity=0`, `add_quantity=0` y
`kitchen_text` igual a la etiqueta normalizada. La etiqueta es requerida, se recorta al límite ya
existente y se rechaza duplicada por producto ignorando mayúsculas, minúsculas y espacios
periféricos. La actualización corporativa sólo acepta nombre, orden y estado `active|archived`;
archivar y reactivar conservan el registro. `instruction` sigue permitiendo texto libre y no se
altera. `display_order` es un entero no booleano dentro del rango operativo existente; entradas
malformadas generan un error de negocio explícito y no modifican registros.

Contratos:

- `GET /api/v1/catalog/variation-notes?product_id=...` lista el catálogo corporativo de notas,
  incluyendo archivadas para administración;
- `POST /api/v1/products/{product_id}/variation-notes` recibe `{name, display_order?}` y fuerza
  las invariantes anteriores;
- `PUT /api/v1/variation-notes/{option_id}` recibe únicamente `name`, `display_order` y/o
  `status: active|archived`;
- `GET /api/v1/branch-administration/catalog/variation-notes` entrega producto, nota, estado
  central, `effective_enabled` y `override` de la sucursal canónica;
- `PUT /api/v1/branch-administration/catalog/variation-notes/{option_id}` recibe
  `action: available|unavailable|inherit`; `inherit` elimina el override;
- `GET /api/v1/products/{product_id}/modifiers` continúa siendo la única fuente efectiva del POS.

El administrador corporativo requiere `catalog.manage` para crear, renombrar, ordenar, archivar y
reactivar. La administración de sucursal requiere `branch.admin.access` para consultar y
`catalog.branch.manage` para cambiar únicamente la excepción del `active_branch` autorizado. La
lectura efectiva del POS requiere `pos.operate`. No se acepta una sucursal arbitraria del navegador
ni se usa `localStorage` como autoridad.

Al crear un pedido, una selección `preset_instruction` toma exclusivamente el `kitchen_text`
congelado de la opción; un `text` enviado por cliente se ignora. Por ello no altera componentes,
reservas, consumo ni `modifier_total_cents`, pero queda en `selected_modifiers` y en el snapshot.
El read model/API de KDS expone ese snapshot y cada print job de cocina/comanda incluye
`selected_modifiers` por línea, sin datos personales ni modificación de importes. Este incremento
no conecta la pantalla `kds-web` estática con datos reales. Se auditan alta, edición,
archivado/reactivación y disponibilidad por sucursal; los rechazos de autorización usan la
auditoría existente.

En administración corporativa, `/admin/variations` vive en `AdminLayout` y permite seleccionar o
buscar producto, crear, editar, ordenar, archivar/reactivar y ver estados de carga, vacío y error,
sin exponer precio, receta, ingredientes, cantidades ni inventario. La sesión y autorización de
backend siguen siendo la autoridad; la visibilidad del shell administrativo existente no la
sustituye. En POS, el hub de sucursal ofrece `/pos/administration/variations` sólo con
`branch.admin.access` y `catalog.branch.manage`. Muestra la sucursal canónica y permite buscar
producto o nota y marcar Disponible, No disponible o Heredar.

Al seleccionar un producto en POS, si no tiene grupos se agrega directamente. Si tiene grupos, el
modal conserva los modificadores avanzados. `preset_instruction` se muestra con botones táctiles
multiselección, no con input ni checkbox: dos columnas (una en estrecho), `aria-pressed`, foco
visible, altura mínima de 48 px y los colores operativos verde/blanco. El encabezado es
`Variaciones y cambios · {producto}`, contiene la ayuda `Puedes elegir varias` y el botón
`Agregar al pedido`. Cerrar cancela sin afectar el carrito. Si falla la carga de modificadores, el
POS muestra un error recuperable y no agrega el producto silenciosamente.

## 31. POS-VAR-002 — catálogo y relaciones de variaciones de insumos

> Para ventas y configuración nuevas, los adicionales universales se rigen por la sección 34.2.
> `ingredient_variation_products` permanece como evidencia histórica y deja de limitar en qué
> producto puede utilizarse un adicional.

**Norma vigente POS-VAR-003.** Esta sección describe la migración y los datos legados de 0026.
Sus campos y opciones `remove` se preservan para compatibilidad e historial, pero no gobiernan
ventas ni configuración nuevas: la sección 32 prevalece. El catálogo operativo se llama
**Ingredientes adicionales**, materializa sólo `add`; cualquier `allow_remove=true` falla con
`ingredient_extra_add_only`. Las referencias posteriores a Con/Sin, retiro de receta o exclusión
mutua son comportamiento histórico sustituido, no reglas activas.

POS-VAR-002 conserva el antecedente técnico de POS-VAR-001 y de las asignaciones de insumo. Para
la operación vigente, POS-VAR-003 presenta **Comentarios del pedido** y **Ingredientes
adicionales** como catálogos separados y reutiliza el motor existente, sin crear un segundo
ejecutor de modificadores.

La migración lineal `0026_ingredient_variations`, descendiente de
`0025_legacy_branch_catalog_import`, crea `ingredient_variations` (organización, insumo, etiquetas
normalizadas, estado y timestamps) con unicidad por organización e insumo. La asignación por
producto se guarda en `ingredient_variation_products` con acciones, cantidades `NUMERIC(18,6)`,
cargo explícito, estado y referencias a opciones runtime. Sus checks impiden acciones vacías,
cantidades inválidas y precios sin un Con cobrable. No hay borrado físico. El downgrade quita sólo
estos metadatos después de desvincular/archivar y no borra opciones ni snapshots históricos.

La misma migración crea `ingredient_variation_commands`: registra `organization_id`, `variation_id`,
actor, `idempotency_key` único, hash canónico de la solicitud, resultado JSON sin datos personales,
estado y timestamps. La reserva de la llave y la aplicación viven en una transacción. Un reintento
con hash igual devuelve el resultado persistido sin materializar ni auditar de nuevo; con hash
distinto responde `idempotency_conflict`.

En la frontera del catálogo, las cantidades sólo aceptan `Decimal` interno o una cadena decimal
finita y exacta; `float`, booleanos, `NaN` e infinito responden
`invalid_variation_quantity`. Las etiquetas explícitamente nulas responden
`invalid_ingredient_variation_label`; omitirlas conserva los defaults normalizados.

Cada asignación operativa materializa idempotentemente una opción `add` en el grupo opcional
**Cambios de ingredientes**. Usa insumo afectado, inventario, cantidad configurada y precio
explícito o cero. Las opciones `remove` de 0026 son sólo datos históricos. El pedido reutiliza
`_apply_order_modifiers` y `_add_modifier_component`: el costo promedio vigente por
sucursal/almacén se congela en el snapshot, pero el precio al cliente proviene exclusivamente de
`price_delta_cents`; un retiro heredado enviado manualmente falla con
`ingredient_extra_add_only`.
Un grupo existente con el mismo nombre sólo se reutiliza si pertenece a la organización y producto
autorizados, es opcional y todas sus opciones históricas están referenciadas por asignaciones de
insumos; cualquier opción ajena o capacidad/estado incompatible responde `variation_group_conflict`
sin mutación. Si no quedan opciones activas, el grupo se archiva con máximo cero para no exponer un
grupo vacío; al reactivar una relación se reutilizan sus IDs y se recalcula la capacidad.

El catálogo exige `catalog.manage`; sus endpoints versionados listan, crean, editan y archivan
definiciones, hacen preview y aplican asignaciones ADD. Preview expande categorías a productos
activos actuales, deduplica e informa compatibilidad; el producto requiere receta de venta activa.
Aplicar revalida, es all-or-nothing e idempotente mediante `Idempotency-Key`, y audita definición
y asignaciones. `GET /products/{product_id}/modifiers` sigue como fuente POS y sólo enriquece los
adicionales ADD efectivos.
El Supervisor, con sucursal canónica, sólo administra Disponible/No disponible/Heredar por acción;
el Cajero sólo selecciona las opciones efectivas. Preview, aplicación, replay, conflicto y error
emiten logs estructurados con IDs de variación, actor y sucursal canónica, conteo de destinos y
correlation/idempotency key; nunca contienen nombres ni otros datos personales.

El read model corporativo reporta asignaciones ADD activas y puede advertir el conteo histórico de
retiros sin ofrecerlos. El read model de sucursal incluye nombre, SKU y unidad base del insumo; el
supervisor sólo administra disponibilidad ADD y nunca la configuración corporativa.

La UI corporativa captura el cargo adicional como texto MXN (pesos enteros o con uno o dos
decimales) y lo convierte exactamente a `price_delta_cents` entero seguro para la API. No usa
`float`, no redondea ni acepta valores negativos, no finitos o con más de dos decimales; al editar,
el valor almacenado en centavos vuelve a mostrarse con dos decimales MXN. Si no hay cargo, la UI
envía cero. La configuración ADD ocurre exclusivamente por asignación de producto, no al crear la
definición reutilizable.

## 32. POS-VAR-003 — separación de comentarios e ingredientes adicionales

> La separación conceptual continúa vigente; la sección 34 sustituye únicamente el alcance por
> sucursal y las relaciones obligatorias producto-adicional para escrituras nuevas.

POS-VAR-003 conserva íntegramente el esquema y la única head
`0026_ingredient_variations`: no crea migración, no reescribe tablas, IDs, endpoints, snapshots ni
opciones históricas. Los comentarios del pedido reutilizan POS-VAR-001: son
`preset_instruction`, con `price_delta_cents=0`, `inventory_effect=false`, cantidades cero y sólo
`kitchen_text` congelado en `selected_modifiers`, KDS e impresión. El texto de una etiqueta no
determina su efecto: “Sin …” es comentario si fue creado por el catálogo de comentarios.

Las `ingredient_variations` existentes se presentan como **Ingredientes adicionales** para ventas
nuevas. Preview, bulk apply y actualización individual sólo aceptan `allow_add=true`,
`allow_remove=false`, `add_quantity` Decimal exacto mayor que cero, `remove_quantity=0` y el cargo
explícito existente (`add_price_delta_cents` positivo sólo si se cobra). `allow_remove=true` falla
con `ingredient_extra_add_only`; no se usan float, booleanos ni valores no finitos. Materializan
únicamente opciones `add` con inventario, costo promedio del snapshot, reserva y consumo del motor
actual. La reactivación sólo revive `add_option_id` de asignaciones activas permitidas.

Las opciones `remove` materializadas por POS-VAR-002 se preservan archivadas o activas como datos
heredados, pero se excluyen del read model efectivo del POS y de la administración normal de
ingredientes adicionales; un `option_id` enviado manualmente en una venta nueva falla con
`ingredient_extra_add_only`. Esta defensa sólo identifica opciones vinculadas a
`ingredient_variation_products`, por lo que `remove` o `substitute` legítimos de otros módulos no
se alteran. Pedidos, snapshots, KDS e impresión históricos continúan leyéndose sin mutación.

`/admin/variations` y `/pos/administration/variations` se llaman **Comentarios del pedido** y sólo
administran preset instructions. `/admin/ingredient-extras` y
`/pos/administration/ingredient-extras` son **Ingredientes adicionales**; conservan
`catalog.manage` o `branch.admin.access` + `catalog.branch.manage`, respectivamente, y derivan la
sucursal canónica de sesión. El POS clasifica `preset_instruction` y extras `add` en bloques
visuales separados, sin exponer costo interno ni bloques vacíos. Los comandos y disponibilidad
conservan auditoría, idempotencia, permisos y alcance organizacional existentes.

## 33. DATA-003 — depuración y unificación del catálogo operativo

La revisión de las fuentes privadas de Constitución confirma 156 insumos con SKU numérico y 317
productos cuyo SKU queda numérico al retirar una comilla inicial de importación. Sus 23 categorías
de producto y nombres válidos están en mayúsculas. Los archivos privados no se incorporan al
repositorio ni se imprimen en logs.

La migración `0027_catalog_cleanup` aplica una política cerrada:

- SKU numérico significa exclusivamente `[0-9]+`; los ceros iniciales se conservan como texto.
- En productos se recortan espacios y todas las comillas iniciales `'`, `´`, `‘` o `’` antes de
  validar. En insumos no se corrige un SKU no numérico: se retira.
- Un nombre está en mayúsculas cuando coincide con su transformación Unicode a mayúsculas.
- Un producto se conserva sólo cuando su SKU normalizado es numérico y su nombre está en
  mayúsculas. Colisiones después de normalizar conservan primero el SKU ya canónico y retiran los
  duplicados.
- Categorías no mayúsculas se archivan. Si un producto conservado todavía las referencia, se
  reasigna a la categoría mayúscula equivalente; si no existe, la migración crea esa categoría
  canónica antes de archivar la anterior.
- `drinks` corresponde a las categorías `AGUAS`, `BEBIDAS`, `EXTRA JUGOS`, `EXTRA LICUADOS`,
  `JUGOS`, `LICUADOS`, `SMOOTHIES Y EXTRACTOS` o a nombres inequívocos de bebida.
- `packing` corresponde a `SERVICIOS A DOMICILIO` o a nombres inequívocos de empaque como bolsa,
  empaque, contenedor, cubierto o servilleta. Lo demás usa `kitchen`.
- Insumos conservados quedan activos y corporativos. Los de `PLASTICOS Y DESECHABLES` usan
  `item_type=packaging`; los demás conservan su tipo operativo.

Productos e insumos conservados quedan `catalog_scope=organization` y `source_branch_id=NULL`.
La migración elimina excepciones de `branch_product_availability` de productos conservados para que
todas las sucursales hereden disponibilidad central. El selector de sucursal permanece porque
existencias, almacén y disponibilidad futura siguen siendo locales; no filtra la identidad del
catálogo compartido. Productos sin precio vigente positivo permanecen visibles en administración,
pero POS no los ofrece para cobrar ni inventa un precio.

La eliminación solicitada es un retiro lógico reversible: `status=archived` y exclusión de los read
models normales. No se hace `DELETE` físico de productos, categorías o insumos porque pueden estar
referenciados por pedidos, recetas, movimientos, costos o snapshots históricos. Las tablas
`catalog_cleanup_runs` y `catalog_cleanup_records` conservan resumen y valores previos; el downgrade
restaura campos, categorías creadas y excepciones locales. La migración no modifica ni elimina
movimientos, existencias, costos, pedidos, pagos o snapshots.

Los registros de importación de productos que quedan normalizados pasan a `imported`, se limpian sus
motivos de estación pendiente y se recalcula el resumen del lote. Presentaciones y recetas
incompletas continúan en revisión. Un evento `catalog.cleanup.applied` registra sólo conteos e ID de
ejecución, sin datos privados. `GET /api/v1/catalog/cleanup-status` requiere `catalog.manage` y
expone el último resumen para verificación operativa.

Las importaciones y altas posteriores aplican la misma frontera: categorías y nombres de producto
en mayúsculas, SKU numérico normalizado, alcance corporativo y estación determinista. Los clientes
continúan aislados por sucursal.

## 34. OPS-WAVE-001 — comentarios, adicionales, pedidos y compras de sucursal

Esta ola se divide en cuatro incrementos lineales. Ningún incremento puede abrir una migración
paralela desde `0027_catalog_cleanup`; cada uno comienza sobre el `main` integrado del anterior.
Las pantallas conservan `PosLayout`, tipografía, verde operativo, tarjetas, tamaños táctiles e
iconografía existentes. Los códigos internos permanecen en inglés y las etiquetas visibles usan
español de México.

### 34.1 POS-CAT-002 — comentarios corporativos relacionados con productos

Los comentarios dejan de depender de sucursal y dejan de duplicarse como definición independiente
por producto. Para escrituras nuevas se crean:

- `order_comment_presets`: organización, texto, texto normalizado, orden, estado, creador,
  actualizador y timestamps;
- `order_comment_products`: comentario, producto, estado, actor y timestamps, con unicidad por
  pareja.

La normalización recorta espacios, colapsa espacios internos y compara sin distinguir mayúsculas ni
acentos sólo para detectar duplicados; el texto visible conserva la forma confirmada por el usuario.
Cada comentario admite hasta 120 caracteres. El alta masiva acepta como separadores coma o salto de
línea, descarta entradas vacías, limita cada comando a 100 valores y muestra un preview con creados,
existentes y duplicados antes de confirmar. Una coma literal dentro de un comentario no se admite en
esta versión.

La pantalla corporativa se divide en dos columnas. La izquierda agrupa las subcategorías reales de
`product_categories` bajo categorías operativas desplegables derivadas de la estación de sus
productos activos: `kitchen` se presenta como **Alimentos**, `drinks` como **Bebidas** y `packing`
o cualquier estación no reconocida como **Otros**. Cada subcategoría tiene una casilla y muestra
cuántos productos activos alcanzará; no se persiste una jerarquía paralela ni se modifica el
catálogo. La derecha contiene el textarea y la vista previa de comentarios y destinos. El lote
acepta coma, salto de línea o dos o más espacios como separadores, de modo que un solo espacio puede
seguir formando parte de comentarios como “Sin cebolla”.

La UI convierte las subcategorías seleccionadas en el conjunto deduplicado de productos activos y
muestra los conteos de subcategorías, productos y comentarios antes de confirmar. Cambiar texto o
selección invalida el preview. El contrato `GET /api/v1/catalog/products` incluye `category_id`
además de `category_name`; la UI relaciona productos y subcategorías por ese identificador estable
y considera únicamente productos con `status=active`. La carga del árbol es independiente de la
lectura de comentarios, de modo que un error en comentarios no se representa como catálogo vacío.
`POST /api/v1/catalog/order-comments/bulk/preview` sólo calcula el preview y
`POST /api/v1/catalog/order-comments/bulk` crea o reactiva comentarios y agrega relaciones sin
retirar relaciones no incluidas. `GET /api/v1/catalog/order-comments` lista el catálogo global y
`PUT /api/v1/catalog/order-comments/{id}/products` reemplaza el conjunto de productos sólo después
de mostrar el impacto. Crear, editar, archivar o relacionar exige `catalog.manage`; no existe
`branch_id` ni override local en ninguno de estos contratos. Supervisor y Cajero sólo leen y usan.
`POST /api/v1/catalog/order-comments/archive-all` archiva atómicamente todos los comentarios activos
de la organización, actualiza actor y timestamp, registra un único evento
`order_comment.all_archived` con el conteo afectado y responde de forma convergente con cero cuando
ya no quedan activos. No elimina presets, relaciones ni snapshots. La UI muestra sólo activos por
defecto, permite revelar archivados y exige confirmación explícita antes del archivo masivo; la
sección de comentarios no monta controles de disponibilidad local heredados.
`DELETE /api/v1/catalog/order-comments/{id}` elimina un preset actual y
`DELETE /api/v1/catalog/order-comments/all` elimina todos los presets actuales, además de opciones
`preset_instruction` heredadas que pertenezcan a los grupos dedicados `Variaciones y cambios` o
`Comentarios del pedido`. Ambos contratos exigen `catalog.manage` desde un rol de alcance
organizacional; un rol limitado a sucursal falla cerrado aunque posea el mismo permiso. Todas las
escrituras del catálogo —alta/reactivación, edición, reasignación, archivo y borrado— comparten un lock
transaccional PostgreSQL por organización. Cada writer materializa su respuesta confirmada antes de
liberar el lock con `commit`, evitando respuestas 404/500 posteriores a una escritura ya persistida.
Dentro de la misma transacción,
capturan en `order_comment.deleted` o `variation_note.legacy_deleted` el estado recuperable antes de
retirar primero overrides/relaciones y después opciones, presets y grupos vacíos. Un grupo heredado se
considera dedicado sólo si es opcional y todas sus opciones son `preset_instruction`; cualquier mezcla
con modificadores reales aborta el lote completo. Cada grupo retirado registra además
`variation_note.legacy_group_deleted` con su snapshot y opciones. El comando masivo registra
`order_comment.all_deleted` con conteos de presets, relaciones, opciones y grupos, y converge a cero al
repetirse. Los snapshots de
líneas de pedido son JSON sin FK al catálogo y no se modifican. La renovación de catálogo offline
reemplaza de forma acotada `order_comment_products` y `order_comment_presets` de la organización y
retira las opciones `preset_instruction` sólo de grupos heredados dedicados antes del upsert firmado,
para que las bajas centrales no sobrevivan como filas obsoletas en SQLite.
La UI permite eliminar cada comentario o vaciar el catálogo completo, separa visualmente la acción destructiva y redondea
botones, tarjetas, campos y checkboxes con foco visible y objetivos táctiles de al menos 40 px. Archivo,
borrado individual, borrado masivo, aplicación, edición, reasignación y cambio de estado comparten un
estado pendiente que impide lanzar dos mutaciones del catálogo desde la misma pantalla.
Las señales mínimas son los eventos de auditoría por elemento, el resumen masivo con conteos actuales,
heredados y relaciones, y la generación/hash del siguiente bundle firmado. Deben responder: ¿quién
eliminó qué configuración y con qué alcance?, ¿cuántas filas y relaciones se retiraron?, ¿la repetición
convergió a cero?, y ¿la renovación firmada eliminó las filas obsoletas de la sucursal?
El cliente liga el preview al texto exacto y al conjunto ordenado de destinos; cambiar cualquiera de
ellos invalida la confirmación hasta pedir un preview nuevo. Al seleccionar comentarios en POS, el
carrito conserva y muestra sus textos elegidos, mientras que el backend conserva el snapshot final.

#### 34.1.1 POS-COMMENTS-001 — alcance visible y editable por producto

La pantalla `/admin/variations` usa el catálogo corporativo vigente de `order_comment_presets` y
`order_comment_products`; no reutiliza la configuración heredada de `ingredient_variations`. El árbol
de alta conserva los niveles categoría operativa → subcategoría, y cada subcategoría puede desplegar
sus productos activos con nombre y SKU. `selectedProductIds` es la única fuente de verdad de los
destinos: la selección de una subcategoría agrega o retira todos sus productos, mientras que una
casilla individual permite excepciones. El estado de la subcategoría se deriva de sus hijos como
vacío, parcial o completo; nunca se persiste una relación con la categoría.

El filtro de productos admite nombre o SKU y no cambia silenciosamente la selección fuera de la
vista. El resumen y el preview muestran el conjunto exacto de productos elegidos. Cambiar una
subcategoría o un producto invalida el preview vigente. `POST /catalog/order-comments/bulk` mantiene
su semántica aditiva: crea o reactiva relaciones incluidas, pero no retira relaciones anteriores de
un comentario existente. La UI debe explicarlo y dirigir cualquier desvinculación al editor
individual para evitar bajas masivas accidentales.

Cada tarjeta del catálogo de comentarios puede desplegar `products` recibidos por
`GET /catalog/order-comments`, agrupados por subcategoría y ordenados por nombre. El editor parte del
conjunto vigente, muestra el impacto agregado/retirado y envía el conjunto deseado completo a
`PUT /catalog/order-comments/{id}/products`. El backend continúa siendo autoridad para exigir
`catalog.manage`, organización vigente, productos `active` y al menos un destino; responde con el
conjunto persistido, con `products` y `product_ids` coherentes, y registra
`order_comment.products_replaced`. Un error conserva el editor y la
selección para corrección; un éxito invalida y vuelve a consultar comentarios y productos.

Cada chip desplegado incorpora un botón de retiro rápido con `X`. En dispositivos con puntero el
botón aparece al pasar el cursor o recibir foco; en dispositivos sin hover permanece visible. La UI
calcula el conjunto restante desde los `product_id` persistidos y reutiliza el mismo
`PUT /catalog/order-comments/{id}/products`; no retira el chip de forma optimista. Mientras persiste,
el retiro queda deshabilitado. El éxito refresca el comentario y anuncia el producto retirado; el
error conserva el chip y se anuncia dentro de su tarjeta. Si sólo queda un producto, la `X` se muestra
deshabilitada porque el backend exige al menos un destino.

Los controles desplegables exponen `aria-expanded`; las subcategorías parciales comunican estado
mixto y cada casilla tiene nombre accesible con producto y SKU. Selección, expansión, búsqueda,
confirmación y cancelación deben operar por teclado. No se introduce esquema, migración, permiso,
override de sucursal ni dependencia nueva, y los snapshots históricos permanecen inmutables.

Cada línea de creación o enmienda de pedido envía `comment_preset_ids`. El backend verifica que el
comentario y su relación con el producto estén activos y congela en `selected_modifiers` un snapshot
con `kind=order_comment`, ID, texto y `effect_type=preset_instruction`. Precio, cantidades, artículos
y efecto de inventario son siempre cero o nulos. KDS, impresión e historial leen el snapshot.

La migración `0028_global_order_comments_extras` deduplica los presets existentes y crea relaciones
desde las opciones históricas `preset_instruction`. No elimina `modifier_groups`,
`modifier_options`, `branch_modifier_options`, pedidos ni snapshots previos. El downgrade elimina
únicamente los datos nuevos y restaura los campos ampliados de adicionales.

### 34.2 POS-CAT-003 — ingredientes adicionales universales

`ingredient_variations` continúa como identidad corporativa del adicional, pero recibe configuración
canónica: `portion_quantity` `NUMERIC(18,6)`, `sale_price_cents`, estación, orden y estado. El precio
puede ser cero, pero siempre es explícito; nunca se deriva del costo promedio. El insumo, unidad y
cantidad gobiernan reserva, consumo y costo teórico de la sucursal. `status=needs_review` es un
estado no publicable para conflictos o configuraciones incompletas heredadas.

Toda alta corporativa nueva exige los tres valores canónicos completos: porción Decimal positiva,
precio entero no negativo en centavos y estación `kitchen`, `drinks` o `packing`. El control POS
acepta de una a 99 porciones enteras por adicional y el backend impone el mismo límite. Los importes
del carrito se calculan y presentan desde centavos enteros, sin `float` ni redondeo implícito.

Las relaciones `ingredient_variation_products` se conservan para pedidos e historial antiguos, pero
no autorizan ni limitan ventas nuevas. Si las asignaciones antiguas de un adicional discrepan en
cantidad, precio o estación, la migración lo deja `needs_review`; no elige valores arbitrariamente ni
lo publica al POS. El administrador resuelve el conflicto y lo activa. La pantalla canónica sólo
configura el adicional universal; no crea, edita ni retira relaciones históricas por producto ni las
presenta como condición de disponibilidad. Desde `0028`, cualquier `add_option_id` o
`remove_option_id` enlazado a esas relaciones queda excluido del read model de ventas y una selección
manual falla tempranamente con `ingredient_extra_add_only`; esto no oculta modificadores `add`,
`remove` o `substitute` ordinarios que no estén enlazados. Los endpoints heredados de preview,
aplicación, actualización y archivo de asignaciones responden
`ingredient_variation_assignments_read_only` sin crear, modificar ni archivar datos; la consulta de
asignaciones históricas permanece disponible para auditoría.

El POS coloca **Ingredientes adicionales** junto a **Cliente**. El botón se deshabilita sin líneas en
el carrito. Al abrirlo:

1. si existe una sola línea, queda seleccionada como destino;
2. si hay varias, el cajero elige la línea de producto;
3. el cajero selecciona uno o más adicionales y número entero de porciones;
4. el carrito muestra cada adicional bajo la línea destino, su cargo y un control para retirarlo.

No existe relación previa producto-adicional. `GET /api/v1/catalog/ingredient-extras/available`
requiere `pos.operate`, deriva la sucursal autorizada sólo para validar el alcance y devuelve las
definiciones activas globales; no devuelve overrides ni filtra por producto. La línea de pedido envía
`ingredient_extras=[{extra_id, portions}]`; el backend valida el catálogo global, multiplica cantidad
y precio, construye el componente de consumo y congela ID, nombre, insumo, unidad, cantidad, precio,
costo vigente y estación. IDs de asignaciones históricas o acciones `remove` se rechazan con
`ingredient_extra_add_only`. La venta no confía en precios ni costos enviados por el navegador.

### 34.3 POS-ORD-002 — catálogo compacto, retiro de carrito y enmienda de pedidos no pagados

El POS presenta categorías y, debajo, una única cuadrícula de tarjetas de producto. Se elimina la
banda redundante que repetía los nombres de los mismos productos entre ambos niveles.

Antes de crear un pedido el botón menos sobre cantidad uno retira la línea y un botón con icono de
papelera permite retirarla directamente. Ambos tienen `aria-label`, foco visible y objetivo táctil
mínimo de 44 px. Esta operación es local y no genera auditoría porque aún no existe pedido.

`GET /api/v1/orders/{order_id}` devuelve líneas activas, snapshots, eventos, pagos, `version`,
`editable` y `edit_block_reason`. El detalle siempre requiere `orders.read` y alcance de sucursal.
Una enmienda requiere `orders.amend`, ausencia de pago confirmado, estado `ACCEPTED` y todas las
tareas productivas en `PENDING`. Producción iniciada, pedido cerrado o cancelado son sólo lectura.

`POST /api/v1/orders/{order_id}/amendments` recibe `Idempotency-Key`, `expected_version` y la imagen
completa deseada de líneas. El backend recalcula productos, comentarios, adicionales y totales. No
borra historia: `orders` recibe `version`; `order_lines` recibe estado, revisión,
`supersedes_line_id`, `updated_at` y `removed_at`; `order_amendments` conserva before/after,
solicitante y versión. Las líneas sustituidas se retiran lógicamente, las tareas pendientes se
cancelan y se crean nuevas, y la diferencia de reserva se registra con movimientos compensatorios.
El comando crea `ORDER_AMENDED` y auditoría. Un conflicto de versión responde
`order_version_conflict` sin cambios parciales.

La navegación y el encabezado usan **Pedidos**, no **Historial**. Todas las filas se pueden abrir.
En escritorio la vista usa un patrón maestro–detalle: la lista ocupa la columna principal, conserva
la fila seleccionada resaltada y `GET /orders/{id}` alimenta un panel lateral derecho con folio,
cliente, tipo, estado, líneas, total y acciones. No se usa un modal. Sin selección, el panel presenta
un estado vacío que explica cómo revisar un pedido; mientras carga, el estado permanece contenido en
esa columna sin desplazar la lista. Las no editables muestran detalle y motivo del bloqueo. Las
editables ofrecen **Editar pedido**, navegan al POS en modo edición con banner y folio, y usan el
endpoint de enmienda en lugar de crear otro pedido. Guardar no confirma un pago automáticamente. En
anchos reducidos ambas columnas se apilan conservando el detalle dentro del flujo de la página. La
navegación usa la ruta explícita `pos/orders/:editOrderId/edit`; el POS obtiene el identificador del
segmento de ruta y conserva temporalmente `edit_order_id` sólo para compatibilidad con enlaces
anteriores. La carga del pedido no espera al catálogo para reconocer y mostrar el modo edición. Para
reconstruir el carrito se prefiere el producto vigente del catálogo por `product_id`; cuando no está
visible, se usa el snapshot inmutable de `order_lines` (`product_id`, `product_name`,
`unit_price_cents`, `station`). Este fallback sólo alimenta la interfaz: la enmienda continúa
enviando IDs y el backend recalcula disponibilidad, precio, modificadores, consumo y total.

### 34.4 POS-PAY-003 — cobro diferido para llevar y domicilio

`orders.status` conserva el ciclo operativo. El cobro es un eje separado: la lectura de pedidos
devuelve `payment_status=CONFIRMED|PENDING`, `payment_method` confirmado y
`payment_method_intent`. La proyección visible es **Pendiente de pago** cuando `order_type` es
`takeout` o `delivery` y todavía no existe un pago `CONFIRMED`; esto no impide crear tareas de cocina
ni reservar inventario.

Al confirmar el checkout diferido, `POST /api/v1/orders` (y su homólogo offline en `offline_orders.py`)
exige `payment_method_intent` (`cash|debit_card|credit_card|transfer`) únicamente para `delivery`
no programado; para `takeout` (**Cobrar al entregar**), admite `None` u opcional validado sin nueva
migración Alembic, crea el pedido `ACCEPTED` y no inserta en `payments`.
Pedidos `dine-in` conservan el flujo inmediato de pedido seguido por pago. Desde **Pedidos**,
`POST /api/v1/orders/{id}/payments` registra el método realmente recibido, exige el total vigente,
crea el pago inmutable, eventos y auditoría sin cerrar ni entregar la orden.

### 34.5 POS-NAV-001 — navegación de caja y categorías agrupadas

El comportamiento por estación descrito en esta sección es el vigente. CAT-CLASS-001 (§49)
implementa su sustitución por clasificación comercial explícita, únicamente después de sus gates
de compatibilidad y activación. Legacy permanece como modo inicial.

El menú lateral del POS sólo expone **Punto de Venta**, **Clientes**, **Pedidos** y, cuando el
permiso lo habilita, **Administración**. Las rutas heredadas `/dashboard` e `/inventory` redirigen
sin mostrar superficies paralelas: la primera vuelve a `/pos` y la segunda abre
`/administration/inventory`. La tarjeta **Inventario** vive dentro del centro de Administración y
su ruta exige `branch.admin.access`.

La franja superior es una cuadrícula fija de cinco controles: **Todo**, **Alimentos**, **Bebidas**,
**Otros** y **Favoritos**. Un segundo panel adaptable muestra las categorías concretas del grupo
activo. La proyección `categoriesForCatalogMenuGroup` parte de
`categoriesWithAvailableProducts`, excluye categorías vacías y no repite la categoría sintética
**Todas**. La proyección de productos usa `station`: `kitchen` pertenece a **Alimentos**, `drinks`
a **Bebidas** y cualquier otra estación a **Otros**. **Todo** no filtra por estación.

**Favoritos** conserva IDs de productos concretos por usuario y sucursal en la clave local
`pos_product_favorites_v1:${user_id}:${branch_id}`. Es una preferencia de presentación, no
autoridad del catálogo: no crea categorías, no altera productos y omite IDs que ya no pertenecen a la
proyección. `productsForCatalogMenuGroup` filtra Favoritos sólo por `product.id`; la proyección de
categorías no modela Favoritos. Por ello FAVORITOS inicia directamente en productos y no renderiza el
panel de categorías. Cada tarjeta concreta expone un botón de estrella hermano del botón de selección
del producto —nunca anidado— con `aria-label` y `aria-pressed`; una variante/tamaño es un `product_id`
independiente. Quitar una estrella desde Favoritos oculta únicamente esa tarjeta y conserva carrito y
búsqueda. Cambiar de grupo limpia únicamente la personalización transitoria y conserva búsqueda y
carrito. Los controles usan iconos de la librería existente y foco visible; no requieren controles
**Siguiente** o **Regresar**.

### 34.6 POS-SEC-001 — ajuste de cortesía con autorización reforzada

El subtotal del carrito es una proyección visual, no un campo contable libre. Para el flujo previo a
crear el pedido, las cortesías se autorizan en `order_adjustment_authorizations`: conserva hash
canónico del carrito, subtotal Python, tipo/valor normalizados, delta en centavos, total resultante,
justificación, solicitante, Supervisor autorizador, expiración y eventual pedido consumidor. Sus
importes son inmutables; sólo cambia atómicamente de `AUTHORIZED` a `CONSUMED`. `orders.total_cents`
se crea con la proyección cobrable autorizada y nunca se modifica un pago confirmado.

Sólo se permiten reducciones entre cero y el subtotal calculado. Para aumentar el cobro se agrega un
producto o ingrediente adicional. La justificación es obligatoria y se recorta. Cambiar cualquier
línea invalida la autorización y exige una nueva; nunca se recalcula el dinero en el navegador.

El Cajero autenticado solicita la acción y un Supervisor elegible de la misma sucursal captura su
PIN/código. `POST /api/v1/orders/adjustments/authorize` verifica credenciales y alcance, calcula con
`Decimal` y persiste una autorización identificada, de un solo uso y expiración máxima de dos
minutos, limitada a actor solicitante, organización, sucursal y hash del carrito. La credencial no se
guarda ni se registra y se borra del estado del navegador al cerrar el diálogo.

`POST /api/v1/orders/quote` puede proyectar la autorización sin consumirla. `POST /api/v1/orders`
recalcula el mismo carrito, exige que subtotal y hash continúen idénticos y consume la autorización
mediante compare-and-swap dentro de la creación. Reutilizar, expirar, cambiar actor/sucursal/carrito
o variar precios falla de forma atómica. La auditoría conserva importes e IDs, nunca credenciales, y
el pago posterior debe coincidir con `orders.total_cents`.

El modal del POS muestra tipo, valor, justificación y credencial de Supervisor. Tras confirmar, el
carrito presenta por separado “Subtotal”, “Cortesía / Descuento” y “Total”; todos son DTO del backend.

### 34.7 PUR-OPS-001 — proveedores y compras desde la sucursal

La página de Proveedores dentro del POS continúa leyendo el catálogo corporativo, pero agrega
**Nuevo proveedor** para usuarios con `suppliers.create`. El alta exige código y nombre comercial;
RFC y contacto son opcionales. Se valida duplicidad por código o RFC en la organización, se crea el
registro central y se habilita para la sucursal canónica mediante `supplier_branch_terms`. El evento
`supplier.created_from_branch` registra actor y sucursal. Supervisor no puede editar proveedores
existentes ni condiciones de otra sucursal; Cajero sólo opera POS.

Para que un proveedor nuevo pueda comprarse, la misma página ofrece **Nueva presentación** con
insumo, unidad comercial, contenido aprovechable y precio. El permiso
`purchase_presentations.create` permite al Supervisor crear una presentación central auditada desde
su sucursal, pero no modificar precios históricos ajenos ni inventar conversiones.
Mientras ese permiso granular no exista como permiso persistido en la migración correspondiente,
la compatibilidad temporal para la alta usa `purchases.manage` con alcance de sucursal; la lectura
usa `purchases.read`. La edición y el precio histórico permanecen bajo `admin.manage`.

Compras deja de ser sólo lectura. Con `purchases.manage` el Supervisor crea un borrador con proveedor,
folio, documento, fecha, método de pago y una o más líneas. La etiqueta visible **Producto/Insumo**
selecciona realmente una presentación de compra para conservar conversiones exactas. Cada línea
captura cantidad de presentaciones, precio unitario, descuento e impuesto informativo. El backend
recalcula subtotal, total y cantidad base con `Decimal`; el navegador no es fuente de verdad.

Los métodos de este incremento son `cash`, `card` y `transfer`. Efectivo es el predeterminado y
establece `paid_from_cash=true`; confirmar exige turno abierto, `cash.movement.withdraw` e idempotencia y crea
un retiro `SUPPLY_PURCHASE` enlazado. Tarjeta y transferencia no escriben caja. `credit` permanece
bloqueado hasta implementar la cuenta por pagar de `PRD-FR-105`, evitando deuda sin sublibro.
Confirmar genera `PURCHASE_RECEIPT` y actualiza costo promedio; cancelar usa las compensaciones ya
definidas. La sucursal del payload nunca reemplaza la sucursal canónica de sesión.
El editor completo de §51 conserva además `other`; PUR-CASH-001 (§51.8) reconcilia su selector y
default con esta regla sin habilitar crédito.

### 34.8 Migraciones, permisos, observabilidad y orden de entrega

La cadena prevista es:

1. `0028_global_order_comments_extras` — comentarios globales y configuración canónica de extras;
2. `0029_order_amendments` — versiones, líneas retiradas y enmiendas;
3. `0030_supervisor_order_adjustments` — autorización reforzada, ajustes y permisos de pedidos;
4. `0031_branch_supplier_purchase_permissions` — permisos y procedencia de altas de proveedores.

Cada migración debe tener downgrade probado, conservar una sola head y no alterar pedidos, pagos,
movimientos o snapshots históricos. `0028` crea `order_comment_presets` y
`order_comment_products` sin `branch_id`, agrega los campos canónicos de
`ingredient_variations` y conserva intactos los grupos, opciones y asignaciones históricas. En la
consolidación, sólo una configuración ADD consistente se publica; cualquier discrepancia de
cantidad, precio, estación u orden queda `needs_review`, sin elegir un valor. Antes de cambiar ese
estado, `0028` guarda en su tabla propia `ingredient_variation_0028_status_backups` el estado
anterior de cada variación afectada. El downgrade restaura ese estado exactamente antes de retirar
el respaldo, tablas y columnas propias de `0028`, de modo que `0027 -> 0028 -> 0027 -> 0028`
repite la detección sin perder `active` ni `archived`. Nunca borra pedidos, pagos, movimientos,
snapshots, `modifier_groups`, `modifier_options`, `branch_modifier_options` ni
`ingredient_variation_products`. La migración registra un resumen de consolidación por cada
organización afectada, sin nombres de productos, textos de pedidos ni datos personales.

Los nuevos permisos son `orders.amend`,
`orders.adjust_total`, `suppliers.create` y `purchase_presentations.create`; Administrador recibe
todos, Supervisor recibe los cuatro con alcance operativo, Cajero recibe únicamente `orders.amend`.

Los comandos emiten logs estructurados y métricas por resultado para alta masiva de comentarios,
configuración de adicionales, enmiendas, ajustes, reautenticación, proveedores y compras. Logs y
auditoría nunca incluyen contraseñas, tokens completos, RFC, teléfonos ni payloads personales.

## 35. POS-CAT-004 — selección previa de opción por categoría

La administración presenta estas entidades con el lenguaje operativo **Grupos y subgrupos** sin
duplicar el modelo: `product_categories` es el grupo de productos y cada
`category_option_value` del único `category_option_group` de la categoría es un subgrupo visible.
La estación integrada conserva una lista maestra de grupos, el detalle del grupo, el catálogo
opcional de subgrupos y la cobertura de productos en una sola ruta. La ruta heredada
`/category-options` converge en `/categories`; no mantiene una segunda superficie de edición.

La captura primaria no expone la configuración técnica de `category_option_groups`. Para crear un
subgrupo el administrador aporta únicamente su nombre; la categoría seleccionada determina el grupo
padre. Python crea, cuando haga falta, el selector canónico con `code='subgroup'`,
`name='Subgrupos'`, modo único obligatorio y estado inactivo. También deriva el código estable del
valor a partir del nombre explícitamente capturado y asigna el siguiente orden disponible; al editar
un nombre conserva código, orden y estado existentes. La UI ofrece una sola transición visible:
mostrar u ocultar los subgrupos en POS. Código interno, nombre del nivel y estado técnico permanecen
persistidos y auditables, pero no son campos de captura cotidiana.

Productos nunca conserva un catálogo local de subgrupos. Al seleccionar un grupo consulta su
cobertura canónica y envía el ID estable del valor dentro del comando de configuración del producto
definido en SDD §48. Producto, precio vigente y asignación de subgrupo se validan y escriben en una
sola transacción; un fallo no conserva un alta o actualización parcial. El endpoint de asignación
individual permanece para la estación de cobertura y compatibilidad, pero la pantalla Productos no
lo encadena después de declarar guardado. Python sigue validando organización, relación
grupo-categoría-producto, estado del valor y auditoría.

`category_option_groups` pertenece a una organización y categoría, con `code` estable,
`name` visible, `selection_mode='single'`, `is_required=true`, orden y estado. La unicidad por
`organization_id + category_id` permite como máximo un grupo histórico por categoría; un grupo
archivado se reactiva o actualiza, no se reemplaza por una segunda configuración. El código sólo es
único dentro de esa categoría: dos categorías corporativas pueden usar `size`. Sus
`category_option_values` tienen código único dentro del grupo, orden y estado. La relación explícita
`product_option_value_assignments(product_id, group_id, option_value_id)` admite a lo sumo un valor
por producto y grupo. No contiene precio, receta, disponibilidad, inventario, texto de cocina ni
`price_delta_cents`.

Python es la autoridad de las invariantes: organización común de categoría, grupo y producto; el
producto debe pertenecer a la categoría del grupo; y el valor debe pertenecer al grupo. Toda
escritura corporativa exige `catalog.manage`, se ejecuta en una transacción, registra un
`audit_event` append-only y usa errores de dominio estables. Las lecturas corporativas requieren
solamente `catalog.manage` y no dependen de `pos.operate`; el enlace y la ruta también se protegen
en UI. Activar un grupo primero calcula la
cobertura de productos activos vendibles de su categoría y rechaza `category_option_group_incomplete`
sin mutación parcial si falta una asignación válida. Administración corporativa puede consultar la
cobertura y los incompletos, incluyendo cada producto relevante con su asignación actual o `null`;
Administración de sucursal no recibe estas rutas. No se puede asignar un valor inactivo/archivado.
Mientras un grupo esté activo no se puede inactivar/archivar un valor que deje un producto sin valor
activo; la validación se realiza antes de escribir y revierte la transacción ante duplicados,
relaciones cruzadas, códigos, estados, modos u órdenes inválidos.

El editor corporativo permite crear y editar explícitamente el nombre visible de cada valor. Los
cambios se guardan por una acción explícita y pueden cancelarse; no se escriben automáticamente al
perder foco. Código, orden y estado pueden seguir enviándose por API para compatibilidad, pero si se
omiten Python los genera o conserva conforme al caso. La cobertura separa un conteo y marca de los
incompletos, sin afirmar que toda la lista sea incompleta.

La estación deriva, desde `coverage.products[].assignment.value_id`, el conteo de productos activos
asignados a cada subgrupo. Un valor con conteo cero conserva su estado canónico, pero presenta la
advertencia de que no aparecerá en POS y una acción **Crear producto en {subgrupo}**. La acción
navega a `/products` con `create=1`, `category_id` y `subgroup_id`; Productos resuelve esos IDs
contra categorías y cobertura canónicas, abre un borrador nuevo y preselecciona ambos valores. Los
parámetros nunca crean ni asignan por sí mismos, no transportan nombre, precio o receta y se retiran
de la URL después de hidratar el borrador para evitar reabrirlo accidentalmente.

Los comandos destructivos conservan `catalog.manage`, alcance corporativo y el mismo bloqueo de
organización que las escrituras hermanas. Eliminar un valor individual falla con
`category_option_value_in_use` si existe cualquier asignación, incluso de un producto inactivo o
archivado. Eliminar la configuración completa falla con `category_option_group_delete_active`
mientras esté publicada; cuando está inactiva elimina en una sola transacción sus asignaciones,
valores y grupo técnico. Eliminar una categoría falla con `category_delete_has_products` si existe
cualquier producto relacionado; sólo una categoría vacía puede retirar su configuración técnica y
su referencia de prioridades administrativas antes de borrar la fila. Cada éxito registra un
`audit_event` append-only con identidad previa y conteos, sin nombres de productos ni datos de
pedidos. El evento es corporativo (`branch_id = null`) y conserva las filas administrativas previas
de categoría, selector, valores, asignaciones por ID y prioridades modificadas para permitir una
compensación explícita; no existe una restauración automática. No hay cascada implícita hacia
productos, recetas, precios, pedidos o inventario.

Operación debe poder responder: (1) cuántas eliminaciones terminaron o fueron bloqueadas y por qué;
(2) cuántos valores o asignaciones retiró cada limpieza completa; y (3) si ocurrió un fallo
inesperado después de iniciar la transacción. El evento `catalog_structure_delete` registra sólo
operación, resultado, razón estable y conteos acotados; `audit_event` conserva actor, entidad y
snapshot administrativo del éxito. Ninguna señal incluye productos, pedidos o datos personales.

La proyección pública se centraliza en Python. Un producto elegible conserva las reglas existentes:
activo, en alcance de sucursal, disponible y con `price_cents` entero positivo. Para una categoría
con grupo activo, sólo se publica un producto cuya asignación activa coincide con un valor activo del
grupo; no hay fallback a todos los productos. `GET /categories?branch_id=` devuelve
`selection_group: null` o un grupo con valores ya ordenados y sólo valores que tienen al menos un
producto elegible. `GET /catalog/products?branch_id=` añade `selection: null` o los IDs, códigos,
nombres y orden del grupo/valor. Ambos endpoints usan la misma proyección. Un fallo de proyección se
registra `category_option_projection_error` sin PII y se propaga como error recuperable, nunca como
catálogo sin filtro.

El POS mantiene estado local mínimo: categoría activa, opción seleccionada y búsqueda. Al entrar a
una categoría configurada sin opción muestra tarjetas del grupo; la selección no llama al flujo de
modificadores ni al carrito. Al cambiar categoría u opción se limpia únicamente el estado
transitorio de modificadores. Si una recarga invalida el valor seleccionado, lo limpia y vuelve a
pedirlo; la búsqueda se conserva y se aplica después. La carga falla con una tarjeta explícita y
**Reintentar**, que repite ambas proyecciones; un selector activo sin valores visibles muestra un
estado vacío recuperable. El contrato de pedido no cambia: sólo envía
`product_id` concreto y `operations.py` vuelve a resolver precio, snapshot, disponibilidad y total.

La migración lineal `0034_category_option_selection` crea exclusivamente las tres tablas e índices
nuevos y no infiere ni migra asignaciones por texto. Su downgrade retira únicamente esas tablas;
por tanto un ciclo upgrade/downgrade/upgrade conserva exactamente las tablas e historia previas en
PostgreSQL y SQLite. Rollback operativo: archivar el grupo para restaurar el flujo de categoría sin
selector, manteniendo la configuración y auditoría. Observabilidad mínima: `category_option_projection_incomplete`
y `category_option_projection_error` se registran estructuradamente sin PII; la infraestructura no
expone aún métricas dedicadas.

El schema `pos-catalog-projection-v1` es un contrato ejecutable: sus objetos de categoría y producto
verifican tipos, mínimos, `additionalProperties`, `selection_mode='single'`, `is_required=true` y
las variantes nulas y activas de `selection_group`/`selection`. Las pruebas negativas del validador
forman parte del contrato y no se sustituyen por una comparación superficial de llaves.

## 36. POS-ATT-001 — checador de personal por código

La migración lineal `0032_attendance_clock`, descendiente de `0031_delivery_assignments`, agrega
`employee_code` nullable de longitud seis a `users` y `drivers`, además del registro central
`employee_code_registry`. Los valores se recortan, convierten a mayúsculas y deben satisfacer
`^[A-Z0-9]{6}$`. El registro central reserva atómicamente cada código para un único
`subject_type + subject_id` y su restricción única por organización y código evita colisiones entre
ambos catálogos, incluso ante escrituras concurrentes por la API. Las columnas de catálogo tienen
restricción de longitud y una referencia compuesta al código reservado para la misma persona. Los
registros heredados quedan con `NULL`: no se inventan claves ni se altera su vigencia; todo registro
nuevo requiere código. El UUID sigue siendo la identidad técnica usada por relaciones y auditoría.

La migración correctiva `0033_restore_superadmin_role` repara de forma idempotente la asignación
del rol `Administrador corporativo` de la cuenta superadministradora canónica cuando una edición
propia fallida de una versión anterior la hubiera eliminado. No cambia contraseñas, códigos,
usuarios, roles ni permisos. La denegación de permisos revierte primero cualquier mutación pendiente
de la sesión y sólo después confirma su evento `authorization.denied`, para que la auditoría no
pueda convertir una respuesta 403 en una escritura parcial.
El `INSERT` correctivo tipa explícitamente sus parámetros como `VARCHAR(36)` para que PostgreSQL y
Psycopg no infieran tipos incompatibles al reutilizarlos en la inserción y en `NOT EXISTS`.

`attendance_checks` es append-only y conserva `organization_id`, `branch_id`, `subject_type`,
`subject_id`, snapshots de código y nombre, `local_date`, `daily_sequence` (1 entrada, 2 salida),
`checked_at` UTC y `created_by`. Una restricción única por organización, persona, fecha local y
secuencia impide duplicar la misma posición diaria. El downgrade se bloquea si existen checadas,
o códigos asignados, porque retirarlos destruiría historial o identidad operativa; sin esos datos,
quita tabla, índices y columnas.

`POST /api/v1/attendance/checks` exige actor autenticado con `pos.operate`, resuelve la sucursal con
`authorize_branch_scope` y nunca acepta hora, fecha, nombre ni tipo desde el navegador. El backend
normaliza y valida los seis caracteres, resuelve la reserva central hacia exactamente un Usuario o
Repartidor activo, obtiene `datetime.now(UTC)` y
calcula `local_date` con la zona IANA persistida en `branches.timezone`. Una clave ausente o ambigua,
una zona inválida o una tercera checada del mismo día falla sin insertar. El evento de auditoría
incluye ID de checada, tipo y secuencia, pero no copia la clave ni el nombre.

`GET /api/v1/attendance/checks` exige `branch.staff.read`. Acepta `employee_code`, `day` ISO,
`month` `YYYY-MM` y `branch_id`; día y mes son excluyentes. Un actor con alcance de sucursal queda
forzado a su sucursal, mientras un actor corporativo puede consultar todas o seleccionar una activa.
La respuesta se ordena por fecha y hora descendente e incluye `display_state=single|entry|exit`: la
proyección recalcula `single` cuando sólo existe la primera checada y la convierte en `entry` cuando
aparece la segunda.

El shell POS abre el checador como diálogo, actualiza el reloj cada segundo y contiene un único campo
`password` para la clave, botón de registro, estados de envío, error y confirmación. El enlace vive
entre Pedidos y Administración y está disponible para sesiones POS válidas. Administración agrega
la tarjeta y ruta `/administration/attendance`, protegidas por `branch.staff.read`, con filtros de
código, día/mes mutuamente excluyentes y sucursal autorizada. La interfaz asigna azul a `single`,
verde a `entry` y rojo a `exit`; los colores siempre se acompañan con texto, no son el único medio
de interpretación.

## 37. POS-UX-002 — jerarquía visual de tarjetas sin fotografía

La presentación de imagen de una tarjeta se determina exclusivamente en el frontend mediante el
helper puro `productCardPresentation(image_url)`: `null`, `undefined`, una cadena vacía o una cadena
que queda vacía después de `trim()` producen `fallback`; una cadena no vacía produce `image`. El
helper no interpreta datos de catálogo ni cambia disponibilidad, selección, precio o carrito.

Sólo `filteredProducts.map(product)` —la cuadrícula de productos concretos ya proyectados por el
backend— consume el helper. Esa tarjeta recibe modificadores explícitos con/sin imagen. En fallback
el visual mide 52 px y el icono existente de `lucide-react` mide 32 px; el nombre usa 14 px,
`line-height: 1.25`, peso 700 y ajuste de palabra para admitir tres líneas sin elipsis ni recorte.
El precio conserva `formatMxnCents` y sus reglas existentes. La tarjeta puede crecer verticalmente
para evitar solape en el grid de escritorio y su variante `minmax(132px, 1fr)` hasta 1120 px.

Una URL no vacía conserva `img`, `alt={product.name}`, contenedor visual de exactamente 72 px y
`object-fit: contain`; el contenedor es un ítem flex rígido (`height`, `min-height` y
`flex-basis` de 72 px), recorta su contenido y su `img` no puede exceder sus dimensiones. La
evidencia visual mide tanto el contenedor como el elemento `img`. No recibe la tipografía especial
del fallback. Las tarjetas del selector previo
`activeSelectionGroup.values` no invocan el helper ni los modificadores: conservan icono de 48 px y
la transición local que no agrega al carrito. No hay contrato API, backend, migración, asset ni
dependencia nueva.

## 38. POS-CASH-OPS-001 — caja, cuentas, corte y perfiles acumulativos

**Estado:** decisiones de producto aprobadas el 2026-08-10. PCO-001 implementa perfiles, permisos y
alcance; PCO-002 implementa conceptos de caja versionados y lectura efectiva; PCO-003 implementa el
ledger, compensaciones y efectivo esperado. PCO-004 queda autorizado el 2026-08-12 para cierre
operativo y monitor de ventas. Corte final, reapertura, reportes PCO-007 y offline siguen
definidos/no implementados. `SDD-ADR-015` sigue siendo la
regla de autorización; esta sección no compara nombres de rol en clientes ni API.

### 38.1 Perfiles, permisos y alcance

La semilla propuesta conserva roles especializados y agrega los perfiles acumulativos como conjuntos
de permisos. Todos los permisos se evalúan en Python con `require_permission` y
`authorize_branch_scope`; el cliente recibe sólo una proyección de capacidades. Dueño recibe de forma
explícita cada permiso persistido vigente de su organización, incluidos `admin.manage`,
`catalog.manage` y permisos especializados/corporativos, más `access.organization.all_branches`.
No existe wildcard que el cliente pueda afirmar y aun Dueño no cruza organizaciones. Los demás perfiles
usaban originalmente `assigned_branch` como único alcance. BRANCH-SCOPE-001 (§58) conserva una
asignación única para Cajero, Cajero jefe y Líder, y añade a Supervisor y Administrador movilidad explícita
entre sucursales autorizadas sin conceder permisos nuevos sobre cada módulo. La pertenencia de Dueño se
representa por concesión persistida de autoridad de organización, no por el texto `Dueño`; no se
asigna ningún usuario a ese perfil durante la migración. PCO-001 incorpora
`role_authority_grants(authority_kind=organization_all_permissions)` para que el backend conceda a
Dueño cada permiso persistido actual o futuro de su organización; `profile_transition_mappings`
reserva el mapeo individual reversible/auditable, sin conversión automática de Administrador
corporativo ni de usuarios legacy.

Un rol con `scope=branch` exige `user_roles.branch_id` explícito, activo y perteneciente a la misma
organización del usuario/rol; crear o reemplazar una asignación sin él responde
`branch_assignment_required` sin escritura. Si el usuario ya posee una fila en `user_roles` para el
mismo `role_id` con un `branch_id` distinto, la asignación (`assign_user_role` o `update_user`)
actualiza `user_roles.branch_id` sobre esa fila existente bajo el lock de gobernanza sin violar la
clave primaria `(user_id, role_id)`, incrementa `users.authorization_version` (salvo que la misma
operación ya lo haya incrementado) y registra `user_role.branch_updated` con `role_id`,
`previous_branch_id` y `branch_id`; si el `branch_id` coincide, la operación es idempotente y no
incrementa versión ni duplica auditoría. El formulario de alta de usuarios en Admin inicializa
`branch_id` vacío (`""`) y limpia la sucursal al seleccionar un rol `scope=organization`, sin
preseleccionar silenciosamente la primera sucursal del catálogo. En runtime, un dato legacy
`branch_id=NULL` nunca entra en `scoped_role_ids` y se audita como `no_scoped_role`. La excepción de
movilidad de §58 requiere simultáneamente asignación branch válida, `pos.branch.select` y el grant
persistido de workspace; no convierte el rol en corporativo. Un rol con
`organization_all_permissions` sólo puede ser asignado o revocado por un actor que ya posea esa misma
concesión persistida en la organización; `admin.manage`, un nombre de rol o payload no sustituyen esa
autoridad. La semilla deja cero Dueños, por lo que la asignación normal falla cerrada. El único camino
inicial es el comando interno de bootstrap aprobado y explícito, que no se invoca desde Alembic ni
contra datos reales dentro de PCO-001.

El rol con esa concesión tiene el invariante `scope=organization`. Un actor sin la misma concesión no
puede cambiar su alcance, borrarlo ni reemplazar sus permisos; devuelve respectivamente
`owner_authority_required` o, para el actor ya autorizado, `owner_role_scope_immutable`,
`owner_role_delete_forbidden` y `owner_role_permissions_immutable`, con auditoría de denegación. El
actor con la misma autoridad puede renombrarlo: la etiqueta sigue sin ser autoridad y el grant mantiene
los permisos persistidos actuales/futuros. `create_role` y el reemplazo de permisos no pueden crear
`role_authority_grants`; un rol organizacional con el permiso ordinario
`access.organization.all_branches` conserva sólo ese permiso explícito y no obtiene autoridad dinámica.

El bootstrap inicial se expone sólo como comando interno de mantenimiento `bootstrap_initial_owners`,
no como ruta HTTP. Recibe `organization_id` explícito, `operational_actor_user_id`, `provenance` y
los dos correos exactos configurados como input (`aniacuestas@gmail.com`, `mangoex@gmail.com`). Valida
primero organización activa, actor operacional preexistente de la misma organización, rol único con
grant y ambos usuarios existentes/activos. La inspección externa de sólo lectura confirmó que los dos
usuarios preservan Administrador corporativo legacy; el comando no lo remueve ni lo convierte.
Después inserta ambas asignaciones y eventos en una transacción.
No crea usuarios, contraseñas, organizaciones, roles ni grants. Cualquier conflicto de conjunto
(correo faltante/duplicado, otra organización, Dueño externo, parcialidad o rol ambiguo) responde un
error estable sin asignación parcial y deja auditoría de rechazo cuando ya existe alcance para auditar.
Antes de escribir esa auditoría, el comando revierte la transacción pendiente del llamador: la denegación
nunca confirma una escritura ajena. La misma regla protege una denegación de autoridad de transición y
mantiene el `organization_id` solicitado en el evento. Para actor existente pero inactivo o de otra
organización, `authorization.denied` conserva su ID como actor real; si el actor no existe, el evento
usa `actor_user_id=NULL` y sólo la razón estable `actor_not_authorized`, respetando la FK y sin
inventar identidad.
Un rerun con exactamente el mismo conjunto ya aplicado produce `already_bootstrapped` y sólo auditoría
de replay. La revisión Alembic nunca invoca ese comando.

`profile_transition_mappings` implementa el workflow de mantenimiento explícito con `PENDING ->
MAPPED -> REVERSED`: `organization_id`, `target_branch_id`, snapshot JSON de roles, procedencia y
keys de idempotencia de creación/aplicación/reversión. Un índice único parcial sobre
`pending|mapped` impide dos operaciones abiertas por usuario/perfil; múltiples `reversed` conservan
historia append-only. El dry-run devuelve únicamente IDs, scope y códigos/nombres de rol, nunca email,
nombre visible ni otra PII. Crear, aplicar y revertir requieren actor con la misma autoridad
organizacional y validan primero una organización existente/activa, incluso al cargar un mapping ya
existente. Organización ausente/inactiva revierte trabajo pendiente y devuelve
`profile_transition_organization_invalid` sin intentar auditoría ni insertar mapping. Aplicar valida
alcance, agrega sólo el perfil destino y conserva especialidades;
aplicar revalida que el rol legacy continúe asignado al usuario con el mismo `branch_id` capturado en
`role_snapshot`. Revertir elimina únicamente la fila
destino con el mismo `role_id` y `target_branch_id` que creó el mapping; ausencia o cambio de sucursal
es `profile_transition_target_assignment_conflict`, se audita y no cambia a `REVERSED`.
Reintentos, incluidos los que llegan después de una colisión de inserción, comparan `user_id`, roles,
sucursal y procedencia: sólo payload idéntico devuelve el estado/auditoría de replay; otro es
`profile_transition_idempotency_conflict`. Conflicto de key/payload o transición ilegal, incluido rol
legacy fuera de la organización, falla cerrado. Administrador corporativo legacy no se convierte automáticamente en Dueño: una
solicitud sólo existe por llamada explícita de mantenimiento y sigue las mismas validaciones.

Antes de sembrar, la revisión `0035` hace preflight fail-closed de los 19 permisos y seis perfiles
reservados: cualquier ID/código de permiso o ID/nombre organizacional de rol preexistente aborta la
revisión. El downgrade sólo borra por IDs reservados de esta revisión, nunca por código ambiguo, y se
bloquea si hay grants, asignaciones, mappings o concesiones externas.

La reparación forward-only posterior a `0047_canonical_roles_and_permissions` usa exclusivamente los
IDs reservados por `0035`, exige organización, nombre y alcance canónicos, y aborta si existen roles
homónimos en otra organización o falta cualquier permiso del perfil. Nunca busca autoridad con
`LOWER(name)`, nunca crea roles o permisos y nunca omite una precondición. Retira de los cinco perfiles
de sucursal sólo los grants excedentes frente a la matriz acumulativa aprobada; Dueño conserva su
concesión persistida y no recibe asignaciones automáticas. No hay downgrade automático porque no es
seguro reconstruir una escalación previa: rollback de aplicación y reconciliación de datos son
operaciones distintas.

| Capacidad / permiso estable | Cajero | Cajero jefe | Líder | Supervisor | Administrador | Dueño |
|---|---:|---:|---:|---:|---:|---:|
| `pos.operate`, `orders.create/read`, `payments.read/confirm` | sí | sí | sí | sí | sí | sí |
| `cash.concept.read`, `cash.movement.withdraw` | sí | sí | sí | sí | sí | sí |
| `cash.shift.read/open/close`, `cash.movement.deposit/read`, `cash.reconciliation.perform` | no | sí | sí | sí | sí | sí |
| `orders.amend`, `purchases.read/manage`, `inventory.waste` | no | sí | sí | sí | sí | sí |
| `cash.user_cut.read/create`, `orders.cancel` | no | no | sí | sí | sí | sí |
| `recipes.manage`, `inventory.read`, `reports.ingredient_sales.read`, `reports.waste.read` | no | no | no | sí | sí | sí |
| `reports.sales.read`, `reports.expenses.read` | no | no | no | no | sí | sí |
| `admin.manage`, `catalog.manage` y cada permiso corporativo/especializado persistido de organización | no | no | no | no | no | sí |
| `access.organization.all_branches` | no | no | no | no | no | sí |

`cash.movement.withdraw` sustituye gradualmente el nombre previo `cash.withdraw`; la migración debe
mantener una compatibilidad explícita y temporal, no permisos implícitos. Nuevos permisos atómicos:
`cash.movement.withdraw`, `cash.movement.deposit`, `cash.movement.read`, `cash.movement.compensate`,
`cash.concept.read`, `cash.concept.manage`,
`cash.reconciliation.perform`, `cash.user_cut.read`, `cash.user_cut.create`,
`cash.user_cut.reopen.request`, `cash.user_cut.reopen.authorize`, `orders.reopen.request`,
`orders.reopen.authorize`, `reports.sales.read`, `reports.expenses.read`,
`reports.ingredient_sales.read`, `reports.waste.read` y `access.organization.all_branches`.
`cash.concept.read` corresponde a cualquier perfil que pueda retirar/depositar; `cash.concept.manage`
y `cash.movement.compensate` corresponden a Dueño. `orders.reopen.request` corresponde a Cajero jefe
y superiores; `orders.reopen.authorize` corresponde sólo a Dueño. `cash.user_cut.reopen.request` y
`cash.user_cut.reopen.authorize` corresponden sólo a Dueño. PCO-001 los siembra como permisos sin
implementar las rutas de los incrementos posteriores. Ningún
permiso compuesto como `cash.manage` sustituye estas facultades.

### 38.2 Modelo, invariantes y cálculos autoritativos

Entidades propuestas: `cash_movement_concepts` (código, tipo permitido, versión, vigencia,
evidencia/referencia requerida), `cash_movements` (turno, caja, sucursal, tipo `DEPOSIT|WITHDRAWAL`,
concept snapshot, importe en centavos, referencia/evidencia, actor, idempotency key y compensación),
`cash_shift_closures`, `user_cash_cuts`, `user_cash_cut_operations`, `order_reopen_requests` y
proyecciones de `sales_monitor`/`ingredient_sales` de sólo lectura.

#### 38.2.1 PCO-002 — catálogo de conceptos sin activar el ledger

El catálogo separa identidad e historia. `cash_movement_concepts` conserva `id`, organización,
`code` inmutable, estado `active|archived`, actor y marcas UTC. `cash_movement_concept_versions`
conserva una fila append-only por publicación: `id`, `concept_id`, entero `version`, nombre visible,
`allowed_movement_type=deposit|withdrawal|both`, `valid_from`, requisitos de referencia/evidencia,
actor y marca UTC. La pareja `(concept_id, version)` es única. Archivar sólo cambia el estado y la
marca de la identidad; nunca elimina versiones ni reutiliza el código.

`cash_concept_commands` gobierna las mutaciones con unicidad `(organization_id, idempotency_key)`,
tipo de comando, hash SHA-256 del payload canónico, resultado estable, actor y marcas UTC. Un replay
idéntico devuelve el resultado persistido; la misma clave con comando, objetivo o payload diferente
falla `idempotency_conflict`. El hash y la respuesta se calculan/persisten en Python; la UI no decide
versión, vigencia efectiva ni estado.

La lectura efectiva recibe `movement_type`, fecha UTC y alcance de sucursal autorizado. Excluye
identidades archivadas, versiones futuras y tipos incompatibles; entre versiones elegibles devuelve
sólo la de mayor número. La lista administrativa conserva toda la historia. PCO-002 no modifica la
tabla legacy `cash_movements`, no crea movimientos, no calcula esperado y no implementa outbox;
esas escrituras comienzan únicamente en PCO-003.

El control administrativo `datetime-local` presenta y precarga componentes de la zona local del
navegador. No puede derivar su valor visible con `Date.toISOString().slice(...)`, porque esa cadena UTC
se reinterpretaría como hora local. Al construir el comando, el frontend convierte una sola vez el
valor local capturado a ISO UTC; el backend conserva la autoridad sobre la efectividad contra `now UTC`.

#### 38.2.2 PCO-003 — ledger manual, compras y efectivo esperado

PCO-003 extiende `cash_movements` de forma compatible; no crea un ledger paralelo ni reescribe filas
legacy. Agrega campos nullable para `concept_id`, `concept_version_id`, `concept_snapshot`,
`reference`, `evidence_refs` y `compensates_movement_id`. Los comandos manuales nuevos exigen todos
los campos de concepto/referencia/evidencia; las compras del sistema preservan `source_type=PURCHASE`
y `source_id` sin fingir un concepto de usuario. La cancelación de una compra crea `deposit` exacto
enlazado al retiro; filas históricas `cash_reversal` siguen proyectándose como entrada.

`cash_movement_commands` conserva organización, actor, command type `create|compensate`, objetivo,
Idempotency-Key, hash SHA-256 canónico, estado y resultado JSON estable. La unicidad es por
organización. El hash incluye actor, sucursal, caja, tipo, concepto, centavos, referencia, evidencias
y objetivo de compensación. Replay idéntico devuelve el resultado persistido aunque después existan
otros movimientos; cualquier diferencia falla `idempotency_conflict`. La columna legacy
`cash_movements.idempotency_key` recibe una clave técnica determinista derivada, nunca el texto
secreto ni la autoridad del comando.

El cliente envía `branch_id` y `register_id`; Python autoriza el alcance y resuelve el único turno
`OPEN`. La migración hace preflight y aborta si ya existen dos turnos OPEN para la misma pareja; crea
un índice único parcial por sucursal/caja y runtime devuelve `cash_shift_ambiguous` si una base dañada
vuelve a violar el invariante, nunca selecciona `.first()` silenciosamente. La confirmación de una
compra cash recibe `register_id` explícito y no cae por defecto a `CAJA-01`. No acepta
`organization_id`, `actor_user_id`, `cash_shift_id`, snapshot, signo,
`expected_cash_cents` ni diferencia desde el navegador. Un movimiento manual usa el concepto efectivo
de mayor versión con `valid_from <= now UTC`, tipo compatible e identidad activa. Copia un snapshot
inmutable con identidad, código, versión, nombre, tipo, requisitos y vigencia.

La compensación sólo requiere `cash.movement.compensate`, usa mismo turno/sucursal e importe exacto,
crea el tipo opuesto, copia la procedencia conceptual del original y exige motivo y evidencia. Se
rechaza compensar una compensación, una fila ajena, una fila no confirmada, un original ya compensado
o un turno no abierto. `reversal_of_id` legacy y `compensates_movement_id` nuevo describen la misma
relación económica: si existe cualquier reversa/compensación hacia el original, otra se rechaza. Un
índice único parcial sobre `compensates_movement_id`, más preflight/consulta de `reversal_of_id`,
impide doble compensación concurrente. Nuevas cancelaciones de compra escriben `deposit` y ambos
campos apuntan al retiro para compatibilidad; filas históricas `cash_reversal` no se reescriben.

La lista canónica proyecta para cada fila un `compensation_state` derivado en backend
(`eligible|compensated|compensation|ineligible`) y `compensated_by_movement_id` nullable. `eligible`
exige original confirmado `deposit|withdrawal`, turno todavía `OPEN` y ausencia de reversa o
compensación entrante/saliente; nunca se confía en una deducción parcial de la página actual. La
proyección no concede autoridad: el POST vuelve a autorizar y revalidar bajo el guard del turno.

El POS muestra `Compensar` sólo cuando la sesión contiene `cash.movement.compensate` y la proyección
es `eligible`. El formulario inline/modal solicita exclusivamente motivo y una o más referencias de
evidencia; importe, signo, concepto, sucursal, turno y vínculo se derivan en Python. Cada intención
conserva su Idempotency-Key hasta respuesta confirmada o conflicto explícito. Cancelar o abrir otra
fila descarta por completo la intención anterior (vínculo, motivo, evidencia y clave); durante un
envío no se permite abandonar ni sustituir la intención. Tras crear o compensar,
el cliente vuelve a consultar el ledger y muestra el `current_summary` recibido; no deja una fila
confirmada ausente hasta recarga manual. Fallo de red mantiene la intención reintentable y no declara
éxito. Filas `compensated|compensation|ineligible` muestran estado y vínculo, pero no acción.

`evidence_refs` es un arreglo JSON no vacío de máximo 10 strings opacos; cada referencia se recorta,
debe tener 1..600 caracteres y no se interpreta como archivo ni URL confiable. El contrato rechaza
propiedades adicionales. Referencia, evidencias, Idempotency-Key y hashes nunca se copian a logs ni al
payload de auditoría; auditoría conserva IDs, tipo, centavos, resultado y procedencia mínima.

Como `cash_movements.reason_code` legacy admite 48 caracteres y el código de concepto 64, PCO-003 no
lo copia ciegamente: usa `MANUAL_DEPOSIT`, `MANUAL_WITHDRAWAL` o un código sistémico corto y conserva
el código completo del concepto sólo en el snapshot. Movimiento manual, compra cash, compensación y
el cierre vigente comparten un guard de serialización sobre el turno. Sin adelantar los estados de
PCO-004, un movimiento que gana el guard queda incluido antes del resumen; un cierre que lo gana
primero deja el turno no OPEN y el movimiento falla sin escritura. La implementación debe normalizar
la carrera en errores de negocio, no en excepción SQL.

`calculate_expected_cash` es una función Python autoritativa: fondo inicial + pagos confirmados cuyo
método es `cash` + `deposit` - `withdrawal`; interpreta `cash_reversal` legacy como depósito. No suma
compras ni cancelaciones por otra consulta: participan sólo mediante su `cash_movement`. Todo importe
es entero de centavos y la respuesta expone componentes reconciliables.

La suma se itera en Python sobre filas confirmadas; un tipo desconocido falla cerrado. Estados legacy
distintos de `confirmed`, incluido `completed`, no participan y se reportan como excluidos sin
normalización silenciosa. Un replay conserva `summary_at_commit` como evidencia histórica y puede
incluir además `current_summary` recalculado; nunca etiqueta el snapshot persistido como total actual.
La cancelación de compra conserva permiso `purchases.manage` y crea su compensación interna en la misma
transacción; no exige `cash.movement.compensate`, que pertenece exclusivamente al endpoint manual de
Dueño. `source_type` legacy en minúsculas se preserva en almacenamiento y se proyecta a un enum
canónico en la API; no se reescribe historia sólo para cambiar mayúsculas.

La revisión `0037_cash_movement_ledger` desciende linealmente de `0036_cash_concepts`, añade columnas,
tabla e índices sin sembrar conceptos ni alterar filas legacy. El downgrade se bloquea si existe un
comando PCO-003 o cualquier fila usa los campos nuevos; sólo una base sin historia PCO-003 puede volver
a `0036`. Debe pasar `0036 -> 0037 -> 0036 -> 0037` en SQLite y PostgreSQL aislado, conservando una
huella determinista de filas legacy. PCO-003 no agrega outbox/inbox: ante falta de red el POS muestra
fallo no confirmado y PCO-008 resolverá `pending_sync`.

#### 38.2.3 PCO-004 — cierre operativo y monitor de ventas trazable

PCO-004 no reutiliza `cash_shift_cuts` para nuevas escrituras y no crea `user_cash_cuts`. Agrega
`cash_shift_closures` como artefacto append-only uno-a-uno con turno: identidad organizacional,
sucursal, caja, turno, actor, fecha UTC y `summary_snapshot` canónico. El snapshot contiene al menos
ventas y pagos confirmados, pagos cash, fondo, depósitos, retiros, movimientos excluidos, efectivo
esperado y conteos de operaciones. `cash_shift_commands` conserva comandos `open|close`, actor,
objetivo, `Idempotency-Key`, hash SHA-256 del payload canónico, resultado estable y estado
`completed`, con unicidad por organización. Replay idéntico devuelve el mismo turno/cierre; cambio de
actor, sucursal, caja, importe inicial u objetivo bajo la misma clave falla `idempotency_conflict`.

El cierre canónico recibe el ID del turno en la ruta y un objeto JSON vacío; sucursal, caja, actor,
estado, resumen, esperado y fecha se resuelven en Python. Rechaza propiedades adicionales, en
particular `counted_cash_cents`, `expected_cash_cents`, `difference_cents`, actor, organización,
sucursal, caja o estado. Bajo el guard compartido cambia internamente `OPEN -> CLOSING`, calcula e
inserta el cierre y confirma `OPERATIVELY_CLOSED` en una sola transacción. Un fallo recuperable
revierte cierre, auditoría y estado a `OPEN`. El evento `cash_shift.operationally_closed` registra
IDs, actor y componentes seguros; no contiene clave idempotente ni payload completo. El endpoint
legacy `POST /cash-shifts/close` permanece sólo como alias de transición con payload exacto
`branch_id, register_id`; usa la misma semántica e idempotencia y rechaza cualquier contado o campo
extra con `cash_shift_counted_cash_forbidden`. Nunca ignora el contado ni escribe un corte legacy.

Pago, movimiento manual, compra cash y cierre usan el mismo guard. `POST /orders/{id}/payments`
recibe `register_id`, autoriza la sucursal del pedido y resuelve el turno `OPEN` de esa caja en el
momento de confirmar. `payments.cash_shift_id` representa el turno que cobró; `orders.cash_shift_id`
continúa representando el turno que capturó. El resumen y monitor atribuyen venta al pago confirmado,
no al turno de captura. Si el pago gana el guard se incluye antes del cierre; si el cierre gana, el
pago devuelve `cash_shift_not_open` sin pago, eventos, snapshot ni cierre de pedido. Esta regla aplica
también al cobro inmediato y corrige la carrera de cobro diferido sin reescribir pagos históricos.

`order_lines` congela `family_id_snapshot`, `family_name_snapshot` y
`family_snapshot_source=captured|legacy_catalog_backfill` al crear o enmendar. La revisión
`0038_cash_shift_closures_sales_monitor` hace preflight y completa líneas legacy mediante la FK
producto-categoría vigente durante la migración; una relación ausente o incoherente aborta. El origen
`legacy_catalog_backfill` queda visible porque es determinista, pero no afirma que el catálogo actual
sea idéntico al de la venta histórica.

Cada pago confirmado obtiene en la misma transacción un `sales_operation_snapshot` append-only y sus
`sales_operation_line_snapshots`. La cabecera conserva pago, pedido, turno de cobro, caja, folio,
servicio, moneda, fecha, totales y calidad. Cada línea conserva producto/familia, cantidad e importes
`gross_cents`, `discount_cents`, `courtesy_cents`, `tax_cents`, `net_cents`. PCO-004 registra cero
sólo cuando el dominio de la operación conoce explícitamente que no hubo descuento, cortesía o
impuesto registrado; un dato histórico sin fuente queda `NULL` con
`quality_status=legacy_backfill|incomplete`. Nunca calcula IVA por tasa supuesta ni interpreta la
diferencia pago-líneas como cortesía. Las rutas futuras de ajustes/impuestos deben alimentar estos
campos antes de activar su mutación.

`ReportingProjectionService` filtra el intervalo semiabierto `[from_utc,to_utc)` y exige
`from_utc < to_utc`. Acepta sucursal, caja, turno de cobro, familia snapshot y servicio
`dine-in|takeout|delivery`. Python itera centavos enteros y IDs distintos: suma líneas coincidentes,
cuenta cada pedido una vez aunque contenga varias familias y devuelve, por indicador, `known_cents`
y `unknown_operation_count`. Los desgloses por familia y servicio reconcilian contra el filtro
aplicado; el drill-down usa exactamente los mismos filtros y un cursor estable
`confirmed_at,payment_id`, no expone PII y devuelve folio existente sólo como referencia de la
operación. La UI no usa `reduce`, `parseFloat` ni fórmulas financieras: sólo convierte filtros
locales una vez a UTC y presenta la proyección autoritativa.

La UI exige una sucursal autorizada concreta con zona IANA válida antes de construir límites locales;
no ofrece “todas las autorizadas” como una zona ambigua. El API exige datetimes con zona y los
normaliza a UTC. La lista de turnos usa `limit` inclusivo de `1..100` y cursor
`opened_at_utc|cash_shift_id`, ordenado descendentemente por esa tupla; el drill-down usa
`confirmed_at_utc|payment_id`, con timestamp con zona y UUID válidos. Ambos rechazan cursores o
límites inválidos sin devolver una página parcial. El preflight de `0038` también rechaza pago/pedido
con moneda ausente, no ISO-3 o distinta tras normalizar mayúsculas: la migración no puede crear un
snapshot de ventas con una moneda inventada. Apertura, cierre, conflictos del guard y consultas del
monitor emiten logs estructurados con `metric`, `result`, `branch_id` y, para rechazos, `error_code`,
sin clave de idempotencia, filtros, payloads ni PII.

El preflight de servicio acepta para pagos **confirmados** históricos sólo `dine-in`, `takeout`,
`delivery` y el alias legado exacto `takeaway`. Durante el backfill, una expresión determinista
proyecta únicamente `takeaway -> takeout` en `sales_operation_snapshots.service_type_snapshot`; no
actualiza `orders.order_type`, no habilita `takeaway` en comandos nuevos y conserva el constraint del
snapshot en los tres valores canónicos. Cualquier otra variante, mayúscula, espacio o tipo desconocido
falla antes de crear snapshots o cambiar las filas legacy.

El monitor canónico vive en POS `/sales-monitor`, visible y guardado sólo con
`reports.sales.read`; Administrador y Dueño pueden elegir cualquiera de sus sucursales autorizadas
conforme a §58, siempre revalidada por backend. Settings muestra estados
`loading|open|closed|submitting|error`, cierra por ID, conserva la clave ante fallo incierto y muestra
el resumen congelado y la leyenda “el corte final queda pendiente”. Un error de consulta falla
cerrado. La UI es española, navegable por teclado y contenida a 1440x900 y 1000x800. No se agregan
estación, impresión, Excel/descarga ni formato especial de nota de consumo.

La revisión `0038` desciende sólo de `0037`, crea tablas/índices y columnas compatibles, y no cambia
permisos. Debe pasar `0037 -> 0038 -> 0037 -> 0038` en SQLite y PostgreSQL aislado conservando una
huella de turnos, pagos, pedidos y líneas legacy. El downgrade elimina sólo snapshots generados por
backfill; se bloquea si existe cierre/comando PCO-004, snapshot capturado o línea con origen
`captured`. Rollback de aplicación desactiva rutas nuevas conservando historia `0038`; jamás vuelve a
habilitar el cierre legacy con contado cero.

- Un movimiento confirmado requiere turno `OPEN`, sucursal/caja canónicas, importe positivo y
  concepto efectivo vigente compatible. Es inmutable. Su corrección crea **otro** movimiento con
  `amount_cents` positivo, tipo opuesto y `compensates_movement_id`; por ejemplo, compensar un retiro
  de 3000 crea depósito de 3000. Original y compensación participan una vez con su signo natural.
  Una clave idempotente reutilizada con otro payload devuelve `idempotency_conflict`.
- El efectivo esperado se calcula exclusivamente en Python como `opening_float + SUM(signed_amount)`:
  `CASH_PAYMENT` y `DEPOSIT` tienen signo positivo; `WITHDRAWAL` tiene signo negativo. Una compra
  cash confirmada debe crear exactamente un `WITHDRAWAL` con `source_type=PURCHASE` y su documento
  como `source_id`; **no existe** el término separado `cash_purchase_withdrawals`. Compensaciones
  ya están incluidas por ser movimientos del signo opuesto. Para ejemplo: fondo 10,000 + pago cash
  5,000 + depósito 1,000 - retiro manual 2,000 - compra cash 3,000 = esperado 11,000 centavos.
  El importe contado y la diferencia son enteros de centavos; nunca `float` ni total del navegador.
- `CashShift` conserva `OPEN -> CLOSING -> OPERATIVELY_CLOSED`. El comando transaccional deja el
  cierre y resumen juntos o revierte a `OPEN` ante fallo recuperable; no persiste un resumen parcial.
  El cierre operativo no crea corte final. `UserCashCut` es `DRAFT -> COUNTED -> FINALIZED`; si
  una reapertura autorizada, sólo permite `FINALIZED -> REOPEN_REQUESTED ->
  REOPEN_APPROVED|REOPEN_REJECTED` y únicamente `REOPEN_APPROVED -> COMPENSATED`. Mientras el gate
  no estén implementadas, esas transiciones y rutas quedan fail-closed. Una operación que llegó a estar
  asociada a un corte `FINALIZED` conserva esa asociación immutable de por vida: una reapertura o
  compensación crea artefactos referenciados, pero nunca la libera ni permite asociarla a otro corte.
  La unicidad histórica sobre asociación de operación (más lock) impide solapamiento parcial aunque
  varíen inicio/fin. Las fechas se almacenan UTC; zona/día operativo y tolerancia siguen en
  la zona de sucursal; el día operativo es inicialmente 00:00–23:59 local y la tolerancia cero.
- `OrderReopenRequest` permite exactamente `REQUESTED -> APPROVED|REJECTED|EXPIRED` y sólo
  `APPROVED -> APPLIED`; `REJECTED`, `EXPIRED` y `APPLIED` son terminales. Solicitud corresponde a
  Cajero jefe o superior y autorización a Dueño. `PCO-005A` implementa consulta, creación,
  aprobación y rechazo sin mutar la historia; reserva `EXPIRED` sin TTL automático y mantiene
  `APPROVED -> APPLIED` fail-closed con `order_reopen_policy_pending`. `PCO-005B` sustituye ese gate
  sólo mediante `OrderCorrection`, conforme a `SDD-ADR-027`; edición directa de pagado, cerrado o
  producción iniciada continúa rechazada.

#### 38.2.5 PCO-005A — cuentas y workflow request-only

`GET /orders/accounts` recibe intervalo UTC consciente y semiabierto, sucursal, turno, caja, tipo de
servicio, búsqueda folio/cliente, límite `1..100` y cursor opaco. Python valida y liga el cursor al
hash de filtros y ordena por `(created_at, id, origen)` descendente. Pedidos operativos y solicitudes
web pendientes comparten límite y cursor; fecha, servicio y búsqueda se aplican antes de paginar.
Una solicitud pendiente no coincide con filtro de turno/caja ni se duplica si ya fue aceptada.
El origen desambigua identidades coincidentes; un cursor anterior sin origen corresponde a pedido.
El botón Ver pedidos navega con identificador y sucursal confirmados sin recargar la sesión; el
historial conserva el transporte local/central y rechaza un enlace de otra sucursal antes de consultar.
Para pagos confirmados proyecta operación
y líneas desde los snapshots de venta; no consulta catálogo vigente ni completa faltantes. El DTO
expone elegibilidad y estado de solicitud activa, pero nunca claves de idempotencia o evidencia.

La revisión `0039_order_reopen_requests` agrega `order_reopen_requests` y
`order_reopen_commands`. La solicitud conserva organización, sucursal, pedido, versión/estado,
`before_snapshot`, motivo, referencias opacas de evidencia, solicitante, decisión y timestamps UTC.
Un índice parcial admite una sola solicitud `REQUESTED|APPROVED` por pedido. El command log conserva
tipo `request|approve|reject|apply`, hash SHA-256 canónico, respuesta estable y unicidad
`(organization_id, idempotency_key)`. Replay idéntico devuelve el mismo resultado; key/payload o
objetivo distinto falla `idempotency_conflict`.

Una solicitud sólo es necesaria cuando existe pago confirmado, estado `CLOSED` o producción fuera
de `PENDING`. Un pedido editable responde `order_reopen_not_required`; estados cancelado, rechazado,
fallido o devuelto responden `order_reopen_not_eligible`. Crear, aprobar o rechazar nunca modifica
`orders`, líneas, pagos, movimientos de inventario, tareas, cierres, cortes o snapshots. Aprobar o
rechazar compara la versión vigente con la capturada; divergencia devuelve `order_version_conflict`
y conserva `REQUESTED`. El downgrade de `0039` se bloquea cuando exista solicitud o comando; sólo
una base sin historia PCO-005A puede regresar a `0038`.

#### 38.2.6 PCO-005B — aplicación mediante corrección compensatoria

`OrderCorrection` es el agregado append-only que materializa una solicitud aprobada sin cambiar el
pedido, pago, snapshot de venta, turno, cierre o corte originales. Conserva organización, sucursal,
pedido y solicitud, versión capturada, folio de corrección, `before_snapshot`, `after_snapshot`,
moneda, total corregido, delta financiero, actor y timestamps UTC. Una solicitud admite exactamente
una corrección y sólo se marca `APPLIED` dentro de la transacción que escribe todos sus resultados.

`OrderCorrectionLine` conserva la imagen deseada y el enlace nullable a la línea original. La parte
retenida de una línea usa producto, precio, familia y consumo del snapshot original; una adición usa
producto, precio y receta vigentes como operación nueva, con snapshot nuevo. El backend nunca
consulta catálogo vigente para reconstruir la porción histórica. La proyección de cuenta devuelve
por separado original y corrección; no cambia el folio ni el total histórico original.

`OrderPaymentAdjustment` enlaza el único pago confirmado original y registra `CHARGE|REFUND`, importe
positivo, método, moneda, estado, turno actual cuando aplica y evidencia opaca. Python calcula
`corrected_total_cents - original_paid_cents`. Delta positivo crea `CHARGE`; negativo crea `REFUND`
por el valor absoluto; cero no crea ajuste y queda conciliado en la corrección. Cash exige un turno
`OPEN` actual y crea exactamente un movimiento enlazado del signo correspondiente; tarjeta débito,
crédito o transferencia exigen confirmación manual y evidencia mientras no exista adaptador. La
corrección pertenece al periodo actual; nunca mueve el pago original ni libera su asociación a corte.

`OrderProductionAdjustment` registra por línea/tarea y cantidad
`RELEASE|WASTE|RECOVERY|ADDITION`. Reducir una tarea `PENDING` cancela la tarea mediante transición y
libera sólo su reserva; cualquier tarea `IN_PROGRESS` afectada responde `production_in_progress` sin
escritura; reducir una tarea `COMPLETED` exige `waste|recovery`. `WASTE` conserva el consumo y agrega
clasificación/evidencia; `RECOVERY` agrega el movimiento positivo enlazado. Toda adición crea reserva,
snapshot de consumo y tarea `PENDING` nuevos.

`POST /orders/reopen-requests/{id}/apply` exige Dueño, `Idempotency-Key`, versión esperada, imagen de
líneas, disposiciones productivas, `register_id` y método/evidencia de liquidación cuando el delta no
es cero. `register_id` es una selección de caja, no autoridad sobre el turno: es obligatorio sólo
para delta cash y el backend deriva el único turno `OPEN` de esa sucursal/caja. El navegador no envía
actor, organización, totales, moneda, `cash_shift_id` ni IDs de movimientos. El servicio bloquea
solicitud, pedido y turno cash aplicable; revalida estado, versión, alcance, snapshot, pago,
moneda, producción y hash canónico. Corrección, líneas, ajuste financiero, movimientos, tareas,
eventos, auditoría, command log y `APPLIED` se confirman juntos. Replay idéntico devuelve la respuesta
almacenada sólo después de reautorizar; clave con otro objetivo o plan falla `idempotency_conflict`.

La siguiente revisión desde `0039` es aditiva. Agrega tablas de corrección y ajustes, checks, claves
foráneas, consulta por organización/sucursal/UTC, unicidad por solicitud y command hash. El downgrade
sólo funciona sin correcciones ni ajustes; con historia falla cerrado. PostgreSQL valida locks e
índices con `PCO005B_TEST_POSTGRES_URL` explícita y base aislada con prefijo `pco005b_`; nunca usa
`DATABASE_URL`. SQLite valida semántica de dominio/migración, no sustituye la evidencia PostgreSQL de
concurrencia.

#### 38.2.7 PCO-006 — corte final por usuario y reapertura compensatoria

Baseline implementado PCO-006. Para CORTE-CIEGO-001, §71/SDD-ADR-048 formaliza el
contrato objetivo aprobado: separa captura, finalización y proyecciones de lectura.
La expresión histórica «Líder o superior», captura sólo por importe y respuesta de
snapshot no conceden esas mismas facultades en la nueva política. Su activación
requiere §71.11; la evidencia PCO-006 no acredita la extensión todavía no implementada.

`UserCashCut` materializa un corte final sin reutilizar `cash_shift_cuts`. La tupla canónica es
organización, sucursal, caja, turno, cajero responsable y periodo UTC semiabierto. El cajero
responsable no lo afirma el navegador: es el actor persistido al abrir el turno. PCO-006 agrega
`cashier_user_id` a `cash_shifts`; la apertura nueva lo captura en la misma transacción y la migración
intenta completarlo únicamente desde un comando de apertura inequívoco. Un turno legado sin una sola
fuente autoritativa queda no elegible con `cash_cut_cashier_unknown`; nunca se asigna por nombre,
correo, última venta o actor del corte.

La revisión `0041_user_cash_cuts` agrega `user_cash_cuts`, `user_cash_cut_operations`,
`user_cash_cut_commands`, `user_cash_cut_reopen_requests` y `user_cash_cut_compensations`. El corte
conserva los IDs canónicos, zona IANA, inicio/fin UTC, estado `DRAFT|COUNTED|FINALIZED`, fondo,
componentes del efectivo esperado, contado, diferencia, tolerancia, cajero, creador/finalizador,
versión y timestamps. Crear borrador y capturar contado son comandos idempotentes separados; un
borrador o conteo no reserva operaciones. Finalizar exige turno `OPERATIVELY_CLOSED`, periodo exacto
`[opened_at, closure.closed_at)`, estado `COUNTED`, tolerancia inicial cero y permiso
`cash.user_cut.create` de Líder o superior dentro de la sucursal.

Al finalizar, Python bloquea turno, cierre y corte, revalida organización/sucursal/caja/cajero y
calcula el snapshot desde el fondo del turno, pagos cash `CONFIRMED` y movimientos cash `confirmed`
del mismo turno. El navegador sólo envía alcance, contado y versión esperada; nunca esperado,
diferencia, tolerancia, operaciones, actor o estado. `difference_cents = counted_cash_cents -
expected_cash_cents` usa enteros. Cada pago y movimiento incluido crea una asociación append-only con
tipo, ID, importe firmado y timestamp snapshot. La unicidad global por organización, tipo e ID de
operación, más el lock, impide doble contabilización aun si otro corte usa un periodo distinto. Fondo
y componentes se congelan en el reporte; una fila confirmada desconocida o una operación fuera del
periodo/turno falla antes de escribir el corte.

Historial y detalle devuelven el snapshot inmutable, operaciones incluidas y estado de reapertura,
con límite `1..100`, cursor ligado a filtros y alcance revalidado. No exponen idempotency keys, hashes,
evidencia ni texto libre completo. El POS integra el flujo en la administración de caja existente:
selecciona un turno cerrado elegible, muestra cajero/caja/periodo derivados, captura sólo contado,
pide confirmación y refresca desde API. No calcula importes ni presenta éxito antes de confirmar.

Sólo Dueño puede crear una solicitud de reapertura con contado corregido, motivo y referencias opacas
de evidencia, y aprobarla o rechazarla. No se exige un actor distinto porque esa regla no fue
aprobada. Una solicitud activa por corte conserva el snapshot propuesto y transita
`REQUESTED -> APPROVED|REJECTED`; únicamente `APPROVED -> COMPENSATED`. Compensar no edita el corte
ni el ledger: crea un artefacto enlazado con contado corregido, esperado/tolerancia originales,
diferencia corregida y delta contra la diferencia original, calculados por Python. Las asociaciones
de operaciones permanecen ocupadas de por vida y el corte original continúa consultable.

Todos los comandos reautorizan antes de replay, comparan hash canónico y confirman agregado,
asociaciones, command log, auditoría y estado juntos. Un fallo inyectado después de cualquier
escritura revierte todo. Logs y métricas usan IDs técnicos, sucursal, acción, resultado y código de
error; omiten contado, diferencia individual, motivo, evidencia, clave y PII. PostgreSQL aislado usa
exclusivamente `PCO006_TEST_POSTGRES_URL` con base `pco006_*`; SQLite prueba semántica y migración, no
sustituye locks PostgreSQL. El downgrade sólo procede sin historia PCO-006; con cortes, comandos,
asociaciones, solicitudes o compensaciones falla cerrado sin borrar filas.

#### 38.2.8 PCO-007 — recetas por alcance y reportes históricos

PCO-007 completa `OPEN-016/017` sin reconstruir el monitor de ventas de PCO-004. La mutación de
receta existente deja de depender de `catalog.manage`: exige `recipes.manage`, actor autenticado y
alcance resuelto en backend. Supervisor y perfiles superiores crean una versión únicamente para una
sucursal asignada. `branch_id=NULL` significa receta corporativa y sólo se acepta cuando el actor
posee la concesión persistida `organization_all_permissions`; nunca se infiere por correo, nombre de
rol, `is_superadmin` ni permiso ordinario. Dueño puede crear versión corporativa o una excepción de
sucursal propia. La lectura administrativa devuelve la receta efectiva y su procedencia
`branch|organization`; una excepción de sucursal prevalece sólo en esa sucursal.

Crear una versión de receta exige `Idempotency-Key`, `expected_active_recipe_id`, rendimiento,
unidad y componentes estrictos. El navegador no envía versión, cantidades brutas, costos, estado,
actor u organización. Python normaliza con `Decimal`, valida unidades/componentes, bloquea producto y
receta activa, retira únicamente la versión activa del mismo alcance y crea la siguiente versión sin
reescribir historia. Un editor obsoleto falla `recipe_version_conflict`; replay idéntico reautoriza y
devuelve el resultado persistido, mientras clave con actor, producto, alcance o payload distinto
falla `idempotency_conflict`. `recipe_version_commands` conserva hash y respuesta redactada. La
auditoría registra IDs técnicos, versión y alcance; no componentes completos ni costos.

La publicación excepcional del catálogo histórico de recetas no es una migración Alembic ni corre al
arranque. Un publicador manual primero construye un dry-run desde un manifiesto JSON versionado,
sin PDF/XLS ni inferencias por nombre. Sólo acepta el baseline productivo resuelto de 307 productos
y 132 insumos activos. Las recetas `11057` y `24001..24007`, que dependen de los insumos sin costo
`001026..001028`, permanecen pendientes: el publicador no crea sus productos, precios, insumos,
recetas ni la categoría `CAFE Y MACCHA`; por ausencia de producto activo no figuran en menú ni están
disponibles para venta. Si cualquiera de esos SKU ya existe en el catálogo, falla cerrado. Su alta
posterior requiere otro paquete gobernado con presentación de compra y costo promedio autorizado.
Cada componente elegible persiste la unidad base real de su insumo, aunque el manifiesto utilice un
alias compatible. Toda receta que ya tenga historia queda preservada, incluido `06002` con sus
versiones y comandos. El publicador verifica la huella SHA-256 del manifiesto, exige actor activo con
`recipes.manage` y concesión persistida `organization_all_permissions`, confirma exactamente el
entorno, serializa por organización y registra la auditoría en la misma
transacción después de las inserciones. Un replay revalida todos los campos deterministas sin borrar,
relinkear ni editar componentes y sólo se acepta si existe la auditoría de la aplicación original.
El reporte y la auditoría fijan las listas exactas de ocho recetas y tres insumos pendientes para que
un cambio de alcance no pueda incorporarlos silenciosamente.

`ingredient_sales` toma como autoridad ventas confirmadas de `sales_operation_snapshots`, sus líneas
y `order_line_consumption_snapshots`. Cada componente congelado ya representa el total histórico de
su línea: Python suma su cantidad bruta `Decimal` sin volver a multiplicarla por la cantidad de línea,
y agrega sólo por la misma tupla
`item_id, unit_id`. La respuesta conserva nombre/código/unidad snapshot, cantidad decimal como texto,
operaciones conocidas y procedencia de receta. Una unidad ausente o dos unidades incompatibles del
mismo insumo jamás se suman: permanecen en grupos separados y aumentan
`incomplete_operation_count`; componente sin identidad, cantidad válida o snapshot produce
`historical_snapshot_missing` para esa operación y nunca se sustituye por cero ni por receta vigente.

Las ventas originales se atribuyen a `confirmed_at`. Una corrección PCO-005B se atribuye a
`applied_at` como delta de cantidades: las reducciones escalan el snapshot histórico original y las
adiciones usan el snapshot nuevo de `operational_order_line_id`. La disposición productiva
`WASTE|RECOVERY` no cambia por sí misma la cantidad vendida; su efecto pertenece al reporte de merma.
Así, consultar ambos periodos reconcilia la venta corregida sin mover ni recalcular la operación
original.

`expense_report` emite eventos documentales canónicos, no una suma ciega del ledger. Una compra
confirmada crea una fuente `purchase` en `confirmed_at` con subtotal, descuento, impuesto y total
separados; su retiro cash `PURCHASE` se enlaza pero no crea otra fila. Cancelar la compra agrega en
`cancelled_at` un evento inverso enlazado, sin borrar el original ni contar el depósito compensatorio.
Un retiro manual confirmado y no enlazado a compra/corrección constituye fuente `cash_movement`; su
compensación agrega el inverso. Depósitos ordinarios, ajustes de pedido y movimientos de inventario no
son gastos. EXP-001 (§56, implementado) agrega documentos de gasto operativo y sus inversos como
fuentes propias; excluye sus movimientos enlazados de la fuente manual para evitar doble conteo.
Un movimiento sin impuesto canónico devuelve `tax_cents=NULL` y aumenta
`unknown_tax_source_count`; Python nunca infiere IVA. Totales monetarios se expresan en centavos y
derivan con `Decimal` desde la fuente persistida.

Ambos reportes aceptan periodo UTC semiabierto, `branch_id` explícita, límite `1..100` y cursor opaco
ligado a filtros. Sin `branch_id`, sólo un rol de alcance organizacional con el permiso específico
del reporte puede solicitar consolidado; un perfil de sucursal debe enviar una sucursal asignada.
Esta autoridad no se infiere del nombre Administrador o Dueño ni concede otros permisos. La UI convierte una vez el día local usando la
zona IANA de la sucursal y React/TypeScript se limita a presentar DTO, advertencias y paginación. El
backend emite `ingredient_sales_projection_total` y `expense_report_request_total` con resultado,
sucursal y código de error, sin filtros completos, nombres, componentes, razones libres ni PII.
POS y Admin consumen esos mismos endpoints. Admin obtiene el selector exclusivamente de
`session.allowed_branches`: `branch_id=null` representa toda la organización sólo para una sesión
organizacional cuando el mismo permiso visible de la pestaña proviene de un rol organizacional; un rol
corporativo no relacionado no expande un permiso de sucursal. Una sesión restringida conserva su
sucursal activa. La consulta de una sucursal muestra y usa su zona IANA; el consolidado histórico
organizacional define y muestra un período UTC. React no mezcla días locales de zonas diferentes ni
recalcula los agregados autoritativos de Python.

La revisión `0042_recipe_reports` parte de `0041_user_cash_cuts`, agrega
`recipe_version_commands` e índices de consulta sobre compras, movimientos y snapshots; no copia ni
recalcula historia. El downgrade elimina índices y la tabla sólo cuando no contiene comandos; con
historia de versionado falla cerrado. SQLite valida semántica/migración y PostgreSQL aislado, mediante
`PCO007_TEST_POSTGRES_URL` y una base `pco007_*`, valida locks, unicidad, planes e índices. Nunca usa
`DATABASE_URL`.

### 38.3 Componentes, contratos y errores

`CashOperationsService`, `CashMovementLedger`, `UserCashCutService`, `OrderReopenWorkflow` y
`ReportingProjectionService` viven en backend Python; POS/Admin sólo solicitan candidatos y muestran
respuesta, explicación de elegibilidad y estado de sincronización. Contratos versionados propuestos:
Toda ruta resuelve actor y alcance canónico; toda mutación lleva `Idempotency-Key` y ante error
devuelve código estable sin escritura parcial.

| Método y ruta | Permiso mínimo | Contrato / resultado |
|---|---|---|
| `GET /api/v1/cash/concepts/effective` | `cash.concept.read` | alcance canónico, tipo y fecha; sólo conceptos vigentes devueltos por backend |
| `GET /api/v1/cash/concepts` | `cash.concept.manage` | catálogo corporativo con identidad, estado e historia completa; especificado para PCO-002 |
| `POST /api/v1/cash/concepts`, `PUT /{id}/versions`, `POST /{id}/archive` | `cash.concept.manage` | mutaciones con `Idempotency-Key`, código inmutable, versionado/archivo sin borrar historia; especificado para PCO-002 |
| `POST /api/v1/cash/movements` | retiro o depósito | `Idempotency-Key`, caja/turno canónicos, tipo, `concept_id`, importe, referencia/evidencia; devuelve movimiento y esperado actualizado |
| `POST /api/v1/cash/movements/{id}/compensations` | `cash.movement.compensate` | Dueño, `Idempotency-Key`, motivo/evidencia; crea importe positivo de tipo opuesto referenciado |
| `GET /api/v1/cash/movements` | `cash.movement.read` | filtros de sucursal, caja, turno, fecha y tipo; cursor y DTO redactado sin Idempotency-Key |
| `POST /api/v1/cash/shifts/open` | `cash.shift.open` | apertura idempotente con sucursal/caja y fondo inicial en centavos; backend deriva actor/estado/fecha |
| `GET /api/v1/cash/shifts/current`, `/cash/shifts` y `/cash/shifts/{id}` | `cash.shift.read` | turno actual o último cierre; lista/detalle paginados por alcance y snapshots inmutables |
| `POST /api/v1/cash/shifts/{id}/close-operationally` | `cash.shift.close` | `Idempotency-Key`, body vacío estricto, cierre separado y resumen autoritativo; sin contado ni corte final |
| `POST /api/v1/cash-shifts/open`, `GET /cash-shifts/current|summary`, `POST /cash-shifts/close` | permiso canónico equivalente | aliases temporales fail-closed; misma autoridad/respuesta, cierre sólo sucursal/caja y rechazo explícito de contado/extras |
| `GET /api/v1/orders/accounts` y `GET /api/v1/orders/{id}` | `orders.read` | mismos filtros canónicos/cursor y el detalle existente reutilizado con snapshots, alcance y elegibilidad |
| `POST /api/v1/orders/{id}/reopen-requests` | `orders.reopen.request` | solicitud request-only idempotente de Cajero jefe+; PCO-005A captura snapshot y no muta el pedido |
| `GET /api/v1/orders/reopen-requests`, `POST /{id}/approve`, `/reject` | `orders.reopen.authorize` | consulta y decisión idempotentes de Dueño; PCO-005A compara versión y conserva historia |
| `POST /api/v1/orders/reopen-requests/{id}/apply` | `orders.reopen.authorize` | Dueño, `Idempotency-Key`, versión, líneas, compensaciones y caja seleccionada para cash; backend deriva turno y crea corrección enlazada con transición `APPROVED -> APPLIED` atómica |
| `POST /api/v1/cash/user-cuts`, `POST /{id}/counted-cash` | `cash.user_cut.create` | crea borrador/captura contado con `Idempotency-Key`, alcance UTC explícito y sin finalizar implícitamente |
| `POST /api/v1/cash/user-cuts/{id}/finalize` | `cash.user_cut.create` | finaliza idempotente, usa lock/asociaciones exclusivas y no deja corte parcial |
| `GET /api/v1/cash/user-cuts`, `GET /api/v1/cash/user-cuts/{id}` | `cash.user_cut.read` | historial/detalle con alcance, operaciones incluidas y snapshot |
| `POST /api/v1/cash/user-cuts/{id}/reopen-requests` | `cash.user_cut.reopen.request` | solicitud de Dueño, idempotente y definida para PCO-006 |
| `POST /api/v1/cash/user-cuts/reopen-requests/{id}/approve`, `/reject`, `/compensate` | `cash.user_cut.reopen.authorize` | Dueño aprueba/rechaza/compensa idempotentemente en PCO-006; compensar conserva asociaciones históricas |
| `GET /api/v1/reports/sales-monitor` y `/sales-monitor/drill-down` | `reports.sales.read` | intervalo UTC semiabierto y mismos filtros de sucursal, caja, turno de cobro, familia snapshot y servicio; conocidos/faltantes, facetas, cursor y operaciones trazables |
| `GET /api/v1/products/{id}/recipe?branch_id=...` | `recipes.manage` | receta efectiva y procedencia; sucursal explícita o corporativa sólo para autoridad organizacional |
| `PUT /api/v1/products/{id}/recipe` | `recipes.manage` | nueva versión idempotente con alcance y versión esperada; nunca edita historia ni acepta cálculos cliente |
| `GET /api/v1/reports/ingredient-sales` | `reports.ingredient_sales.read` | periodo UTC, alcance, cursor, cantidades Decimal por unidad snapshot, correcciones como delta e incompletos explícitos |
| `GET /api/v1/reports/expenses` | `reports.expenses.read` | eventos documentales canónicos, compra/retiro únicos, reversas enlazadas e impuestos separados |
| `GET /api/v1/reports/waste` | `reports.waste.read` | alcance, periodo UTC y drill-down a merma/corrección sin editar historial |

Errores estables: `actor_required`, `permission_denied`, `branch_scope_denied`,
`cash_shift_not_open`, `cash_shift_ambiguous`, `cash_concept_invalid`, `cash_reference_required`, `cash_evidence_required`,
`cash_shift_not_found`, `cash_shift_busy`, `cash_shift_counted_cash_forbidden`,
`sales_monitor_period_invalid`, `sales_monitor_filter_invalid`, `sales_monitor_cursor_invalid`,
`idempotency_conflict`, `cash_movement_already_compensated`, `cash_cut_scope_invalid`,
`cash_cut_already_finalized`, `cash_cut_in_progress`, `order_reopen_not_eligible`,
`cash_cut_cashier_unknown`, `cash_cut_shift_not_closed`, `cash_cut_period_invalid`,
`cash_cut_transition_invalid`, `cash_cut_version_conflict`, `cash_cut_operation_conflict`,
`cash_cut_reopen_active`, `cash_cut_reopen_transition_invalid`,
`order_reopen_policy_pending`, `order_reopen_transition_invalid`, `order_reopen_plan_invalid`,
`production_in_progress`, `production_disposition_required`, `payment_adjustment_invalid`,
`order_version_conflict`, `recipe_branch_required`, `recipe_corporate_scope_denied`,
`recipe_version_conflict`, `report_period_invalid`, `report_cursor_invalid` y
`historical_snapshot_missing`. Todos son
respuestas sin escritura parcial y generan auditoría de denegación para acciones sensibles.

### 38.4 Compatibilidad de permisos y límites de receta

La migración no cambia autoridad por nombre. `cash.withdraw -> cash.movement.withdraw` conserva
compatibilidad temporal explícita. `orders.amend`, actualmente concedido a Cajero, se mantiene sólo
durante la ventana aprobada y luego migra de forma mapeada a Cajero jefe; no se revoca implícitamente.
`dashboard.read` conserva dashboards heredados, mientras `reports.sales.read` y
`reports.expenses.read` son reportes nuevos y no se infieren uno del otro. `catalog.manage` conserva
catálogo corporativo; `recipes.manage` es permiso separado. Supervisor sólo puede editar una versión
de receta dentro de sucursal/alcance aprobado, nunca mutar silenciosamente receta corporativa/global;
Dueño administra la receta corporativa y la ruta queda para PCO-007.

### 38.5 Offline, seguridad, observabilidad y migración

El gateway SQLite WAL persiste comando, actor autenticado, alcance observado, idempotency key,
payload canónico, resultado local y outbox; la nube PostgreSQL revalida actor, permiso y alcance antes
de confirmar inbox. Un éxito local se marca `pending_sync`, no éxito final. Los conflictos de permiso,
turno cerrado o corte ya finalizado quedan visibles y no se compensan automáticamente.

Acciones R3: movimientos de efectivo, compras en efectivo, cancelación, reapertura, merma,
confirmación de corte y modificación de receta. Exigen actor real, auditoría append-only con antes/
después seguros, correlation/causation id, UTC y step-up cuando la política aprobada lo indique.
Logs nunca contienen contraseña, token, evidencia binaria, cliente o referencias completas. Métricas:
`cash_command_total{action,result}`, `cash_cut_difference_cents`, `cash_authorization_denied_total`,
`cash_outbox_lag_seconds`, `order_reopen_request_total` y `ingredient_sales_projection_error_total`.

La migración se secuencia después de la head integrada vigente: (1) permisos/perfiles y tabla de
mapeo reversible de roles semilla en PCO-001; (2) conceptos y ledger de movimientos sin reescribir
`CashMovement` existente; (3) cierres/cortes y solicitudes; (4) índices/proyecciones de reporte;
(5) replicación SQLite/outbox. Cada revisión PostgreSQL/SQLite debe hacer upgrade/downgrade en una
cadena única, preservar pagos, movimientos, snapshots, auditoría y roles especializados. La
alternativa de convertir automáticamente Administrador corporativo en Dueño queda **descartada**;
el mapeo individual explícito se registra y audita antes de cualquier asignación.

## 39. Remediación previa a piloto

Esta sección diseña los hallazgos de la auditoría de 2026-08-19. `SDD-ADR-028/029` permanecen
reservadas para el paquete PCO-008/008R ya aprobado y todavía no publicado en `main`; las nuevas
decisiones comienzan en 030 para evitar colisiones al trasplantar ese paquete.

### 39.1 SDD-ADR-030 Aprobada — frontera operacional default-deny y artefactos sensibles

**Estado: aprobada por el Dueño de producto el 2026-08-19 mediante la instrucción exacta
“Apruebo SDD-ADR-030, SDD-ADR-031 y los paquetes SEC-001A, OPS-WAVE-001R, MOB-ORD-001 y PCO-008P
para implementación y pruebas aisladas por Terra, con auditoría posterior de Sol”.** Se elige una frontera
default-deny para toda ruta de mantenimiento, KDS, sincronización e impresión. Una ruta no se vuelve
interna por carecer de enlace en la UI: debe declarar una clase de autenticación, capacidades
granulares y alcance. Las identidades humanas reutilizan RBAC; gateway, KDS y agente de impresión
usan credenciales de dispositivo rotables y ligadas a organización/sucursal/dispositivo. El backend
rechaza credencial ausente, inválida, revocada o de otro alcance antes de consultar replay o mutar.

`seed_menu` y `seed_branches` dejan de ser HTTP y se convierten en comandos internos idempotentes,
con confirmación explícita de entorno, dry-run, actor operacional y auditoría redactada. No se
habilita un bypass por encabezado secreto genérico ni por red privada. El retry de impresión sólo
encola un intento enlazado; `PRINTED` exige acuse autenticado del agente. KDS y sync aceptan
únicamente transiciones/comandos incluidos en su allowlist y revalidan alcance en servidor.

El repositorio sólo conserva fixtures sintéticos. CI ejecuta un inventario determinista de paths y
contenido prohibido para bases, respaldos, claves y credenciales, con allowlist versionada mínima.
Eliminar una base o backups del árbol futuro no borra copias históricas. Hacer privado el repositorio,
rotar credenciales y reescribir historia son operaciones distintas, potencialmente disruptivas y
fuera del cambio de código: cada una requiere inventario, respaldo, responsables, ventana y
autorización humana separada.

Alternativas descartadas: confiar en rutas ocultas; conservar seeds HTTP con un booleano de entorno;
usar una credencial compartida para todas las sucursales; marcar impresión como completada al pedir
retry; o declarar saneada la exposición sólo con `.gitignore`.

### 39.2 SDD-ADR-031 Aprobada — ingreso público canónico y confirmaciones veraces

**Estado: aprobada por el Dueño de producto el 2026-08-19 con la misma instrucción registrada en
SDD-ADR-030 y ampliada el 2026-08-25 mediante “Adelante con todo el plan hasta completar para merge
y push”.** La ampliación autoriza rechazo por actor con `orders.create` y alcance de sucursal,
revalidación operacional sin repricing, límites global/cliente seudonimizados y publicación GitHub;
no autoriza despliegue ni migración productiva. Se separa
`PublicOrderIntent` de `Order`. El endpoint público
`POST /api/v1/public/branches/{public_key}/order-intents` exige `Idempotency-Key`, body estricto y una
`public_key` opaca que el servidor resuelve a organización y sucursal activas. Nunca acepta
`branch_id`, precio, total, folio, actor, turno, estado, reserva ni identificadores internos como
autoridad. El hash canónico incluye versión de contrato, sucursal resuelta y payload normalizado.
`GET /public/branches` sólo lee claves configuradas; no inserta ni confirma transacciones. Una
sucursal sin clave conserva `public_key: null` y no habilita captura. La creación administrativa de
sucursal puede provisionar una clave aleatoria opaca en su misma transacción; no rota claves existentes.
La ruta heredada `POST /api/v1/public/orders` permanece cerrada con un error estable
`public_order_unavailable`, independientemente del estado del feature flag. No delega al servicio
heredado de creación directa de pedidos ni puede crear o seleccionar turnos de caja. El flag sólo
controla la captura canónica de intenciones; nunca reactiva la escritura operacional heredada.

Python valida cada producto/variante/modificador contra la proyección pública vigente, cantidades
enteras acotadas y texto/teléfono mínimos; calcula importes en centavos y cantidades/conversiones con
`Decimal`. Una transacción persiste intención, líneas snapshot, command result, correlation id y
auditoría técnica. Replay idéntico devuelve el mismo resultado después de revalidar la ruta pública;
misma clave con otro payload responde `idempotency_conflict`. Timeout cliente conserva la clave y
consulta `GET /api/v1/public/order-intents/{public_reference}`; nunca genera folio aleatorio.

La escritura pública usa rate limiting Redis por clave pública y señales seudonimizadas, límites de
tamaño/cantidad y métricas sin PII. Si no puede verificarse el límite o la configuración de sucursal,
la escritura falla cerrada; la lectura de catálogo puede degradar de forma independiente. Teléfono,
nombre/dirección y texto libre no forman parte de etiquetas, logs o errores. WhatsApp es una
proyección opcional posterior al commit, configurada por sucursal mediante adaptador; su falla no
convierte el pedido en rechazado ni sustituye la persistencia.

Una intención válida queda `PENDING_REVIEW`. `POST /api/v1/order-intents/{id}/accept` exige actor con
`orders.create` y alcance de sucursal, `Idempotency-Key` y versión esperada. El servicio reutiliza el
dominio canónico para crear pedido, reservar inventario, crear tareas/eventos/outbox y enlazar la
intención exactamente una vez. No crea ni selecciona `CashShift`; el turno se resuelve sólo cuando
una operación autenticada realmente cobre conforme a PCO-004. Rechazar conserva la intención y
auditoría sin crear pedido.

El frontend móvil presenta éxito únicamente con la referencia persistida y estado devuelto. En
resultado incierto mantiene carrito y clave para consultar/reintentar; en rechazo conserva los datos
editables y muestra el código traducido. React/TypeScript no calcula precios autoritativos ni
transforma errores HTTP en éxito.

Alternativas descartadas: crear directamente una orden confiando en UUID/total del navegador;
fabricar un folio cuando falle la API; abrir/reutilizar el primer turno disponible; usar WhatsApp
como fuente de verdad; o duplicar reservas y producción dentro del controlador público.

El servidor de SPAs resuelve cada asset contra la raíz canónica de su aplicación y exige que el
resultado permanezca dentro de esa raíz después de normalizar segmentos y resolver enlaces
simbólicos. Una ruta absoluta, `..`, su variante codificada o un symlink que escape del directorio
responde 404 y no cae al `index.html`; el fallback de navegación sólo aplica a rutas no existentes
que sí pertenecen a la raíz autorizada.

### 39.3 Componentes, estados y contratos

- `OperationalRouteGuard`: resuelve identidad humana/dispositivo, capacidad, organización y
  sucursal antes del handler; las rutas sensibles no tienen fallback anónimo. KDS humano exige el
  permiso persistido `kds.tasks.operate`; KDS dispositivo deriva organización/sucursal de la
  credencial persistida, nunca de `BRANCH_ID` ni del cliente. La credencial sólo es válida si la
  sucursal pertenece a su organización y ambas continúan activas.
- `SyncService`: el replay de comandos se particiona por organización, sucursal y dispositivo
  autenticados. La descarga de eventos remotos pendientes es por organización y sucursal porque
  el diseño offline no garantiza un único gateway por sucursal; el dispositivo autenticado aporta
  ese scope persistido, pero no filtra eventos por su autoría. Un envelope ausente, malformado o
  ajeno se deniega antes de replay, escritura o auditoría con claves foráneas no confiables.
  La observación humana usa el permiso persistido `sync.events.read` y una sucursal explícita que el
  backend reautoriza; `orders.create` no concede acceso a eventos ni estado de sincronización.
- `PrintJobService`: el agente `print.agent` hace pull sin scope cliente de intentos `QUEUED` de
  su credencial; estados `QUEUED -> CLAIMED -> PRINTED|FAILED`. Retry sólo abre intento desde
  `FAILED`, serializa la transición y conserva un único intento activo. Todo trabajo nuevo
  crea su intento inicial `QUEUED` en la misma transacción; `PRINTED` sólo procede del acuse y
  `FAILED` conserva código técnico redactado. Un claim vencido se reconcilia explícitamente a
  `FAILED` por el mismo scope tras el lease, con causa `CLAIM_LEASE_EXPIRED`; nunca se reencola ni
  reimprime silenciosamente. El pull usa índice por organización, sucursal, estado, creación e id.

KDS, listado/retry humano de impresión y observación sync nunca usan `BRANCH_ID` como scope de
autorización. Las rutas humanas reciben `branch_id` explícito y reautorizado; falta, inactividad o
sucursal ajena se deniegan antes de leer. La migración aditiva posterior a la reparación 0056 crea
`sync.events.read` y concede por IDs reservados `kds.tasks.operate`, `print.jobs.read`,
`print.jobs.retry` y `sync.events.read` sólo a Supervisor, Administrador y Dueño. No busca roles por
nombre ni concede esas capacidades a Cajero, Cajero jefe o Líder.
- `LegacySeed0049Guard`: `0049_seed_la_primavera_branch_and_user` permanece inmutable como historia,
  pero su revisión posterior `0058_verify_0049_la_primavera_seed` no infiere ni reconstruye roles
  que 0049 pudo haber eliminado. Antes de avanzar exige una sola organización canónica, una
  sucursal de nombre exacto `La Primavera`, su único almacén, la cuenta conocida, el rol Cajero por
  ID reservado y una única asignación Cajero-sucursal. Acepta la huella conjunta de creación de las
  tres entidades con código `SUC02|PRIMAVERA` o el estado canónico `SUC06` aprobado por el dueño de
  datos el 2026-08-30. La huella limpia exige `Almacén La Primavera`; sólo el camino SUC06 admite
  además la grafía exacta confirmada `Almacen La Primavera`. Este segundo camino exige las mismas
  identidades exactas pero no interpreta
  timestamps posteriores como autoridad. Ambos conservan la asignación sin mutarla y registran en
  auditoría si se verificó la huella limpia o el estado canónico aprobado. Una coincidencia parcial,
  cualquier otra identidad/código o asignaciones adicionales detienen la revisión en 0057 sin
  escritura. El caso detenido requiere una decisión humana basada en respaldo/evidencia previa y una
  compensación separada; nunca `DELETE`, fallback al primer rol, `stamp` ni reparación automática.
  El downgrade es forward-only porque borrar la evidencia tampoco podría recuperar autoridad
  histórica perdida.
- `InternalSeedService`: valida esquema, actor, organización y el manifest completo contra una
  allowlist versionada antes de escribir. Admite `ensure_organization.v1`,
  `ensure_branch_topology.v1` y `ensure_menu_catalog.v1`; el orden obligatorio es organización,
  razón social/unidad/sucursales/almacenes y después categorías/unidades/insumos/productos/precios,
  disponibilidad y recetas. Cada entidad recibe su ID explícito del manifest y toda referencia debe
  pertenecer al mismo manifest o existir ya dentro de la organización; no se generan IDs ni datos
  aleatorios. Dinero usa centavos enteros y cantidades usan `Decimal` serializado como texto.
  `dry-run` exige una base ya migrada y sólo hace lecturas/validación; no crea DDL. `apply` es una
  transacción atómica, idempotente y reproducible por hash canónico del manifest. La auditoría de
  operación organizacional usa `branch_id = NULL` y sólo registra actor, hash e inventario de tipos,
  sin contenido del catálogo. Los entrypoints legacy quedan fail-closed; ventas/mock y cualquier
  generación no determinista quedan excluidos y las capacidades estructurales pasan únicamente por
  el comando gobernado.
- `PublicOrderIntentService`: estados `PENDING_REVIEW -> ACCEPTED|REJECTED|EXPIRED`; no hay regreso
  a pendiente ni borrado. `ACCEPTED` guarda `order_id` único. `REJECTED` exige actor con
  `orders.create`, alcance de sucursal, versión esperada, clave idempotente y motivo interno; conserva
  decisión y auditoría sin crear `Order`, pago, reserva, tarea, evento u outbox. La consulta pública
  expone estado y versión, nunca el motivo. `EXPIRED` sigue reservado: no existe TTL, scheduler ni
  comando de expiración en este incremento.
- `OrderAcceptanceService`: puerto compartido por POS/canales para snapshots, reservas, tareas,
  eventos y outbox. Conserva snapshots calculados por Python al capturar un canal; HTTP sólo valida
  frontera y delega.
- `order_outbox_events` es el handoff durable local de la transacción de aceptación. Este incremento
  no incluye un publisher ni un destino externo porque no existe contrato aprobado de consumidor;
  `published_at` permanece nulo y el éxito HTTP depende sólo del commit local. Publicar/operar ese
  consumidor será un paquete posterior con adaptador, idempotencia y observabilidad propios.
- `RepositoryPolicyGate`: lista rutas prohibidas, detecta firmas sensibles y prueba que fixtures y
  excepciones sean sintéticos; escanea también fuentes de test, encabezados PEM/OpenSSH sin
  asignación, sidecars SQLite y dumps/exportes SQL. La allowlist exige path, hash y procedencia
  exactos y el reporte nunca imprime contenido ni hashes.
- `OrderAuthorityService`: `POST /orders/quote` reutiliza exactamente el pricer Python de creación
  para precio base, modificadores y extras. Pago, producción y fulfillment son ejes separados: el
  pago conserva el estado operativo; el primer trabajo KDS inicia producción, el último completa a
  `READY`; y `start_delivery|deliver|close` transicionan mediante máquina de estados, permiso
  `orders.fulfill`, scope de sucursal, CAS, command log e idempotencia estable.

Errores nuevos: `device_actor_required`, `device_scope_denied`, `operational_route_denied`,
`print_job_transition_invalid`, `print_ack_required`, `public_branch_not_found`,
`public_order_rate_limited`, `public_order_schema_invalid`, `public_order_unavailable`,
`public_order_result_unknown`, `public_order_transition_invalid` y `repository_artifact_forbidden`.
Todos producen cero escritura parcial y observabilidad redactada.

### 39.4 Migración, despliegue y rollback

`SEC-001` usa una migración aditiva para identidad de dispositivo, permiso KDS, intentos de impresión,
constraints de ownership/estado e índice de pull. Es reversible sólo mientras no exista historia; con
historia se bloquea el downgrade, se desactiva la ruta y se conserva auditoría. `OPS-WAVE-001R`
reutiliza migraciones/contratos de cortesía, proveedor, compra
e impresión ya definidos y agrega únicamente lo que falte en la head integrada; nunca reescribe
pagos, compras o trabajos históricos. `MOB-ORD-001` crea tablas aditivas de intent, líneas y command
log desde la head vigente, con downgrade bloqueado si hay historia.
La migración `0044_audit_fulfillment` agrega permisos granulares de impresión/fulfillment, el
command log de fulfillment y las autorizaciones de ajuste pre-pedido sobre la head `0043`; no
duplica las tablas SEC ya publicadas y bloquea downgrade cuando existe historia.

El proceso web no importa ni ejecuta Alembic al arrancar. `RESTAURANTOS_AUTO_MIGRATE` no forma parte
de `Settings` y no puede reactivar esa capacidad; cualquier promoción de esquema requiere una
operación separada y autorizada. Un fallo conserva el código de salida no cero de Alembic y no se
degrada a warning de aplicación. En particular, publicar una revisión en GitHub no la ejecuta en
producción.

El orden de promoción es: contención de repositorio y rutas; reparación POS; pedidos públicos; luego
trasplante PCO-008/008R sobre la head resultante. Cada paquete tiene feature flag default-off cuando
introduce una ruta nueva, migración SQLite y PostgreSQL aislado, canary sintético y rollback de
aplicación anterior a cualquier downgrade. `DATABASE_URL` y datos reales quedan prohibidos en pruebas;
cada gate PostgreSQL usa su variable `*_TEST_POSTGRES_URL` y base aislada con prefijo del paquete.

## 40. Conciliación y Auditoría Gerencial Multi-Sucursal (FIX-01..FIX-07)

### 40.1 Límites de Fecha y Zona Horaria Local de Sucursal

El día usa [medianoche local, siguiente medianoche local), convertido a UTC con la zona IANA
persistida de la sucursal; sigue días de 23/25 horas y no solapa eventos. Zona o fecha inválida
produce error explícito, sin sustitución por zona del servidor. D-01/D-02 aprobadas el 2026-10-09
se desarrollan en §57.1: saldo por apertura de turnos, actividad calendario independiente, snapshot
cerrado inmutable y arqueo nullable con cobertura completa. Admin/POS/Excel usan contrato v2.

### 40.1.1 Exactitud monetaria

Los importes de compras se convierten con `Decimal(str(total))`, multiplicación por 100 y
`ROUND_HALF_UP` al centavo, igual que el comando de compra. Los acumulados diarios y consolidados
usan enteros o Decimal; la serialización JSON mantiene los campos existentes en pesos. El adaptador
Rappi aplica la misma conversión a importes en unidad mayor, sin modificar valores ya en centavos.

### 40.2 Persistencia de Auditoría Gerencial (`0043_reconciliation_audit_log`)
El estado de revisión gerencial y notas de auditoría se persiste en la tabla `reconciliation_audit_logs`:
- `id`: UUID primario
- `organization_id`, `branch_id`: claves foráneas
- `date`: `YYYY-MM-DD`
- `reviewed`: booleano
- `audited_by_user_id`: clave foránea a `users.id`
- `notes`: texto de observaciones del auditor
- `audited_at`, `created_at`, `updated_at`: marcas temporales UTC
- Restricción única: `uq_reconciliation_audit_logs_branch_date (branch_id, date)`

### 40.3 Autorización Reforzada Step-Up para Cortesías y Descuentos
Para aplicar cortesías y excepciones en el POS sin persistir contraseñas, el endpoint
`POST /api/v1/auth/supervisor-authorize` valida el PIN de 4-6 dígitos o contraseña del supervisor,
verifica los permisos `orders.discount.authorize` y `branch.admin.access` para la sucursal activa, y
emite una autorización segura con `supervisor_user_id` y `supervisor_name`.

## 41. Captura asistida de pedidos en POS

### 41.1 SDD-ADR-032 Aprobada — borrador local, autoridad canónica intacta

La solicitud del 2026-08-28 aprueba el paquete `POS-AI-001` para reducir la recaptura del Cajero sin
delegar decisiones comerciales a un modelo. La primera versión es un intérprete local y
determinista, desacoplado del checkout: recibe texto ya visible/editable, normaliza español de México
y produce un `AssistedOrderDraft`. No persiste la frase, no crea una entidad de dominio y no invoca
un proveedor externo. El icono se presenta junto a la sucursal en el encabezado de venta y se
identifica como **Captura asistida**, no como mesero, porque mesas y meseros siguen fuera de alcance.

El borrador contiene `customer_name`, `phone`, `order_type`, candidatos de producto por ID efectivo,
cantidad e instrucciones capturadas. La resolución es fail-closed: sólo una coincidencia inequívoca
puede quedar lista para aplicar. Ambigüedad, ausencia, producto no disponible o instrucción no
configurada quedan visibles como `unresolved`; texto parecido nunca autoriza sustituciones. La
normalización de teléfono reutiliza 10 dígitos nacionales o 12 con prefijo `52`. `para recoger` y
`para llevar` proyectan `takeout`; `a domicilio` proyecta `delivery`; la ausencia conserva el tipo de
servicio vigente en vez de adivinarlo.

Aplicar copia exclusivamente datos resueltos al estado editable de React. El nombre se propone como
titular, el teléfono dispara la búsqueda exacta existente por `phone` y `branch_id`, y sólo una
respuesta selecciona cliente automáticamente. Cero resultados abre el flujo vigente de alta; más de
uno exige elección. Las líneas usan los mismos IDs, comentarios `preset_instruction`, modificadores y
extras del carrito. Si una línea requiere cardinalidades aún no resueltas, se abre la personalización
normal y no se agrega silenciosamente.

La cotización y `POST /orders` no aceptan el texto natural ni confían en importes derivados por el
intérprete. Continúan calculando en Python, validando permiso `orders.create`, sucursal, caja,
disponibilidad, snapshots e idempotencia. Cerrar o descartar el modal no cambia carrito, cliente,
tipo de servicio ni checkout. La captura por voz es una mejora progresiva: se muestra cuando la API
`SpeechRecognition` del navegador está disponible, inicia sólo por acción del Cajero y queda sujeta al
permiso de micrófono del navegador. Puede usar servicios de su fabricante, no OpenRouter. Si la API no
existe o el permiso se deniega, el campo de texto y el resto del POS permanecen operables; no existe
una variable de build o runtime necesaria para habilitar este control.

### 41.2 Frontera de extensión futura

`AssistedOrderInterpreter` es una función/puerto puro con entrada acotada y salida estructurada. Una
implementación futura basada en modelo debe vivir detrás de un adaptador de servidor y jamás dentro
del bundle web con secretos. Ese paquete deberá decidir proveedor, residencia/retención de datos,
consentimiento, redacción de PII, presupuesto, circuit breaker, evaluación contra corpus sintético y
fallback determinista. Ninguna respuesta externa podrá contener autoridad de precio, inventario,
cliente, sucursal o pedido; siempre se reconciliará contra proyecciones canónicas antes de mostrarse.

### 41.3 Despliegue y reversibilidad

`POS-AI-001` no agrega tabla, migración, permiso ni escritura. Se despliega como frontend POS y puede
revertirse retirando el control y el intérprete sin afectar pedidos existentes. El dictado se expone
sólo cuando existe capacidad del navegador, sin bandera runtime/build; el texto manual es el fallback obligatorio. No se autoriza
despliegue productivo en este paquete de implementación.

El dictado conserva una solicitud lógica durante 3000 ms desde su último resultado no vacío. Un timer
independiente detiene reconocimiento y reinicios al vencer; `onend` sólo reinicia antes de ese plazo.
Detener, cerrar el modal, error permanente o excepción al iniciar cancelan ambos timers sin borrar la
captura escrita. Cada sesión reemplaza únicamente su propio resultado acumulativo sobre una base de
texto manual, evitando duplicados entre resultados interim o reinicios técnicos.

### 41.4 SDD-ADR-033 Aprobada — OpenRouter redactado con guardas canónicas

La evolución `POS-AI-002` sustituye el intérprete léxico como fuente de candidatos por un adaptador
OpenRouter alojado exclusivamente en la API. El navegador envía la frase al backend autenticado con
`branch_id`; el backend extrae nombre y teléfono, los reemplaza antes de la frontera externa y envía
al modelo sólo texto redactado y una lista acotada de IDs/nombres del catálogo efectivo. La clave se
lee de `RESTAURANTOS_OPENROUTER_API_KEY`, nunca de una variable `VITE_*`.

El adaptador usa `POST /api/v1/chat/completions`, `response_format=json_schema` estricto y
`provider.require_parameters=true`. Su salida únicamente propone `product_id` y cantidad. El servicio
rechaza IDs ajenos, cantidades fuera de 1..99, productos inactivos/no disponibles, JSON inválido,
timeout y errores del proveedor. No acepta precios, clientes, modificadores libres ni comandos.

Después de resolver un producto, Python carga `list_product_modifiers` para la sucursal, reconoce sólo
opciones cuyos nombres efectivos aparecen en el texto redactado y calcula de manera determinista las
cardinalidades. Por cada grupo cuyo `minimum_selections` no esté satisfecho devuelve una pregunta con
sus `option_id` válidos. El POS puede seleccionar esas opciones, respetando `maximum_selections`, pero
no habilita **Agregar al pedido** hasta satisfacer todos los mínimos. La aplicación sólo modifica el
estado editable del carrito y dispara la búsqueda telefónica vigente; cotización y checkout conservan
su autoridad.

El endpoint no persiste conversaciones y los logs sólo pueden incluir resultado, modelo, latencia,
sucursal y código de error sin frase, nombre, teléfono ni payload del proveedor. La integración queda
apagada si falta la clave. Reversión: retirar las variables o volver a la versión anterior; no requiere
migración ni altera pedidos históricos. El fallback operativo es la captura manual normal del POS, no
una interpretación local permisiva.

## 42. POS-UX-003 — catálogo progresivo y modificadores por pestaña

### Base visual clara vigente

POS, Administración, KDS y móvil importan packages/ui/src/styles/neutral.css como base visual
clara compartida. Mantiene superficies claras (color-scheme: only light), tipografía de sistema
y tokens de color semánticos (verde éxito/marca, naranja advertencia, rojo peligro/alerta, azul información,
púrpura IA). Por instrucción explícita de negocio, se elimina la condición de escala de grises
para conservar en todo momento el color natural de fotografías, imágenes de platillos, notificaciones
y estados operativos sin alterar el contenedor de los overlays fijos. Los estados conservan texto,
iconos, bordes y foco visible accesible.

El catálogo centra nombres y permite renglones únicamente entre palabras completas, sin guiones
automáticos ni truncamiento. Las pestañas de modificadores y sus opciones usan la misma cuadrícula
adaptable de las categorías: columnas de al menos 150 px, altura mínima de 158 px y proporción 1:1;
pueden crecer para conservar contenido. Las notas de instrucciones permanecen debajo de su opción.
El panel de opciones conserva una altura mínima útil y scroll; Agregar sigue accesible al pie.

`POS-UX-003` es una composición exclusiva de estado transitorio del frontend. El helper puro
`progressiveCatalogStage` recibe si existe una categoría concreta, si su selector previo ya es válido
y si hay un producto con modificadores abierto; devuelve `categories`, `selection`, `products` o
`modifiers`. No crea IDs de catálogo, no calcula precios ni altera disponibilidad, carrito, pedido o
las cardinalidades canónicas recibidas desde la API.

En la presentación al Cajero, las categorías concretas se titulan **Grupos** y los valores del
selector previo se titulan **Subgrupos**. Este vocabulario no cambia la máquina de estados, la
proyección, la elegibilidad, la búsqueda, el carrito ni el `product_id` concreto enviado al backend.

La barra `TODO/ALIMENTOS/BEBIDAS/OTROS/FAVORITOS` se mantiene visible y es el único reinicio global
del flujo: limpia categoría, valor previo y personalización transitoria mediante la transición POS
existente, preservando carrito y búsqueda. FAVORITOS inicia explícitamente en `products` sin una
categoría activa; los demás grupos inician en `categories`. Cada etapa posterior muestra un resumen compacto de las
decisiones anteriores con controles explícitos para cambiar o regresar. La región central sólo
renderiza el contenido de la etapa actual; por tanto no presenta categorías, productos y
complementos en paralelo. Loading, error, vacío y Reintentar siguen usando los estados de proyección
existentes y permanecen accesibles con `role=status` o `role=alert`.

Al abrir modificadores, el primer grupo disponible queda activo. Todos los grupos se renderizan como
pestañas grandes persistentes y sólo el grupo activo expone sus opciones. La pestaña comunica
`Obligatorio`/`Opcional`, `minimum_selections` y `maximum_selections` ya recibidos; no crea una nueva
obligatoriedad. La selección sigue pasando por `toggleModifier`, que conserva los máximos y la
exclusión ya existente para variaciones de ingredientes. `modifierSelectionsMeetMinimums` sólo
controla el estado disabled y el mensaje de Agregar: `confirmModifiers` mantiene su validación
defensiva. Tras agregar se limpia sólo la personalización y vuelve a `products` para la misma
categoría/valor; los productos sin grupos siguen entrando directamente al carrito.

## 43. AIA-001 — asistente administrativo de conocimiento y configuración

El asistente vive exclusivamente en `apps/admin-web` y su disparador sustituye el botón decorativo
`FileText` del encabezado por `UserRound`; el avatar conserva su autoridad de perfil. La UI envía
consultas a `/api/v1/admin-ai/proposals`. Una respuesta de conocimiento queda `DRAFT`; sólo una
salida de proveedor que supere el contrato backend puede quedar `READY_FOR_REVIEW`.

El acceso frontend está además gobernado por `VITE_ADMIN_AI_ASSISTANT_ENABLED`, una compuerta de
build separada y deshabilitada salvo valor exacto `true`. Con la compuerta apagada `AdminLayout` no
renderiza `UserRound`, no monta `AdminAssistantPanel` y tampoco monta `AdminProposalReview` aunque
la URL contenga `admin_ai_proposal`. El perfil permanece disponible. Esta suspensión de superficie
no cambia permisos, persistencia ni la frontera backend y no autoriza habilitar el proveedor.

`AdminAiService` separa cuatro autoridades:

1. `CanonicalKnowledge`: allowlist versionada de reglas y referencias PRD/SDD para organización,
   catálogo, pedidos, recetas, inventario, caja, permisos, auditoría y operación.
2. `AdminAiProvider`: adaptador backend opcional, deshabilitado por defecto, con JSON Schema estricto,
   temperatura cero, timeout finito y transporte inyectable para pruebas sin red.
3. `ProposalValidator`: normaliza una única acción allowlist, comprueba evidencia textual para cada
   valor material, IDs/ownership/estado, fuentes conocidas y construye snapshot actual, propuesta,
   advertencias, ruta de revisión y fingerprint del contexto.
4. `ProposalApplier`: en aceptación vuelve a autenticar, exige el permiso canónico de la acción,
   bloquea/relee la propuesta, verifica estado, expiración, fingerprint e idempotencia y delega a
   `create_product`, `update_product`, `create_inventory_item`, `create_modifier_group`,
   `create_modifier_option` o `update_product_recipe_versioned`. El modelo nunca recibe un puerto de
   escritura ni controla commits.

La propuesta contiene una sola acción para que la transacción del servicio canónico siga siendo la
unidad atómica; configuraciones compuestas se expresan como una secuencia explícita de propuestas.
Estados: `DRAFT -> READY_FOR_REVIEW -> APPLIED|REJECTED|EXPIRED`. No hay regreso a un estado anterior.
Replay de la misma aceptación devuelve el resultado persistido; otra clave falla. Un fingerprint
distinto produce `admin_ai_proposal_stale` y cero escritura. Rechazo y expiración son terminales.

Persistencia aditiva `admin_ai_proposals`: organización, sucursal opcional, proponente, estado,
fingerprint, payload validado sin prompt/transcript, expiración, revisor, clave idempotente, resultado
y timestamps terminales. La auditoría registra creación de respuesta/propuesta, rechazo y aplicación
con tipo de acción y fuentes, sin prompt, secreto ni contenido completo. El downgrade se bloquea si
existe historia.

El contexto externo se limita a reglas allowlist y proyecciones mínimas de catálogo: IDs, nombres,
SKU/estado/versiones, grupos, unidades e insumos con su estado. Se excluyen tablas de clientes, usuarios,
roles, pedidos, pagos, caja, compras, producción, inventario físico y auditoría. Una respuesta local
cuando el proveedor está apagado puede orientar con fuentes canónicas, pero conserva `DRAFT`, un
warning explícito y un `change_set` vacío.

Antes de invocar al proveedor, `AdminAiService` clasifica las consultas de diagnóstico de precios.
`product_sale_price` usa `price_versions.price_cents`; `inventory_purchase_price` usa una presentación
de compra activa y el mismo resolver efectivo de precio/historial por sucursal definido en §58.1;
`inventory_average_cost` usa el estado de costo por
sucursal, almacén e insumo. “Insumos sin precio” no selecciona ninguna de esas autoridades: se
responde de forma determinista con una pregunta que presenta las tres opciones, queda `DRAFT`, no
invoca al proveedor y no genera `change_set`. Una intención explícita cuya proyección todavía no
forme parte del contexto allowlist también falla cerrada como orientación local. Esta frontera evita
que el modelo trate productos sin precio de venta como si fueran insumos o convierta ausencia de
presentación en costo promedio cero. Los IDs técnicos se conservan sólo en campos estructurados para
validación y navegación; en el MVP, `answer`, `questions` y `warnings` rechazan cualquier UUID en vez
de intentar inferir si está acompañado por una etiqueta legible.

Los predicados de diagnóstico son exactos. Un producto está **sin precio de venta** cuando no tiene
una única versión vigente (`valid_to IS NULL`) con `price_cents > 0`; más de una versión vigente es
un conflicto de integridad separado, no un faltante. Un insumo está **sin precio de compra** cuando
no tiene al menos una presentación activa, de proveedor activo, con precio efectivo positivo para la
sucursal: último historial/proyección de esa sucursal o, si nunca compró, baseline corporativo
identificado. Nunca lee `purchase_presentations.last_net_price` global como si fuera una compra local;
precio cero no se interpreta como cotización utilizable. Un insumo está **sin costo promedio calculado**
para un alcance cuando no existe `inventory_cost_states` de su sucursal/almacén con `last_cost_at`
informado; `average_unit_cost = 0` con recepción confirmada puede ser un costo real y no se clasifica
por sí solo como faltante. La ausencia parcial entre almacenes se reporta por almacén y no se agrega
como una certeza de toda la sucursal.

`AIA-002B` habilita dos proyecciones internas deterministas, separadas del `context` serializado al
proveedor. Ambas exigen sucursal y filtran catálogo corporativo más registros cuyo
`source_branch_id` coincida; nunca agregan insumos exclusivos de otra sucursal.
`missing_purchase_price` selecciona insumos activos sin una presentación activa de
proveedor activo con precio efectivo positivo resuelto para esa sucursal/baseline; cuando hay sucursal, un término explícitamente
deshabilitado excluye ese proveedor, mientras que la ausencia de términos conserva la disponibilidad
corporativa vigente. `missing_average_cost` exige sucursal, almacén activo e `inventory.read`, y
selecciona insumos activos sin `inventory_cost_states.last_cost_at`. Ninguna proyección lee o devuelve
`quantity_on_hand`, `average_unit_cost`, `last_unit_cost`, contactos, documentos, movimientos o
historial detallado.

Crear, recuperar o rechazar una respuesta diagnóstica revalida la autoridad indicada por
`diagnostic.kind` y el `branch_id` persistido. `missing_purchase_price` usa `purchases.read` con la
compatibilidad canónica existente (`purchases.read`, `purchases.manage`, `catalog.manage` o
`admin.manage`); no introduce un grant nuevo. `missing_average_cost` exige el grant independiente
`inventory.read`: conocer el UUID y conservar `catalog.manage` no permite leer ni mutar ese
lifecycle después de revocarlo.

El resultado queda `DRAFT`, `change_set` vacío y `external_provider=false`. Su bloque estructurado
`diagnostic` contiene `kind`, alcance técnico, conteo total, truncamiento y hasta 100 filas ordenadas
por nombre/SKU con `id`, nombre legible, SKU y unidad base. El texto visible resume el conteo y como
máximo diez etiquetas; UUIDs almacenados erróneamente como nombre o SKU se sustituyen por una etiqueta
segura. La proyección no entra al fingerprint de propuestas aplicables: cambios de compras o costo no
invalidan propuestas de catálogo ajenas, y el diagnóstico nunca puede aceptarse.
El total y las filas acotadas se resuelven en una sola sentencia mediante conteo de ventana, para que
PostgreSQL no pueda mezclar snapshots distintos entre un `COUNT` y un `SELECT` concurrentes.

`AIA-002C` añade aclaración conversacional sin tabla nueva ni persistencia de prompt/transcript.
`AdminAiPromptRequest` admite `parent_proposal_id` y una `clarification_choice` opcional. El servicio
recupera la propuesta padre sólo dentro de la misma organización y actor, exige que sea `DRAFT`, no
terminal ni expirada, y que su sucursal coincida con el turno actual. El payload JSON conserva sólo
el enlace padre, número de turno y opciones canónicas no materiales. Para una aclaración de precio
de insumos, las únicas opciones ejecutables son `missing_purchase_price` y `missing_average_cost`;
una respuesta libre como “de compra” se resuelve contra esas opciones. Respuestas que no determinen
una sola opción producen otro turno `DRAFT`, nunca una inferencia ni una llamada externa. React
mantiene el transcript visible sólo durante la sesión del modal, conserva el compositor y marca la
consulta como pendiente de aclaración hasta recibir diagnóstico o propuesta revisable. Cada turno
se audita como una propuesta nueva y vuelve a ejecutar permisos; conocer un ID padre no amplía
alcance ni permite aceptar un diagnóstico. La autorización usa la sucursal real del turno. El padre
se selecciona `FOR UPDATE` y, al crear el hijo en la misma transacción, se consume adelantando su
expiración; así revisión y continuación se serializan y un mismo padre no produce dos ramas ni evade
el límite de cinco turnos. Para aclaraciones genéricas React reenvía como `conversation_context` sólo
los mensajes anteriores del usuario, máximo cuatro y únicamente en tránsito; Python combina ese
contexto efímero con la pregunta pendiente autenticada, pero no lo guarda en payload ni auditoría.
Una opción estructurada no ofrecida falla cerrado. Cerrar el modal limpia mensajes e invalida una
respuesta HTTP tardía antes de que pueda repoblar el estado local. Cada continuación exige una UUID
`conversation_idempotency_key`, incluida sólo en el metadato no sensible `conversation` del hijo. Si
el padre ya fue consumido y existe un hijo del mismo actor, sucursal, padre y clave, el servicio
devuelve ese hijo sin crear otro; una clave distinta continúa fallando cerrado. React conserva la
misma clave después de un error de transporte y un guard síncrono impide dos envíos simultáneos.
Antes de devolver un replay, Python vuelve a exigir el permiso específico del diagnóstico
(`purchases.read` o `inventory.read`); la idempotencia no congela permisos revocados.

Errores explícitos: `admin_ai_disabled`, `admin_ai_provider_unavailable`,
`admin_ai_provider_invalid_response`, `admin_ai_prompt_invalid`, `admin_ai_source_unknown`,
`admin_ai_change_set_invalid`, `admin_ai_evidence_missing`, `admin_ai_reference_invalid`,
`admin_ai_conversation_invalid`, `admin_ai_conversation_scope_mismatch`,
`admin_ai_conversation_context_required`,
`admin_ai_conversation_idempotency_required`,
`admin_ai_proposal_not_found`, `admin_ai_proposal_not_ready`, `admin_ai_proposal_expired`,
`admin_ai_proposal_stale` e `idempotency_conflict`. Todos fallan antes de una escritura de dominio.

La liberación ejecuta concurrencia y migración en una base PostgreSQL aislada `aia001_*`; el test no
lee `DATABASE_URL`. Los eventos `admin_ai_proposal` y `admin_ai_review` registran resultado, IDs
técnicos, modo de proveedor, decisión, estado, tipo de acción o código de error, pero omiten prompt,
transcript, secreto e idempotency key. El despliegue entra con el flag apagado; habilitación de
staging, credencial y canary son acciones operativas separadas. Ante proveedor inestable o conflicto
inesperado se apaga el flag sin revertir la migración ni borrar historia.

## 44. ROOT-LANDING-001 — portada pública de escritorio y acceso móvil al menú

La portada vive aislada en `apps/landing-web` como HTML, CSS, JavaScript y medios estáticos. No
importa clientes API, sesión, permisos ni código de Admin, POS, KDS o `mobile-web`. Su build copia
únicamente esos recursos a `dist`, y las imágenes y scripts se sirven bajo `/landing-assets/` con la
misma contención canónica que impide escapar de su raíz estática. Un recurso inexistente devuelve
`404`; nunca recibe el `index.html` como fallback de SPA.

`GET /` es la única ruta que selecciona experiencia por dispositivo. `Sec-CH-UA-Mobile: ?1` tiene
precedencia como señal explícita; cuando no está presente, una allowlist acotada de agentes de
teléfono cubre iPhone, iPod, Android con marca `mobile`, Windows Phone, BlackBerry y Opera Mini. Una
señal desconocida conserva la portada de escritorio. La variante móvil responde con redirección
temporal `307` a `/menu/`; la variante de escritorio entrega `landing-web/index.html`.

Ambas respuestas declaran `Cache-Control: no-store`, `Vary: Sec-CH-UA-Mobile, User-Agent` y
`Accept-CH: Sec-CH-UA-Mobile`, evitando que un proxy reutilice una variante para otro dispositivo.
El `<head>` de la portada contiene una salvaguarda equivalente antes de preloads y estilos para
teléfonos que no hayan comunicado la señal al primer request. Esa salvaguarda sólo usa capacidades
del navegador para navegación y no obtiene autoridad sobre sesión o rutas.

Las rutas `/menu/`, `/admin/`, `/pos/`, `/kds/`, `/api/` y `/health/*` conservan sus manejadores y
contratos actuales. Los enlaces de la portada hacia aplicaciones internas son relativos al mismo
origen. No hay migración, variable productiva nueva, escritura de datos ni cambio de autenticación.
La reversión consiste en restaurar el HTML mínimo de la raíz y retirar el paquete/copia estática de
la imagen; las aplicaciones operativas y la base de datos no requieren compensación.

## 45. MOBILE-UPSELL-001 — venta cruzada determinista y acotada por sucursal

`POST /api/v1/public/order-upsell-recommendations` conserva una frontera de sólo lectura y recibe
`current_product_ids`, `branch_id` y el `customer_id` opcional heredado. Para la superficie pública,
la ausencia o invalidez de sucursal falla cerrada con `recommendations: []`. La proyección canónica
del catálogo POS es la autoridad de producto, precio y disponibilidad; el recomendador no consulta
un catálogo paralelo ni puede crear o modificar líneas del carrito.

La clasificación prioriza `station`: `drinks`, `bar` y `barra` son bebida; `kitchen`, `cocina` y
`food` son alimento. Sólo si la estación no es concluyente se usan categorías completas normalizadas,
nunca subcadenas del nombre. Estaciones o categorías desconocidas quedan fuera del ranking. La
generación de candidatos excluye el carrito y aplica el complemento de categoría. Una coocurrencia
requiere al menos dos pedidos no cancelados; se ordena por pedidos distintos descendentes y por ID
para desempate. Para carritos de una sola categoría, si no basta la coocurrencia se permite
popularidad histórica de la categoría complementaria dentro de la sucursal. El carrito mixto no usa
ese fallback. Sin evidencia se retorna una lista vacía.

El frontend no reclasifica ni completa la respuesta. Al cambiar carrito o sucursal limpia el estado
anterior antes de solicitar nuevas sugerencias; una respuesta vacía, inválida o un error de transporte
mantiene oculto el carrusel. Este fallo no bloquea el formulario, no cambia totales y no participa en
la creación de la intención pública. No se agrega proveedor externo, migración, variable productiva
ni dependencia; la reversión restaura únicamente el selector anterior.

## 46. ADMIN-RETRO-001 — catálogo administrativo con imagen moderna Kiwi

### 46.1 Presentación aislada de administración

`admin-web` conserva React, rutas y componentes existentes. Su raíz identifica el tema
`data-admin-modern`; el marcador retro queda desactivado. Los tokens y selectores se limitan
a esa aplicación, incluidos diálogos
renderizados fuera del contenedor principal. No se alteran tokens de los paquetes compartidos
ni hojas de estilo POS/KDS/mobile desde este tema específico. La fase visual compartida vigente
de §42 se aplica por encima de este tema: conserva superficies claras y texto oscuro, sustituye
los acentos Kiwi por escala de grises y usa fuentes de sistema.
Los colores no sustituyen etiquetas, iconos ni mensajes de estado; el texto conserva contraste
WCAG AA de al menos 4.5:1. Se fuerza el tema claro de Admin incluso con preferencia oscura del SO.

El escritorio conserva encabezados compactos, bordes discretos, radios y tipografía moderna
de Kiwi con fallback de sistema. Las tablas mantienen encabezados, números tabulares
y una selección visible. La barra de navegación permanece clara; errores y avisos incluyen
texto, no sólo icono o fondo. Foco visible, etiquetas asociadas, navegación por teclado,
estados de carga/error/vacío y acciones en 390, 768 y 1440 px forman parte del contrato.
La vista estrecha puede desplazar una tabla en su propio contenedor, nunca ocultar los controles.

El listado principal inicia en Catálogo y Menú y termina con Administración, Agentes y Punto de
Venta POS. Agentes conserva `/` y su coincidencia `/overview`; POS conserva el handoff canónico.
Configuración y Cerrar sesión permanecen en el pie; el menú colapsado conserva nombres accesibles.

La reversión de presentación retira el tema administrativo sin migración de datos. Los flujos
funcionales conservarán la autoridad Python para cálculos; la UI sólo captura valores,
presenta resultados del servidor y confirma operaciones tras respuesta persistida.

### 46.2 Contratos administrativos complementarios

Nuevas rutas versionadas bajo `/api/v1/admin-catalog`, con autenticación central real y
validación estricta en frontera y dominio. Errores de dominio explícitos. No aceptan actor
de un cuerpo JSON ni scope organizacional proporcionado por el cliente como autoridad.

| Ruta | Contrato |
|---|---|
| `GET /category-priorities` | Categorías activas y dos secuencias completas independientes, más versión de edición |
| `PUT /category-priorities` | `catalog.manage`, secuencias de IDs sin repetidos/omisiones/IDs ajenos, versión esperada y auditoría |
| `POST /recipes/bulk-preview` | Misma autorización de receta canónica; destinos, alcance y composición; devuelve diferencias, versiones esperadas y huella del contenido normalizado |
| `POST /recipes/bulk-apply` | Misma captura revisada, huella de preview, versiones esperadas e Idempotency-Key; nuevas versiones y resultado persistido del lote |
| `GET /stock-thresholds?branch_id=...` | Lectura autorizada de inventario del único almacén canónico; insumos, umbrales y comparación Python con stock canónico |
| `PUT /stock-thresholds/{item_id}` | `catalog.manage`, acceso a sucursal, cantidades decimales exactas, versión esperada y auditoría |
| `DELETE /stock-thresholds/{item_id}` | Retiro de configuración con alcance, versión esperada y auditoría; no elimina movimientos |
| `GET /items/{item_id}/recipe-usages?branch_id=...` | Lectura de recetas, usos directos de recetas efectivas activas; el alcance central sólo se permite al actor corporativo |

Persistencia aditiva mediante una revisión después de `0064_add_branches_google_review_url`.
Prioridades viven en configuración propia de Admin, separada del `display_order` comercial
existente: así la personalización no modifica POS. Umbrales se identifican por organización,
sucursal, almacén e insumo; restricción única, revisión monotónica y NUMERIC(18,6) para cantidades.
Los umbrales admiten como máximo seis decimales y doce dígitos enteros; se rechazan valores
no representables y precisión excedente, sin redondear silenciosamente ni propagar errores Decimal.
La proyección usa la consulta canónica de stock y no introduce una fórmula de saldo alternativa.

El comando masivo bloquea los productos destino en orden estable, comprueba permisos y versión
activa de todos y sólo entonces retira versiones activas e inserta nuevas recetas, componentes,
resultado idempotente y auditoría en una sola transacción. Reutiliza normalización de componentes
y semántica de versionado canónicas, sin llamar en bucle una función que haga commit por producto.
La vista previa no escribe recetas ni reservas. Cambiar captura o destinos invalida el preview;
el servidor recomputa su huella y valida versiones, nunca confía en totales de cliente.
Replay de la misma clave, actor y payload devuelve resultado original; clave usada con otro
contenido o actor falla. La autorización vigente se comprueba también al repetir el comando.
Rollback ante un fallo inyectado no deja un subconjunto aplicado. PostgreSQL serializa writers
con locks y SQLite conserva atomicidad mediante transacción de escritura; las pruebas cubren
ambos dialectos. Los históricos y snapshots nunca se recalculan por esta operación.

Los importes y cantidades viajan como representaciones exactas; Python Decimal es autoridad.
Rechazar NaN/infinito, unidades ajenas/incompatibles, rendimientos no positivos, merma fuera del
rango y cuerpos desconocidos. La UI no implementa fórmulas de merma, stock o costo.
La consulta inversa filtra recetas efectivas antes de filtrar componentes para evitar mostrar
la receta central cuando una local distinta la sustituye. No devuelve costos ni PII.

El downgrade retira únicamente tablas/índices nuevos de configuración y comandos del paquete;
no destruye versiones de recetas creadas en tablas canónicas, ni pedidos o ledger. Antes de un
rollback productivo se conserva auditoría/resultados de comandos; no se autoriza ejecutar una
migración productiva en este trabajo. La migración y su reversión se prueban con bases locales
aisladas. Las configuraciones de 46.2 no cambian eventos offline ni añaden dependencias críticas.

### 46.3 Preguntas operativas

1. ¿Qué lote se aplicó completo, quién lo ejecutó y en qué alcance? Auditoría de comando y
   versiones destino, resultado `success`/`replay` y correlation ID, sin payload sensible en logs.
2. ¿Qué impidió aplicar un cambio o hizo obsoleto su preview? Código estable de conflicto,
   autorización o validación; ninguna salida de error declara éxito parcial.
3. ¿La alerta proviene de un umbral vigente y de qué lectura? Revisión de configuración,
   sucursal/almacén autorizados y fecha de consulta en la respuesta; no se persiste otro saldo.
4. ¿Cuánto tarda una consulta de usos o un lote? Duración y resultado del servicio, sin nombres
   de productos/insumos ni identificadores de alta cardinalidad como etiquetas de métricas.

### 46.4 Composición fija de combos

Concreta PRD-FR-010/242 y BDD-SC-004. La decisión de alcance de esta iteración es composición
fija con precio propio, basada en la tabla de componentes de SR-HU-14 y el escenario canónico
de estaciones. No se infieren elecciones ni sustituciones de la captura vacía del referente.

La composición es una entidad versionada, separada de la receta de insumos del producto:
cabecera por producto combo y alcance, versión, vigencia, actor y auditoría; componentes por
producto vendible, cantidad positiva de unidades enteras validada con Decimal y orden.
Se conserva la semántica existente de unidades de productos y tareas (`quantity` entero);
una fracción se rechaza al configurar la composición, aunque multiplicarla por algún pedido
produjera un entero. Esto no restringe cantidades fraccionarias de insumos en recetas.
El alcance local prevalece sobre el
corporativo. El comando exige versión esperada e idempotencia y valida pertenencia, vigencia,
duplicados y ausencia de ciclos/anidación antes de escribir. El precio permanece en
`price_versions` del producto combo; los componentes no agregan líneas cobrables autónomas.

La aceptación expande la composición efectiva en snapshots vinculados a la línea original:
identidad y versión de composición, producto componente, cantidad, estación y receta efectiva.
Cada tarea de producción queda enlazada inequívocamente a su snapshot de componente por
identidad persistida. Nombre y estación son atributos descriptivos y nunca una clave de enlace:
dos productos con el mismo nombre y estación conservan consumos y compensaciones distintos.
Python calcula cantidades y consumo exactos; la reserva y las tareas se crean en la misma
transacción de aceptación. La receta del combo no se usa como atajo para ocultar los productos
componentes. La producción y la comanda conservan su identificación y estación; empaque no
libera una línea incompleta. Los cambios de catálogo posteriores no cambian esos snapshots.

Edición, reapertura y cancelación reutilizan el estado canónico y las compensaciones vigentes;
deben probarse contra los snapshots sin liberar dos veces, recalcular con recetas posteriores
ni duplicar importes, tareas o movimientos. SQLite operativo y PostgreSQL central deben
conservar la misma expansión e identidad durante replay/sincronización. La migración es aditiva;
el rollback no elimina snapshots utilizados por pedidos y debe rechazar una reversión que no
pueda conservar su interpretación. No se modifica la apariencia de POS/KDS/móvil.

Contrato administrativo versionado:

- `GET /api/v1/products/{product_id}/composition?branch_id=...`: usuario con `recipes.manage`
  y alcance autorizado; devuelve producto, alcance solicitado, `expected_version` de ese
  alcance (0 si no hay cabecera local), `current_composition` y `effective_composition`.
  En corporativo se exige autoridad de organización; la omisión de sucursal significa ese
  alcance explícito. Ausencia de composición es null, no un error de transporte.
- `PUT /api/v1/products/{product_id}/composition`: mismo permiso, `Idempotency-Key` obligatorio;
  cuerpo estricto con `branch_id`, `expected_version` y `components` de `product_id`/`quantity`
  como cadena decimal exacta de unidades enteras. No admite actor, organización, precios,
  costos ni IDs de snapshot aportados por el cliente. Respuesta con nueva versión y componentes
  legibles (nombre/SKU), cantidades serializadas como texto y precio canónico informativo.
- Un producto es combo por su composición efectiva activa, no por un precio, nombre o SKU
  especial; no se introduce un estado mutable paralelo en products. El catálogo expone esta
  relación cuando el consumidor la necesita. La UI administrativa presenta el editor junto al
  producto y conserva el borrador si la versión esperada entra en conflicto.
- La lectura distingue versión del alcance solicitado y composición heredada para que crear
  una primera sustitución local no envíe por error la versión de la cabecera corporativa.
- Tras un conflicto de versión, el editor conserva el borrador y permite consultar y comparar
  la composición vigente. Sólo una revisión explícita del usuario habilita reintentar ese
  borrador con la nueva versión esperada; no hay sobrescritura ni reintento automático.

Alcance de entrega acordado el 2026-09-18: ADMIN-RETRO-001 implementa el recorrido online.
La operación de pedidos offline y su sincronización quedan para un incremento posterior; las
pruebas SQLite/PostgreSQL de esta entrega no acreditan el transporte offline de pedidos.

## 47. ORD-OFF-001 — pedidos operativos locales y reconciliación

### Política de cierre aprobada

El cierre operacional central toma el mismo lock estable de sucursal que la adquisición de lease,
antes del lock de turno. Una concesión ACTIVE bloquea el cierre con
`offline_orders_close_requires_handoff`, aunque haya caducado: central no conoce comandos aún
locales. El gateway debe congelar escrituras, drenar todos los comandos y devolver autoridad con
evidencia verificada antes de permitir cierre. Conflictos o acuses faltantes conservan el bloqueo.
No se añade cierre offline ni cierre forzado ni corrección automática de historia.

### 47.1 Autoridad y recorrido

Incremento R3 autorizado al retomar pedidos offline después de ADMIN-RETRO-001. Conserva PRD180–189,
BDD001/002 y BDD501. Un gateway operativo coordina las cajas y KDS de su sucursal. Con operación
local activada, los comandos del pedido se envían siempre al gateway, también con internet; la nube
recibe su reconciliación. Un timeout de escritura nunca dispara un segundo POST alternativo a nube.
La creación POS ya significa ACCEPTED: reserva y tareas se generan una vez en create_local_order;
no se encadena accept_pending_order al crear un pedido POS.

La concesión de autoridad identifica un solo gateway por sucursal y un `lease_epoch` persistente.
Mientras exista esa autoridad, la nube rechaza escrituras directas que compitan con ella. Caducar
la concesión impide nuevas aceptaciones; no habilita otro gateway automáticamente. La devolución
o recuperación explícita de autoridad requiere reconciliar su evidencia pendiente. No se ofrece
alta disponibilidad de gateways mediante un vencimiento de reloj.

El dominio Python canónico calcula precios, modificadores, combos y consumo con Decimal/enteros.
SQLite WAL conserva pedido, snapshots, tareas, pagos, auditoría, resultado y outbox en una transacción.
No se aceptan totales, costos, saldos ni filas SQL calculadas/enviadas por el navegador como autoridad.
Los servicios existentes reciben control explícito de commit para formar parte de esa unidad de
trabajo; el comportamiento online por defecto conserva su commit actual.

### 47.2 Catálogo congelado y ejecución determinista

La captura selecciona explícitamente las columnas del contrato de cada tabla del bundle;
en particular conserva `users.authorization_version` aunque las lecturas implícitas de usuarios
la omitan por compatibilidad de expansión. No sintetiza una versión 1 durante la hidratación.
La semilla sigue sin transportar credenciales y el lector conserva el rechazo de filas incompletas.

La API emite y conserva un bundle inmutable, versionado y limitado a la sucursal/dispositivo:
productos y disponibilidad, categorías, precios, modificadores, recetas/componentes/unidades,
composiciones de combos y costos canónicos. Su manifiesto incluye schema version, hash, emisión y
caducidad de dos horas. El bootstrap operacional incluye sólo las identidades/permisos mínimos y
turnos autorizados necesarios; nunca contraseñas, claves privadas, credenciales de otros dispositivos
ni catálogos/datos operativos de otra organización/sucursal. El gateway verifica origen/firma/bindings
y no sobrescribe evidencia operacional al actualizar catálogo.

La reconciliación usa el bundle almacenado por el servidor, no un bundle aportado por el cliente.
La caducidad de dos horas limita nuevas aceptaciones, no elimina el derecho a reintentar un comando
aceptado dentro de su vigencia. Para una primera ejecución, el servidor comprueba esa vigencia
histórica y vuelve a validar permisos, dispositivo y turno actuales. La recuperación de un acuse
ya persistido sigue la frontera de transporte e intención exacta de §58.3.
La fecha de aceptación no puede superar el reloj UTC central al reconciliar: un reloj local
adelantado deja el comando pendiente para reintento, sin ejecutar efectos futuros ni alterar su
fecha firmada. No se introduce una tolerancia temporal implícita.
Las lecturas de precio/receta se hacen mediante un contexto explícito de catálogo; escrituras y
revalidación de permisos/turno usan la sesión operacional. Un contexto por comando proporciona
accepted_at y UUIDv7 deterministas para pedido, líneas, tareas, snapshots y movimientos. No se
monkeypatchean funciones globales. Cada ID deriva del command_id y contador interno de ejecución;
el mismo comando produce las mismas identidades en SQLite y PostgreSQL.

El folio local se conserva al sincronizar. Es una cadena de hasta64 caracteres formada por código
de sucursal y caja normalizados/acotados, UUID del comando de creación sin guiones y secuencia local
persistida. El UUID completo evita colisiones incluso entre gateways o después de restaurar una
copia; la secuencia se asigna dentro de la transacción local. Un replay reutiliza el folio original.

### 47.3 Frontera, secuencia y conflictos

El protocolo de pedidos y sus grants son distintos del protocolo cash v1/grant v2 de PCO-008.
Los formatos por defecto siguen siendo caja v2/pedidos v3; la activación explícita de §58.3 añade
caja v3/pedidos v4 con versión de autorización firmada, conservando verificadores legacy estrictos.
El grant de pedidos firmado vincula actor, organización, sucursal, dispositivo, bundle, hash y época de
autoridad. Cada comando incluye además una firma Ed25519 del gateway sobre su sobre canónico;
la clave pública se registra al adquirir autoridad y no cambia dentro de una época. El encadenado
de hashes comprueba causalidad, pero no sustituye esa autenticación del dispositivo.
La allowlist comprende creación/aceptación POS, pago, transición KDS, entrega, edición y cancelación
según las reglas y permisos canónicos existentes. No amplía apertura/cierre de caja, cortes,
compensaciones administrativas o proveedores externos offline. Los contratos de payload son
estrictos y rechazan actor/alcance/resultados derivados aportados en el cuerpo.

Cada comando incluye schema/command type, identidad, intención idempotente, actor autenticado,
org/branch/device, accepted_at, grant firmado, bundle ID/hash, aggregate ID, secuencia y predecesor.
El grant limitado a dos horas contiene sólo capabilities autorizadas; el dispositivo transporta
comandos pero no concede permisos humanos. Para nuevas ejecuciones, firma, ventana, binding y
capability se verifican local y centralmente; central valida actor/permiso vigente y estado de
turno/caja. Un acuse mínimo confirmado no concede una ejecución nueva ni permiso humano: §58.3
define el transporte autenticado y la conservación de intención requeridos para recuperarlo.

Reconciliación serializada por agregado y clave idempotente: dominio + inbox + evento + auditoría +
checkpoint forman una sola transacción PostgreSQL. Una confirmación perdida devuelve el resultado
persistido; cambiar intención bajo la misma clave es conflicto. Comandos posteriores esperan al
predecesor. Un conflicto estable queda visible y bloquea sus descendientes, sin borrar el resultado
local, compensar automáticamente ni impedir que otros pedidos independientes se reconcilien.
Un predecesor todavía ausente es transitorio y se reintenta; un hash incompatible o predecesor
en conflicto produce un rechazo durable. Fallos de autenticidad o bundle no confiable nunca
se convierten en evidencia aceptada por el inbox. La base exige checkpoint, secuencia y época
positivos y estados CONFIRMED/CONFLICT. La reversión de la migración se bloquea si existe evidencia
de bundles, concesiones, grants o comandos; no borra historia para habilitar un downgrade.
Turno cerrado, permiso revocado o versión operacional divergente generan conflicto revisable;
no se cambian saldos ni historia para forzar concordancia.

### 47.4 Operación, interfaz y recuperación

POS/KDS muestran operación local y estados pendiente, confirmado, conflicto y gateway no disponible.
Mantienen claves y borradores ante timeout. La descarga/actualización del catálogo requiere conexión;
no se fabrica éxito sin catálogo/grant válidos ni se procesa fuera de la ventana de dos horas.
Los recursos de aplicación necesarios para recargar POS/KDS quedan disponibles offline; no se
cachean respuestas autenticadas ni tokens como recursos públicos. KDS e impresión usan identidad y
snapshots locales; el acuse de impresión conserva la semántica canónica y no se duplica al sincronizar.

El runtime conserva loopback por defecto. Acceso LAN requiere configuración explícita, TLS y origen
exacto, credencial/grants acotados y protección de archivos; no abre interfaces de red implícitamente.
Instalación, certificados, aprovisionamiento y rollout real permanecen fuera de la autorización de código.
Reinicio recupera comandos en vuelo y reintenta con backoff; no pierde aceptaciones ya persistidas.

Preguntas operativas: ¿qué pedido sigue pendiente y por qué? ¿qué stream está bloqueado por conflicto?
¿se repite un comando sin duplicar efectos? ¿hay catálogo/grant vigentes y conectividad con la nube?
Estado local, antigüedad del backlog, códigos estables y checkpoints contestan esas preguntas; logs
redactados omiten grants, credenciales, datos de cliente y payloads completos.

### 47.5 Renovación y devolución explícita de autoridad

Antes de devolver autoridad, el gateway congela nuevas aceptaciones con un estado durable leído
por cada writer dentro de su transacción SQLite. El worker continúa drenando el outbox. Con todos
los comandos confirmados fija un manifiesto firmado que incluye dispositivo, sucursal, época,
identidad del handoff, watermark y la relación íntegra de comandos, hashes y secuencias de esa
época. Central comprueba sus checkpoints confirmados, identidad, firma, ausencia de huecos y
concordancia exacta con su inbox bajo
lock de sucursal; confirma recibo, auditoría y RELEASED en una transacción. Un conflicto o una
confirmación faltante impide devolver autoridad. La pérdida de ACK deja el gateway congelado;
reintentar el mismo handoff devuelve el recibo persistido sin reabrir escritores.

La recuperación explícita desde RELEASED incrementa la época; conserva la evidencia y clave
pública de la época anterior. Vencimiento solo nunca autoriza un segundo gateway. El mismo
dispositivo puede renovar explícitamente su concesión ACTIVE, incluso vencida, sin transferirla;
necesita catálogo y grants nuevos vigentes antes de aceptar más comandos.

La renovación verifica y prepara un bundle antes de cambiar el activo, con escrituras congeladas
y comandos locales confirmados. Conserva pedidos abiertos, snapshots, pagos, movimientos, auditoría
y outbox; no reinicializa SQLite. Actualiza referencias y seed autorizado, y publica el catálogo
con recuperación durable ante reinicio. Los pedidos existentes mantienen sus snapshots, sin
recalcular precios ni consumos por el cambio de catálogo. Nuevos comandos usan sólo el bundle y
grants activos. Impedir renovar por tener pedidos abiertos provocaría un bloqueo irrecuperable
al caducar el catálogo; por ello los pedidos abiertos no impiden la renovación segura.

La evidencia order v3 cubre pedidos y sus cobros; no se presenta como recibo de movimientos manuales
cash v1. El procedimiento local verifica además que el outbox cash no conserve pendientes ni
conflictos antes de devolver autoridad para el cierre, manteniendo sus firmas y recibos separados.


Límite de confianza de la devolución: la firma del dispositivo atesta que el gateway congeló
su admisión y enumeró toda su cola local. La nube verifica la firma, la secuencia y la igualdad
exacta con su inbox confirmado; no demuestra la inexistencia de comandos nunca comunicados.
Un dispositivo o clave privada comprometidos pueden omitir un sufijo local y mentir sobre esa
completitud. Exigir un contador central antes de cada aceptación impediría aceptar sin conexión.
Este protocolo presupone gateway y almacenamiento íntegros, clave privada protegida y devolución
operada sobre esa misma instancia; el compromiso o pérdida del almacenamiento requiere incidente
y conciliación supervisada, nunca borrado de SQLite ni liberación automática por caducidad.

La publicación sincroniza el archivo de catálogo y el bundle antes de completar REFRESHING;
en POSIX también sincroniza el directorio después de cada reemplazo. Python no expone fsync de
directorio portable en Windows: allí se mantiene reemplazo atómico y recuperación por journal,
pero no se acredita resistencia a toda pérdida eléctrica del filesystem. La prueba de despliegue
sobre el sistema y almacenamiento reales debe cubrir ese riesgo antes de activar una sucursal.

## 48. ADMIN-PROD-001 — configuración confiable y progresiva de productos

### 48.1 Autoridad, alcance y lenguaje

Productos es un catálogo corporativo. `catalog.manage` autoriza la escritura y el backend resuelve
organización, actor y permisos; el navegador no puede afirmar esos valores. La sucursal seleccionada
se usa únicamente para consultar receta efectiva, disponibilidad y vista previa POS. No se crea una
excepción de disponibilidad ni se modifica una receta al guardar los datos generales del producto.

La interfaz presenta un selector de productos desplegable en la parte superior, con búsqueda y
filtro de grupo; al seleccionar, el detalle utiliza todo el ancho disponible. Cambiar de producto
durante una edición o alta exige confirmar el descarte; cancelarlo conserva selección y borrador.
La barra de acciones y las secciones visibles conservan el recorrido familiar de seis pestañas:
**Principal / Varios**, **Receta**, **Precios promoción**, **Imagen de producto**,
**Monedero electrónico** y **Combo / Paquete fijo**. Se renderizan como un
único `tablist` semántico paginado: las flechas y los indicadores cambian únicamente el subconjunto
de pestañas visible, mientras teclado o activación explícita seleccionan el panel. El componente
calcula dos, tres o hasta cuatro cápsulas por página según el ancho, conserva la sección activa al
redimensionar y anuncia la página sin exponer contenido activo oculto.

Una sección sólo presenta controles editables cuyo valor pueda leerse nuevamente desde una fuente
canónica. Impuesto, unidad de venta, modalidades de servicio, favorito, código de barras, precio
abierto, conteo de comensales, cargo adicional, comisión, precios por canal, monedero y comentarios
de preparación no se envían ni se anuncian como guardados hasta que una especificación posterior
defina su autoridad, alcance y persistencia. Ocultarlos o marcarlos explícitamente como no
disponibles es preferible a una falsa confirmación. El editor oculta las modalidades heredadas
**Comedor**, **Domicilio** y **Rápido**, así como el conteo ligado a servicio rápido: el tipo de pedido
vigente se elige en POS y no constituye disponibilidad del producto por canal.

### 48.2 Contrato de configuración

Se introducen los comandos versionados:

- `POST /api/v1/catalog/product-configurations`, para crear;
- `PUT /api/v1/catalog/product-configurations/{product_id}`, para actualizar;
- `GET /api/v1/catalog/products/{product_id}/pos-preview?branch_id=...`, para comprobar elegibilidad
  sin escribir.

Las dos escrituras requieren actor autenticado, `catalog.manage`, `Idempotency-Key` no vacío y un
payload estricto `admin-product-configuration-v1`. Crear recibe `name`, `sku`, `category_id`,
`subgroup_option_value_id` nullable, `price_cents`, `station`, `image_url` nullable y `status`.
Actualizar recibe los mismos campos y `expected_updated_at`. Campos desconocidos se rechazan; no se
ignoran silenciosamente. `sku` continúa siendo numérico, único por organización y capturado por el
operador; el navegador no lo genera. Nombre y grupo conservan las reglas canónicas existentes.

`station` sólo acepta `kitchen`, `drinks` o `packing`. La UI los presenta como **Cocina**,
**Bebidas** y **Empaque**, respectivamente, y nunca envía la etiqueta visible. Cualquier estación
adicional requiere ampliar primero el dominio. `price_cents` es entero positivo en centavos; React
puede formatearlo, pero Python valida y versiona el importe. `status` usa únicamente estados del
producto (`active`, `inactive`, `needs_review`), sin reinterpretar “suspendido” en el navegador.

El servidor resuelve `category_id` dentro de la organización. Cuando la categoría tiene un selector
activo, `subgroup_option_value_id` es obligatorio, debe pertenecer al único grupo de esa categoría y
estar activo. Un selector inactivo puede recibir opcionalmente un valor activo para preparar su
cobertura antes de activarlo; una categoría sin selector o con selector archivado exige `null`. El
valor nunca se infiere por nombre. La respuesta devuelve la
configuración persistida, precio vigente, asignación efectiva, `updated_at` y una evaluación de
completitud. La UI reemplaza su borrador por esa respuesta y no fabrica éxito antes de recibirla.

### 48.3 Transacción, idempotencia e historia

La operación Python bloquea la identidad de producto y la clave de comando en orden estable. Para
crear, comprueba unicidad de SKU antes de insertar producto, precio, asignación y auditoría. Para
actualizar, `expected_updated_at` evita sobrescribir una edición concurrente; un conflicto responde
`product_configuration_version_conflict` y no escribe. Cambiar el precio cierra la versión vigente y
abre otra dentro de la misma transacción; conservar el precio deja intacta la historia.

`catalog_product_configuration_commands` conserva organización, actor, clave idempotente, hash de
solicitud, tipo de comando, producto, estado, resultado y timestamps, con unicidad por organización y
clave. Mismo hash devuelve el resultado persistido; hash distinto responde
`idempotency_key_conflict`. Producto, precio, asignación, auditoría y resultado del comando se
confirman juntos. La implementación no llama operaciones que hagan `commit` intermedio: los helpers
de precio y subgrupo participan en una sesión gobernada por el comando.

La migración es aditiva: agrega únicamente la tabla de comandos y sus restricciones. No reescribe
productos, precios, recetas ni asignaciones existentes. El downgrade se bloquea si hay comandos con
resultado, porque retirarlos eliminaría evidencia idempotente; el rollback operativo vuelve la UI al
editor anterior sólo mientras el nuevo contrato siga disponible para recuperar reintentos.

### 48.4 Receta real y comprobación POS

**Receta** consulta `GET /api/v1/products/{product_id}/recipe` con el alcance autorizado.
Sin producto persistido muestra “Guarda el producto para configurar su receta”. Sin receta muestra
un estado vacío y un acceso al editor canónico si el actor conserva `recipes.manage`. Con receta
muestra componentes, unidades, rendimiento, versión, procedencia y costo únicamente cuando esos
datos provienen de la API. Editar crea una versión mediante el contrato de recetas existente; no
forma parte del comando de datos generales y nunca sustituye historia.

La vista previa POS usa la misma proyección de catálogo que consume el POS. Devuelve `eligible`,
grupo/subgrupo resueltos y códigos estables de no elegibilidad, como producto inactivo, precio no
positivo, falta de asignación o indisponibilidad local. `Ver en POS` requiere producto guardado y
sucursal autorizada; abre el recorrido correspondiente sin agregar líneas al carrito. Un fallo de
proyección se muestra como error recuperable, nunca como catálogo vacío ni como éxito.

### 48.5 Borradores, validación y compatibilidad

`Nuevo` crea sólo un borrador local etiquetado **Borrador sin guardar**. No inserta un renglón que
parezca persistido, no genera SKU aleatorio y no precarga importes, monedero o canales de ejemplo.
Los defaults permitidos deben venir de una política canónica identificable en la respuesta de
bootstrap; si no existe, el campo queda vacío. Guardar permanece deshabilitado mientras falten
campos requeridos y presenta errores de dominio junto al control y en un resumen accesible.

Los botones `+` de Grupo y Subgrupo abren un diálogo contextual sin abandonar Productos. El alta
rápida de Grupo conserva íntegro el borrador y, al confirmarse en la API canónica, selecciona el
nuevo grupo y limpia únicamente un subgrupo que ya no sería compatible. El alta rápida de Subgrupo
queda fijada al grupo que el operador ya seleccionó, muestra ese contexto antes de confirmar y,
después de persistir, actualiza la cobertura y selecciona el nuevo subgrupo. Cancelar o cerrar el
diálogo no modifica ningún campo del producto; un error conserva tanto el borrador como el texto
capturado en el diálogo. La interfaz no navega al catálogo general para realizar estas altas.

Las rutas legacy `POST/PUT /api/v1/catalog/products` siguen disponibles durante la migración de
clientes, pero no son usadas por el nuevo editor y deben rechazar campos desconocidos en vez de
descartarlos. La retirada futura exige telemetría de uso y otro cambio explícito. La pestaña de
producto compuesto fue retirada; su contrato compatible no mezcla composición de productos con
receta de insumos ni crea una superficie administrativa alterna.

### 48.6 Decisiones abiertas, observabilidad y prueba R3

- `OPEN-ADMIN-PROD-001`: definir autoridad fiscal para IVA/exención/no facturable.
- `OPEN-ADMIN-PROD-002`: definir alcance y precedencia de servicios, disponibilidad y precios por
  canal frente a sucursal e integraciones.
- `OPEN-ADMIN-PROD-003`: definir dominio de código de barras, precio abierto, comensales, cargos,
  comisiones y monedero.
- `OPEN-ADMIN-PROD-004`: elegir almacenamiento/adaptador de medios antes de ofrecer carga de archivos;
  la URL validada existente puede mantenerse como opción técnica.

### 48.7 Producto compuesto seleccionable

`PRD-FR-245` separa tres conceptos: receta de insumos, combo fijo y producto compuesto elegible.
El primero transforma o consume inventario del producto; el segundo expande siempre una composición
versionada; el tercero conserva una sola línea comercial y permite elegir productos simples dentro
de grupos. Su contrato de dominio y APIs permanecen por compatibilidad con configuraciones y ventas
existentes, pero **Productos** ya no monta la pestaña **Modificadores / Producto compuesto** ni sus
herramientas de prueba o copia. La única superficie administrativa visible es
`/admin/modifiers`; el combo fijo se administra en **Combo / Paquete fijo** y no comparte comandos
ni tablas con esta configuración. Los comentarios reutilizables del pedido permanecen en su catálogo
corporativo; Productos no presenta campos locales sin una autoridad canónica visible.

`modifier_groups` agrega `included_selections`, entero entre cero y `maximum_selections`.
`modifier_options` agrega `component_product_id` nullable y `component_quantity` entera positiva.
`effect_type=product_component` exige ambos campos y prohíbe IDs de insumo; los demás efectos los
mantienen nulos. El producto componente es corporativo, activo y de la misma organización; no puede
ser el padre, combo fijo ni contener otra opción `product_component`. Puede pertenecer a otra estación
y conservar grupos ordinarios propios. En cada sucursal la
proyección POS oculta una opción cuyo producto o receta efectiva no estén disponibles. La resolución
del componente no une `price_versions`: los productos internos sin precio de venta independiente son
válidos y el motor usa exclusivamente el recargo de la opción y los modificadores hijos.

La selección conserva el orden explícito del cajero. Python aplica `included_selections` a las
primeras opciones de cada grupo; sólo las restantes suman su `price_delta_cents`, multiplicado por la
cantidad de la línea. El navegador puede anticipar ese total, pero cotización y aceptación recalculan
con el catálogo vigente. Cada producto componente expande su receta efectiva, multiplicada por
`component_quantity` y la cantidad de la línea, y después aplica sus modificadores hijos dentro del
snapshot de consumo del padre. El snapshot congela producto, nombre, cantidad, receta, opciones
hijas, precios listados/aplicados y si la selección padre fue incluida. La aceptación crea una tarea
por componente en su estación; KDS recibe únicamente los modificadores de ese componente. La
anidación termina allí: un modificador hijo no puede seleccionar otro producto.

La presentación POS usa navegación progresiva sin cambiar ese contrato. Los grupos del padre
permanecen visibles como tarjetas de contexto. Al elegir una opción `product_component`, la lista de
productos de ese grupo se sustituye por las opciones ordinarias del hijo, también como tarjetas;
tocar cualquier tarjeta superior vuelve a la lista del grupo elegido sin descartar las selecciones ya
capturadas. Este estado es exclusivamente de interfaz: `component_modifiers`, cardinalidades, orden,
precio y consumo continúan usando el payload y la autoridad Python existentes.

La compatibilidad técnica usa `GET/PUT /api/v1/products/{product_id}/modifier-configuration`; estos
endpoints no tienen una ruta visible en Productos. La lectura requiere
un rol de alcance organización y `catalog.manage`; el mismo permiso asignado a un rol de sucursal no
autoriza el catálogo corporativo. Devuelve sólo grupos ordinarios administrables, productos candidatos y
`expected_version`; nunca usa la proyección `/modifiers` del POS. Incluye `inventory_candidates`
con ID, nombre, SKU y unidad base de insumos activos de la organización y alcance del padre:
un producto corporativo sólo admite insumos corporativos; uno local también admite los de su
sucursal. Lectura y escritura comparten el predicado de alcance, bajo la misma guarda
corporativa; no expone existencias ni costos ni exige un permiso adicional de lectura de inventario.
El contrato permite modificar efectos ordinarios, insumos, cantidades y texto de cocina por separado,
además de productos componentes e instrucciones. Las cantidades de insumo son no negativas y
representables en NUMERIC(18,6), con máximo `999999999999.999999`; un validador compartido cubre
el PUT versionado, altas/ediciones heredadas y ambas clonaciones respecto al producto destino.
El dominio normaliza instrucciones a IDs nulos, cantidades cero e inventario desactivado.
Cambiar entre efectos ordinarios conserva IDs, cantidades e indicador; cambiar a instrucción
o producto componente limpia campos incompatibles. El servicio bloquea referencias archivadas
o fuera de alcance antes de guardar;
las cantidades enteras de producto aceptan la representación Decimal canónica (`1.000000`).
Una edición conserva `inventory_effect` de efectos ordinarios; instrucciones nunca afectan inventario
y productos componentes siempre incluyen su receta. Cambiar explícitamente de tipo limpia referencias
y cantidades incompatibles. El botón de guardar informa si falta un dato o no hay cambios.
La escritura recibe toda la
configuración, `expected_version` e `Idempotency-Key`, bloquea en orden estable el padre y cada producto
componente solicitado antes de producto/configuración, valida el árbol
completo y archiva o actualiza sus filas en una transacción junto con versión, comando y auditoría.
Misma clave, actor y payload devuelve el resultado; una clave reutilizada con otro contenido falla.
Una versión obsoleta conserva el borrador del cliente y responde
`modifier_configuration_version_conflict` sin escritura parcial.
Cada ruta heredada que crea, edita, archiva, reordena o clona grupos u opciones toma los mismos
bloqueos e incrementa la revisión canónica dentro de su transacción; un fallo revierte también ese
incremento. La clonación heredada rechaza grupos con `product_component`, porque podría trasladar
relaciones a un padre incompatible; no existe una operación visible para crear o copiar esos árboles.
La configuración seleccionable y la composición fija comparten un bloqueo por producto y se
rechazan recíprocamente: tampoco se puede convertir en combo fijo un producto ya utilizado como
componente seleccionable. Así, dos escritores concurrentes no pueden crear ambos modelos.

La antigua pestaña, su selector de copia y su vista previa ya no forman parte del Admin visible. Los
endpoints de copia y preview permanecen exclusivamente como compatibilidad técnica y conservan
versión esperada, idempotencia, cardinalidad y autoridad Python; no justifican reintroducir una
segunda superficie de administración. Ninguna validación del navegador autoriza ni recalcula nada:
`POST /modifier-configuration/selection-preview` vuelve a validar catálogo, cardinalidades, precio e
inventario mediante `_price_order_line`. La respuesta conserva `source=python` y
`context_fingerprint`; React presenta `item_name` y usa `item_id` sólo como fallback técnico, sin
transformar centavos con aritmética binaria ni derivar consumo.

Preguntas operativas: (1) ¿qué actor y versión aplicaron una configuración?, respondida por auditoría
y resultado de comando; (2) ¿por qué una opción dejó de proyectarse en una sucursal?, respondida por
códigos estables de producto/receta/alcance; (3) ¿un reintento creó otra versión?, respondida por el
resultado `applied`/`replay`; y (4) ¿qué catálogo congeló un pedido?, respondida por snapshots sin PII.
La migración es aditiva y su downgrade se bloquea si existe historial de configuración o comandos;
PostgreSQL prueba writers concurrentes y SQLite prueba migración y atomicidad local.
El catálogo offline que incorpora `included_selections`, `component_product_id` y
`component_quantity` se emite como `ord-off-catalog/v2`. El hidratador nuevo acepta también bundles
`v1` y completa esos campos con valores neutros; un nodo anterior debe actualizarse antes de recibir
un bundle `v2`. Payloads anidados que no sean objetos, cantidades no finitas, cardinalidades fuera
del entero representable y precios negativos se rechazan con errores de negocio antes de escribir. Además de la validación de frontera, las tablas de
opciones central y por sucursal conservan restricciones `CHECK` de precio no negativo.

Preguntas operativas y señales mínimas:

1. ¿Cuántos comandos crean/actualizan, fallan o entran en conflicto? Log y contador por operación y
   código estable, sin nombres, SKU ni URLs.
2. ¿Un reintento recupera el mismo resultado sin duplicar precio o asignación? Contador de replay y
   conflicto de hash.
3. ¿Existe alguna escritura parcial? Prueba de inyección de fallo y métrica de rollback; el valor
   esperado de parciales confirmados es cero.
4. ¿Por qué un producto guardado no aparece en POS? Código de elegibilidad de cardinalidad acotada,
   organización/sucursal redactadas y enlace a auditoría por ID opaco.

Las afirmaciones R3 de atomicidad, idempotencia, historia de precios y paridad POS no se acreditan
con una ruta feliz. La evidencia debe intentar refutarlas con fallo entre escrituras, replay con
igual y distinto hash, dos actualizaciones concurrentes, precio sin cambio, subgrupo cruzado,
permisos insuficientes y diferencias PostgreSQL/SQLite. El cierre requiere migración reversible,
pruebas focales, CI, QA visual y auditoría independiente; no autoriza despliegue ni datos productivos.

## 49. CAT-CLASS-001 — clasificación comercial independiente (implementado localmente; activación pendiente)

### 49.1 Modelo, autoridad y contratos

Se propone `product_categories.classification_code`, nullable durante expansión y limitado por
CHECK a `food`, `drinks`, `other`. NULL significa pendiente, nunca Otros ni una estación inferida.
Cada grupo tiene una clasificación y cada producto hereda la de su grupo. No se agrega un campo
editable duplicado en productos. Los códigos tienen etiquetas Alimentos, Bebidas, Otros; el
responsable del catálogo debe ratificar esta lista antes de la carga, sin asumir paridad completa
con Soft Restaurant. No cambia el dominio de `products.station`.

Agregar versión entera positiva de configuración a grupos. La escritura canónica incorpora
`classification_code`, `expected_version` e `Idempotency-Key`; en creación la versión esperada es
cero y en actualización coincide con la persistida. La respuesta confirma clasificación y versión.
Las rutas versionadas existentes de categorías, el alta rápida de grupos y cualquier importador,
seed o escritor heredado deben participar en la misma validación, bloqueo, versión y auditoría.
No crear una segunda ruta que permita eludir la autoridad canónica. Inventariar estos escritores
antes de implementar; herramientas offline nunca administran el catálogo corporativo.

Autorizar actor activo, organización del actor y alcance corporativo con `catalog.manage` antes de
leer o escribir configuración administrativa. Una sucursal con el mismo permiso no obtiene ese
alcance. No confiar en organización, clasificación heredada ni versión proporcionada por el cliente.
Las lecturas operativas conservan sus permisos y alcance de sucursal existentes y no exponen
comandos administrativos ni auditoría. Proyecciones públicas conservan sus filtros actuales.

La lectura administrativa se distingue explícitamente: `GET /api/v1/categories` sin `branch_id`
debe exigir alcance corporativo y `catalog.manage` antes de devolver configuración/versiones.
La variante con `branch_id` conserva la autorización operativa canónica de esa sucursal y sólo
devuelve proyección comercial, sin versión de escritura ni metadata administrativa. Inventariar
consumidores sin branch antes de endurecer el contrato y migrarlos a su lectura autorizada;
no ampliar simplemente el DTO actual, cuya autenticación por sí sola no acredita alcance.

El comando agrupa cambio, incremento de versión, auditoría y resultado idempotente en una sola
transacción. La clave se limita por organización, operación y actor; autorizar también cada replay.
Misma clave y hash devuelve resultado original; otro hash produce conflicto sin escribir. Dos
escritores con la misma versión dejan un ganador. Emplear bloqueo/actualización condicional y
restricción única para comandos; probar PostgreSQL real y atomicidad SQLite. Fallos entre escrituras
revocan todo. Auditar actor, entidad, antes/después, versión y correlación, sin payloads sensibles.
Errores estables propuestos: `invalid_classification`, `category_version_conflict`,
`idempotency_key_conflict`, `classification_rollout_incomplete`; reutilizar errores de autorización
canónicos sin revelar existencia de entidades ajenas. UI conserva borrador ante rechazo.

### 49.2 Lecturas y UX

Grupos y subgrupos añade selector Clasificación; alta rápida desde Productos usa el mismo contrato.
Productos muestra la clasificación heredada como sólo lectura. La estación conserva su significado
operativo y su campo separado. Cambiar grupo actualiza la clasificación heredada, valida el
subgrupo y no altera automáticamente la estación. El catálogo POS y su vista previa reciben el
código canónico junto con versión/generación y filtran por él, conservando Todo, Favoritos, búsqueda,
carrito y elegibilidad actuales. Nunca derivar clasificación de nombres o de estaciones después de
activar. Clasificación, grupo y productos proceden de una generación coherente de catálogo.

Ejemplo de aceptación: Cerveza IPA en Bebidas/Cervezas/Artesanales conserva la estación elegida;
un alimento preparado en barra sigue en Alimentos. Un grupo no se reparte entre clasificaciones
por tener estaciones diferentes. Las clases vacías se presentan según el patrón vigente de POS;
no se vuelve vendible un producto por clasificarlo. Auditar también mobile, pedidos públicos,
exportaciones y recomendaciones: preservar su contrato actual; no reemplazar reglas operativas que
usan estación por clasificación comercial. Los reportes históricos no se recalculan por este cambio;
una futura dimensión comercial histórica requeriría su propio snapshot y especificación.

### 49.3 Migración, compatibilidad y activación

1. Expansión aditiva con Alembic nuevo, sin modificar 0068/0069 ni reseed. Campos NULL para datos
   anteriores; no actualizar estaciones, productos, precios, recetas, movimientos ni pedidos.
2. Inventario de grupos por organización, incluidos inactivos/archivados, sin imprimir datos
   personales. Un informe puede sugerir clasificación por estaciones, pero es sólo sugerencia.
   Grupos mixtos, vacíos y estaciones antiguas requieren decisión explícita igual que los demás.
3. Preparar mapping revisable con ID, clasificación elegida y versión esperada. Aplicarlo con el
   comando auditado e idempotente, nunca SQL directo; reanudar por resultado de comando y detener
   filas con versión cambiada. La operación productiva requiere autorización separada.
4. Desplegar primero lectores compatibles con modo legacy y modo explícito, manteniendo apagada la
   activación. Los lectores legacy conservan exactamente su navegación por estación; no mezclan
   ambas reglas. NULL se muestra Pendiente en Admin y no oculta productos del POS legacy.
5. Diseñar bundle `ord-off-catalog/v3` con clasificación, versión y modo. El lector nuevo acepta
   v1/v2 en modo legacy; nunca los interpreta como explícitos. El emisor no envía v3 a gateways
   antiguos. Verificar negociación de capacidades en refresh/manifest antes de emitir; implementar
   esa negociación si hoy no existe. Versionar/verificar firma y hash por el mecanismo canónico.
   La instalación SQLite y el cambio de generación son atómicos; un bundle corrupto, incompleto,
   de otra sucursal o versión incompatible conserva el último bundle válido.
   Cada instalación conserva un número monotónico por organización/sucursal, modo y hash firmados.
   Rechaza generaciones inferiores incluso con firma válida; una generación igual sólo es replay
   si coincide hash y modo. Una reversión autorizada emite generación superior en modo legacy,
   nunca reutiliza un bundle viejo. Después de adoptar v3, v1/v2 sin generación no pueden reemplazarlo;
   su aceptación se limita al bootstrap/transición legacy anterior. Persistir marcador y catálogo
   atómicamente para que un reinicio no pierda la protección contra replay.
6. Pasar de `preparing` a `adopting` sólo con mapping completo de grupos activos, consumidores online
   compatibles y acuse de preparación/capacidad de todas sus sucursales habilitadas. Este gate
   permite emitir la generación explícita; el estado `explicit` exige los acuses de instalación
   definidos abajo. Una sucursal desconectada sin acuse de preparación impide iniciar adopción y
   conserva operación legacy. Tras activar, creación o
   reactivación exige clasificación válida. Grupos archivados pueden permanecer NULL pero no
   reactivarse sin clasificar. Versionar el modo del catálogo, nunca usar un flag sólo del navegador.
7. Antes de activar comparar por sucursal los conjuntos de productos vendibles y sus precios,
   estaciones, recetas y disponibilidades. Sólo cambia la ubicación comercial. Cache y refresh
   deben actualizar clasificación y grupos como una unidad; órdenes en curso conservan snapshot.

El rollout distingue `legacy`, `preparing`, `adopting`, `explicit` y `reverting`. El acuse de
capacidad/preparación del paso 6 sólo habilita emitir la generación explícita, no acredita su
instalación. En `adopting`, registrar por sucursal acuse autenticado de instalación con generación,
hash y modo exactos; lecturas online de esa sucursal siguen su modo confirmado y no un flag global.
Sólo declarar la organización `explicit` cuando todas las sucursales habilitadas acusan esa
generación explícita. Una desconexión después de preparar deja adopción pendiente visible y no
autoriza afirmar simultaneidad; el nodo sigue su último catálogo válido. No es posible garantizar
un cambio instantáneo entre nodos desconectados. `reverting` exige el mismo seguimiento hasta
acuse del nuevo legacy. Invalidar preparación ante cambio del conjunto de sucursales/grupos o de
versiones del mapping: revalidar cobertura y comparar el catálogo bajo control de concurrencia
antes de publicar. Desde `preparing`, escritores nuevos no pueden introducir grupos activos sin
clasificación. Pruebas deben cubrir carrera entre validación, alta/reactivación y publicación.

El catálogo offline actual incluye `product_categories` pero su allowlist no incluye
`category_option_groups`/valores/asignaciones. Verificar el recorrido real del gateway: agregar las
filas mínimas y scoped si son necesarias para la jerarquía offline, con contrato y pruebas de
cobertura, sin asumir que la presencia de categorías ya prueba paridad de subgrupos.

Reversión: detener activación/escrituras de clasificación; emitir una nueva generación en modo
legacy conservando columnas, valores, versiones y auditoría. Confirmar adopción por cada consumidor;
un nodo desconectado conserva su último modo verificado hasta refresh. No degradar físicamente el
esquema con comandos/historia existentes. El downgrade sólo se prueba en base desechable sin uso;
en producción preferir corrección hacia adelante. Backup y ensayo de restauración previos a la
migración productiva. Nunca restaurar un backup completo sobre ventas posteriores para deshacer
únicamente la clasificación.

### 49.4 Preguntas operativas

- ¿Faltan grupos o clientes compatibles para activar? Informe por organización/sucursal con
  pendientes y capacidades; métrica agregada de cobertura sin IDs como etiquetas.
- ¿Fallan o se duplican cambios? Contadores por resultado/código estable, replay, conflicto y
  rollback; correlación opaca con auditoría para investigar. No registrar nombres ni tokens.
- ¿Desapareció un producto o cambió una estación/precio? Comparación de huellas y conjuntos previa
  a activación; cualquier diferencia no explicada detiene el canary.
- ¿Qué generación usan las sucursales y pueden volver al modo anterior? Acuses de bundle, edad de
  última instalación y errores de firma/compatibilidad; visibilidad de nodos sin acuse.

Umbrales de bloqueo: cualquier fuga de alcance, diferencia de dinero/routing/historia, producto
vendible perdido, escritura parcial o bundle inválido aceptado. No inventar SLO de latencia:
medir baseline y acordar presupuesto de regresión antes de release, evitando consultas N+1.


### 49.5 Precisiones del contrato implementado

`configuration_version` es la versión administrativa del grupo; `expected_version` viaja en el
comando. Legacy conserva compatibilidad para cambios sin campo de clasificación, pero participa en
bloqueo, incremento de versión y auditoría, y no puede introducir activos NULL desde preparación.
`catalog_generation`/`catalog_hash` se refieren al bundle confirmado, 0/vacío antes del primer ACK en
legacy. `catalog_projection_hash` es un token separado de topología viva (productos, categorías,
grupos, valores y asignaciones); dos GET incompatibles fallan sin instalar arrays mezclados. El POS
valida además pertenencia exacta de selección al grupo. Lectura central y writers de clasificación,
subgrupos y altas/bajas de sucursales participan en el bloqueo de organización.

La preparación registra una atestación corporativa `online_readiness` por sucursal (`cat-class/v1`),
tras comprobar lectores online desplegados; no se presenta como detección automática de clientes.
Gateway negocia v3 por bootstrap/renew y confirma instalación mediante dispositivo+lease actuales.
El CLI `acknowledge-catalog` verifica ambos markers persistidos contra el bundle firmado, nunca
confirma sólo descarga. `rollout_version` por emisión distingue un ACK legacy anterior de una
reversión recién solicitada. Endpoints, mapping y secuencia se detallan en CAT-CLASS-001, sin ejecutar
migración productiva ni canary automáticamente.

## 50. RECIPES-UX-001 — editor contextual de recetas

### 50.1 Una sola autoridad y dos puntos de entrada

Productos monta el mismo `RecipeManager` que usa `/recipes`; no duplica el escritor ni crea un
contrato alterno. Al abrir la pestaña **Receta**, presenta directamente el editor de la única receta
efectiva resuelta por producto y alcance; no muestra una tarjeta de selección intermedia. El editor
consulta esa receta y `GET /api/v1/recipes/workspace?branch_id=...` para obtener únicamente los
insumos autorizados. La sucursal procede del contexto canónico y la API vuelve a autorizarla. Sin
producto, sucursal, permiso o workspace no se habilita la escritura ni se inventan opciones locales.

**Guardar y configurar receta** reutiliza el comando idempotente de configuración de producto. El
cliente guarda una intención local de continuación; sólo una respuesta confirmada con `saved.id`
selecciona el producto, activa **Receta** y abre el editor. Un rechazo conserva el borrador del
producto y nunca abre un editor contra un ID temporal. Guardar normalmente conserva el recorrido
actual. El workspace `/recipes` sigue siendo la entrada para buscar y administrar muchas recetas.

### 50.2 Presentación de cantidades y costos

El formulario envía exactamente `yield_quantity`, `yield_unit_id` y, por componente, `item_id`,
`unit_id`, `net_quantity` y `waste_percent` como cadena decimal. Python convierte el porcentaje
visible a la fracción `waste_rate` canónica con `Decimal`; el navegador no realiza esa conversión.
Cantidad bruta y costo en vivo deben proceder del preview Python puro de §51.3, etiquetados con
su fuente y vigencia; no se persisten. Este diseño sustituye la autorización anterior de aritmética
en el navegador; SR-WORKSPACE-001 implementa esa autoridad en runtime. Tras guardar,
la lectura efectiva y `latest_cost` del backend distingue costo confirmado de preliminar. Precio de venta puede
mostrarse junto al costo por rendimiento para contexto, pero la UI no publica margen ni toma
decisiones financieras.

El filtro de insumos reduce opciones por nombre o unidad sin retirar del DOM la opción ya elegida.
La unidad de rendimiento se selecciona de las unidades canónicas presentes en el workspace. La IA
puede llenar componentes, pero la persona conserva edición y confirmación; la escritura siempre
pasa por el mismo PUT versionado, `expected_active_recipe_id` e `Idempotency-Key`.

### 50.3 Resultado, errores y operación

Un éxito no cierra el diálogo automáticamente. Se muestra la confirmación persistida y una acción
explícita para volver al producto, manteniendo seleccionado ese producto. Validaciones locales,
fallos de red y conflictos dejan todos los campos capturados en pantalla. Un conflicto de versión
bloquea la sobrescritura y pide reabrir para obtener el baseline vigente; no reintenta de forma
automática con otra versión. Si falla la lectura de la receta efectiva, Productos y el editor
permanecen cerrados a escritura hasta que una relectura confirmada recupere el baseline vigente.

Preguntas operativas: ¿se pudo cargar el workspace autorizado?, ¿el guardado confirmó una versión
nueva?, ¿hubo conflicto/replay y la captura se conservó?, ¿se abrió el editor sólo tras confirmar el
producto? Las señales existentes de PCO-007 para workspace/versionado responden las tres primeras;
la última queda cubierta por prueba de UI. No se agregan logs con nombres, ingredientes o texto de IA.

## 51. SR-WORKSPACE-001 — nota completa y configuración relacionada

**Estado: implementado con evidencia local; CI y producción pendientes.** PRD-FR-249..252 gobierna este incremento.
Reutiliza §5.10, §9.1, §34.7, §48 y los escritores de receta/compuesto; ADR-037 registra la
decisión técnica. [Plan y evidencia](12-softrestaurant-comparison-plan.md) distinguen baseline
de diseño de las rutas/guardas implementadas y sus límites de verificación.

### 51.1 Dependencias, alcance y permisos

Organización/sucursal autorizada -> proveedor/condiciones -> presentación activa del proveedor ->
insumo/unidad base -> borrador -> confirmación -> movimientos, costo y eventual retiro único.
Almacén se resuelve por sucursal, nunca por partida. Un insumo puede aparecer en varias filas y
presentaciones; cada recepción participa en el saldo/costo acumulados.

Compra exige `purchases.manage` para la sucursal; efectivo exige además permiso canónico de retiro
y turno/caja autorizados. Alta de presentación conserva permisos/alcance vigentes de §34.7;
navegación contextual no concede edición de precios históricos al supervisor. Compuesto conserva
permiso corporativo `catalog.manage`. Cada ID y replay se autoriza en servidor, sin confiar en el
listado ni permisos del navegador.

### 51.2 Editor y contrato documental

Editor presentacional compartido en `packages/ui`; DTOs en `packages/contracts`. Cada app aporta
transporte, identidad y contexto autorizado. No se comparte sesión/cache de borradores sensibles.
Queries incluyen organización/sucursal; cambiar contexto cancela lecturas y descarta respuestas
previas. Se avisa antes de abandonar captura; no se añade persistencia sensible en almacenamiento
local por este incremento.

Cabecera: sucursal, proveedor, tipo, folio, fecha documental, modalidad ya soportada y
`delivered_by_name` opcional de hasta 160 caracteres. El nombre se recorta en la frontera de dominio,
se conserva como snapshot descriptivo del documento y no reemplaza `created_by`, `confirmed_by` ni
otro actor interno. Incluye `supplier_catalog_exception` y un motivo acotado; el motivo es obligatorio
sólo cuando la excepción está activa. Partida:
`presentation_id`, cantidad comercial, precio antes de descuento, descuento monetario e impuesto
monetario. Equivalencias e importes proceden de Python. No se deduce IVA, merma ni unidad del texto.
Agregar/quitar/editar filas sólo modifica captura anterior al guardado. Cada fila presenta controles
iconográficos accesibles para insertar inmediatamente después y eliminar; la eliminación se bloquea
cuando queda una sola fila, el límite permanece en 200 y el foco pasa a una fila válida después de
cada acción. Cambiar proveedor conserva
filas como pendientes de resolver y bloquea guardar hasta sustituir/retirar incompatibles
explícitamente. En modo normal el selector agrupa por insumo y sólo ofrece presentaciones activas
del proveedor elegido. La agrupación usa `item_id` y etiqueta nombre más SKU para no mezclar
insumos homónimos. En modo excepcional ofrece el catálogo activo autorizado y muestra también su
proveedor de catálogo. Cambiar presentación no arrastra el precio anterior sin revisión humana.

Fecha documental conserva su día; timestamps de operación son UTC. Al abrir una captura nueva y
limpia, el editor propone el día calculado con la zona IANA de la sucursal devuelta por la sesión
canónica. No usa el día UTC, no reemplaza una fecha recuperada y una zona inválida no fabrica fecha.
El editor sigue exigiendo fecha explícita antes de guardar. `purchase-create-http-v1.schema.json` y el DTO compartido
definen la captura online con día o timestamp, notas/evidencia y decimales textuales; el envelope
offline de `purchase-command.schema.json` permanece compatible y separado. `payment_method=other` no representa cuenta por pagar ni
acredita métodos de §34.7 todavía no soportados por el recorrido actual.

La migración aditiva incorpora `purchase_documents.delivered_by_name VARCHAR(160) NULL`; documentos
anteriores conservan `NULL`. El downgrade se permite sólo cuando no existe un nombre persistido,
para no borrar evidencia descriptiva. Creación, recibo idempotente, detalle y listado devuelven el
campo sin incluirlo en logs ni auditoría. La migración aditiva `0109_purchase_general_discount`
incorpora `purchase_documents.general_discount_percent NUMERIC(9, 6) NOT NULL DEFAULT 0` con
restricción `0 <= general_discount_percent <= 100` (downgrade bloqueado si existen compras con
porcentaje mayor a cero). Cuando `general_discount_percent > 0`, el dominio exige que todas las
partidas tengan `discount = 0` (`purchase_discount_conflict` si se combinan), calcula
`discount_total = (subtotal + tax_total) * (general_discount_percent / 100)` con `Decimal`,
prorratea `discount_total` proporcionalmente al importe bruto `(cantidad * precio + impuesto)` de
cada partida absorbiendo el residuo en la última partida no nula para preservar la suma exacta,
reduce `line_total` e `inventory_cost = max(0, line_subtotal - descuento_asignado)` junto con
`cost_per_base_unit`, y mantiene `total = subtotal - discount_total + tax_total`. Al confirmar,
recepción e inventario usan el `inventory_cost` prorrateado y el retiro de caja usa `total`. En el
editor, capturar un porcentaje mayor a cero limpia y deshabilita el campo `Descuento ($)` por
partida; `PurchaseSummary` muestra la etiqueta de descuento general con porcentaje formateado a dos
decimales. El editor integra un asistente opcional de autocompletado
documental y multimodal (`PUR-AI-CAPTURE-001`, §61.1) que consulta `POST /api/v1/purchases/ai-extract`
y aplica el resultado como estado local editable (`applyExtraction`) sin persistir ni alterar el
contrato de `POST /api/v1/purchases/preview` o `POST /api/v1/purchases`.

El modal mantiene altura máxima respecto del viewport, `min-height: 0` en su cuerpo flex y
desplazamiento vertical. Las acciones finales permanecen alcanzables por teclado y scroll; a ancho
de escritorio los controles `+` y papelera comparten el renglón de partida, y en ancho reducido
pueden reacomodarse sin recortar campos ni foco.

`POST /api/v1/purchases` recibe el documento entero y devuelve ID, estado `draft`, todas las líneas
y cálculos persistidos. Detalle relee el documento autorizado. Confirmación reutiliza transacción
canónica, snapshot de presentaciones, recepción por fila, promedio ponderado y retiro único cuando
procede. Cancelación preserva originales/referencias compensatorias. No hay nuevo estado ni
endpoint para editar borradores persistidos.

El editor envía `Idempotency-Key` y `If-Purchase-Preview` (huella Python). La intención congela
ambos headers y el cuerpo mientras el resultado es incierto. Dentro de la transacción de creación
se bloquean las presentaciones en orden, se recalcula y compara la huella antes de insertar;
`purchase_preview_changed` obliga a releer/revisar. El recibo se consulta primero al recuperar,
para devolver el resultado original aunque el catálogo haya cambiado; se reautoriza al actor.
Un rechazo posterior al lookup que prueba ausencia de recibo permite corregir; red/5xx, conflicto
de clave y pérdida de permiso durante recuperación mantienen la intención protegida. Un fallo
de refresco después del POST 200 nunca se clasifica como rechazo de la creación.

Compatibilidad: creación sin clave conserva defaults y respuesta anteriores, sin recuperación
durable. Con clave se exigen cabecera, fecha y campos de fila explícitos, tipos de contrato y
respuesta decimal textual. Clientes anteriores sin `If-Purchase-Preview` siguen recalculando por
el writer autorizado y no acreditan revisión de una huella; el editor nuevo siempre la envía.
Previews de presentación exigen IDs explícitos de ambas unidades. Alta directa legacy puede
conservar la unidad base conocida del insumo cuando no recibe ID comercial; no deduce unidad ni
conversión del nombre. Rendimiento y contenido útil siguen siendo explícitos y positivos.

### 51.3 Previews puros Python

Rutas implementadas y verificadas localmente:
- `POST /api/v1/purchases/preview`: cabecera contextual y `lines[]`; equivalencias/importes.
- `POST /api/v1/purchase-presentations/preview`: datos explícitos; costo informativo/equivalencias.
- `POST /api/v1/inventory/items/{id}/cost-preview`: almacén y entradas explícitas requeridas por
  fórmulas informativas existentes; resultados con fuentes, sin mutar costo contable.
- `POST /api/v1/recipes/{product_id}/preview`: sucursal, rendimiento y componentes del contrato
  de receta; cantidades brutas/costos sin crear versión.

Delegan en funciones de dominio compartidas con escritores, sin helpers que hagan commit.
DTOs estrictos rechazan campos desconocidos, decimales no finitos, valores no persistibles, IDs
ajenos y relaciones inválidas. El límite técnico del workspace es 262144 bytes de cuerpo, contado también en transferencia
fragmentada antes de parsear JSON, y 200 partidas/componentes por solicitud. Folio, notas y evidencia
respetan las cotas persistibles de 80/600/600 caracteres; se rechazan campos desconocidos.
No se acepta cuerpo/colección sin límites. Cantidades/dinero son cadenas decimales sin `float`;
validación de formato en UI no reemplaza dominio.

Compras conserva exactamente el orden actual, con `ROUND_HALF_UP`:
1. Cantidad comercial, precio, descuento e impuesto a seis decimales.
2. Subtotal de fila = redondear a seis decimales(cantidad * precio).
3. Cantidad base = redondear a seis decimales(cantidad * rendimiento base congelado).
4. Costo recibido = subtotal de fila - descuento; excluye impuesto.
5. Costo por unidad base = costo recibido / cantidad base, a seis decimales.
6. Subtotal/descuentos/impuestos del documento suman filas ya redondeadas;
   total = subtotal - descuentos + impuestos. No se redondea sólo al final.

Cantidades/rendimientos positivos; precio/impuesto no negativos; descuento entre cero y subtotal.
Flete permanece cero. Costo informativo de presentación conserva precio neto / contenido
aprovechable de §5.10; recepción conserva `base_unit_yield`. No se presume equivalencia entre ambos
campos sin datos explícitos; una diferencia se identifica y resuelve bajo las reglas de presentación,
sin cambiar fórmulas silenciosamente. Recetas reutilizan bruta = neta / (1 - merma), subrecetas y
costeo canónicos. Costos informativos de insumo con impuesto/merma nunca cambian el promedio contable.

Resultado incluye fuente/fingerprint del contexto y versión de captura UI; sólo se muestra la
respuesta de la captura/contexto vigente. Fingerprint no concede permiso ni evita recalcular.
Editar invalida resultados anteriores; error conserva campos y deja de presentar resultados como
vigentes. Sin conectividad, previews online no fabrican cifras ni muestran estimaciones locales como
Python. No cambia el protocolo offline de pedidos. Guardar/confirmar revalidan; cambios de relación
o valores de catálogo no confirmados por la persona requieren relectura/revisión. Preview no promete
existencia o costo futuro.

### 51.4 Creación recuperable y concurrencia

Evidencia durable conforme al patrón §48: organización/sucursal/tipo de comando/clave, actor, hash
canónico del payload y resultado/ID. Clave se genera una vez por intento lógico y se conserva ante
timeout; misma clave/actor/payload autorizados devuelve resultado original. Actor, alcance o
payload distintos producen conflicto estable. Siempre se reautoriza antes de devolver replay.

Documento, líneas, evidencia y auditoría se confirman en una transacción. Unique existente
sucursal/proveedor/tipo/folio sigue protegiendo identidad comercial; no sustituye idempotencia ni
se cambia folio para sortear conflicto. Ante resultado incierto se reenvía el mismo comando, sin
confirmar automáticamente ni generar otra clave. Confirmación tiene clave propia y namespace
distinto; no cambia retrospectivamente su semántica.

Dos creaciones concurrentes dejan un solo resultado; una carga diferente no deja efectos parciales.
Se reutiliza infraestructura de comandos sólo si sus constraints/retención sirven para este
dominio; en otro caso requiere migración aditiva bajo ADR-037. Release preserva explícitamente
clientes antiguos y bloquea editor nuevo hasta disponer de escritor recuperable/previews.
Rollback no borra documentos, ledger, snapshots ni evidencia. Migración y producción requieren
autorización separada.

### 51.5 Insumo, presentación, excepción urgente y alta contextual

Proveedor de compra explícito y activo de la organización o error. Por omisión, la presentación
debe pertenecer a ese proveedor. La excepción urgente es una elección humana visible, no un fallback:
requiere booleano estricto, motivo no vacío de hasta 240 caracteres y una presentación activa del
mismo alcance. El snapshot de cada partida excepcional conserva `purchase_supplier_id`,
`catalog_supplier_id`, motivo y marca de excepción. Confirmar recibe inventario con el insumo y la
conversión congelados, pero no actualiza el precio ni el historial de la presentación del proveedor
de catálogo; el último proveedor del costo de inventario es el proveedor real del documento.
El evento de auditoría registra cantidad de partidas excepcionales, sin copiar el motivo libre a logs.

La excepción no crea ni modifica presentación, proveedor ni términos de sucursal y no amplía el
contrato offline. Sin casilla o motivo, una presentación ajena se rechaza antes de persistir. Unidad base
corresponde al insumo o conversión autorizada. Empaque comercial puede ser pieza/caja con contenido
medido; su nombre no demuestra conversión masa/volumen/piezas. Contenido/rendimiento/equivalencias
requeridas son explícitos y positivos. Cero permitido se conserva; vacío no se convierte con
`valor || default`. No se introduce IVA 16 % ni merma culinaria por omisión.

Alta contextual es comando independiente con permisos, validación e historial. Cancelar conserva
captura; tras alta confirmada se relee presentación en el alcance de la nota antes de agregarla.
Catálogo puede persistir aunque se abandone la compra. Etiquetas distinguen precio por presentación,
costo informativo por base y promedio contable del almacén; no prometen que cambiar catálogo
revalorice existencias ni recetas históricas.

### 51.6 Productos, compuestos y copia

Se preservan APIs y reglas de dominio ya implementadas para compatibilidad, sin exponer un editor
duplicado dentro de Productos. Los sets compartidos muestran orden, cardinalidades e incluidos en
`/admin/modifiers`; los grupos heredados por producto sólo permanecen disponibles para compatibilidad
operativa e histórica mediante su API.
Precio/consumo de prueba proceden del dominio Python de pedidos sin crear pedido/reserva. Comentarios
no se convierten en componentes. Componentes exigen producto corporativo activo, misma organización/
estación y receta activa, sin autorreferencia, combo ni configuración seleccionable anidada.
La copia corporativa no certifica disponibilidad en todas las sucursales: preview y pedido
exigen receta efectiva en la sucursal seleccionada y rechazan componentes no elegibles.

Copia toma versiones leídas de origen/destino, presenta reemplazo de grupos/opciones y exige
confirmación. Comando orquestador usa escritor canónico del destino y valida relaciones/recetas
en la misma transacción; IDs propios del destino evitan compartir entidades mutables; se reutilizan IDs del destino cuando
coincide el nombre canónico, nunca los IDs del origen. Conserva orden,
cardinalidades, incluidos, cantidades y recargos. Origen cambiado, destino obsoleto, dependencia
inválida o clave incompatible revierte todo y conserva captura. Versiones se comprueban bajo
bloqueo compatible con otros writers. Clonación legacy no se usa para componentes. Precio base,
receta, combo fijo y visibilidad no se copian. Pedidos mantienen snapshots.

No se amplía bundle offline si se escribe el contrato de compuesto ya soportado. Un cambio de bundle
activa compatibilidad/gateway antes de release. Máximo cero como infinito, otra estación, horarios
o terminales requieren alcance propio; no se adoptan del tutorial.

### 51.7 Secuencia y operación

Plan divide guardas/previews, documento recuperable/editor, catálogo contextual y copia.
Editor nuevo usa funciones Python, alcance autorizado y recibos durables de creación.
PRD-FR-249..252 tiene evidencia local descrita en el cierre del plan; CI y liberación no se
acreditan por esos resultados.

Preguntas: ¿qué documento/partidas se confirmó y con qué efectos?, ¿se recuperó respuesta perdida o
rechazó clave incompatible?, ¿qué guarda evitó efectos parciales?, ¿cómo se compensó la nota?
Auditoría canónica con actor/alcance/comando/documento/referencias responde primera/cuarta.
Eventos de log de creación registran operación/resultado y código estable de rechazo; permiten
distinguir replay de validación/conflicto sin payload, nombres, folios ni claves idempotentes.
No se agregaron contadores ni correlación distribuida; su integración operativa queda pendiente.
Previews no se auditan como mutaciones. Para la excepción también se responde: ¿qué líneas usaron
una presentación ajena?, ¿se evitó modificar su catálogo?, ¿el motivo y snapshot quedaron en el
documento? Auditoría, snapshots y pruebas de ausencia de efectos responden sin exponer el motivo en logs.
Las fronteras nuevas de previews, creación y copia convierten fallos SQL a 503 con código/mensaje
constantes. El log registra sólo tipo de excepción; no emite SQL, parámetros ni traceback crudo.
La UI conserva una creación/copia incierta y exige recuperar la misma intención tras ese fallo.

### 51.8 PUR-CASH-001 — efectivo explícito y caja de la sucursal activa

Estado: diseño R3, sin implementación acreditada. Amplía FR-207 y conserva FR-108..111,
FR-208 y FR-216. No cambia fórmulas, catálogo de permisos, offline ni estados del documento.

**Captura y frontera.** `PurchaseDraft` inicia en `cash`; `paid_from_cash` se deriva del selector
único, nunca de una casilla independiente. Previews y creación validan en ambas direcciones
`payment_method == cash` si y sólo si `paid_from_cash == true`. Editor y API (preview, creación y
confirmación) admiten únicamente `cash|transfer|card|other`; rechazan `credit` y valores desconocidos.
`other` no representa crédito. Preview y creación con clave conservan su contrato actual de ambos
campos obligatorios; omitirlos sigue siendo error. Sólo la ruta legacy de creación sin clave conserva
los defaults internos ya existentes; no extenderlos a rutas de captura explícita. Cuando ambos
campos vienen explícitos y son incoherentes se rechazan, sin normalización silenciosa.
Los documentos históricos se muestran fielmente y no se reescriben. Un borrador histórico incoherente
o con método fuera de la lista no se confirma mientras siga incoherente: se corrige mediante la
edición versionada de §51.9 o se cancela. Revisar también confirmación, no sólo captura. DTO/esquemas
online se actualizan junto al backend; `purchase-command.schema.json` del gateway queda fuera del cambio.

**Contexto mínimo.** La cuenta autentica actor y alcance; `AdminSession.active_branch.id` fija la
sucursal de captura. Se agrega `GET /api/v1/purchases/cash-context?branch_id=...`, sólo lectura,
autorizado por `purchases.manage` y `cash.movement.withdraw` en esa sucursal. Devuelve
`branch_id` y `open_registers: [{register_id, cash_shift_id, opened_at}]`, exclusivamente organización
actual, sucursal autorizada y estado OPEN. `register_id` conserva el significado actual de código de
caja (`cash_shifts.register_code`), no UUID de registro. No devuelve saldos, pagos, cierres ni datos
personales; no requiere ni concede `cash.shift.read`. La lista histórica `/cash/shifts` exige ese
otro permiso y no se amplía. Se reutilizan guardas de alcance/turno; no se crea un segundo ledger.
Duplicidad de turnos OPEN para un código se rechaza con `cash_shift_ambiguous`, nunca se elige uno.

La UI valida cualquier preferencia local contra esta respuesta. Una preferencia sólo se conserva
por organización/actor/sucursal; el `pos_register_id` global antiguo es como máximo una pista,
nunca autoridad. Se selecciona la pista válida, o la única caja OPEN; varias sin pista requieren
elección, cero permite borrador pero bloquea confirmación. Sin permiso se muestra el motivo sin
consultar datos de caja. Cambiar contexto descarta respuesta tardía y selección, conserva la guarda
de borrador existente y no mueve una compra persistida a otra sucursal. Antes de enviar, la UI exige
que la sucursal del documento coincida con el contexto activo revisado. La API coteja sucursal del
body, documento y permisos vigentes; no puede demostrar qué sucursal está seleccionada en el
navegador de un actor autorizado en varias. Un cambio de contexto UI bloquea el envío/recuperación
de la intención anterior hasta regresar explícitamente a su contexto autorizado; no cancela un
comando que ya se envió y puede estar confirmado. No se agrega una sesión de sucursal server-side.

**Confirmación y replay.** La UI nueva envía `Idempotency-Key` y `{branch_id, register_id,
expected_cash_shift_id}` para efectivo; para otros métodos sólo `{branch_id}`. El monto procede del
documento recalculado en backend, no de la UI. `expected_cash_shift_id` identifica el turno revisado.
La API valida tipos/coherencia, compara sucursal con documento y alcance, exige permiso de retiro
y revalida OPEN en la transacción. Si cambió el turno devuelve conflicto
`purchase_cash_context_changed` sin efectos; no redirige al nuevo turno de la misma caja.
Clientes antiguos con sólo `register_id` conservan el guard OPEN de su sucursal documental;
no se les asigna una caja implícita. No efectivo rechaza campos de caja en el contrato nuevo.

Serializar por documento antes de releer estado y decidir efectos; en PostgreSQL bloquear su fila
y en SQLite reutilizar la reserva de escritura existente. Mantener el guard compartido con cierre
y los locks de inventario, verificando orden compatible con cancelación y cierre. Claves diferentes
para la misma compra no pueden producir dos recepciones. Para una clave ya confirmada, reautorizar
y comparar actor, documento, sucursal y caja/turno explícitos antes de devolver el resultado.
Reutilizar `confirmation_idempotency_key`, `confirmed_by`, `branch_id`, `cash_movement_id` y el
turno del movimiento como evidencia persistente de esa identidad; no se prevé tabla ni migración.
El replay válido devuelve el documento vigente y sus referencias, incluso si después se cerró
el turno o se compensó la compra, sin exigir un nuevo OPEN ni volver a escribir. Una identidad
distinta produce conflicto; una clave de otra compra nunca se reutiliza. La implementación debe
probar que estos campos bastan, incluyendo registros antiguos, antes de declarar cerrado el gate.

Una transacción conserva recepción, costo Decimal, retiro `SUPPLY_PURCHASE`/`PURCHASE`, vínculo,
estado y auditoría; fallo en cualquiera revierte todo. `calculate_expected_cash` ya resta los
retiros: no restar además el total de compras. Cancelación conserva compensaciones y la exigencia
actual de que el turno original siga abierto; no se introduce una cancelación postcierre.

La revisión muestra método/sucursal/caja/turno/total y permanece abierta ante rechazo. Durante una
respuesta incierta se congela clave y body exacto hasta recuperar resultado. Antes del POST, guardar
en sessionStorage únicamente el sobre mínimo de confirmación (organización/actor/documento y
clave/body con IDs de sucursal/caja/turno), separado por contexto; nunca partidas, precios, notas,
tokens ni folios. Es metadata de recuperación del comando, no persistencia del borrador sensible.
Recargar consulta el documento y recupera ese intento con el mismo actor autorizado antes de ofrecer
una nueva confirmación; un borrador leído no demuestra por sí solo que no haya un POST en vuelo.
Eliminar el sobre tras resultado definitivo; cerrar sesión impide su uso por otra cuenta. No recrear
una clave automáticamente por timeout
ni cambiar caja dentro del mismo intento. Sin intención recuperable se muestra estado pendiente
y se relee el documento; una nueva intención sólo procede tras descartar la ejecución anterior.
Tras éxito se invalidan consultas de compra, inventario/costo y caja correspondientes al alcance,
sin exigir permisos de lectura adicionales ni hacer fallar una confirmación por fallo del refresco.

**Operación.** Preguntas: ¿qué compra retiró cuánto y de qué turno?, ¿el reintento duplicó efectos?,
¿qué guarda rechazó el retiro? Auditoría enlaza actor/sucursal/documento/movimiento/turno; logs
estructurados registran operación, resultado, código de rechazo y correlación, sin payloads, folios,
tokens ni claves idempotentes crudas. Pruebas de conteo y conciliación contestan la segunda pregunta.
No se agrega una regla de fondos insuficientes ni apertura automática: se conserva la política
existente. No se altera dinero personal, crédito, pagos mixtos ni cuentas por pagar.

### 51.9 PUR-DRAFT-001 — detalle, edición y descarte de compras pendientes

Estado: diseño e implementación R3 por persistencia, dinero e inventario futuro. Amplía FR-108 y
FR-207 sin cambiar fórmulas, permisos, estados, offline ni los efectos de confirmación/cancelación.

**Lectura y acciones.** `GET /api/v1/purchases` conserva el documento completo con sus partidas. La
lista de sucursal ofrece **Ver** a quien tenga `purchases.read`; **Editar**, **Confirmar** y
**Eliminar borrador** exigen `purchases.manage` y estado `draft`. Ver abre el detalle sin mutación.
Eliminar no ejecuta `DELETE`: solicita motivo y usa
`POST /api/v1/purchases/{purchase_id}/discard`, que vincula la intención al estado `draft`; conserva documento,
partidas y auditoría con estado `cancelled`, no crea reversas y deja de mostrarlo entre pendientes.
Una compra confirmada conserva la acción **Cancelar** y sus compensaciones vigentes.

**Edición autoritativa.** `PUT /api/v1/purchases/{purchase_id}` recibe el mismo cuerpo explícito de
captura más `expected_version`, `Idempotency-Key` y `If-Purchase-Preview`. La sucursal es inmutable y
debe coincidir con documento, contexto activo y permiso vigente. Sólo `draft` es editable. Python
revalida proveedor/presentaciones, exactitud Decimal, excepción, fecha y método; recalcula importes y
reemplaza encabezado y partidas en una única transacción. No acepta IDs de línea del cliente ni
calcula totales en TypeScript. El evento `purchase.updated` registra actor, sucursal, versión anterior
y nueva, campos cambiados, conteos, importes y hashes anterior/nuevo; no registra notas, evidencia,
nombres, payloads completos ni claves.

`purchase_documents.version INTEGER NOT NULL DEFAULT 1` aumenta exactamente una vez por edición.
`purchase_update_commands` conserva organización, sucursal, actor, documento, clave, hash de la
intención, versión esperada y resultado. Misma clave e intención autorizada recupera el resultado;
otra identidad, documento, versión o body entra en conflicto. El downgrade se bloquea si existen
recibos de edición o documentos con versión mayor a uno. La migración es aditiva y no reescribe
importes, estados ni partidas históricas.

**Carreras y revisión.** Actualizar, confirmar, descartar y cancelar serializan primero por documento. Edición
exige coincidencia exacta de `expected_version`; un valor obsoleto devuelve
`purchase_version_conflict` sin escrituras. La UI siempre envía la versión mostrada al confirmar,
editar o retirar. Para compatibilidad, un cliente anterior sin versión sólo puede transicionar un
documento todavía en versión 1; después de una edición recibe `purchase_version_required`. Si una
edición gana, una confirmación o descarte basados en la versión anterior fallan y obligan a revisar;
si la transición gana, la edición falla por estado. Un fallo al reemplazar partidas, auditar o
guardar el recibo revierte el comando completo. Previsualizar, ver, editar o descartar un draft deja
en cero sus movimientos de inventario y caja y no actualiza costo promedio ni precio vigente.

Crear y editar adquieren el lock de identidad documental normalizada (sucursal, proveedor, tipo,
folio) antes de bloquear presentaciones en orden de ID. Edición conserva antes su lock de sucursal
y documento. No se espera una identidad mientras se retienen presentaciones: crear un folio y
renombrar un borrador al mismo folio deben producir un único ganador y conflicto de identidad,
sin deadlock ni recibos o auditorías parciales. La validación del preview permanece bajo los locks
de presentación y el replay conserva su autorización y resultado original.

**Recuperación y operación.** El editor persistido se hidrata desde el snapshot servidor y usa una
clave de recuperación separada por organización, actor, sucursal y documento. Durante una respuesta
incierta congela clave, versión y body; nunca transforma un timeout en una intención nueva. Logs
estructurados emiten sólo `operation`, `result` y código estable. Preguntas operativas: ¿qué actor
cambió qué versión de qué documento?, ¿un replay repitió la edición?, ¿qué conflicto de versión o
estado evitó confirmar datos no revisados?, ¿un descarte de draft produjo algún efecto financiero o
de inventario? Recibos, auditoría y pruebas de ausencia de efectos responden sin exponer contenido
sensible. Despliegue y migración productiva requieren autorización separada.

## 52. POS-CAJERO-001 — captura, espera y confirmación de caja

### 52.1 Contratos conservados y presentación

Recoger agrupa visualmente dine-in/takeout con selector de cobro explícito. En **Cobrar al entregar**
(`takeout` no programado), el método previsto en Revisar pedido es opcional y desmarcable: permite
confirmar sin seleccionar método (`payment_method_intent: null`). **Domicilio** mantiene `delivery`
y método previsto obligatorio (`409 payment_method_intent_required`). Nuevo pedido inicia takeout.
No mesas ni cambios de permisos. Confirmar pedido crea ACCEPTED/tareas/reservas; cobro y
fulfillment permanecen comandos independientes. **Pedidos** (`History.tsx`) inicializa su filtro Día
con la fecha actual en `branchTimezone` (sin sobreescribir ediciones manuales del cajero), vacía la
fecha al pulsar **Limpiar filtros** y omite `from_utc`/`to_utc` en la pestaña **Programados**. La UI
no infiere entrega de pago ni preparación de aceptación; usa estado, production_tasks y
payment_status. Conserva snapshots, auditoría y compensaciones. Operación R3: órdenes `takeout` sin
método previsto emiten `ORDER_ACCEPTED` / `PAYMENT_CONFIRMED` con transición `payment_status=PENDING->CONFIRMED`,
y rechazos en `delivery` sin método devuelven código estable `payment_method_intent_required`.

KDS conserva tareas CANCELLED de versiones enmendadas como historial. Al completar una tarea,
la comprobación de trabajo pendiente excluye COMPLETED y CANCELLED; toda tarea activa pendiente
impide READY. Sólo cambia IN_PRODUCTION→READY cuando el conjunto activo quedó completado.
No resucita tareas canceladas ni altera eventos/consumos de versiones anteriores.

La proyección de contacto lee únicamente snapshots: teléfono primario activo de phones,
domicilio street/exterior/interior/neighborhood/postal_code/city/state y references/instructions,
con fallback legacy phone/address_text/notes. No consulta ni modifica el cliente vigente.
El teléfono normalizado del snapshot tiene precedencia para conservar el código de país en
acciones de contacto; el capturado sólo es fallback cuando el normalizado no existe.
React renderiza texto, nunca HTML de notas. line_notes se conserva al restaurar y cotizar.

### 52.2 Borradores locales sin comandos de dominio

localStorage versionado de captura activa y lista en espera, local a este navegador, con
contexto user_id/branch_id/register_id/transporte y gateway si aplica. Se valida esquema,
límites y contexto antes de restaurar. Web Locks mantiene un escritor exclusivo por contexto:
otra pestaña informa el bloqueo, sin sobrescribir captura; cerrar/navegar libera el bloqueo.
Si el navegador no soporta el bloqueo, la captura se bloquea con explicación visible.
Sólo contiene captura (líneas/selecciones/notas y IDs de
cliente/domicilio/repartidor, nombre y método previsto). Una proyección acotada del cliente
seleccionado conserva su presentación al recuperar; el dominio revalida IDs y captura snapshots
vigentes al crear la orden. No contiene tokens, autorizaciones de descuento,
pagos ni estado confirmado. Precios descriptivos guardados no son autoridad: siempre cotización
Python actual y validación de disponibilidad/dependencias. Persistir falla cerrado y visible.

Navegar/recargar conserva activo. Suspender guarda antes de vaciar; recuperar retira de espera
sólo después de escritura de captura activa. Cerrar sesión/401 limpia borradores. Una edición de
orden no se convierte en borrador nuevo. Checkout incierto bloquea suspensión/restauración hasta
recuperar comando con claves existentes; una respuesta confirmada retira la captura correspondiente.
Borradores no se sincronizan ni se presentan como órdenes offline; órdenes usan gateway/outbox
canónicos. La UI identifica claramente la conservación local del borrador.

### 52.3 Autoridad monetaria Python

Preview puro Python de efectivo recibe total autoritativo y texto decimal sin agrupadores,
máximo dos decimales. Rechaza bool/float, signo negativo, exponentes, exceso de precisión y
valores fuera de rango seguro. Devuelve received_cents/change_cents/shortfall_cents/can_confirm;
el cliente sólo presenta, sin restas/multiplicaciones financieras. Preview nunca escribe.
Cotización nueva puede incluir received_cash; preview de orden guardada usa ID y total vigente,
con payments.confirm y alcance. Gateway usa el mismo cálculo Python/autorización local.

Confirmar mantiene amount_cents=total del pedido, caja/turno vigentes y clave estable. El importe
recibido se vuelve a validar al confirmar; recibido/cambio son evidencia del comando, no otra
venta ni movimiento adicional. Campos opcionales conservan compatibilidad de consumidores
anteriores; snapshots históricos no se reescriben. No se incorporan tarifa o pagos mixtos.

El preview guardado es POST /api/v1/orders/{id}/payment-preview (o la misma ruta relativa
en order-api del gateway). La confirmación acepta received_cash opcional para compatibilidad;
cuando existe forma parte de la intención idempotente normalizada y evidencia en evento,
auditoría y cola de impresión. amount_cents mantiene su contrato de entero sin coerción de
float, bool o texto. Recibo técnico de pago guarda clave/cuerpo/contexto antes del POST en
sessionStorage. Una respuesta incierta sólo permite reintentar ese cuerpo; un rechazo de
dominio inequívoco permite corregirlo. Conflictos de idempotencia permanecen bloqueados.
`payment_already_confirmed` requiere consultar GET orders/{id} con el mismo transporte y
autoridad. Sólo ID coincidente y payment_status=CONFIRMED permiten mostrar pagado y liberar
el recibo. No se infiere cambio del efectivo de un comando que no confirmó el pago. Lectura
fallida o estado no confirmado conserva la intención pendiente; no se crea otro pago.

### 52.4 Verificación y operación

Las preguntas del plan POS-CAJERO-001 se responden por replay/idempotencia, conteo de tareas y
estado de impresión, recuperación/aislamiento de borrador y auditoría de actor/turno/sucursal.
Se usan códigos de error y resultado de comando, nunca teléfono/domicilio o payload en logs.
Se prueban fronteras central/gateway y guardas existentes antes de la auditoría R3 independiente.


Notas nuevas o modificadas se validan en creación y enmienda (texto, máximo 500). Cotización
sólo exige texto y no escribe; una enmienda puede conservar literalmente una nota histórica
mayor mediante source_line_id de su propia línea activa y el mismo producto. La fuente no
puede repetirse y se valida antes de escribir; también determina supersedes_line_id. Borrar
o reordenar otras líneas no cambia esta relación. Consumidores sin fuentes conservan linaje
posicional, pero no reciben exención de notas largas. Cuando hay fuentes explícitas, líneas
sin fuente son nuevas. No se trunca contenido histórico.
La captura activa conserva selección de destino/cliente incluso antes del primer producto;
suspender exige al menos una línea. Recuperación de checkout exige también la caja exacta.
Una autorización operacional ausente/401 limpia captura local e invalida su escritor, pero no
borra el recibo técnico incierto: se recupera tras renovar autoridad en el mismo contexto.
Logout elimina los recibos técnicos de pago/checkout/fulfillment. Gateway caído no borra captura.
No se añade cancelación desde esta vista: la auditoría detectó falta heredada de serialización
común con pago/KDS. Su habilitación requiere corrección y gate PostgreSQL cancel/cancel,
cancel/pay y cancel/KDS. Fulfillment conserva las transiciones y CAS canónicos existentes.
Impresión usa GET print-jobs y POST print-jobs/{id}/retry sólo para FAILED, con ambos permisos;
no existe contrato para reimprimir un ticket ya impreso en esta POS.

## 53. UIX-USABILITY-001 — preferencia visual del catálogo POS

### 53.1 Contrato y persistencia

`branches.pos_catalog_visuals_enabled` es un booleano no nulo con default `true`. La sesión
canónica lo publica dentro de `active_branch`; consumidores anteriores que no conozcan el campo
mantienen el catálogo actual. `PUT /api/v1/branches/{branch_id}/pos-catalog-appearance` acepta
únicamente `{ "visuals_enabled": boolean }`, vuelve a autorizar `admin.manage`, bloquea la sucursal,
persiste y audita actor, sucursal y valor. No se almacena como preferencia del navegador.
El bundle offline ya incluye la fila completa de sucursal: antes de hidratar, un gateway SQLite
existente agrega la columna con default visible si aún conserva el esquema anterior.

### 53.2 Presentación y alcance

Configuración agrega **Apariencia del catálogo** sólo para quien posee `admin.manage`. Al guardar,
el valor confirmado por el PUT se aplica de inmediato a la sesión React. En arranques con gateway,
una consulta central con timeout corto combina sólo esta preferencia de la misma sucursal; sin
respuesta o sin red se conserva el último valor del bundle firmado hasta su renovación. `true` conserva
imágenes/iconos centrales;
`false` retira los visuales de tarjetas de grupo, subgrupo y producto y aumenta tamaño/jerarquía de
sus nombres mediante una clase de estado. Precio, favorito, foco, área clicable y nombre accesible
no cambian. `pos-sale-menu` conserva siempre `getCatalogGroupIcon`: la preferencia no afecta la
barra superior ni iconos funcionales de cuenta, búsqueda o navegación.

### 53.3 Migración, operación y reversión

La migración es aditiva y reversible mientras no existan preferencias `false`; el downgrade
cierra primero la ventana de escritores en PostgreSQL y se bloquea si perdería una decisión
explícita. No hay backfill inferido. Preguntas operativas: ¿quién
cambió la preferencia y en qué sucursal?, ¿qué valor usa la sesión activa?, ¿la barra superior
conserva sus iconos? `pos.catalog_appearance.updated`, sesión y pruebas semántico-visuales responden
sin registrar datos personales adicionales. La migración o despliegue productivo requieren
autorización separada.

## 54. UIX-CATALOG-COLOR-001 — jerarquía cromática del catálogo POS

### 54.1 Paleta determinista

El menú superior usa botones blancos y texto oscuro, conforme a PRD-FR-260 y al cambio de marca
Mimenu de `35e3396`. Cada `CatalogMenuGroupId` conserva icono, etiqueta y clase explícita. Las
variables pastel del área central se derivan del ID canónico (`all`, `food`, `drinks`, `other`,
`favorites`), sin inferir clasificación a partir de nombres ni agregar persistencia.

### 54.2 Aplicación y accesibilidad

Los botones de `pos-sale-menu` conservan contraste AA de texto en reposo, hover y selección. El
grupo activo se distingue por `aria-pressed`, borde y elevación; foco mantiene contorno visible.
`pos-sale-screen` publica la clase de `activeMenuGroup` para las superficies centrales; sus
variables existentes de superficie y texto conservan contraste AA. El modo sin iconos de §53
no retira los iconos del menú superior ni altera navegación, clasificación, precios o carrito.

### 54.3 Compatibilidad

La paleta es CSS/React presentacional: no cambia API, PostgreSQL, SQLite, bundle offline, permisos ni
estado de pedido. Búsqueda y Favoritos pueden iniciar directamente en productos, pero la clase sigue
derivándose de `activeMenuGroup`; **Todo** y **Favoritos** tienen paletas explícitas y no reutilizan
accidentalmente la última categoría visitada.

## 55. MODIFIER-SCOPE-001 — catálogo compartido de modificadores

### 55.1 Autoridad y modelo

`modifier_sets` es la cabecera corporativa versionada; `modifier_set_products` conserva el alcance
explícito y `modifier_groups.modifier_set_id` permite que el árbol normalizado vigente pertenezca a
un set o a un producto, nunca a ambos. Las opciones continúan en `modifier_options`, por lo que los
recargos en centavos, cantidades `Decimal`, overrides de sucursal y snapshots usan el mismo motor.
Los grupos existentes conservan `product_id`; no hay consolidación ni asignación inferida durante la
migración. La baja lógica preserva IDs usados por historia.

### 55.2 API transaccional

`GET/POST /api/v1/catalog/modifier-sets`, `PUT/DELETE /api/v1/catalog/modifier-sets/{id}`,
`GET/PUT /api/v1/catalog/modifier-sets/{id}/configuration` y
`PUT /api/v1/catalog/modifier-sets/{id}/products` requieren autoridad corporativa y
`catalog.manage`. Crear, renombrar, archivar, editar el árbol o reemplazar el alcance exige
`Idempotency-Key`; cada
respuesta persistida incluye versión. `expected_version` y bloqueo de cabecera impiden lost update.
Producto inexistente, inactivo, no corporativo, conjunto vacío, insumo fuera de alcance o una segunda
profundidad de `product_component` rechazan toda la transacción. La auditoría registra set, versión y
conteos, no payloads de inventario. Un producto relacionado con un set no puede ser cabecera ni
componente de combo fijo. Sí puede ser un componente seleccionable cuando el set contiene únicamente
modificadores ordinarios. Los writers adquieren `product-composition-mode` para cabecera y componentes en orden estable, además
de `shared-modifier-product`, para que ambos órdenes de escritura fallen cerrados sin carrera.
Archivar cambia a estado `archived` la cabecera, sus relaciones, grupos y opciones en una sola
transacción; el nombre almacenado recibe un sufijo técnico único para permitir una configuración
nueva con el mismo nombre visible. Los snapshots aceptados nunca dependen de esas filas archivadas.

### 55.3 Lectura POS, precio e historia

`list_product_modifiers` une grupos legados del producto con grupos activos de sets activos cuya
relación al producto siga activa. El resultado usa los mismos IDs de opción para todos los productos
asignados y pasa por `_apply_order_modifiers`; Python vuelve a validar disponibilidad, cardinalidad,
recargo e inventario al aceptar. Una asignación retirada desaparece de ventas nuevas. Los snapshots
de líneas aceptadas conservan nombre, texto, precio y efecto aplicados y no se consultan de nuevo.
Comentarios, extras universales y composición fija no cambian de autoridad. Una opción seleccionable
puede resolver grupos ordinarios del producto hijo; su payload `component_modifiers` se vuelve a
validar y cotizar en Python y queda anidado en el snapshot de la línea.

### 55.4 Administración y operación

`/admin/modifiers` aparece junto a Comentarios del pedido. Reutiliza selección jerárquica por
categoría/producto y su patrón de trabajo en dos columnas: alcance a la izquierda y creación o editor
de grupos/opciones a la derecha. Comunica estados vacío/parcial/completo, mantiene visibles los
requisitos de creación y conserva el borrador ante errores. Un intento incompleto no envía el comando:
explica el nombre o alcance faltante y dirige el foco al campo correspondiente. Es
la única superficie administrativa visible para modificadores: el editor compartido ofrece productos
componentes, permite editar el nombre y eliminar la configuración completa con confirmación, pero
oculta copia; Productos no monta pestaña, resumen, enlace ni editor de modificadores.
Un grupo nuevo inicia con cero selecciones incluidas para no neutralizar silenciosamente un recargo
capturado. El editor explica que `0` cobra cada opción desde la primera y que cualquier valor mayor
reserva, por orden de selección, opciones sin recargo. La POS comunica en la línea si la selección
quedó sin recargo o con recargo estimado, pero el importe de línea y cuenta continúa viniendo
exclusivamente de `/orders/quote` y del mismo motor Python usado al aceptar y cobrar. La captura
asistida conserva precio de catálogo y precio aplicado por separado y respeta la misma posición
incluida antes de transferir el borrador editable al carrito.
Crear y reemplazar alcance registran en cuarentena de memoria el cuerpo y la clave idempotente antes
de enviar. Un `401` vuelve al mismo workspace tras autenticar, remonta el borrador y reintenta el
comando exacto; no persiste credenciales ni el payload en almacenamiento durable del navegador.

Preguntas operativas: ¿qué actor cambió árbol o alcance?, ¿qué versión confirmó el Admin?, ¿qué sets
efectivos recibió un producto?, ¿qué precio/opción congeló la venta? Auditoría, versión, lectura POS
y snapshot responden respectivamente. Migración y despliegue productivos requieren autorización
separada. En release, la migración autorizada a `0075_shared_modifier_sets` debe completarse antes de
publicar la UI que depende de `modifier_sets`, seguida por smoke acotado; el downgrade se bloquea
mientras exista catálogo compartido para no perder configuración.

### 55.5 Compatibilidad del catálogo offline

Los paquetes firmados v1/v2/v3 omiten `modifier_set_id` en grupos directos y el decodificador lo
normaliza a null. SQLite existente agrega esa columna nullable sin reescribir filas; las tablas de
sets y asignaciones vacías permiten las consultas del motor actual y los targets FK. No se importan
tablas por recorrido indiscriminado del metadata en el catálogo de sólo lectura.

El emisor comprueba exactamente los productos del snapshot. v1/v2/v3 siguen rechazando una asignación
activa con `offline_shared_modifiers_unsupported` antes de firmar o renovar y no pueden introducir
`modifier_set_id` no nulo. `ord-off-catalog/v4` transporta `modifier_sets`,
`modifier_set_products`, grupos y opciones íntegros, conserva la generación/clasificación de v3 y
se hidrata en orden FK antes de atender pedidos. Historia y paquetes legados siguen operativos; un
gateway anterior rechaza v4 por versión en vez de vender omitiendo opciones.

## 56. EXP-001 — Conceptos de gasto y Gastos

Implementación R3 local; evidencia y liberación en plan EXP-001. Autoridad: FR-263..265; integra FR-052/216/220 sin convertir
un gasto en compra. El cambio usa el ledger existente, no crea otro saldo editable.

### 56.1 Límites, interfaz y permisos

Dos vistas compartidas en Administración y su acceso desde POS: **Conceptos de gasto** y **Gastos**.
El catálogo permite alta, edición y archivo. El listado de gastos muestra folio interno, concepto,
sucursal, fecha, importe, método y estado; permite captura/revisión/detalle, filtros y anulaciones
autorizadas. Formulario: concepto activo, fecha de comprobante explícita, total MXN, método sin
selección implícita, referencia/comprobante, observaciones y referencias de evidencia. Impuesto
informativo opcional incluido en total; nunca calcular IVA automáticamente. Referencia y evidencia
son obligatorias al confirmar efectivo conforme al estándar de egresos; sin inventar un comprobante
cuando falta. Para otros medios referencia obligatoria, evidencia opcional. Un beneficiario puede
describirse en observaciones, sin catálogo de proveedores ni FK a él.

Nuevos permisos persistidos: `expense.concept.read` y `expenses.read/manage` para
Supervisor, Administrador y Dueño; `expense.concept.manage` y `expenses.cancel` sólo Dueño.
Efectivo exige además `cash.movement.withdraw`; anular efectivo exige `cash.movement.compensate`.
Consultar estadísticas conserva `reports.expenses.read`. No inferir permiso por nombre/rango de rol
en runtime ni por `purchases.manage`; migración asigna la matriz a roles canónicos, no a roles
personalizados ni al legacy Administrador corporativo como si fuera Dueño. Todos los comandos y
replays revalidan organización, permiso y alcance. Catálogo corporativo no habilita otras sucursales.

### 56.2 Modelo y estados

Tablas nuevas, migración aditiva desde el head real al implementar:

- `expense_concepts`: UUID, organización, código inmutable único por organización, nombre,
  descripción, estado active/archived, versión de concurrencia, actor y marcas UTC. Cambios auditados;
  no delete ni reutilización de códigos archivados. Ejemplos del PRD son propuestas de contenido,
  no altas productivas automáticas. Nombre 1..160, código 1..64, descripción hasta 600 caracteres.
- `expense_documents`: UUID, organización/sucursal, folio interno único generado por servidor,
  concepto y snapshot de código/nombre al confirmar, fecha documental local explícita, total_cents
  positivo entero, tax_cents opcional entre cero y total, moneda MXN, método enum cash/transfer/card/other,
  referencia hasta 120, notas hasta 600, evidence_refs acotadas con esquema seguro existente,
  estado draft/confirmed/cancelled, versión, actores/timestamps y vínculo a retiro/compensación.
  No columnas supplier_id, presentation_id, item_id, warehouse_id ni recipe_id. DTO también las rechaza.
- `expense_commands`: recibo durable con organización, actor, tipo/objetivo, clave idempotente,
  hash canónico de body+versión revisada y resultado; unicidad organización+clave. Sirve para crear,
  editar y transicionar documentos y conceptos. Recibo, auditoría y efecto comparten commit.

Importes entran como enteros de centavos en el contrato (límite técnico entero seguro acordado en
schema, sin floats); captura decimal se valida exactamente antes de convertir. Acumulados se
calculan en Python con enteros/Decimal, nunca sumas monetarias JS. Proveedor/almacén no se consultan
como precondición. La sucursal sí debe existir y estar autorizada.

Máquina: draft permite editar con versión y confirmar o descartar mediante cancelled;
confirmed sólo admite cancelación compensatoria; cancelled es terminal. La fecha documental no
altera confirmed_at/cancelled_at del servidor. Borrador sin turno es válido; concepto archivado entre
captura y confirmación obliga a elegir uno activo. Confirmado es inmutable; editar concepto no
reescribe su snapshot. Código/nombre del concepto se resuelven en servidor, no se aceptan del cliente.

### 56.3 Contratos online y operación transaccional

Rutas versionadas implementadas (esquemas estrictos y errores de negocio estables):

| Ruta `/api/v1` | Permiso y efecto |
| --- | --- |
| GET `/expense-concepts` | expense.concept.read; activos por defecto, archivo para gestión autorizada |
| POST `/expense-concepts`, PATCH `/{id}`, POST `/{id}/archive` | expense.concept.manage; versión, idempotencia y auditoría |
| GET `/expenses`, GET `/expenses/{id}` | expenses.read; alcance, filtros, cursor y detalle |
| POST `/expenses`, PATCH `/expenses/{id}` | expenses.manage; creación/edición de draft sin efectos financieros |
| GET `/expenses/cash-context?branch_id=...` | expenses.manage + cash.movement.withdraw; metadatos OPEN mínimos |
| POST `/expenses/{id}/confirm` | expenses.manage; efectivo requiere permiso de retiro y turno revisado |
| POST `/expenses/{id}/cancel` | draft: expenses.manage; confirmed: expenses.cancel y, si cash, permiso de compensación |
| GET `/expenses/summary` | reports.expenses.read; agregados operativos por filtros autorizados |
| GET `/expense-commands/{key}` | Recupera recibo del mismo actor tras reautorizar alcance y permiso original |
| POST `/expense-commands/{key}/resolve` | Bajo el lock del comando, devuelve el recibo o registra un cierre definitivo de clave todavía no ejecutada |

Contrato compartido: `packages/contracts/operating-expenses-v1.ts` y
`operating-expenses-v1.schema.json`. Total permitido: 1..2147483647 centavos, por compatibilidad
con INTEGER del ledger existente; impuesto incluido opcional 0..total. Fecha documental estricta
YYYY-MM-DD; no se usa float. Listado keyset por created_at descendente/id ascendente, límite 1..100,
next_cursor ligado a actor/sucursal/filtros/límite. Summary agrega en SQL sobre confirmación y
anulación, sin depender de la página. Acepta periodo UTC semiabierto o fechas locales inclusivas
from_date/to_date con sucursal explícita; el servidor convierte usando su zona horaria.

Recuperación: sessionStorage conserva sólo clave/ruta/método ligados a actor y sucursal; contenido
y evidencia permanecen en memoria/servidor. Un resultado incierto congela nuevos comandos hasta
recuperarlo. GET sin recibo no demuestra que el POST no se ejecutó; resolve escribe un tombstone
bajo el mismo lock para impedir un envío tardío. No anula un documento ya confirmado. Al cerrar
un intento se recupera su resultado existente o se permite una nueva captura con otra clave.

Registrar rutas estáticas antes de `/{id}`. Mutaciones requieren Idempotency-Key; edición/transición
incluye versión revisada. Clave repetida con misma intención autorizada recupera resultado; misma
clave con actor/objetivo/body diferentes da conflicto. Reautorizar antes de devolver recibo; replay
exitoso después del cierre o anulación no ejecuta de nuevo ni exige un turno OPEN nuevo.

Contexto de sucursal/caja sigue PUR-CASH-001 §51.8, extrayendo un resolver compartido parametrizado
por permiso de dominio; Gastos no exige purchases.manage. Reutiliza alcance/guardas, no la API de
Compras ni sus modelos. Preferencia POS validada, única caja propuesta, varias requieren selección.
Body cash contiene branch_id, register_id, expected_cash_shift_id y versión; no cash prohíbe campos
de caja. La UI verifica contexto activo; API verifica documento/body/permisos/turno. Cambio de
cuenta/sucursal invalida lecturas e intentos aún no enviados; nunca reasigna un comando en vuelo.

Confirmar bloquea documento y relee estado/versión, bloquea también la fila del concepto antes de
revalidar su estado para serializar contra archivo/edición, revalida sucursal, y si cash usa el guard
OPEN compartido con cierre. SQLite conserva serialización de escritura; PostgreSQL lock de fila y
orden documentado compatible con cierre/cancelación. Genera un `cash_movements` withdrawal por total,
`reason_code=OPERATING_EXPENSE`, `source_type=EXPENSE`, `source_id=expense.id`, sin concepto manual
obligatorio ni creación automática de catálogo de caja. Copia referencia/evidencia del documento.
Las guardas de identidad/versionado, movimiento, transición, auditoría y recibo son atómicas.
El rechazo o fallo de BD produce rollback completo. No cash ejecuta la misma transición sin ledger.
Ninguna ruta llama recepción, reserva, costeo, producción o actualización de precios de proveedor.

Anular confirmed requiere motivo. Cash exige evidencia de devolución real, bloquea el turno original
OPEN y crea depósito del mismo importe, enlazado al retiro, con fuente EXPENSE_CANCELLATION; si ya
cerró no se redirige a otro turno ni se altera el cierre. No cash registra la reversión documental
sin operar bancos. El endpoint manual de compensación rechaza el retiro EXPENSE, el depósito
EXPENSE_CANCELLATION y cualquier descendiente enlazado a ese documento antes de intentar replay
o escritura; remite al documento para no dejar estados divergentes. La pertenencia se comprueba
mediante enlaces persistidos, no sólo un source_type recibido del cliente. Cierres pueden leerlos
normalmente. Doble anulación
no crea dos depósitos. Cancelar draft no genera reversa estadística ni movimiento.

UI conserva error y captura; durante incertidumbre congela clave/body/versión y permite recuperar
el mismo comando. Sobre mínimo de IDs/clave en sessionStorage por actor/organización/sucursal,
sin evidencia, notas ni tokens. Guardar draft ya persiste en servidor. No regenerar clave por timeout.
Refrescar listas/resumen/caja autorizado tras éxito no puede repetir un comando si falla el refresco.
Sin conectividad no se envía ni presenta confirmación exitosa; este incremento online no modifica
gateway, colas offline ni contratos de compras.

### 56.4 Estadísticas y compatibilidad

Documento confirmado crea evento `expense` en confirmed_at; cancelación de confirmado crea
`expense_cancellation` inverso en cancelled_at. Fuente nueva agrega concepto snapshot y método;
importe bruto confirmado, reversas y neto por concepto/sucursal/método proceden de la misma proyección
Python para `/expenses/summary` y `/reports/expenses`. Borradores y cancelaciones de draft no cuentan.
Periodo UTC semiabierto convertido desde zona IANA de sucursal; fecha de comprobante se muestra
pero no retrofecha eventos. Null tax conserva impuesto desconocido, nunca se convierte a cero.

Extender reporte canónico FR-220 con esas fuentes y excluir EXPENSE/EXPENSE_CANCELLATION de retiros
manuales por identidad documental, no por texto del concepto. Conservar compras y retiros históricos
como categorías separadas; no transformarlos automáticamente en Gastos ni sumarlos otra vez.
Actualizar DTO/esquemas/consumidores del reporte juntos, incluyendo enums de fuente, paginación y
cursor ligado a filtros. Verificar clientes existentes antes de liberar: no publicar una respuesta
incompatible con consumidores estrictos sin versionar el contrato afectado. `/expenses/summary`
incluye sólo documentos EXP-001, nunca compras ni el total del ledger. Agregados cubren todo el
filtro, no sólo la página visible; índices de organización/sucursal/fecha/concepto sostienen la consulta.

`reconciliation_reports.py` y dashboard corporativo hoy derivan gastos fijos de retiros, incluso por
texto del concepto. Para EXPENSE usar fuente/vínculo explícitos; no depender de palabras como retiro
o bóveda. Efectivo esperado continúa derivado sólo de movimientos del turno, incluyendo retiro y
depósito EXPENSE una vez; gastos no cash jamás entran a esa fórmula. Mantener contratos legacy de
conciliación de caja y rotular sus totales como salidas de efectivo; estadísticas nuevas de todos
los medios se muestran aparte y no se presentan como utilidad contable. Pruebas de reconciliación
deben cubrir documento/ledger/reporte/resumen y consumidores del dashboard, no sólo una vista nueva.

### 56.5 Migración, auditoría y verificación

Migración 0076 crea tablas/índices/permisos/FK/constraints y soporta SQLite/PostgreSQL.
Valida IDs canónicos, organización, nombre y scope antes de escribir; no concede por nombre a
roles externos. Colisiones de permisos o grants externos en downgrade bloquean la operación.
La definición v1 se conserva en expense_schema_v1.py como contrato congelado de migración. Relaciones e IDs
se validan contra organización y sucursal; ninguna FK nueva apunta a inventario o proveedores.
Restricciones impiden importe no positivo, tax fuera de total y vínculo cash en documento no cash.
Índices únicos de comando y referencias de movimiento evitan doble ejecución. No backfill por
nombre de gastos fijos antiguos. Downgrade sólo sin conceptos de gasto, documentos/comandos ni
movimientos asociados; un catálogo auditable sin documentos también bloquea la eliminación.
Revertir aplicación deshabilita nuevas capturas, conserva lecturas/
historia y no elimina registros. Despliegue debe mantener compatibles los lectores de movimientos
y reportes; no volver a una versión que desconoce EXPENSE sin un gate de compatibilidad explícito.

Preguntas: ¿qué gasto produjo qué retiro?, ¿por qué falló y quedó sin efectos?, ¿se duplicó en caja
o estadísticas?, ¿se anuló con devolución real? Auditoría registra actor, alcance, concepto snapshot,
documento, transición, referencias de movimiento y motivo; logs sólo operación/código/resultado y
correlación sin evidencia, razones libres, tokens ni clave cruda. Pruebas de conteos/sumas y enlaces
permiten refutar duplicación. El historial de inventario/costo/proveedores debe permanecer idéntico
antes/después de crear, confirmar, reintentar y anular, con cualquiera de los cuatro métodos.

## 57. AUD-CORE-001 — Remediación de compras, gastos, caja y alcance

Estado: especificación R3 del 2026-10-09; runtime y gates en verificación. Plan de ejecución en
`implementation-plans/AUD-CORE-001.md`. Complementa §34.7, §38, §40, §51.8 y §56;
no sustituye PUR-CASH-001 ni acredita sus pruebas. PRD funcional existente conserva autoridad.

### 57.1 Proyecciones financieras y atribución temporal

`calculate_expected_cash` sigue siendo autoridad del efectivo por turno: apertura + pagos cash
CONFIRMED + depósitos confirmados - retiros confirmados, conservando cash_reversal legacy según §38.
Conciliación, consolidado y Excel reutilizan el mismo predicado y cálculo para la misma población
de turnos; los desgloses son clasificaciones de esos efectos, no cargos adicionales. Una compra
no se resta por documento después de haber restado su retiro. Movimientos excluidos por estado
siguen excluidos y observables; no normalizar estados históricos ni clasificar desconocidos como cash.

Identidad de fuente/vínculo determina las categorías: PURCHASE se desglosa por compra/proveedor;
EXPENSE por concepto snapshot; sus compensaciones se enlazan al original; otras fuentes conservan
su clasificación legacy sin convertirse en documentos de Gastos. Ningún movimiento entra en dos
categorías de egreso. Gastos no cash participan en estadísticas operativas, nunca en esperado de caja.
La compensación manual PURCHASE admitida por caja conserva la categoría del proveedor por su
original, aun cuando no cancele el documento. No se presenta además como depósito genérico.
Un vínculo documental inválido no se sustituye por datos inventados: se identifica como discrepancia
de integridad y no se certifica la conciliación. Fuentes nuevas no conocidas requieren actualizar
el contrato y consumidores antes de liberación, no un fallback permisivo.

El evento positivo de compra usa confirmed_at; la reversa exige confirmed_at no nulo y usa
cancelled_at. Descartar draft no genera evento. Nunca filtrar el positivo por status actual:
cancelar mañana conserva el positivo de hoy. En conciliación cash la fecha del movimiento efectivo
determina el egreso/devolución; el documento aporta descripción y vínculo, no una segunda fuente
monetaria. Fecha documental y created_at no retrofechan confirmaciones ni recepciones reportadas.
Datos originales, snapshots de cierre y marcas de auditoría revisada no se reescriben al corregir
una proyección. Un reporte corregido es una lectura actual de historia, no un nuevo cierre certificado.

§40.1 se expresa equivalentemente como [medianoche local, siguiente medianoche local) convertido
a UTC con la zona IANA de la sucursal; no sumar 24 horas en UTC ni usar la zona del servidor.
Conforme D-01/D-02 aprobadas el 2026-10-09 («Adelante»), el saldo selecciona los turnos de la
organización/sucursal abiertos en ese intervalo local. OPEN usa todos sus efectos confirmados;
el saldo puede evolucionar hasta el cierre. En PostgreSQL la selección ordenada toma FOR SHARE
y sostiene el estado/ledger frente a escritores que toman el guard del turno. El lector no
adquiere luego branch fence ni locks de documentos; SQLite conserva su semántica transaccional
local. Consolidado/Excel acumulan esos locks hasta finalizar la lectura; su duración y esperas
son un riesgo operativo medible antes de publicación, sin certificar ausencia universal de carreras. OPERATIVELY_CLOSED usa expected_cash_cents congelado
en cash_shift_closures. Los detalles verificables leen efectos hasta closed_at inclusive y deben concordar
con apertura, cash, depósitos, retiros y cobros del snapshot; una discrepancia falla cerrada,
sin reescribir el cierre ni fabricar una partida de ajuste. Un efecto confirmado posterior al
cierre falla con conflicto explícito. Los desgloses reconstruidos no se presentan como snapshots
congelados de categorías; sólo los totales de cierre lo son. Los turnos legacy cerrados pueden usar
su cash_shift_cuts como snapshot explícito, verificando apertura, cobros, esperado y diferencia.
No se suman cortes por usuario: representan períodos/actores distintos del turno completo.

El reporte v2 expone contract_version=2, population (kind=shifts_opened, shift_ids, timezone,
from_utc/to_utc, frozen_shift_ids), balance y desgloses de esa población. activity tiene
kind=calendar_events y sus propios totales/desgloses en el intervalo semiabierto de created_at
efectivo; no incluye apertura, esperado, contado ni diferencia. Positivos y compensaciones se
conservan en sus días aunque el turno se haya abierto otro día. Consolidado suma separadamente
cada población y cada turno una sola vez por su apertura; no es una existencia simultánea de cajas.

physical_count registra status=PENDING|COUNTED|EMPTY, counted_shift_ids y pending_shift_ids.
Un cash_shift_cuts histórico FINAL de un turno CLOSED, con vínculo/scope íntegros,
created_at concordante con closed_at y snapshot concordante, es
una fuente física explícita; su contado no negativo y diferencia contado-esperado se validan.
Estados desconocidos o incoherentes fallan cerrados; el lector no autoriza nuevas escrituras legacy. Sin fuente equivalente: physical_cash_count
y difference=null; con población vacía: EMPTY y ambos null, incluidos consolidados sin sucursales;
sus nueve totales de actividad permanecen cero bajo el mismo contrato. Nunca inferir contado de un campo
JSON closing_cash_cents, apertura o cierre operativo. Cero físico real permanece 0. Una población
con un turno pendiente conserva ambos totales nulos. La revisión gerencial sigue independiente.
Su botón refleja las alternativas de autorización vigentes del backend: audit.read,
branch.admin.access o admin.manage, con alcance activo; cash.shift.close por sí solo no autoriza
esta acción. Esta paridad no añade grants ni modifica la autoridad del comando.

GET /api/v2/reports/branch-reconciliation/{daily,consolidated,export} conserva dashboard.read y
alcance; audit continúa en v1. Los consumidores Admin/POS usan v2 y descarga autenticada con el
mismo token. El export vigente es mensual y requiere sucursal explícita; Admin no sustituye
Todas las Sucursales por la primera sucursal, y etiqueta el alcance/mes del archivo.
El consolidado sin `branch_id` selecciona sólo sucursales activas de la organización y revalida
permiso financiero y `dashboard.read`; una sucursal inactiva no se itera como objetivo vigente ni
convierte una consulta corporativa válida en `permission_denied`.
Campos monetarios existentes siguen en pesos exactos calculados con Decimal; sólo
contado/diferencia admiten null. En HTTP v2 el dinero usa cadenas decimales canónicas de dos
posiciones (ej. "1700.00"), nunca serialización float ni concatenación accidental. El cliente
valida el formato y usa BigInt de centavos para sumas de presentación y formato MXN; la autoridad
del saldo continúa en Python/Decimal. Cantidades/IDs de filas y contract_version siguen enteros.
v1 falla con reconciliation_contract_upgrade_required
tras validar autorización, porque no representa las dos poblaciones ni la ausencia de arqueo; no vuelve
a ejecutar la fórmula defectuosa. Los contratos JSON/TypeScript documentan v2. Excel etiqueta
ambas poblaciones, deja celdas de contado/diferencia vacías cuando pendientes y conserva cero real.

### 57.2 Transiciones de compra, locks e identidad

Implementar íntegramente §51.8. Efectivo es método único con booleano derivado, lista cerrada de
métodos, contexto mínimo parametrizado por permiso y expected_cash_shift_id en el contrato nuevo.
Reutilizar el resolver de Gastos con purchases.manage sin acoplar modelos de Compras y Gastos.

Confirmación/cancelación autorizan organización, sucursal activa y permisos vigentes del documento;
el nombre de rol, un parámetro del navegador o una FK aislada no conceden autoridad. El replay
revalida alcance y actor pero no exige un nuevo turno OPEN para un resultado previamente confirmado.
Sucursal inactiva bloquea nuevas transiciones y no elimina historia; acceso histórico especializado
no se amplía dentro de esta corrección. Cambiar actor, documento, sucursal o contexto de pago bajo
la misma clave devuelve conflicto antes de cualquier nuevo efecto.
Antes de devolver replay o compensar se valida la identidad completa de los originales: retiro
PURCHASE, importe y actor confirmador, organización/sucursal/turno y flags; conjunto de recepciones
contra líneas/snapshots, con documento, organización/sucursal/almacén, unidad, cantidades/costos,
actor y estado confirmado. Original ausente, adicional o inconsistente produce
purchase_effect_integrity_conflict sin efectos; no autoriza otro almacén por una referencia corrupta.
La validación no exige turno OPEN para replay válido ni reescribe originales legacy válidos.

Tomar el lock de documento y releer el estado antes de decidir efectos. PostgreSQL utiliza fila
FOR UPDATE; SQLite conserva la reserva de escritura existente. Confirmación y cancelación siguen
un mismo orden estable: sucursal con FOR NO KEY UPDATE, documento, guard OPEN del turno cuando
corresponda y locks de inventario ordenados por sucursal/almacén/insumo. La sucursal serializa con
el fence de escritores de órdenes/KDS sin conceder ni cambiar autoridad offline. NO KEY UPDATE
permite el KEY SHARE de referencias FK de movimientos manuales que ya poseen el turno, evitando
invertir branch/shift. Se verifica con PostgreSQL real, incluyendo esperas implícitas de FK.
La guarda compartida de turno adquiere antes branches FOR KEY SHARE, filtrada por organización
y sucursal, adelantando la protección que necesitaría la FK del movimiento. Evita que caja manual,
compensación o EXP retengan shift mientras un cierre/fence fuerte retiene branch. Es compatible
con el NO KEY UPDATE previo de Compras; no cambia fences, grants ni autoridad offline. Se relee
OPEN después de cualquier espera. Un cierre ganador rechaza el movimiento sin efectos parciales.
Comprobar el orden real con cierre, movimientos manuales y compensaciones: ninguna ruta que ya
tenga turno bloqueado debe esperar documento/inventario en orden inverso. Las guardas operativas
preexistentes prevalecen; la prueba de carreras es el gate para aceptar el orden concreto.

Actualizar draft -> confirmed y confirmed -> cancelled con predicado de estado bajo el lock;
comprobar fila afectada. Una clave diferente contra un confirmado se rechaza sin efectos. Una
cancelación concurrente de draft no puede ser seguida por una confirmación que leyó un estado viejo.
Validación, retiro, recepción, costo, precio/historial de proveedor, documento, auditoría y evidencia
idempotente comparten commit; fallo en cualquier escritura produce rollback completo.
Las claves internas de efectos se derivan de la intención con SHA-256 y dominio explícito,
con longitud acotada: admitir una clave externa de 180 caracteres no desborda columnas de efectos.
Replays históricos conservan sus referencias persistidas y no regeneran claves internas.
No introducir una migración para simplificar sin comprobar primero la suficiencia de las referencias
persistidas exigida por TC-328. Si faltan, activar diseño/migración aditiva en este paquete antes de
implementar, sin modificar migraciones históricas ni deducir intenciones legacy inexistentes.

### 57.3 Cancelación agregada por insumo

Bajo los mismos locks, agrupar todas las recepciones a revertir por
(organization_id, branch_id, warehouse_id, item_id, unit_id). Obtener saldo físico autoritativo y
sumar cantidades/costos con Decimal; la suma de todas las partidas, no cada partida aislada, debe
ser menor o igual a la existencia física. Proyectar todos los saldos/valores resultantes antes de
escribir. Precio cero sigue permitido: no corregir el defecto prohibiendo compras gratuitas.

Por insumo: Q_restante = Q_física - suma(Q_recepciones); valor_restante =
Q_física * costo_promedio_actual - suma(costos_netos_originales), con cuantización canónica de seis
decimales. Conservar la guarda/tolerancia existente de valor negativo y el costo cero cuando
Q_restante = 0; no crear otra política de valorización. Persistir una reversa referenciada por cada
recepción original y un estado de costo final por insumo. No usar reservas de venta como existencia
física ni cambiar la política existente de disponibilidad/reservas dentro de este paquete.

Cancelar compra cash conserva purchases.manage y compensación interna del turno original OPEN
según §38; no añadir cash.movement.compensate ni cambiarla por la política de Gastos. Gastos
confirmados conserva expenses.cancel y, para cash, devolución acreditada y permiso de compensación.
Gastos no permite compensación manual que despegue efectos financieros de su documento (§56).
Se conserva el permiso existente de compensación manual de caja para fuentes admitidas, incluido
PURCHASE; cancelación posterior detecta original ya compensado y no genera otra devolución.

### 57.4 Relaciones, consultas y errores de alcance

Proveedor y sucursal de supplier_branch_terms deben pertenecer a la organización autenticada;
mantener el permiso corporativo de catálogo existente. Validar ambos destinos antes de escribir
o auditar éxito. Revisar paridad de alta/contactos/presentaciones, sin redefinir condiciones ni grants.
La lectura de compra tampoco amplía autoridad por sus hijos: movimiento cash o inventario vinculado
de otra organización/sucursal provoca purchase_effect_integrity_conflict sin exponer su contenido.
No ocultar una discrepancia histórica como compra válida ni pedir acceso al scope corrupto.
Conciliación valida el turno padre de cada pago/movimiento de actividad aunque su apertura quede
fuera del día consultado: misma organización/sucursal, intervalo de vida y estado reconocido.
Concepto y versión deben corresponder entre sí y pertenecer a la organización del movimiento;
los joins descriptivos filtran ese scope y un vínculo inválido falla antes de devolver el nombre.
El pedido padre de un pago también debe existir y tener el mismo scope; ocultar el vínculo ajeno
como Cliente General no constituye integridad. Su turno de captura puede diferir del turno de cobro
conforme ADR-026; no se exige igualdad entre orders.cash_shift_id y payments.cash_shift_id.
Estas guardas se comparten en diario, consolidado y Excel, sin excluir silenciosamente dinero.

Listado de compras usa el resultado de authorize_branch_scope: sucursal resuelta significa filtro
explícito; None corporativo significa todas las sucursales autorizadas de la organización, nunca
branch_id IS NULL ni todas las organizaciones. Cuenta restringida sin branch_id conserva resolución
de su sucursal, no obtiene vista corporativa. Mismo alcance en detalle, confirmación, cancelación,
replay, listados y reportes. La UI incorpora actor y organización en claves de consultas y descarta
respuestas obsoletas sin mover una compra persistida a otra sucursal.
El permiso concreto debe provenir de un rol con alcance corporativo para resolver None. Combinar
un rol corporativo sin ese permiso con otro restringido que sí lo tiene no amplía el segundo.

Validación y autorización quedan dentro del manejador canónico. Mantener 401 para falta de sesión,
403 para alcance/permiso, 404 para ausencia conforme al endpoint, 409 para conflictos de negocio
y 503 constante para indisponibilidad de almacenamiento. No cambiar masivamente códigos HTTP del
sistema ni exponer SQL, parámetros, tokens, razones libres o existencia de entidades ajenas.

### 57.5 Dependencias y gates efectivos

El runtime objetivo de API/container/CI sigue Python 3.12; Node/pnpm conservan el contrato raíz.
Resolver y versionar dependencias directas/transitivas de runtime y desarrollo con versiones
exactas y hashes verificables para ese objetivo; Windows/gateway se verifican en su plataforma
sin copiar ciegamente un freeze de Python global 3.14. Manifiestos siguen describiendo rangos
permitidos; lockfiles describen la resolución utilizada. La herramienta generadora queda fijada
como herramienta de desarrollo, sin añadir dependencia crítica al dominio. Si una dependencia
crítica resulta necesaria, requiere ADR antes de introducirse.

Instalación limpia instala externos desde lock verificado y después paquetes propios sin
reresolver dependencias. pip check se ejecuta con el paquete propio instalado; se prueba importar
create_app, construir rutas multipart y levantar health en test sin BD productiva. Dockerfiles y
CI usan la misma resolución Python y pnpm --frozen-lockfile. No elevar pisos de versiones ni
actualizar toda la aplicación sólo para conseguir verde; cualquier cambio se valida focalmente.

CI provisiona bases aisladas para los módulos activados, incluida PCO003_TEST_POSTGRES_URL,
actualmente ausente de ci.yml aunque test_cash_ledger_postgres.py la requiere. Nuevas pruebas de
remediación PostgreSQL reciben una base exclusiva, no comparten módulos que destruyen schema.
En CI el gate obligatorio falla ante URL ausente, servicio no listo o pruebas omitidas. Skip local
por falta de servicio se reporta como pendiente, nunca como prueba de concurrencia superada.

### 57.6 Operación y evidencia

Preguntas operativas: (1) ¿ledger, reporte y exportación explican el mismo efectivo para el mismo
alcance? (2) ¿qué documento produjo cada efecto y un replay/carrera lo duplicó? (3) ¿qué guarda
rechazó una transición sin escrituras parciales? (4) ¿qué versión/lock y gates reales respaldan la
versión desplegada? Señales: comparación focal por IDs/periodo, auditoría de vínculos y conteos,
logs estructurados operación/resultado/código/correlación redactada y manifiesto de build/CI.
No registrar payloads o usar documentos/usuarios como etiquetas de métricas sin límite.

Toda afirmación R3 se acompaña en el cierre de evidencia, contraejemplo intentado, resultado y
riesgo residual. Release exige SQLite/PostgreSQL focales, consumidores de API, CI efectivo y una
auditoría Sol independiente fresca. Datos corruptos ya existentes se diagnostican sólo lectura;
repararlos exige autorización productiva y compensación/procedimiento específico, no un backfill
silencioso. Volver a la aplicación vulnerable no es una reversión segura: contener escrituras y
preservar lectores compatibles e historia mientras se prepara una corrección hacia adelante.

### 57.7 Diagnóstico histórico preparado; ejecución separada

`python -m restaurant_os.system_diagnostics --organization-id <id>` usa exclusivamente
`AUDCORE_DIAGNOSTIC_DATABASE_URL`, sin fallback a DATABASE_URL. Es una herramienta operativa,
sin endpoint nuevo ni permisos nuevos. Su ejecución contra producción requiere la autorización
separada de §57.6; durante desarrollo sólo se verifica en bases de prueba exclusivas.

La conexión PostgreSQL usa snapshot REPEATABLE READ y transacción READ ONLY con timeouts;
SQLite abre un archivo existente en mode=ro, activa query_only y mantiene una transacción de
lectura. Nunca confirma, migra, crea schema, actualiza saldos ni emite compensaciones. SQLite
in-memory, dialectos distintos y una organización inexistente se rechazan explícitamente.

El resultado sólo contiene IDs propios, códigos constantes, conteos y fechas locales de periodos
que requieren revisión. No incluye folios, notas, actores, payloads, evidencia, importes, SQL,
credenciales ni IDs de entidades ajenas. Verifica originales de compras mediante el mismo
invariante de §57.2, cash incoherente, referencias huérfanas de compras/gastos, reversas duplicadas
o incoherentes aunque su padre exista, confirmaciones sin evento temporal, terms entre organizaciones y estados
de inventario negativos. Un negativo es candidato a investigación, no prueba causal de una
cancelación: no se altera la política existente de consumo. Periodos afectados por compras cash
son candidatos a recalcular con la proyección corregida, no prueba de que se haya emitido un
reporte incorrecto ni autorización para cambiar snapshots.

El límite explícito de documentos/evidencias y los conteos totales informan cobertura parcial;
las reversas entrantes se verifican también desde originales propios aunque el hijo tenga
organización/sucursal ajena; esos conflictos devuelven sólo el ID del original propio.
Un resultado truncado nunca acredita historia sana. Un error de almacenamiento impide emitir un
reporte exitoso y el CLI devuelve un mensaje constante sin URL ni texto de la excepción.

## 58. BRANCH-SCOPE-001 — alcance corporativo y contexto seguro de sucursal

**Estado:** especificado para implementación; riesgo R3 por permisos, caja, offline y migraciones.
Este paquete sustituye únicamente las reglas anteriores que fijaban a Supervisor y Administrador a
una sola sucursal. No autoriza despliegue, migración, configuración ni modificación de datos
productivos.

### 58.1 Dos contextos independientes

El selector de consulta del panel (`dashboardBranchId`) conserva su alcance propio. El Copiloto
se remonta por actor y sucursal consultada: cambiar cualquiera limpia resultados, error y prompt,
aborta la consulta anterior y descarta su resolución incluso si el transporte ya la había recibido.
Así una respuesta financiera de A nunca se atribuye a B. Esto no cambia autorización del servidor
ni el contexto operativo POS.

El sistema conserva dos conceptos distintos:

1. `configuration_scope`, usado al editar configuración en Admin;
2. `active_branch`, usado al operar POS, caja, inventario y vistas dependientes de sucursal.

`configuration_scope` es una unión discriminada, nunca una cadena opcional:

```text
{ kind: "organization", branch_id: null }
{ kind: "branch", branch_id: UUID }
```

Admin inicia siempre con `{kind:"organization", branch_id:null}` para insumos, proveedores,
presentaciones, recetas, productos y precios. No deriva ese valor de `active_branch`, URL,
`localStorage`, primera sucursal ni preferencia POS. Una escritura sin `kind`, con `branch_id` en
alcance organización, sin `branch_id` en alcance sucursal o fuera del alcance del actor devuelve
`configuration_scope_invalid` o `permission_denied` sin mutación.

La franja superior muestra **Todas las sucursales** o **Sólo {Sucursal}** y permanece visible durante
la edición. Al elegir una sucursal, un diálogo con foco contenido, nombre de sucursal y acciones
Cancelar/Continuar confirma la intención; cancelar conserva organización. El selector mantiene al
menos 16 px de separación visual respecto del borde superior y del contenido en 1440x900 y 1024x768,
sin recorte de foco ni superposición. La confirmación es una protección de UX; la autorización real
continúa en Python mediante scope explícito.

La ausencia de excepción hereda la configuración corporativa, incluidas sucursales creadas después.
No se duplican identidades centrales. Cada módulo conserva su autoridad:

| Módulo | Definición corporativa | Excepción de sucursal |
|---|---|---|
| Insumos | identidad, unidad y conversión central | umbrales/configuración operativa de almacén; nunca existencia editable |
| Proveedores | identidad y contactos centrales | `supplier_branch_terms` |
| Presentaciones | identidad, empaque, conversión, proveedor y condiciones base centrales | habilitación/preferencia/condiciones efectivas en una relación local versionada; no se clona la presentación |
| Recetas | versión corporativa `branch_id=NULL` | versión de receta con `branch_id` concreto |
| Productos | identidad, categoría, estación y composición centrales | disponibilidad local existente; no identidad paralela |
| Precios | `price_versions` corporativo | `branch_price_versions` aditivo, versionado y con precedencia explícita |

Una superficie que aún no tenga contrato local muestra el valor heredado en modo lectura y bloquea
“Guardar sólo aquí”; nunca crea una copia aproximada. Precio efectivo elige una versión local vigente
si existe y, en otro caso, la versión corporativa vigente. Empates, solapes o moneda incompatible
fallan cerrados. Pedidos conservan el precio efectivo en su snapshot y nunca se recalculan.

`branch_price_versions` conserva `id`, organización, sucursal, producto, `price_cents`, moneda,
versión, `valid_from`, `valid_to`, actor y UTC; unique `(branch_id,product_id,version)`. El servicio
bloquea el par sucursal+producto y rechaza intervalos efectivos solapados. La relación
`branch_purchase_presentation_terms` conserva sucursal, presentación, versión, habilitación,
preferencia, vigencias, actor y UTC; unique `(branch_id,presentation_id,version)`. Archivar o volver a
heredar cierra la versión local, no borra historia. Ambos modelos validan organización en Python y FK;
PostgreSQL prueba la carrera y SQLite sólo la transacción e invariantes. Las escrituras nuevas usan
`branch_configuration_commands` con módulo, entidad, scope, expected version, idempotency key, hash,
estado y resultado; los módulos con command log existente lo reutilizan sin crear doble autoridad.

`purchase_presentations` conserva la identidad y un valor base corporativo, pero una compra confirmada
no puede sobrescribir globalmente `last_net_price`, `cost_per_base_unit` ni `is_preferred` de modo que
una compra en A cambie el costo o preferencia efectiva de B. `is_preferred` es el default corporativo y
su excepción vive en `branch_purchase_presentation_terms`. El precio neto y costo unitario reales se
derivan por sucursal de un historial inmutable: `supplier_price_history` se amplía con organización,
sucursal, compra/línea, presentación, moneda, precio neto, costo por unidad base y UTC. Toda compra
nueva escribe ese historial y una proyección local; otra sucursal sólo ve su propio último dato o el
baseline corporativo claramente identificado. Los valores legacy globales se tratan como baseline
hasta su migración, nunca como evidencia de una compra local. Cálculos usan `Decimal`, no `float`.

#### Corrección central de presentaciones

La corrección central (`admin.manage`) admite `supplier_id` y `commercial_unit_id`, validados contra
proveedor activo y unidades de la organización. Insumo, unidad base y código permanecen inmutables.
El escritor bloquea la fila en PostgreSQL y exige `expected_updated_at` al cambiar referencias;
usa comparación condicional también en SQLite. No actualiza compras, órdenes corporativas,
conteos, movimientos ni filas de historial anteriores. Cada operación conserva su snapshot y
proveedor originales, incluso si se confirma después. La auditoría `purchase_presentation.updated`
conserva antes/después de referencias y magnitudes.
Preview de edición y escritor comparten normalización: conservan costo interno si precio y contenido
útil no cambiaron; al corregirlos calculan `precio / contenido útil` con Decimal. El editor muestra dos
decimales conservando el valor interno de campos intactos, rechaza capturas de más de dos decimales
y ofrece usar el rendimiento como contenido útil sólo por acción explícita ante discrepancias
heredadas. No hay reparación masiva ni migración de datos.

### 58.2 Autoridad de selección de sucursal

Se agregan los permisos `pos.branch.select` y `staff.branch.reassign`. Los perfiles canónicos
Supervisor, Administrador y Dueño reciben ambos; Cajero, Cajero jefe y Líder no reciben ninguno. El runtime
no compara nombres. `role_authority_grants` admite un segundo tipo persistido,
`organization_branch_workspaces`, para Supervisor y Administrador. La concesión existente
`organization_all_permissions` de Dueño implica también acceso a workspaces, pero continúa siendo la
única que otorga todos los permisos persistidos.

El API ordinario de roles no crea, cambia ni elimina authority grants. La revisión forward-only es
la única que siembra el nuevo kind después del preflight, y las guardas de rol impiden borrar el rol,
cambiar su scope o retirar el grant por rutas ordinarias, incluso sin asignaciones. Reemplazar permisos continúa
siendo una operación separada: nunca fabrica movilidad sin el grant y nunca convierte movilidad en
autoridad total.

Supervisor y Administrador conservan roles `scope=branch` y una sucursal base en `user_roles`; el
grant de workspace hace portables únicamente los permisos persistidos de ese mismo perfil sobre una
sucursal activa de la misma organización; ese conjunto forma sus `allowed_branch_ids`. No les concede
`admin.manage`, `catalog.manage`, autoridad de Dueño ni
acceso a otra organización. El backend forma `allowed_branch_ids`; para un usuario `pos.operate` sin
`pos.branch.select` exige exactamente una sucursal. Cero o más de una producen
`operational_branch_scope_ambiguous` y no se monta POS.

La movilidad no convierte un reporte operativo POS en consolidado: Supervisor y Administrador
consultan esos reportes sólo para `active_branch`. Esto no modifica el consolidado corporativo de
conciliación de `PRD-FR-226`, cuyo endpoint explícito conserva su propio permiso y scope
organizacional para Administrador corporativo y Dueño. Ningún nombre de rol, omisión accidental de
`branch_id` o selector POS habilita ese contrato corporativo.

La sesión canónica añade de forma compatible:

```text
scope.home_branch_id: UUID | null
scope.allowed_branch_ids: UUID[]
scope.can_select_branch: boolean
scope.authorization_version: integer >= 1
branch_selection_required: boolean
branch_workspace_context_id: UUID | null
branch_workspace_context: opaque | null  # sólo en una respuesta de emisión/rotación
branch_workspace_secret_version: integer | null
branch_context_reissue_required: boolean
```

Con una sola sucursal se resuelve `active_branch`. Con múltiples, una sucursal base válida es el
inicio seguro de Supervisor/Administrador; una preferencia previa sólo se reutiliza después de
revalidarla. Si no existe base ni preferencia confirmable, como puede ocurrir con Dueño,
`active_branch=null` y `branch_selection_required=true`; nunca se escoge la primera silenciosamente.
Una preferencia local sólo puede solicitar un destino y no se publica hasta que el servidor la
confirma. Cada comando sigue llamando `require_permission`/`authorize_branch_scope` con el branch
concreto; la sesión o UI nunca sustituyen esa guarda. `GET /api/v1/auth/session` sólo hidrata el
contexto vigente: cualquier `branch_id` de query se rechaza con 409
`branch_selection_requires_command` y jamás ejecuta una transición.

La selección duradera se materializa en `branch_workspace_sessions`: ID, organización, usuario,
hash de token opaco, versión de secreto, sucursal, `authorization_version`, estado
`active|recovery_only|superseded|revoked|expired`, comando de selección y timestamps UTC. Existe a
lo sumo un contexto `active|recovery_only` por usuario. El token opaco se entrega al cliente como
`branch_workspace_context` sólo al emitirlo o rotarlo, permanece sólo en memoria de sesión y se envía como
`X-Branch-Context`; ni logs ni almacenamiento persistente conservan su valor. Perfiles fijos reciben
un contexto ligado automáticamente a su única sucursal; perfiles móviles reciben o seleccionan uno.
Toda lectura o comando dependiente de sucursal valida en backend bearer, usuario, token hash, estado,
sucursal concreta y versión vigente. Un `branch_id` de payload distinto, un token supersedido o una
segunda pestaña con contexto anterior falla `branch_context_mismatch` o
`branch_context_superseded`, aun cuando la sucursal pertenezca a la organización.

`OperationalRouteGuard.require_human` aplica esa frontera a lecturas/transiciones de KDS,
lectura/reintento de impresión y lecturas de sincronización. Si el request omite sucursal, resuelve
`active_branch` de la sesión canónica, nunca una asignación base independiente del workspace.
Valida el contexto antes del acceso al recurso, conserva el lock del actor hasta el fin de la
transacción y después exige el permiso propio de la ruta; el secreto no concede capacidades.
Los dispositivos conservan su credencial y alcance persistidos, independientes del header humano.
La denegación usa códigos estables y auditoría sin secretos; IDs no existentes o ajenos no se
insertan en FK de actor/sucursal. Con flag apagado se conserva el contrato legacy de estas rutas;
el drenado completo del rollback continúa sujeto a 58.6.

La operación debe poder responder: ¿qué capacidad y causa estable están rechazando solicitudes?,
¿se trata de un contexto obsoleto o de un permiso ausente?, ¿se alcanzó a consultar o modificar el
recurso rechazado? El evento existente `operational_route.denied` responde las primeras dos con
capacidad/código y actor/sucursal válidos; pruebas negativas que observan cero llamadas al recurso
responden la tercera en verificación local. No registra el bearer, el token de dispositivo ni el
secreto de workspace.

`GET /auth/session` devuelve identidad/estado del workspace, pero nunca el secreto. Si el navegador
recarga o perdió una respuesta, marca `branch_context_reissue_required` y llama
`POST /api/v1/auth/branch-context-reissues` con Bearer, `Idempotency-Key`, context ID y versión
esperada. Bajo lock, el backend revalida actor, permiso, sucursal, estado y
`authorization_version`: exige alcance vigente y una capacidad que utiliza el workspace:
`pos.operate` o lectura/emisión/cancelación/recibo fiscal bajo FISCAL-001. Configuración fiscal sola
no concede contexto. La reemisión nunca concede venta, caja, selección ni lease offline; esas
operaciones conservan sus permisos específicos. Además exige el grant de
workspace si el perfil es móvil, pero no fabrica `pos.branch.select` para un perfil fijo. Luego rota
hash/versión de secreto del mismo contexto y devuelve un nuevo token con
`branch_workspace_secret_version` monotónico;
el anterior deja de ser válido. Repetir la misma solicitud puede rotar de nuevo y devolver otro
secreto sin cambiar sucursal ni autoridad; payload distinto con la misma key falla. Así se recupera
el contexto sin persistir secretos planos ni convertir GET en transición.

La primera emisión usa el mismo POST con `context_id:null` y
`expected_authorization_version`. Sólo resuelve la única sucursal autorizada o la base válida;
un actor sin base y con varios destinos debe seleccionar explícitamente. Nunca inicializa otra
sucursal a partir de un payload. Si ya existe un contexto vigente, esa petición inicial falla;
su replay sólo rota el contexto que ella creó si continúa vigente. El resultado persistido guarda
IDs/versiones, nunca el secreto. Lecturas durante el rollout conservan compatibilidad; con
`BRANCH_SCOPE_V2_ENABLED` se hidrata la selección persistida y la ausencia de base no elige la primera.

El cliente conserva el mayor `branch_workspace_secret_version` instalado por context ID y sólo
publica una respuesta si su versión es estrictamente mayor. Dos reemisiones v2/v3 pueden responder en
orden inverso: v3 se instala y la respuesta tardía v2 se descarta junto con su secreto. La versión se
compara antes de habilitar consultas o comandos; no es autoridad por sí misma y el backend continúa
validando el hash vigente.

El cliente central mantiene el secreto separado de los perfiles publicados a React. Cada carga o
selección obtiene un ticket ligado a la credencial y a su generación; una respuesta fuera de ese
ticket no publica perfil ni secreto. GET compatible sin campos de workspace no emite un contexto.
La selección pendiente persiste sólo organización, actor, destino, versión y clave, sin secreto;
recarga reenvía exactamente ese comando aunque GET ya muestre el destino confirmado. Almacenamiento
corrupto o indisponible bloquea un nuevo envío. Un intento de destino diferente no reemplaza el
resultado incierto. El rechazo vigente por turno abierto mantiene el árbol de captura de A; durante
la petición está inerte y callbacks de apariencia preservan ese bloqueo. Un resultado incierto
mantiene la operación bloqueada hasta recuperar el comando.

La proyección central opcional de apariencia/capacidades para un gateway firmado usa sólo GET de
sesión y no invalida su autorización independiente ante 401, timeout o desconexión. El transporte
gateway elimina cualquier header de workspace central; los comandos centrales mantienen su manejo
obligatorio de 401. Admin sin capacidades que utilicen workspace no solicita contexto operativo
como condición para consultar/configurar su catálogo autorizado. Un actor fiscal obtiene y recupera
su contexto con su capacidad fiscal, sin requerir permiso de operación POS. Los operadores de
compras/gastos pueden reemitir con `purchases.manage`, `expenses.manage` o `expenses.cancel`,
con alcance autorizado vigente y sin conceder POS. Admin adquiere este contexto documental sólo
al entrar a `/purchases` o `/expenses`; la compatibilidad de `catalog.manage` con compras no
convierte la consulta de catálogo corporativo en una operación de sucursal.

### 58.3 Cambio operativo de sucursal

El frontend nuevo usa `POST /api/v1/auth/branch-selections` con `Idempotency-Key`,
`target_branch_id` y `expected_authorization_version`. El servidor valida actor activo,
`pos.branch.select`, organización, destino activo, grant de workspace y versión. Antes de responder
comprueba que el actor no tenga en la sucursal actual:

- turno de caja `OPEN` o `CLOSING`;
- confirmación de pedido/pago/caja con resultado incierto pendiente de recuperación;
- concesión offline vigente incompatible;
- reconciliación local pendiente que exija mantener el contexto.

Un bloqueador devuelve 409 y un código estable (`branch_switch_open_shift`,
`branch_switch_uncertain_command`, `branch_switch_offline_grant` o
`branch_switch_pending_reconciliation`) sin cambiar la sesión. El replay idéntico devuelve la misma
respuesta; reutilizar la clave con otro destino o versión devuelve `idempotency_conflict`.

Registro central de comandos inciertos: `operational_command_intents` (0090) conserva identidad
organización/actor/sucursal/contexto/versión, tipo, clave idempotente y hash del request, sin cuerpo,
token, secreto ni snapshot financiero. `prepared` bloquea transiciones desde antes del envío;
`applied` también bloquea hasta recuperar el resultado. `acknowledged` y `no_effect` son terminales.
No se resuelve por TTL ni por confirmación de ausencia aportada por el navegador. Preparación,
ejecución, recuperación y selección usan gobernanza → actor → intención → dominio. La intención
prepared se confirma previamente; applied y evidencia del comando de dominio se confirman juntos.
La validación de contexto operativo toma gobernanza exclusiva antes del actor también en
PostgreSQL. Si debe resolver primero el perfil o la lectura financiera fiscal, adquiere ese modo
antes de cualquier lock compartido o de workspace; no asciende de compartido a exclusivo después.
Esto serializa las transacciones operativas bajo ese fence organizacional. El acceso al PAC sigue
fuera de la transacción y exige reautorización al regresar.
Un commit o rollback interno del dominio rompe ese contrato y se rechaza. El downgrade 0090
rechaza eliminar cualquier intención, incluidas las terminales, para conservar historia.

El incremento inicial integra POST `/orders`, `/orders/{id}/payments` y `/cash/movements`.
Con workspace V2 esas rutas exigen `X-Operational-Intent`; no existe fallback tras error.
POST `/operational-intents` recibe kind, target_id y payload del comando con su Idempotency-Key;
revalida capacidad/contexto vigente y almacena sólo hash/bindings.
La clave conserva la normalización strip del dominio: caja admite 1–180 caracteres y pedidos/pagos
12–160. El CHECK de 0090 discrimina por tipo; el SDK valida los mismos límites después de trim.
La autoridad de caja normaliza sucursal y tipo de movimiento como el dominio, sin modificar el
cuerpo original ni su hash. No se amplían los límites de pedidos/pagos.
Un request previo de dominio
con esa clave exige su recuperación legacy, sin fabricar ausencia. El cliente prepara primero,
envía exactamente el mismo cuerpo/clave y recupera después de leer la respuesta. Si una fase
falla, conserva la intención. El endpoint `/operational-intents/{id}/resolve` sólo permite al actor
activo autenticado recuperar su propia intención: applied exige command log y recurso canónico
coherentes; prepared sólo pasa a no_effect bajo el lock y sin evidencia de dominio. Una ejecución
que llega después de no_effect se rechaza. La lectura de pendientes no revela claves/cuerpos ni
resultados financieros. Recuperación mínima no usa secreto de workspace ni capacidad financiera;
ejecutar/repetir una respuesta completa sí revalida autoridad vigente. Los errores SQL/limpieza
devuelven `operational_command_persistence_unavailable` redactado, sin afirmar ausencia de efectos.
El ingreso de preparación usa el límite canónico de workspace de 262144 bytes antes de parsear
o autenticar; los acuses/listas propios usan Cache-Control no-store. El owner central difiere
auditorías de denegación explícitamente y las confirma después del rollback del dominio, sin
liberar su fence para confirmar un efecto parcial. El default del reconciliador offline se conserva.
El cliente marca una intención pendiente ante errores de preparación/envío/lectura/contexto:
no borra el checkout/pago ni dispara un envío alternativo al gateway. Un fallo del housekeeping
de ACK no convierte una respuesta financiera conocida en ausencia. El panel de recuperación está
disponible también sin contexto operativo o permiso POS; liga handlers/respuestas a cuenta y
generación del render. Sólo acuses terminales coherentes de la misma identidad liberan la fila;
no_effect exige intención originalmente prepared sin recurso, y no se infiere de un else genérico.
Cambiar sucursal o reemitir un contexto distinto exige no tener prepared/applied en ninguna sucursal.
Rotar el mismo contexto conserva la recuperación. En el incremento histórico 0090, apertura/cierre
y compensaciones requerían integración posterior; 0091 los incorpora como se detalla abajo.
Compras directas y documentos de gastos cercan sus escrituras HTTP con el workspace vigente:
crear compra, confirmar/cancelar compra; crear/editar/confirmar/cancelar gasto y resolver su comando
de documento. La sucursal del recurso persistido es autoritativa en actualizaciones, nunca la del
payload. La creación conserva la sucursal explícita de su contrato. Gobernanza precede actor/contexto
y ambos permanecen en la misma transacción hasta el commit del comando existente; autorización de
negocio y forma del cuerpo continúan en sus dominios. Falta de contexto, secreto supersedido, versión
obsoleta, recovery_only o sucursal distinta deniegan antes de efectos; la auditoría usa actor/branch
persistidos o NULL y no conserva secretos/key/cuerpo. Catálogos corporativos de conceptos y comandos
corporativos con destinos explícitos conservan su autoridad organizacional. Este cercado no acredita
registro central de pendientes de estos comandos; su integración sigue en W04.

Preguntas operativas del cercado: ¿por qué se denegó un documento? Auditoría authorization.denied
con motivo y actor/sucursal válidos, sin secreto. ¿Una selección se confirmó antes de terminar la
escritura? Verificar lineage de workspace y command log/documento bajo el actor fence. ¿Se recuperó
un resultado financiero? El command log existente conserva su key original; ausencia de respuesta
no autoriza cambiar sucursal ni emitir otro comando.

Otros comandos operativos y pendientes offline siguen pendientes. Estos incrementos no acreditan
el registro completo ni habilitan movilidad productiva.

Extensión de ciclo de caja (0091): `cash.shift.open`, `cash.shift.close`,
`cash.shift.close.register` y `cash.movement.compensate` usan el mismo protocolo y fence.
Apertura liga sucursal/caja del cuerpo; cierre canónico liga el turno de la ruta; el alias de
cierre conserva su cuerpo sucursal/caja. Compensación liga el movimiento original de la ruta. Sus únicos campos permitidos se validan
antes del hash y del replay; un campo extra no puede reemplazar ese ID. El hash de cuerpos
válidos legacy conserva su fórmula anterior.
Autoridad se deriva del recurso y se revalida; la capacidad de compensación no sustituye el
grant persistido de dueño. Todas las claves de caja conservan strip y 1–180 caracteres.
La prueba de apertura entrega ID de turno; cierre exige command log completed y cierre inmutable
vinculado al turno/organización/sucursal/actor y devuelve ID del cierre. Compensación exige original
y movimiento compensatorio coherentes, sin alterar el original, y devuelve ID del compensatorio.

La unicidad de intención sigue el namespace del command log: open/close/alias comparten
`cash.shift`; create/compensate comparten `cash.movement`. `command_namespace` se deriva de kind,
su CHECK impide suplantarlo, y unique(org,namespace,key) evita dos intenciones incompatibles con
la misma clave incluso entre actores. Pedidos/pagos conservan sus namespaces independientes.
0091 agrega ese dato derivado a filas anteriores sin cambiar identidad/hash/evidencia ni estados;
0090 conserva su factory histórica. Downgrade de 0091 rechaza historia de nuevos tipos, incluso
terminal; filas de tipos anteriores conservan todas sus columnas originales al volver a 0090.
Los comandos de dominio admiten commit=False bajo owner central; default True conserva contratos
legacy. Errores/constraints no hacen rollback/relectura dentro del owner ni confirman efectos solos.
La guarda de apertura conserva denegaciones históricas de permiso y contexto antes de exigir intención,
pero toma gobernanza antes de validar/lockear actor, en la misma transacción que el owner.
Éxito/replay de apertura/cierre se emite después del commit del owner; un rollback no publica
éxito financiero. Prueba corrupta de recurso devuelve evidence_conflict antes de consultar SQL.
El SDK reconoce aliases, mantiene cuerpo/clave originales y recupera sólo acuse mínimo. Un error
incierto de apertura/cierre/compensación no borra su intento ni dispara fallback al gateway.

Selección, reemisión de contexto, emisión de concesión offline y reasignación toman el mismo lock canónico del usuario. Una
selección exitosa supersede el contexto activo y crea uno nuevo antes de confirmar el command log;
por ello dos selecciones concurrentes sólo dejan un contexto activo. Al reejecutar un comando
idempotente, el servidor carga primero el resultado por actor+key y revalida actor activo, permiso,
grant y `authorization_version` antes de entregarlo: un replay nunca resucita autoridad revocada. Si
la respuesta exitosa A→B se perdió y B sigue siendo el contexto actual del comando, el replay
autenticado rota su secreto y devuelve B sin exigir el token A ya supersedido. Si el usuario ya cambió
a C, el contexto fue revocado, la versión cambió o perdió autoridad, devuelve
`idempotent_result_superseded`/`permission_denied` y no revive B.

Cada secreto reemitido, incluido el replay de una selección, registra
`auth.branch_context_reissued` sobre el contexto con actor, sucursal y versiones, sin secreto ni
idempotency key. El replay añade el ID del comando de selección y motivo `selection_replay`.
Auditoría, rotación y respuesta se confirman en la misma transacción. Selección y reemisión son
fronteras transaccionales: ante una excepción ejecutan rollback antes de propagarla; el caller
no puede confirmar accidentalmente un contexto o una auditoría parciales tras capturar el error.

Tras éxito, el cliente cancela consultas, desmonta formularios, limpia sólo concesiones offline
incompatibles y publica la sesión devuelta. Carritos y borradores permanecen almacenados bajo
usuario+sucursal+caja, sin viajar al destino; una captura activa exige confirmación de abandono y se
recupera únicamente al volver a su misma clave. Caja/dispositivo deben validarse otra vez. Respuestas
tardías llevan un número de intento y no pueden restaurar el contexto anterior. El encabezado muestra
siempre la sucursal activa.

Offline no ofrece selección: el bundle firmado y el gateway fijan una sucursal. Volver online exige
revalidar `authorization_version`; una versión obsoleta invalida la concesión antes de aceptar nuevos
comandos centrales. No se promete revocación instantánea de un dispositivo desconectado: por ello una
reasignación se bloquea mientras exista una concesión vigente y los TTL permanecen acotados.

Toda concesión offline, de caja, pedidos u otro dominio, se registra en
`offline_authorization_leases` con ID, organización, actor, sucursal, tipo, hash del grant,
`authorization_version`, dispositivo/bundle, emisión, expiración, revocación y estado. Emitir una
lease, seleccionar workspace y reasignar comparten el lock canónico del usuario; así la comprobación
“sin concesión vigente” y la emisión no pueden ganar simultáneamente. Antes de activar movilidad, los
grants legacy rastreables se importan al registro y los no rastreables se drenan hasta su TTL máximo o
se invalidan rotando la época/clave de firma. Mientras ese preflight no llegue a cero, selección y
reasignación permanecen deshabilitadas.

El registro conserva sólo hash y bindings del grant, nunca una segunda copia del token. La versión
de autoridad de una emisión nueva se toma del usuario bajo el lock canónico; una concesión legacy
retenida sin evidencia de esa versión lleva `authorization_version=NULL` y procedencia explícita,
sin inventar una versión histórica. El esquema admite caja/pedidos; un nuevo dominio requiere
extender su registro antes de habilitar su emisión.

`offline_authorization_rollouts` es evidencia organizacional del preflight. La migración crea
`unprepared`, con inicio de registro/drenado nulos; ni una tabla vacía ni la hora de migración
acreditan que todos los emisores antiguos se retiraron. El drenado debe partir de un cutover
verificado y cubrir el TTL máximo de dos horas; grants de pedidos retenidos aún no registrados
también bloquean mientras sean vigentes. La preparación incompleta o esquema ausente falla cerrado
con `branch_offline_preflight_required`. Una instalación limpia sólo se acredita antes de cualquier
emisión, con origen controlado; no existe una ruta ordinaria para declarar este estado desde UI.
El registro y adopción productivos conservan autorización separada.

La preparación controlada se ejecuta con el comando privado `prepare_offline_adoption`, no por
una transición de selección ni GET. Requiere actor activo con el grant protegido
`organization_all_permissions`, organización activa, esquema de recibo de cutover y confirmación
estricta del retiro de todos los emisores sin registro, con digest SHA-256 de evidencia operacional.
El digest identifica evidencia verificada por el operador; el servicio no certifica automáticamente
el retiro de procesos externos. Toma gobernanza → actor → rollout, usa reloj fresco del servidor
y pasa exclusivamente `unprepared` → `draining`, con fin exactamente dos horas después. No recibe
una fecha backdated, no permite `clean_install`, no rota claves/épocas y no habilita flags.

`offline_authorization_cutovers` conserva un único recibo por organización, actor, hash de key,
hash de payload, digest de evidencia y timestamps. Replay exige la misma autoridad actual, actor,
key/payload y correspondencia del rollout con el recibo; no reinicia el drenado. Otro comando
rechaza el cutover existente. El comando importa la identidad de grants de pedidos retenidos sin
registro después de validar bindings de organización/actor/sucursal/dispositivo/bundle e intervalo:
guarda hash, `retained_legacy` y versión NULL. No copia el token ni convierte esa evidencia en
autoridad para ejecutar. Un origen inválido o un fallo de auditoría/persistencia revierte todo;
errores SQL se redactan. La migración del recibo no crea readiness ni cambia datos históricos y
su downgrade se bloquea cuando hay un cutover. El registro de comandos inciertos es otro pendiente.
El operador autorizado ejecuta `python -m restaurant_os.offline_adoption` desde `apps/api`, con
`RESTAURANTOS_DATABASE_URL` PostgreSQL explícito y `--actor-id`, `--retirement-evidence-sha256`,
`--idempotency-key` y `--confirm-retired-unregistered-issuers`. Su acceso DB y ejecución productiva
requieren autorización operativa separada; no es una API pública ni un login por ID. CLI emite sólo
acuse mínimo después de cerrar recursos, o un código redactado si falla creación/conexión/limpieza.
Con resultado incierto conserva la misma key/payload: una respuesta perdida no borra un cutover
confirmado. El servicio suspende el contexto de pedido mientras opera y lo restaura después;
timestamps/IDs de auditoría no heredan una aceptación offline histórica.

Una revocación central no prueba que el gateway desconectado la recibió: la lease sigue bloqueando
un destino incompatible hasta expirar. Una lease vigente de la misma sucursal no impide recuperar
ese contexto. Una reemisión que cambie de sucursal aplica la misma guarda que selección; reemisión
del contexto vigente y replay de una selección ya confirmada conservan su recuperación.

Los emisores de caja/pedidos consultan permisos efectivos después del lock de gobernanza y actor;
en V2 exigen el workspace actual antes de leer material de firma. PostgreSQL usa `FOR NO KEY UPDATE`
en el actor: conserva el mutex frente a selección/mutaciones de autoridad y permite `KEY SHARE` de
auditoría por FK, evitando el ciclo actor→sucursal contra sucursal→audit del reconciliador. Registro,
fuente retenida de pedidos y auditoría se confirman antes de entregar el token. Errores SQL de
preparación o commit se revierten y se traducen a `offline_authority_persistence_unavailable`, sin
SQL, parámetros ni token en respuesta/log de aplicación. Una pérdida de confirmación tras commit no prueba que
éste no ocurrió; no se deshace historia confirmada mediante rollback.
Pedidos usa un reloj fresco después de adquirir locks de actor, gateway y dispositivo y revalida
expiraciones antes de firmar; una espera no convierte el timestamp inicial del request en autoridad.

Incremento de versión firmada y reconciliación de W04: TDD-TC-354 registra la implementación y
evidencia focal; no acredita adopción controlada, comandos inciertos ni el cierre de W04. El emisor
por defecto conserva caja `offline_grant.v2` y pedidos `order_grant.v3`, con versión ligada al
registro central por hash del token. Sólo la activación explícita siguiente cambia la emisión.

La emisión versionada requiere activación explícita de
`RESTAURANTOS_SIGNED_OFFLINE_AUTHORITY_ENABLED=true`, apagada por defecto. Primero se actualizan
los gateways verificadores compatibles y después se activa el emisor; la activación requiere 0088
incluso con movilidad V2 apagada. Sin activación se conservan los formatos legacy y su registro de
versión conocida. Este control de despliegue no desactiva el fence central ni permite adoptar una
versión histórica NULL o ausente. La configuración productiva conserva autorización separada.

Las nuevas emisiones con registro 0088 y activación usan caja `offline_grant.v3`
(header/payload versión 3) y
pedidos `order_grant.v4` / `ord-off-grant/v4` (versión 4). Incluyen `authorization_version` firmado,
entero de 1 a 2147483647: bool, float, string, ausencia y mezcla de formatos se rechazan. Los
verificadores mantienen los formatos legacy estrictos; no agregan un claim a un token anterior.
La emisión sin registro sólo conserva la expansión legacy con V2 apagado. Se actualiza primero
el gateway capaz de verificar ambos formatos, antes de habilitar el emisor nuevo; no se promete
que un gateway anterior entienda una versión nueva.

Reconciliar un comando nuevo toma gobernanza y actor antes de locks de sucursal/agregado. El fence
permanece hasta confirmar dominio, inbox y auditoría. La versión firmada coincide con el registro
por hash, actor, organización, sucursal, dominio, dispositivo/bundle/época y con el usuario actual.
Una emisión legacy registrada puede usar la versión conocida de esa evidencia; un registro
`retained_legacy` con versión NULL nunca hereda la versión actual. Con registro presente, ausencia
de evidencia, revocación o versión obsoleta rechazan la nueva ejecución; un formato nuevo también
rechaza registro ausente con V2 apagado. Sin registro y V2 apagado sólo permanece la ruta legacy
que revalida sus permisos existentes. Expiración actual no elimina la vigencia histórica de una
aceptación dentro del TTL; una revocación central sí impide nuevas confirmaciones.

Pedidos local compara la versión del grant nuevo con el actor de la semilla operacional firmada;
una semilla obsoleta no se sustituye por la versión del token. Un emisor no entrega grant nuevo
para un bundle cuyo actor/version no coincide con la autoridad actual. Se obtiene un bundle nuevo.
Esto no revoca instantáneamente una copia desconectada: siguen aplicando TTL y preflight.

Un fallo SQL de reconciliación intenta revertir la unidad no confirmada; si la limpieza también
falla por SQL, descarta la sesión sin exponer esa excepción secundaria. No declara ausencia de
efectos cuando el servidor pudo confirmar antes de perder el acuse. Expone un error estable y
redactado `offline_reconciliation_persistence_unavailable` (HTTP 503). El gateway conserva la misma
intención para reintento; no convierte falta de persistencia en conflicto durable ni expone token,
SQL o parámetros en la excepción de aplicación. El commit del acuse de lectura libera los locks
del recorrido cuyo caller pidió commit, sin crear efectos de dominio nuevos.
La pérdida del acuse después de un commit real conserva historia y se resuelve recuperando la
misma intención persistida; nunca fabrica una compensación ni ejecuta una intención diferente.

Un replay exacto confirmado recupera sólo el acuse mínimo persistido, sin renovar permiso humano.
Caja conserva su hash de intención sin token y exige identidad de transporte/dispositivo y
bindings durables; no depende de signing material retirado. Pedidos puede recuperar por el
dispositivo actualmente autenticado y ligado al receipt, con hash e intención exactos, antes de
leer claves o exigir la época actual. Esta es una lectura de acuse ya confirmado: no declara válida
una firma nueva ni ejecuta el comando. Un caller interno sin identidad de transporte autenticada
mantiene verificación de grant, firma de dispositivo y época antes del replay. Una intención
distinta, un dispositivo ajeno o un receipt incompleto nunca recuperan éxito. Ni acuse ni conflicto
incluyen datos privados del pedido. Adopción controlada y comandos inciertos siguen pendientes;
este incremento no habilita una organización existente.

`branch_selection_commands` persiste organización, actor, origen, destino, key, request hash,
`authorization_version`, estado, resultado mínimo y UTC. Unique
`(organization_id,actor_user_id,idempotency_key)` permite recuperar la confirmación sin convertir la
selección en autoridad duradera.

### 58.4 Reasignación de Cajero y Cajero jefe

`POST /api/v1/users/{user_id}/branch-reassignments` requiere `staff.branch.reassign`,
`Idempotency-Key` y el body estricto:

```text
target_branch_id: UUID
expected_authorization_version: integer
reason: string 1..300
```

El servicio Python bloquea usuario, asignaciones de rol y estados operativos relevantes. El objetivo
debe estar activo, tener `pos.operate`, carecer de `pos.branch.select` y poseer perfiles branch-scoped
coherentes en una sola sucursal. El actor debe poder trabajar tanto en origen como destino. Turno
abierto/cerrando, comando incierto, concesión offline vigente, otra organización, destino inactivo,
versión obsoleta o asignaciones ambiguas rechazan sin escritura parcial.

En una transacción se actualizan todas las asignaciones operativas branch-scoped del objetivo, se
incrementa `users.authorization_version`, se confirma el registro idempotente y se agrega
`staff.branch_reassigned` con IDs, origen, destino, versión anterior/nueva, motivo y actor. No se
actualiza ninguna fila histórica de pedidos, pagos, movimientos, cortes, inventario, recetas,
auditoría o snapshots. Repetir el mismo comando devuelve el mismo resultado; mismo key con otro
payload falla. Una sesión online antigua pierde alcance en la siguiente llamada porque autorización
y versión se consultan en backend.

### 58.5 Persistencia y migraciones

La implementación usa revisiones forward-only nuevas; nunca edita `0035`, `0047` o `0056`.

1. **Autoridad:** ampliar de forma compatible el constraint de `role_authority_grants` para
   `organization_branch_workspaces`; crear los dos permisos con IDs reservados; preflight de códigos,
   IDs, organización, roles canónicos y grants antes de sembrar Supervisor/Administrador. Dueño los
   obtiene por su autoridad dinámica sin una segunda fila.
2. **Versión, contexto, leases y comandos:** añadir `users.authorization_version NOT NULL DEFAULT 1`,
   `branch_workspace_sessions`, `offline_authorization_leases` y
   `branch_selection_commands`/`branch_reassignment_commands` con organización, actor, objetivo
   cuando aplique, origen, destino, key, hash, versión, estado, resultado y UTC; uniques acotados por
   organización/actor/key. Toda mutación de estado de usuario, asignaciones, permisos o grants que
   afecte autoridad incrementa la versión de los usuarios alcanzados antes de emitir nuevos grants.
   Un índice parcial garantiza un solo workspace operativo (`active|recovery_only`) por usuario; el registro de leases cubre toda
   emisión nueva y el preflight bloquea activación mientras sobreviva una concesión legacy no registrada.
   Los cambios ordinarios de autoridad toman primero un lock transaccional de gobernanza por
   organización y después los locks de usuarios ordenados por ID. Selección, reemisión, leases y
   reasignación siguen el mismo orden. El lock organizacional evita que una asignación nueva escape
   de la enumeración de usuarios de un rol que cambia; los locks de usuario siguen siendo el fence
   canónico de cada workspace. Se acepta serialización de estas acciones administrativas breves,
   sin incluir ventas o consultas generales. Cambios de nombre no incrementan versión; cambios
   efectivos de permisos, scope, asignación o estado sí, una vez por usuario y transacción. Un replay
   de asignación sin efecto no incrementa; una nueva asignación inicia con la siguiente versión.
   La lectura durante expansión puede proyectar versión legacy 1; un comando que debe incrementar
   autoridad exige la columna persistida y falla `authorization_migration_required` antes de mutar
   si falta. Ese fallback de lectura no habilita workspace/lease ni certifica revocación legacy.
    SQLite reserva el writer antes de validar el contexto. Una preparación posterior de caja
    conserva esa transacción; no hace rollback para volver a adquirir la reserva ni descarta
    escrituras pendientes. PostgreSQL conserva el lock del usuario hasta el commit del comando.
3. **Excepciones faltantes:** crear `branch_price_versions` y la relación versionada de condiciones
   de presentación; ampliar el historial de precios de proveedor con alcance de sucursal y añadir
   `branch_configuration_commands` para las escrituras que aún no tengan log, sólo después de
   preflight de solapes, organización, moneda y valores legacy. Las tablas de proveedor,
   disponibilidad y receta existentes permanecen autoridades de sus dominios.

La migración no asigna usuarios, cambia sucursales, abre/cierra turnos ni copia catálogos. El rollout
habilita primero lectura compatible, después escritura detrás de `BRANCH_SCOPE_V2_ENABLED`, y por
último la UI. Rollback primero impide nuevas selecciones/reasignaciones. Un contexto no base con
bloqueadores transiciona atómicamente a `recovery_only`: sólo autoriza consultar/recuperar el comando
incierto ya identificado, cerrar/conciliar el turno existente y sincronizar/revocar sus leases
preexistentes. Una allowlist backend por código de comando deniega expresamente nuevas ventas,
pedidos, pagos, movimientos, aperturas de turno, compras, recepciones, ajustes o configuraciones; la
UI oculta esas acciones, pero no es autoridad. Un contexto no base sin bloqueadores se rota a base.
Un preflight lista contextos no base, turnos `OPEN|CLOSING`, comandos inciertos, leases y
reconciliaciones; sólo al llegar a cero rota cada actor a su base y apaga movilidad. Si no puede
drenarse, no se vuelve al contexto fijo: se aplica corrección hacia adelante. Se conservan tablas,
commands y auditoría. Un downgrade sólo puede retirar estructuras sin historia; si existen comandos o
versiones locales, se bloquea. Datos productivos y activación requieren autorización separada.

### 58.6 Operación, seguridad y evidencia

Preguntas operativas:

1. ¿Quién cambió o intentó cambiar de sucursal, de cuál a cuál y por qué fue rechazado?
2. ¿Qué usuario fue reasignado, con qué versión y existen bloqueadores operativos?
3. ¿Una escritura Admin fue corporativa o excepción local y qué fuente produjo el valor efectivo?
4. ¿Hay sesiones, concesiones offline o respuestas tardías intentando usar una versión obsoleta?

Los eventos `branch.selection.confirmed|denied`, `staff.branch_reassigned|denied` y
`configuration.scope_write` responden esas preguntas con actor/target IDs, organización, sucursal,
versión, módulo, resultado y código estable. Métricas agregan sólo resultado/código/módulo; no usan
usuarios o sucursales como etiquetas sin límite. Logs excluyen tokens, idempotency keys, razón libre,
payloads, pedidos, importes, credenciales y PII.

Las afirmaciones R3 deben refutarse con intento cross-branch, respuesta tardía, replay con payload
distinto, turno abierto, grant offline, carrera de reasignación y precio local solapado. Evidencia
obligatoria: SQLite focal, PostgreSQL aislado para locks/migración, gateway SQLite, TypeScript, builds,
E2E de dos sucursales y los seis perfiles acumulativos, QA visual y CI. Canary, migración y
comportamiento productivo permanecen gates separados.

## 59. GROKBOT-001 — API gobernada para agentes externos

### 59.1 Alcance y límites de autoridad

GrokBot se integra como proveedor externo detrás del subsistema de integraciones. No accede a
PostgreSQL, no consume rutas internas con una sesión humana y no sustituye servicios de dominio.
Kiwi publica una fachada estable `/api/v1/agent-tools` que traduce cada operación a consultas,
propuestas o borradores canónicos. Las rutas internas existentes pueden evolucionar sin convertirse
en contrato del proveedor.

El Hub de Integraciones administra conexión, secreto/callback, estado, salud y bitácora redactada.
La sección Agentes administra las cuatro identidades, sus sucursales y capacidades. Separar ambas
superficies evita confundir “conector disponible” con “bot autorizado”. La integración completa y
cada identidad inician deshabilitadas.

GrokBot expone un único asistente conversacional, denominado Administrador Kiwi, que clasifica la
intención y coordina especialistas privados. Esta topología de experiencia no colapsa la frontera de
seguridad: cada herramienta del especialista usa su propia identidad `administrator`, `kitchen`,
`inventory` o `purchasing`. Si el proveedor no permite credenciales por herramienta, el adaptador
Kiwi selecciona el perfil desde una allowlist fija asociada a la ruta; nunca acepta un perfil,
capacidad, organización o sucursal afirmados libremente por el orquestador.

### SDD-ADR-041 — Identidades de servicio acotadas y escritura mediada por revisión humana

Se adopta un adaptador GrokBot con cuatro identidades de servicio separadas y credenciales
rotatorias. Se rechazan estas alternativas:

- acceso directo a base de datos, porque evade reglas, auditoría y alcance;
- reutilizar bearer/cookies humanos, porque mezcla actor, revocación y no repudio;
- crear un usuario humano ficticio por bot, porque podría adquirir sesión o permisos de rol;
- una clave única omnipotente, porque una filtración comprometería todos los dominios;
- exponer todas las rutas internas de Kiwi, porque acopla al proveedor y amplía la superficie;
- aplicación automática de recetas, insumos, compras o inventario, porque el contenido externo no
  es autoridad de dominio.

Las lecturas usan proyecciones allowlist. Las escrituras aceptadas crean una propuesta o borrador.
Un humano autenticado revisa en Kiwi y el servicio Python canónico vuelve a validar permiso,
sucursal, versión, estado e idempotencia antes de aplicar. GrokBot nunca obtiene rutas para
confirmar/recibir/pagar/cancelar compras, aprobar conteos, crear movimientos o administrar acceso.
La frontera resuelve un `AgentPrincipal` distinto de `UserPrincipal`; un servicio de aplicación
estrecho invoca validadores y comandos de dominio en proceso, sin hacer HTTP interno ni fabricar un
`actor_user_id`.

### 59.2 Componentes y flujo

```text
WhatsApp u otro canal
  -> GrokBot Administrador Kiwi
       -> especialista privado Administrador | Cocinero | Inventarios | Compras
  -> Adaptador GrokBot de Kiwi
  -> autenticación de servicio y política de identidad
  -> Agent Tools API
       -> proyecciones de lectura
       -> propuestas Admin AI con origen GROKBOT
       -> compra canónica en estado DRAFT
  -> revisión humana en Admin
  -> servicio Python canónico
  -> auditoría y callback de estado redactado
```

El adaptador normaliza el contrato de GrokBot al contrato canónico. Si GrokBot sólo soporta webhook
y no invocación de herramientas REST, un relay aislado implementará esa traducción sin mover
autoridad fuera de Kiwi. La selección final depende de la documentación técnica real del proveedor;
la fachada canónica no cambia.

### 59.3 Autenticación y autorización

`POST /api/v1/agent-auth/token` acepta `client_id` y `client_secret` mediante autenticación HTTP
Basic sólo sobre TLS. El secreto se muestra una vez al crearlo y se conserva como hash resistente o
referencia a un gestor de secretos. El token resultante es opaco o firmado, de vida corta, con
audiencia exclusiva para Agent Tools y claims internos de organización, integración, identidad,
versión de autorización y `jti`. La organización y capacidades nunca se toman del body del comando.

Cada llamada revalida que integración e identidad sigan activas, que la versión no haya sido
revocada, que la capacidad esté permitida y que `branch_id` pertenezca a la allowlist vigente. Los
tokens humanos, credenciales de KDS/gateway/impresión y `X-Actor-User-Id` no autentican esta API.
Rotar o revocar una identidad incrementa su versión y bloquea nuevos comandos; recuperar un resultado
idempotente también reautoriza antes de responder.

Capacidades previstas:

| Identidad | Lecturas | Comandos permitidos |
|---|---|---|
| `administrator` | contexto, catálogo, ventas confirmadas agregadas, gastos operativos por concepto, ventas por método de pago, conciliación diaria v2 y cortes finalizados por sucursal/periodo; gastos, métodos de pago, conciliación, datos personales de conciliación y cortes exigen capacidad explícita apagada por defecto | propuesta de producto/configuración allowlist |
| `kitchen` | catálogo, unidades y recetas efectivas | propuesta de nueva versión de receta |
| `inventory` | insumos, unidades, existencia resumida, movimientos acotados y usos de receta | propuesta de alta de insumo |
| `purchasing` | insumos, proveedores, presentaciones/precios, compras confirmadas y necesidades sugeridas | creación de compra `DRAFT` |

La política persistida sólo puede reducir este baseline y debe señalar sucursales concretas o un
alcance corporativo explícito para lecturas y propuestas corporativas compatibles. Una identidad no
puede autoampliarse, administrar otra identidad ni delegar su token.

### 59.4 Fachada HTTP versionada

El contrato de diseño vive en
`packages/contracts/openapi/kiwi-agent-tools-v1.openapi.yaml`. Sus operaciones iniciales son:

```text
POST /api/v1/agent-auth/token
GET  /api/v1/agent-tools/context
GET  /api/v1/agent-tools/catalog/items
GET  /api/v1/agent-tools/sales/summary
GET  /api/v1/agent-tools/expenses/summary
GET  /api/v1/agent-tools/payments/by-method
GET  /api/v1/agent-tools/cash/cuts
GET  /api/v1/agent-tools/cash/daily-reconciliation
GET  /api/v1/agent-tools/inventory/items
GET  /api/v1/agent-tools/inventory/stock
GET  /api/v1/agent-tools/inventory/movements
GET  /api/v1/agent-tools/recipes
GET  /api/v1/agent-tools/suppliers
GET  /api/v1/agent-tools/purchase-presentations
GET  /api/v1/agent-tools/purchases/history
GET  /api/v1/agent-tools/purchase-needs
POST /api/v1/agent-tools/proposals/catalog
POST /api/v1/agent-tools/proposals/inventory-items
POST /api/v1/agent-tools/proposals/recipes
POST /api/v1/agent-tools/purchase-drafts
GET  /api/v1/agent-tools/operations/{operation_id}
```

Las colecciones usan cursor opaco y límite acotado. Los cuerpos son estrictos y referencian IDs
canónicos; texto libre sólo aparece en campos explícitamente limitados. Todo `POST` exige
`Idempotency-Key` y acepta `X-Correlation-Id` no autoritativo. La respuesta `202` devuelve
`operation_id`, tipo, estado y referencia canónica mínima, nunca credenciales o payload crudo.

Las dos lecturas de Compras exigen `agent.purchases.read`, perfil técnico `purchasing` y sucursal
autorizada. `purchase-presentations` expone únicamente presentaciones activas de proveedores
habilitados para la sucursal, con precio neto, costo por unidad base, rendimiento, impuesto y moneda
vigentes. `purchases/history` consulta exclusivamente documentos confirmados por `confirmed_at` en
un intervalo UTC positivo de hasta 31 días, ordenados por `confirmed_at DESC, id DESC`, y devuelve
sus líneas económicas como decimales exactos. El cursor está firmado y ligado a sucursal e intervalo.
La moneda histórica no tiene snapshot en el modelo actual: la respuesta la etiqueta con
`currency_source=current_supplier` para impedir que el consumidor la presente como una evidencia
histórica inmutable. El nombre de presentación usa el snapshot de la línea cuando existe; cualquier
nombre obtenido del catálogo o proveedor vigente declara su fuente en la respuesta. Los índices
`(organization_id, branch_id, confirmed_at, id)` y `(purchase_document_id, id)` acotan el keyset y
la carga de partidas. En PostgreSQL se crean y eliminan concurrentemente; antes de habilitar la
lectura se verifica `indisvalid=true` para ambos. Una creación parcial o índice inválido pausa el
rollout, exige `DROP INDEX CONCURRENTLY` fuera de transacción y después reintenta la migración.
Toda identidad Compras inicia o conserva su política sin esta capacidad hasta
que una persona habilita explícitamente `agent.purchases.read`; la migración no amplía permisos
persistidos.
Ambas respuestas omiten folio, método de pago, vínculo de caja, evidencia, notas, actores,
idempotencia y datos de otra sucursal u organización.

La lectura `cash/cuts` exige perfil técnico `administrator`, capacidad explícita
`agent.cash_cuts.read`, sucursal allowlist y un intervalo UTC positivo de hasta 31 días. Devuelve
únicamente cortes `FINALIZED` cuyo `period_start` cae en el intervalo, ordenados por
`period_start DESC, id DESC`, con apertura, pagos en efectivo, depósitos, retiros, efectivo esperado,
efectivo contado y diferencia en centavos enteros. Si existe una compensación, la proyección usa la
más reciente por `created_at` como valor efectivo y lo señala sin reescribir el snapshot original;
si dos compensaciones del mismo corte comparten el timestamp máximo, responde
`dependency_unavailable` en vez de elegir por un UUID sin significado temporal. El cursor está
firmado y ligado a sucursal e intervalo. La respuesta excluye `cashier_user_id`, creadores,
autorizadores, operaciones asociadas, solicitudes de reapertura, motivos, evidencia y texto libre.
La capacidad queda fuera de la política predeterminada del Administrador y sólo una persona con
`admin.manage` puede habilitarla; guardar esa política incrementa `authorization_version`, por lo que
GrokBot debe obtener un token nuevo. No se expone ninguna ruta Agent Tools para abrir, contar,
finalizar, reabrir, compensar o mover caja.

`expenses/summary` exige el mismo perfil, la capacidad explícita `agent.operating_expenses.read`,
sucursal allowlist y un intervalo UTC positivo de hasta 31 días. Agrega `expense_documents`
confirmados por `confirmed_at` y resta las cancelaciones cuyo `cancelled_at` cae en el intervalo.
El importe es `total_cents` entero. El catálogo `expense_concepts` no tiene clasificación fijo o
variable: la respuesta agrupa por concepto, usa el nombre del snapshot del documento y marca el
código vigente como `current_catalog` cuando el concepto todavía existe. No devuelve folio, notas,
evidencia, actores ni método de pago.

`payments/by-method` exige `agent.payment_methods.read`, también fuera de la política predeterminada.
No reutiliza `agent.sales.read` porque esa capacidad viene habilitada por defecto y su contrato
prohíbe el método de pago. La población y el neto son los de `sales/summary`: snapshots confirmados
en `[from_utc, to_utc)`, `net_cents` incluye IVA y envío, y un pedido de canal externo
(`UBER_EATS`, `DIDI_FOOD`, `RAPPI`, `WHATSAPP`) cuenta como venta. Las correcciones quedan en un
agregado separado y no se restan del neto por método. Un snapshot sin pago, sin pedido de la misma
sucursal o con un método desconocido responde `dependency_unavailable` en lugar de omitir la venta.
No devuelve folio, cliente, teléfono ni identificadores de pago.

`cash/daily-reconciliation` exige `agent.cash_reconciliation.read` y reutiliza
`get_branch_daily_reconciliation` v2. `from_date` y `to_date` son días civiles inclusivos de la zona
de la sucursal, de uno a 31 días. `shifts_opened` es el saldo de los turnos abiertos ese día;
`calendar_activity` son los eventos cuya fecha local cae en ese día. Así, un cobro posterior a la
medianoche local sigue en el turno del día anterior y aparece en la actividad del día nuevo.
Los importes se devuelven en centavos enteros. La diferencia de arqueo sólo existe cuando el conteo
físico está `COUNTED`. Los reembolsos salen de `order_payment_adjustments` `REFUND` aplicados ese
día; las cancelaciones salen de pedidos `CANCELLED` con evento `ORDER_CANCELLED` en el mismo día y
no se suman al efectivo. Kiwi no tiene un ledger distinto de producción o panadería: el campo
`production_bakery.recorded` es falso y `amount_cents` es nulo, sin clasificar conceptos por nombre.
Nombres, teléfonos, folio de retiro y quién recibió el efectivo sólo se incluyen si la política
tiene además `agent.cash_personal_data.read`. Sin esa capacidad la respuesta trae conteos y totales.
La bitácora de auditoría humana de la conciliación no se proyecta. No hay comandos de caja.

`purchases/history` y `purchase-presentations` siguen exigiendo perfil `purchasing`. Abrirlas al
Administrador cambiaría una proyección reservada y expondría costos por línea, no un agregado de
tablero. Los pagos a proveedor hechos desde caja sí aparecen en la conciliación diaria.

El índice existente
`ix_user_cash_cuts_org_branch_period` acota los cortes y la migración reversible agrega
`ix_agent_cash_cut_compensations_org_cut_created_id` para resolver compensaciones por organización,
corte y tiempo. PostgreSQL lo crea/elimina concurrentemente; un índice parcial o inválido pausa la
activación hasta repararlo fuera de una transacción.
Cada edición de política audita actor humano, perfil, versiones de autorización antes/después y
deltas allowlist de capacidades y sucursales, además de los flags antes/después. La bitácora no
incluye client secret, bearer token ni payload conversacional.

Los errores usan códigos estables, entre otros: `agent_unauthorized`, `agent_disabled`,
`agent_capability_denied`, `agent_branch_denied`, `agent_schema_invalid`, `idempotency_conflict`,
`stale_reference`, `rate_limited`, `dependency_unavailable` y `operation_not_found`. Un timeout no
autoriza al cliente a fabricar éxito: consulta la operación o repite exactamente con la misma clave.

La lectura `sales/summary` exige una sucursal allowlist, `from_utc` inclusivo, `to_utc` exclusivo y
un intervalo positivo de hasta treinta y un días. Sólo agrega `sales_operation_snapshots` confirmados
y sus líneas históricas mediante agregados SQL acotados; no materializa snapshots ni listas de IDs
del periodo en memoria. Agrupa importes por moneda, presenta hasta `top_limit` productos por moneda,
consolida cada `product_id` aunque haya sido renombrado y usa el nombre del snapshot más reciente del
periodo. Normaliza el código monetario histórico a mayúsculas y no promete una cantidad máxima de
monedas que el modelo persistente no garantice. Mantiene las correcciones posteriores en un agregado
separado. No proyecta folio,
`order_id`, `payment_id`, caja, método de pago, cliente, empleado ni texto libre. La ausencia o
incompletitud de impuestos, descuentos o cortesías se expresa mediante contadores de calidad, nunca
se transforma silenciosamente en cero conocido.

La lectura `inventory/stock` añade `min_quantity` y `max_quantity`: cadenas decimales exactas de
`inventory_stock_thresholds.minimum_quantity/maximum_quantity`, o `null` sin configuración.
`unit_id` identifica la unidad base tanto de `available_quantity` como de los dos umbrales; no hay
`par_quantity` ni conversión o redondeo nuevo. La consulta enlaza por organización, sucursal
autorizada, almacén activo de esa sucursal e insumo, mediante LEFT JOIN para conservar insumos sin
stock o sin umbral. El estado de stock también se acota a ese almacén. Conserva paginación por
insumo, autorización `agent.inventory.read` y los perfiles ya admitidos, incluido `inventory`.
Sin almacén activo de la organización y sucursal autorizadas falla con `503 dependency_unavailable`,
sin presentar ausencia de almacén como existencia cero ni como falta de umbral.
`as_of` conserva su significado de fecha de la existencia, no de actualización del umbral.
No escribe configuración, ledger, reservas ni costos; no requiere migración. El OpenAPI compartible
y el esquema de respuesta del runtime documentan los campos anulables.

La lectura `inventory/movements` exige la capacidad `agent.inventory.read` y el perfil técnico
`inventory`, además de una sucursal allowlist,
`from_utc` inclusivo, `to_utc` exclusivo y un intervalo positivo de hasta treinta y un días. Consulta
directamente el ledger inmutable `inventory_movements` y pagina del movimiento más reciente al más
antiguo mediante un cursor firmado compuesto por `effective_at` e `id` y ligado a la sucursal y rango
de la solicitud. La proyección allowlist contiene
sólo `id`, `item_id`, `warehouse_id`, `movement_type`, `quantity_delta`, `unit_id`, `effective_at` y
`status`; no expone costos, documentos o referencias, motivo/notas, actor, origen interno,
idempotency key, reversa ni datos de otra sucursal. La ruta es exclusivamente de lectura y no agrega
capacidad para crear, ajustar, revertir o confirmar movimientos.
Un índice B-tree `(organization_id, branch_id, effective_at, id)` respalda el filtro y keyset; se
incorpora mediante migración reversible, con construcción concurrente en PostgreSQL para no bloquear
escrituras del ledger. Su aplicación productiva conserva un gate separado; si PostgreSQL deja el
índice `INVALID` por interrupción, el rollout se detiene, se elimina concurrentemente ese índice y se
reintenta la revisión antes de habilitar la ruta.

### 59.5 Propuestas, borradores y aprobación

Las propuestas reutilizan el lifecycle gobernado de Admin AI con `origin=GROKBOT`, identidad externa,
correlación y snapshot/fingerprint. Continúan admitiendo una sola acción allowlist por propuesta. La
creación de insumo y la versión de receta se validan con las mismas unidades, componentes,
rendimientos y reglas canónicas que Admin. Ninguna propuesta altera la receta activa ni el catálogo
efectivo.

La primera versión reutiliza únicamente `product.create|product.update`, `inventory_item.create` y
`recipe.version` de producto vendible. Sus campos coinciden con el change set Admin AI vigente. Las
recetas de producción no se representan como receta de venta: quedan fuera de v1 hasta agregar una
acción canónica distinta, su permiso y pruebas. El lifecycle se amplía para admitir
`AgentPrincipal`; no se llama al validador de texto/prompts ni se inventa evidencia humana.
Producto e insumo sólo aceptan scope corporativo en v1. Su activación queda bloqueada hasta que el
servicio canónico de catálogo aplique baseline corporativo sin `BRANCH_ID` fijo y materialice
disponibilidad conforme a BRANCH-SCOPE-001; el adaptador no compensa esa deuda insertando filas. Las
recetas sí admiten scope corporativo o una sucursal explícita porque su versión canónica ya representa
ese alcance.

El bot de Compras llama al servicio canónico de creación con estado `DRAFT`; no utiliza preview como
autoridad ni fija un precio que el dominio no pueda validar. El borrador conserva proveedor,
presentaciones, sucursal, partidas y evidencia permitida. Confirmar o cancelar exige sesión humana,
permiso `purchases.manage`, versión vigente y las guardas actuales de inventario/caja. El API de
agentes no expone esos comandos.

Estados de operación externa:

```text
RECEIVED -> VALIDATED -> READY_FOR_REVIEW | DRAFT_CREATED
RECEIVED | VALIDATED -> REJECTED
READY_FOR_REVIEW -> APPLIED | REJECTED | EXPIRED
DRAFT_CREATED -> CONFIRMED_BY_HUMAN | CANCELLED_BY_HUMAN
```

`APPLIED`, `CONFIRMED_BY_HUMAN` y `CANCELLED_BY_HUMAN` sólo reflejan un resultado canónico ya
persistido; el callback no ejecuta la transición.

### 59.6 Persistencia e idempotencia previstas

Una implementación posterior requiere una revisión nueva, sin editar revisiones previas, con
downgrade estructural sólo cuando no exista historia externa; con historia el downgrade falla y el
rollback operativo drena hacia adelante. La revisión agrega:

- `external_agent_integrations`: organización, proveedor, estado, callback y referencias de secreto;
- `external_agent_identities`: perfil, estado, versión de autorización y política de sucursales;
- `external_agent_credentials`: hash/referencia, versión, emisión, expiración y revocación;
- `external_agent_commands`: identidad, operación, branch, key, request hash, estado, referencia
  canónica, resultado mínimo y UTC;
- `external_agent_payloads`: cuerpo original cifrado y acceso restringido cuando la política de
  auditoría lo exija, separado del resumen operativo redactado;
- `external_agent_callback_outbox`: evento, operación, intento, key ID, status HTTP y hash/tamaño de
  respuesta sin cuerpo, próximo intento, lease y estado.

Para conservar actor explícito sin usuarios ficticios, la misma migración amplía de forma aditiva
`admin_ai_proposals`, `purchase_documents` y `audit_events` con
`actor_agent_identity_id`/`created_by_agent_identity_id` según corresponda. La columna humana
existente se vuelve nullable sólo donde sea necesario y un constraint XOR exige exactamente un
origen humano o agente. Filas históricas permanecen humanas, sin reescritura. Una propuesta externa
lleva `origin=GROKBOT`; confirmar/cancelar una compra y aplicar/rechazar una propuesta conservan sus
columnas humanas actuales. Los servicios compartidos aceptan un principal tipado y mantienen
validación de dominio; las rutas humanas continúan construyendo exclusivamente `UserPrincipal`.

Un unique por organización+identidad+idempotency key y bloqueo de la fila de comando protegen la
creación. El hash cubre método, ruta, versión, branch y body canónico. Mismo hash devuelve la misma
referencia después de reautorizar; otro hash falla. Un fallo antes del commit deja cero propuesta o
borrador; un fallo posterior conserva una operación consultable. No se borra historia para reintentar.
Cada transición que deba notificarse inserta el evento de callback en el outbox dentro de la misma
transacción que cambia la propuesta o compra. El worker reclama por lease/lock, firma y entrega fuera
de la transacción; un crash antes del commit no publica ambos y un crash después conserva el evento
reintentable. La respuesta del proveedor nunca decide el commit del dominio.

### 59.7 Callbacks, payloads y privacidad

Kiwi firma callbacks con HMAC-SHA256 sobre timestamp, ID de evento y cuerpo canónico. La firma usa un
secreto exclusivo de callbacks y declara `key_id`; la rotación mantiene una ventana acotada
current/next sin reutilizar client secrets. GrokBot debe validar una ventana de replay; Kiwi reintenta
únicamente eventos seguros con backoff acotado y mantiene el mismo event ID. El callback contiene
estado, tipo, `operation_id` opaco y código de error estable. No incluye recetas completas, costos,
existencias, proveedor, razón libre, secretos, correlaciones aportadas por el proveedor o PII.

La URL de callback se normaliza y acepta sólo HTTPS. Al guardar y antes de cada intento se resuelve
DNS; el transporte conecta únicamente al IP público validado, bloquea loopback, redes privadas,
link-local, metadata, multicast, hosts internos y el propio servicio, y no sigue redirects. Timeout,
tamaño de respuesta, concurrencia e intentos son acotados. Una resolución que cambia a un destino
prohibido falla con código estable y no abre la conexión.

El sistema conserva el payload externo original sólo cuando la política de auditoría lo requiera,
cifrado, con retención definida y acceso restringido. No persiste conversaciones de WhatsApp ni las
envía a logs. Las proyecciones de lectura minimizan columnas y no exponen caja, pagos, clientes,
personal, auditoría cruda o información cross-branch.

### 59.8 Administración y operación

El Hub de Integraciones muestra una tarjeta GrokBot con `Desconectado`, `Conectado`, `Degradado`,
`Drenando` o `Pausado`, prueba de conexión, callback, última actividad y bitácora redactada. La sección
Agentes muestra los cuatro perfiles, estado, última rotación, capacidades efectivas y sucursales. Crear o
rotar un secreto requiere confirmación y lo revela una sola vez; deshabilitar es independiente por
identidad.

Las fronteras `/agent-auth` y `/agent-tools` usan namespaces de límite separados. Antes de autenticar,
`/agent-auth` limita por señal de red seudonimizada y no confía en el `client_id` Basic; una credencial
inválida no puede agotar el bucket de una identidad ni el cupo de herramientas autenticadas.
`/agent-tools` aplica límite global y por identidad validada desde el bearer firmado. Las claves de
Redis sólo reciben un HMAC de la señal, nunca el token o secreto. En producción se
exigen Redis y `RESTAURANTOS_GROKBOT_AGENT_RATE_LIMIT_HMAC_SECRET`; si el limitador falla, la API
responde `dependency_unavailable`, y si rebasa el cupo responde `rate_limited` con `Retry-After`.
La decisión Redis es atómica y comprueba primero el cupo de identidad: solicitudes de una identidad
ya limitada no consumen el bucket global. Los límites por minuto son configuración tipada y el límite
por identidad no puede superar al global.
Los cuerpos `POST|PUT` de autenticación, herramientas y configuración se rechazan antes del parser
cuando exceden 64 KiB.

Preguntas operativas que deben poder responder logs/métricas/trazas:

1. ¿Qué identidad llamó qué operación, para qué sucursal y por qué fue aceptada o denegada?
2. ¿Un reintento recuperó la misma propuesta/borrador o intentó reutilizar la clave con otro cuerpo?
3. ¿Cuántas operaciones esperan revisión humana y desde cuándo, sin etiquetar usuario o sucursal?
4. ¿Qué callbacks fallan, cuántos reintentos acumulan y cuál es el código estable del proveedor?

Eventos `agent.request.accepted|denied`, `agent.operation.created|terminal`,
`agent.credential.rotated|revoked` y `agent.callback.attempted` usan IDs, tipo, resultado, código y
duración; nunca secretos, token, idempotency key, body, conversación o texto libre. Métricas usan
dimensiones acotadas `profile`, `operation`, `result` y `reason_code`.
El middleware de Agent Tools emite `agent.request.accepted|denied` para cada solicitud con ruta
normalizada, identidad autenticada cuando existe, sucursal UUID válida, resultado, código HTTP y
duración; intentos preautenticación no registran `client_id`, secreto ni señal de red. Las lecturas
de gastos, métodos de pago y conciliación diaria no agregan otra bitácora: responden las mismas
preguntas de identidad, sucursal, resultado y duración. No registran nombres, teléfonos ni importes.

### 59.9 Entrega incremental y reversibilidad

1. Contrato y autenticación con feature flag global apagado.
2. Lecturas sintéticas y una identidad canary sin datos productivos.
3. Propuestas de insumo/receta con revisión humana obligatoria.
4. Borradores de compra sin confirmación externa.
5. Callbacks firmados, monitor y rotación.
6. Canary productivo de una sucursal y una identidad, con autorización separada.

El rollback mueve primero la integración a `Drenando`: no emite tokens nuevos ni acepta comandos,
pero los tokens ya emitidos sólo pueden consultar operaciones propias preexistentes mientras el
worker completa callbacks. Al llegar a terminalidad pasa a `Pausado` y toda consulta externa falla
cerrada; una identidad revocada falla inmediatamente como exige BDD-SC-655. La migración,
configuración de secretos, activación y canary productivos requieren autorizaciones separadas. Antes de implementación deben cerrarse el
contrato real de GrokBot, método de firma, límites, reintentos, disponibilidad de tool calling y
retención acordada.

El scaffold usa dos flags explícitos y apagados por defecto: backend
`RESTAURANTOS_GROKBOT_AGENT_TOOLS_ENABLED=false` y Admin
`VITE_GROKBOT_AGENT_TOOLS_ENABLED=false`. Con cualquiera apagado no se presenta una integración
configurable: el backend no registra las rutas y el Admin no muestra la tarjeta. La activación de
ambos pertenece a un release posterior, una vez completos los gates de callbacks, red y operación.
El Dockerfile declara `VITE_GROKBOT_AGENT_TOOLS_ENABLED` como `ARG` del stage frontend y lo proyecta
como `ENV` antes de compilar Admin. Es una facultad de build, no una variable runtime ni un secreto;
si Easypanel no entrega explícitamente el build argument, conserva `false` y la tarjeta no se incluye
en el bundle efectivo.
Las mutaciones de política de identidad exigen `expected_authorization_version`; una versión
obsoleta responde `stale_reference` sin sustituir capacidades o sucursales más recientes.

El orden de release es obligatorio y no lo sustituye el feature flag: primero se autoriza y aplica
la migración aditiva `0078_grokbot_agent_tools` con la versión anterior aún sirviendo tráfico;
después se despliega el runtime nuevo conservando ambos flags apagados; al final, en otra autorización,
se configuran secretos y se habilita el canary. Desplegar el runtime antes de `0078` está prohibido
porque los modelos y las transiciones humanas ya proyectan provenance/callbacks en el esquema nuevo.

## 60. CORP-PUR-001 — órdenes corporativas y recepción distribuida

**Estado:** implementado y verificado localmente; riesgo R3 por inventario, costo, permisos,
concurrencia y migración. No autoriza migración ni despliegue productivo.

### 60.1 Límites y autoridad

`corporate_purchase_orders` es un agregado distinto de `purchase_documents`. Una orden pertenece a
una organización y una razón social, tiene proveedor, folio, moneda, estado y versión. Sus líneas
congelan presentación, insumo, conversión, precio, descuento e impuesto. Cada línea se distribuye en
`corporate_purchase_allocations` hacia una sucursal y su único almacén activo; la suma asignada debe
coincidir exactamente con la cantidad ordenada. La API valida que razón social, proveedor,
presentación, sucursal y almacén pertenecen a la misma organización, y que la sucursal pertenece a la
razón social de la orden.

`purchases.corporate.read` y `purchases.corporate.manage` requieren un rol de alcance organización;
no se satisfacen con un rol local aunque éste administre compras directas. Dueño y Administrador
corporativo reciben ambos permisos en la migración. Una orden de otra organización nunca es
consultable ni operable. El backend Python conserva autoridad de cálculo con `Decimal`.

### 60.2 Estado, recepción y costo

Crear persiste `DRAFT`; aprobar bloquea la orden y la lleva a `APPROVED` sin inventario, costo o caja.
Recibir bloquea orden, asignaciones, almacén e insumos en orden estable, revalida cantidades
pendientes y crea `corporate_purchase_receipts` con líneas inmutables. Cada línea produce un
`inventory_movements` `CORPORATE_PURCHASE_RECEIPT` en el destino, actualiza sólo su
`inventory_cost_states` y agrega historial de precio con organización, sucursal, almacén, orden,
recepción y línea. La orden queda `PARTIALLY_RECEIVED` mientras haya saldo y `RECEIVED` al agotarlo.
En policy 1 histórica, el costo de la última asignación absorbe el remanente de la partida;
policy 2 congela targets base/costo acumulados conforme a §60.5. Cada recepción parcial calcula sus acumulados objetivo y
la recepción final absorbe sus remanentes, de modo que la suma del ledger coincide exactamente con
el costo y la cantidad base congelados aunque la división decimal no sea finita.
Una recepción parcial se rechaza con `corporate_purchase_quantity_below_base_precision` antes de
escribir si su delta base cuantizado es cero o si consumiría todo el delta base dejando cantidad
comercial pendiente. La recepción total continúa permitida; así una conversión mínima no puede
producir división por cero ni dejar una asignación imposible de completar.

Los comandos create/approve/receive/cancel usan clave de idempotencia por organización, hash de body
canónico y resultado durable. Igual clave e igual hash recuperan el mismo resultado; un hash distinto
falla. PostgreSQL usa locks de fila/advisory para impedir sobrerrecepción concurrente; SQLite prueba
invariantes funcionales sin acreditar la carrera. Ninguna ruta corporativa acepta caja ni turno.

### 60.3 Reversibilidad y compatibilidad

Cancelar sólo aplica a `DRAFT` sin recepción. Una recepción confirmada no se edita; su corrección
posterior será un comando compensatorio que referencia movimientos originales y recalcula la
proyección sin borrarlos. Hasta que ese comando quede implementado, la API no ofrece cancelación de
recepciones y la UI lo comunica explícitamente. Las compras directas y sus contratos permanecen sin
cambio; no se reinterpretan como corporativas ni se migran documentos históricos.

La migración 0082 es aditiva y crea tablas, índices, constraints y permisos. El downgrade se niega si
existe cualquier orden, recepción o comando. No se crea almacén central: los destinos continúan
siendo los almacenes canónicos de cada sucursal.

### 60.4 Experiencia y operación

Compras abre con dos acciones inequívocas. **Compra corporativa** muestra razón social, proveedor,
partidas, distribución por sucursal/almacén y progreso de recepción; no muestra una sucursal global
en la cabecera. **Compra de sucursal** conserva el contexto operativo activo, caja y turno. Las
pantallas corporativas sin alternativa local omiten el selector de alcance redundante. El POS sólo
enlaza a Administración y no replica el editor.

`GET /corporate-purchases/options` sirve razones sociales, destinos, proveedores y presentaciones
activas bajo `purchases.corporate.read`; el cliente corporativo no depende de `purchases.read` ni de
una sucursal activa. Un actor de sólo lectura puede consultar órdenes y referencias, pero la UI no
muestra crear, aprobar, cancelar o recibir y el backend vuelve a exigir `purchases.corporate.manage`.
El lector local `GET /purchase-presentations` limita `price_history` a filas legacy globales
(`branch_id IS NULL`) y a la sucursal autorizada; sólo un actor organizacional que consulta sin
alcance local obtiene el historial de todas las sucursales.
`GET /corporate-purchases` devuelve sólo cabeceras resumidas, orden estable y paginación acotada
`limit=1..100`, `offset=0..10000`; líneas, asignaciones y recepciones se cargan únicamente mediante
`GET /corporate-purchases/{id}` al abrir una orden. Esto evita serializar toda la historia y el
patrón N+1 en la lista administrativa. El cliente solicita una fila centinela adicional y ofrece
Anterior/Siguiente, por lo que las órdenes abiertas no quedan inaccesibles al superar la primera
página.

Preguntas operativas:

1. ¿Qué órdenes permanecen aprobadas o parcialmente recibidas y desde cuándo?
2. ¿Qué destino, cantidad y código estable produjo cada rechazo de recepción, sin texto libre?
3. ¿Algún replay o carrera intentó duplicar o exceder una asignación?
4. ¿Coinciden por orden las cantidades asignadas, recibidas y pendientes por almacén?

Eventos auditables: `corporate_purchase.created|approved|received|cancelled`, con IDs, estado,
versión, destino, cantidades, conteos e IDs de movimientos. El log estructurado
`corporate_purchase_command` registra sólo operación, resultado `rejected|replay`, ID de orden
cuando existe y código estable; nunca cuerpos completos, evidencia, notas, precios ni claves de
idempotencia. Rollback de aplicación deshabilita nuevas órdenes/recepciones y conserva lectura e
historia. Migración, despliegue, activación y canary productivos requieren autorización separada.

### 60.5 SDD-ADR-042 Aprobada - targets acumulados congelados y frontera estricta

La remediación AUD-2026-10-13 conserva PRD-FR-274 y corrige H09-H13. Para órdenes nuevas,
`allocation_policy_version=2` congela una secuencia de destinos y un target de costo por asignación.
Con T como total de cantidad base o costo de la partida, Q como cantidad comercial total y S_i
como acumulado comercial en esa secuencia, A_i=ROUND_HALF_UP(T*S_i/Q) a seis decimales
y target_i=A_i-A_(i-1). Python opera en unidades enteras del quantum para evitar división no finita.
La suma telescópica coincide con T y ningún costo es negativo. Target base cero para destino positivo
se rechaza antes de crear la orden; costo cero sí se permite. Cada parcial conserva su acumulado y
la guarda de remanente base ya definida en §60.2.

La migración aditiva no recalcula órdenes, recibos ni ledger históricos: las órdenes anteriores
conservan policy 1, targets de costo nuevos nulos y sus cantidades base originales. Antes de aprobar
o recibir se comprueba conservación base/comercial y costo no negativo del plan legacy. Un plan
inconsistente responde `corporate_purchase_legacy_allocation_invalid` sin efectos, para corrección
compensatoria autorizada posterior. No convertir automáticamente history a policy 2.

Los agregados y valores persistidos se validan nuevamente contra Numeric(18,6), incluido stock nuevo
y promedio derivado. La creación valida `presentation_values` por cada destino, insumo activo,
unidades, proveedor y alcance; la recepción conserva el snapshot aprobado.
SQLite convierte Numeric mediante su codec binario: si el bind/result a seis decimales altera un
Decimal, el comando responde `corporate_purchase_storage_precision_unsupported` y no persiste
efectos. Esta guarda cubre orden, targets y cantidades/costos derivados de recepción; las fórmulas
continúan usando Decimal/enteros. PostgreSQL admite el rango exacto Numeric(18,6). No se oculta esta
limitación de SQLite ni se corrige un snapshot histórico por redondeo automático.
Approve/cancel/receive tienen allowlists estrictas. Identidad URL y body ocupan campos distintos
en el hash; el cliente no puede sobrescribir recurso. Expected version rechaza boolean y replay
continúa exigiendo actor y permiso vigentes. Cambiar URL bajo misma clave produce conflicto.

Rollback de aplicación conserva schema, policy y lectura. Downgrade se bloquea si existen órdenes
policy 2 o targets nuevos; no destruye evidencia. Las cuatro preguntas operativas de §60.4 siguen
gobernando las señales de rechazo/replay/conservación; auditoría independiente refuta quantum mínimo,
cuatro destinos, stock previo, URL cruzada, catálogo local ajeno, overflow y carreras PostgreSQL.

### 60.6 Intención corporativa durable y recepción legible

U01/U02 conservan un journal local por organización y actor, con una intención pendiente a la vez.
Persistir endpoint, comando, cuerpo JSON exacto y clave sucede antes del POST. El journal no contiene
credenciales; se valida al recuperarlo y falla cerrado si está corrupto. No depende de la sucursal
global de Administración. Errores de transporte/5xx, autoridad o conflicto de clave conservan el
intento; la UI congela nueva captura y ofrece recuperación con mismo key/body. Un éxito o rechazo
de negocio que garantiza no aplicación libera el journal. Invalidar consultas después de éxito es
una fase independiente: un error de refresh no convierte el POST confirmado en incierto.
La autoridad que validó `AdminSessionProvider` queda ligada en memoria a su credencial confirmada.
Antes de crear el journal y dentro del lock, se comprueban esa credencial y la misma autoridad;
un cambio de token previo al clic bloquea el comando aunque la vista aún no haya revalidado.
Después de resolver el intento se consulta el detalle actual por ID: un replay puede devolver una
versión anterior a otros comandos ya confirmados.

Snapshots nuevos incluyen identidad de insumo/SKU, presentación y códigos de unidad. Un snapshot
anterior conserva sus referencias originales: ausencia de texto se muestra con ID, sin reescribir
historia desde el catálogo actual. La entrada de recepción empieza vacía, admite decimal positivo
de hasta seis posiciones. Cada destino muestra ordenado, recibido y pendiente comercial/base;
un SKU histórico ausente se declara ausente y el ID interno se identifica por separado. El decimal
pendiente base se resta exactamente en micro-unidades, sin Number.
La cantidad no supera el pendiente; la validación de dominio continúa autoritativa.
La confirmación comunica cantidad, insumo/presentación y sucursal/almacén. No se captura cantidad
mediante fallback booleano, Number ni float. Positivos y errores de precisión/backend se muestran
sin perder la intención incierta.

## 61. Asistencia de compras: frontera, alcance y fidelidad

PRD-FR-275 activa I01/I02 de AUD-2026-10-13. Sugerencias requieren `purchases.read` e
`inventory.read`; merma requiere `inventory.read`; OCR requiere `purchases.manage`. Las consultas de
sugerencias/merma reciben una sucursal explícita, validan organización, estado y autorización antes
de leer datos. Historial comercial se restringe a la misma sucursal; artículos locales sólo se
incluyen en su sucursal de origen. No se confía en permisos incluidos en un token para otorgar roles.
La frontera HTTP mantiene errores de negocio explícitos y no registra el contenido OCR.

OCR admite las líneas textuales verificables `nombre | cantidad [unidad] | precio`, cantidades
positivas a seis decimales y precios no negativos exactos. HALF_UP determina centavos desde Decimal;
la cantidad viaja como string decimal. Proveedor/folio ausentes son null y las líneas inválidas se
reportan con número de línea y código, sin fabricar valores. `status=needs_review` o `insufficient_data`
es un estado de extracción, nunca confirmación documental. Rechazos de autorización se auditan por
las guardas canónicas. La demanda y su explicación se desarrollan en I03/I04; esta frontera no
certifica el modelo actual de recomendaciones.

### 61.1 Extracción multimodal y documental hacia el borrador de compra (`PUR-AI-CAPTURE-001`)

`POST /api/v1/purchases/ai-extract` extiende la asistencia bajo `PRD-FR-249` y `PRD-FR-275` para
autocompletar el editor `PurchaseDocumentEditor`:

- **Autoridad y alcance**: exige actor autenticado activo y autorización explícita de sucursal
  (`authorize_branch_scope(..., "purchases.manage", branch_id)`) en paridad con `POST /api/v1/purchases/preview`.
- **Entradas acotadas**:
  - `raw_text` opcional (hasta 10,000 caracteres) para listas en papel transcritas, notas de texto o
    formato `concepto | cantidad | precio`.
  - `file_base64`, `mime_type` y `filename` opcionales: XML CFDI (`application/xml`, `text/xml`, hasta
    1 MiB decodificado, validado sin DTD/ENTITIES mediante `parse_supplier_xml`), PDF (`application/pdf`,
    hasta 5 MiB decodificado, firma `%PDF-`) e imagen (`image/jpeg`, `image/png`, `image/webp`, hasta
    5 MiB decodificado, firmas mágicas verificadas). El middleware `WorkspaceBodyLimitMiddleware`
    acota `/api/v1/purchases/ai-extract` a 7 MiB de cuerpo HTTP (`purchase_extract_size_exceeded`)
    conservando 256 KiB para el resto de `/api/v1/purchases*`.
- **Adaptadores de extracción**:
  - XML CFDI 3.3/4.0: extracción determinista de emisor (`rfc`, `nombre`), serie/folio, fecha y
    conceptos (`quantity`, `unit_price`, `discount`, `tax`), con soporte opcional de extracción previa
    de texto antes de acudir a IA.
  - PDF: extracción determinista de texto embebido cuando es legible; si es PDF escaneado o imagen y
    existe `OPENROUTER_API_KEY` configurada, invocación al adaptador multimodal con `temperature=0` y
    `response_format` JSON Schema estricto (`purchase_document_extraction`). Si se solicita extracción
    de imagen o PDF escaneado sin proveedor multimodal configurado, responde error explícito
    (`purchase_ai_provider_unavailable`) sin inventar partidas.
  - Texto/lista de compras: parser determinista de cabeceras (`Proveedor`, `RFC`, `Folio`, `Fecha`,
    `Entregó`, `Pago`) y renglones con tuberías o lenguaje natural (`2 Caja Pan Brioche x 50 $500.00`,
    `3 x Aceite Vegetal 20L a $680.00`), con fallback opcional a LLM estructurado cuando hay clave
    configurada y existen líneas libres no estructuradas.
- **Conciliación de catálogo y precisión**:
  - Compara proveedor extraído por RFC exacto o similitud de nombre contra proveedores activos visibles
    en la sucursal.
  - Compara cada concepto contra `list_purchase_presentations(session, branch_id=branch_id)` por SKU,
    código, nombre de presentación e insumo, clasificando `match_status` en `matched` (mismo proveedor),
    `cross_supplier` (presentación de otro proveedor que requiere confirmar o activar excepción
    `PRD-FR-251`) o `unmatched` (`presentation_id=""`, conservando descripción e importes extraídos
    para que el usuario elija la presentación en el renglón).
  - Normaliza magnitudes decimales a cadenas de dos decimales (`0.00`) compatibles con `PRD-NFR-012` y
    `SDD-ADR-010`, rechazando cantidades `<= 0` o importes negativos hacia `warnings` sin fabricar
    valores ni ejecutar efectos en base de datos, inventario o caja.
- **Preguntas operativas y señales**:
  1. ¿Qué formato de entrada o proveedor multimodal está fallando o degradándose? Señal: códigos de
     error explícitos (`purchase_extract_invalid_file`, `purchase_extract_size_exceeded`,
     `purchase_ai_provider_unavailable`, `purchase_ai_upstream_error`) y campo `source_kind` en respuesta.
  2. ¿Cuántas partidas extraídas requieren intervención humana antes de poder guardar la compra? Señal:
     `status` (`ready` vs `needs_review` vs `insufficient_data`), `match_status` por línea y lista
     estructurada `warnings` sin registrar contenido sensible ni bytes del documento en logs.

## 62. FISCAL-001 — facturación directa con autoridad y recuperación

PRD-FR-276 activa F01..F04 de AUD-2026-10-13; D02 limita elegibilidad a pedidos pagados por
completo y no cancelados. La implementación es R3. Emisión productiva, configuración, sandbox
externo y migraciones requieren autorización separada; sólo se ejecutan proveedores sintéticos
durante desarrollo. PRD-FR-160/161 conservan preparación/exportación; OPEN-006 sigue gobernando
una futura factura global automática y OPEN-007 conserva layouts/reglas fiscales no definidos.

### 62.1 Actor, recurso y emisor

Permisos independientes: `invoicing.read`, `invoicing.issue`, `invoicing.cancel`,
`invoicing.receipt.create` y `invoicing.config.manage`. Una migración crea códigos estables sin
otorgarlos a lectores de pedidos ni inferirlos por nombre de rol. Dueño con el grant gobernado
existente obtiene permisos persistidos mediante su autoridad canónica; otras cuentas necesitan
asignación explícita por el proceso autorizado de roles. Configuración exige alcance organización;
leer o escribir documentos exige permiso sobre la sucursal concreta derivada del recurso.

0085 registra los cinco códigos sin asignaciones de rol. La expansión/reducción del registro cambia
la autoridad efectiva de cuentas con `organization_all_permissions`: incrementa una sola vez su
authorization_version, bajo gobierno de organización y lock de usuario, incluso con varios grants.
Preflight rechaza colisiones de ID/código y overflow antes de escribir. Downgrade sin asignaciones
ni configuración/documentos conserva auditoría y vuelve a incrementar la versión; con esos datos
se bloquea. No revierte versiones ni elimina evidencia histórica para facilitar el rollback.

Las listas sin branch solicitan sólo las sucursales autorizadas por `invoicing.read`; omitirlo no
concede un consolidado. Detalle/cancelación cargan documento dentro de la organización, reautorizan
su sucursal y no confían en un branch de formulario. Crear recibo reautoriza el pedido antes del
proveedor. Toda emisión verifica el conjunto completo, IDs únicos, misma organización, sucursal,
razón social y moneda. Cuando el cliente declara branch, debe coincidir con los pedidos.
Las rutas operativas aplican el workspace vigente cuando BRANCH_SCOPE_V2 está activo; el permiso
fiscal continúa siendo obligatorio. La sesión y los controles UI no sustituyen estas guardas.
La proyección administrativa incluye las cinco capacidades fiscales; `invoicing.config.manage`
requiere alcance organizacional del rol que concede esa capacidad, sin tomarlo de otro rol.
El hub admite lector fiscal o configurador fiscal sin `admin.manage`, separa sus consultas/pestañas
y conserva la autoridad requerida por las otras integraciones. Query keys incluyen cuenta,
organización, versión de autoridad y workspace. Config pública se proyecta por campos permitidos;
una clave inesperada legacy no hidrata form ni cache. Una nueva clave vive sólo en memoria, vacío
omite reemplazo y éxito limpia el campo. Cada escritura comprueba la cuenta validada antes de enviar.
El listado administrativo sin branch admite consolidado sólo con `invoicing.read` de alcance
organización. Ese permiso corporativo autoriza también detalle/PDF/XML por recurso sin contexto
operativo, incluso con otra sucursal seleccionada; no toma alcance de un rol corporativo sin esa
capacidad. Una cuenta de sucursal mantiene el contexto vigente para lectura de sucursales activas.
La lectura de historia de sucursales inactivas valida pertenencia y permiso fiscal actual; no
depende de recuperar un contexto operativo que ya no puede emitirse. Ese alcance histórico
exige permiso corporativo fiscal o un rol con `invoicing.read` asignado expresamente a
la sucursal cerrada. La portabilidad `organization_branch_workspaces` sigue limitada a sucursales
activas como establece §50; nunca se usa para inferir alcance sobre historia inactiva ajena.
El listado del lector de sucursal combina su contexto activo autorizado con historia inactiva
autorizada; si sólo tiene alcance inactivo, ofrece sólo esa historia. Recibo, emisión y cancelación conservan contexto activo
y sucursal activa cuando V2 está habilitado. La excepción de lectura nunca concede operaciones.
Denegaciones del contexto registran códigos e IDs verificados, sin su secreto. Guardar configuración
registra estado/entorno e indicador de reemplazo de credencial en la misma transacción, sin payload
ni RFC ni credencial. Un fallo de auditoría impide confirmar el cambio.
La escritura de configuración toma gobierno de organización y lock del actor antes de comprobar
el permiso, y los conserva hasta confirmar cambio y auditoría. La revocación concurrente espera
ese commit o gana antes de autorizar; nunca se confirma con una comprobación ya revocada. El test
de conexión no toma ese bloqueo de escritura ni mantiene el gobierno de organización durante red.

La razón social proviene de `branches.legal_entity_id`. Configuración se relaciona explícitamente
con esa razón social y la identidad del emisor; un registro legacy a nivel organización sin
asignación inequívoca no habilita otros emisores. No se inventan RFC, domicilio, régimen, claves SAT
ni receptor por defecto. Config ausente/apagada o sin identidad/credencial/configuración fiscal
válida falla antes de crear una intención enviable. Los DTO públicos excluyen api_key y respuesta
cruda, exponen sólo si hay credencial configurada. PDF/XML se obtienen mediante descarga autenticada
por recurso; un URL del proveedor no reemplaza esa autorización ni lleva credenciales al navegador.

Configuración del emisor: schema aditivo `fiscal_emitter_configurations` liga identidad de
configuración a organización/razón social con una sola identidad por par; su `current_version`
apunta a revisiones append-only de `fiscal_emitter_configuration_versions`. Cada revisión conserva
ambiente y valores explícitos, incluida credencial cifrada dentro del payload. Actualizar exige
`expected_version` (0 para creación); gobierno, actor, razón social e identidad se bloquean en
ese orden hasta auditar y confirmar. Cambiar ambiente exige una credencial explícita de ese ambiente.
RFC configurado coincide con `legal_entities.tax_id` activo; ausencia o discordancia impide habilitar.
El registro `facturapi_config` legacy permanece sin backfill ni clonación de credenciales y no
habilita nuevas emisiones o recibos. Su lectura y deshabilitación autorizadas conservan historia.

`GET /invoicing/emitters` ofrece las razones sociales activas de la organización exclusivamente
a configuración fiscal corporativa. `GET|PUT /invoicing/emitters/{legal_entity_id}/configuration`
lee/escribe esa identidad explícita; `POST .../test-connection` usa sólo esa configuración. Una
configuración nueva devuelve versión 0, estado deshabilitado y campos fiscales vacíos; nombre/RFC
provienen de la razón social seleccionada, sin adivinar domicilio, régimen, claves SAT ni impuestos.
El formulario elige explícitamente la razón social y conserva la versión en su escritura; consultar
un emisor no cambia el workspace de sucursal. Una credencial omitida o en blanco preserva la revisión
anterior, salvo cambio de ambiente. Versiones antiguas no se sobrescriben.

La prueba de conexión normaliza el objeto `Organization` documentado por Facturapi para
`GET /v2/organizations/me` (identidad no vacía y objeto `legal`); devuelve sólo éxito/mensaje.
Comprueba acceso con la credencial, sin certificar RFC, CSD ni preparación productiva. Revalida
actor, razón social activa y versión después de cerrar la transacción para red. El transporte JSON
rechaza redirecciones, limita la respuesta a 1 MiB/objeto JSON y sanea cuerpos/errores antes de logs;
El transporte JSON debe compartir un presupuesto monotónico de 20 segundos desde su inicio,
incluyendo escritura, cabeceras, lectura y parseo; recibir bytes no reinicia ese presupuesto.
Tras conectar TLS, un watchdog interrumpe el socket al agotarlo y se cancela siempre al finalizar.
DNS/conexión/TLS anteriores a disponer del socket conservan el límite de plataforma; no se
certifica un deadline duro en esa fase. Fallar o agotar plazo conserva resultado incierto para
el futuro comando durable; el transporte no reintenta ni presupone que el proveedor no emitió.
JSON y PDF/XML rechazan un EOF anticipado con Content-Length pendiente; no entregan un
objeto aparentemente completo ni un archivo parcial como descarga exitosa.
La fuente del contrato es https://docs.facturapi.io/en/api/ (Organization detail/object).

El cifrado usa AES-256-GCM de `cryptography` ya declarada, nonce aleatorio y AAD ligado a
organización/configuración/versión/propósito. `RESTAURANTOS_FISCAL_ENCRYPTION_KEYS` define un mapa
key-id a clave base64 de 32 bytes; `RESTAURANTOS_FISCAL_ACTIVE_ENCRYPTION_KEY_ID` elige la clave
de nuevas escrituras. No hay clave por defecto ni derivación del bearer/clave de sesión. Retener las
claves anteriores permite leer revisiones; clave ausente, ciphertext alterado o AAD discordante
falla sin exponer payload. Rotación o eliminación productivas requieren autorización separada.
`cfdi_invoices` conserva referencias nullable de configuración/versión para documentos nuevos;
filas legacy no reciben un origen inventado. F03 conserva esas referencias en la intención durable.
Descarga y cancelación de documentos vinculados usan la revisión histórica guardada, incluso tras
rotación de la configuración actual. La descarga legacy sólo acepta un RFC emisor igual al registro
organizacional histórico; cancelación sin referencia explícita falla antes del proveedor. Cambiar
referencias del documento durante red bloquea la devolución de bytes y su audit de éxito.

Descarga directa: `GET /api/v1/invoicing/invoices/{id}/pdf|xml` deriva el ID remoto del documento
autorizado, nunca de una URL suministrada. Sólo documentos con identidad remota y UUID válidos en
`issued`, `cancellation_pending` o `cancelled` ofrecen el archivo; pendientes o legacy ambiguos
requieren revisión. El adaptador consulta un origen HTTPS fijo, rechaza redirecciones y limita cada
archivo a 10 MiB. Usa timeout de conexión de 20 segundos y deadline monotónico de cabeceras/cuerpo
con watchdog que interrumpe el socket al agotar el presupuesto restante de 20 segundos. DNS y el
establecimiento TLS previo a exponer el socket conservan límites de plataforma: no se declara un
deadline universal de pared de toda la conexión. No publica URLs temporales del proveedor, que son credenciales según
su referencia oficial. Los DTO de lista/detalle ofrecen únicamente rutas locales autenticadas;
omiten también `verification_url` y `self_invoice_url` históricos no validados. El recibo de
autofacturación es un contrato separado. Las filas originales
se conservan. La API cierra su lectura antes de la red y vuelve a comprobar actor, recurso y contexto
antes de entregar bytes y confirmar auditoría mínima de formato/IDs. Fallo de autorización, auditoría
o transporte impide entregar el archivo; errores y logs no incluyen contenido, URL ni clave.
Frontend descarga con la credencial/contexto actuales y descarta una respuesta tardía si cambia la
cuenta, generación o contexto. El archivo se guarda mediante un blob temporal revocado; nunca navega
a una URL remota recibida del DTO. Evidencia local no sustituye la prueba de sandbox del proveedor.

### 62.2 Elegibilidad, dinero y snapshots

Pago completo se comprueba mediante pagos confirmados y sus compensaciones confirmadas, dentro
de la misma organización/sucursal/moneda y respecto del importe operativo vigente del pedido.
No basta `payment_method_intent`, un pago PENDING o la mera existencia de cualquier pago.
Cancelados se excluyen aun con pago. Se conservan IDs/versiones e importes fuente; ninguna operación
fiscal edita pagos, pedidos, movimientos o correcciones históricas. Cambios concurrentes se reevalúan
bajo lock antes de reservar el conjunto para una intención. Una intención vigente impide otra
emisión/recibo del mismo conjunto mientras su resultado sea pendiente o incierto; sustitución y
cancelación usan comandos explícitos y relaciones, nunca una nueva clave para repetir el efecto.

La proyección de elegibilidad conserva al menos un pago CONFIRMED del mismo alcance y moneda.
Su neto, sumando CHARGE y restando REFUND confirmados, debe coincidir exactamente con el importe
vigente: menor conserva rechazo por pago incompleto; mayor requiere revisión de evidencia antes
de emisión, recibo o preparación durable. No se factura un total menor al neto cobrado ni se
modifican fuentes para forzar conciliación. El efectivo entregado y su cambio pertenecen al
contrato de cobro; no se suman al importe confirmado aplicado al pedido. Una
corrección APPLIED aporta el importe corregido; la última por applied_at/id gobierna esa proyección.
Cada compensación debe enlazar un pago original confirmado del pedido y corresponder exactamente
al delta y moneda de su corrección. Evidencia incompleta/inconsistente requiere revisión antes del
proveedor. Bloquear el pedido y sus fuentes permite construir el snapshot; no altera esos hechos.
El delta de corrección sigue la fórmula persistida de PCO-005B: importe corregido menos pago
original confirmado. Un delta cero no permite cambiar el importe. Los centavos del snapshot son
enteros JSON exactos: bool, float, null y estructuras malformadas no se convierten ni comparan con
coerción; producen fiscal_payment_evidence_invalid antes de crear un efecto externo.

Los cálculos usan centavos enteros y Decimal exacto. El snapshot fiscal registra importe,
descuentos, moneda, tratamiento por concepto, tasa/exención y si los importes incluyen impuesto.
No se presume IVA 16%. Si el snapshot comercial no contiene información fiscal suficiente, se
requiere configuración explícita y se identifica su versión/fuente; la ausencia falla cerrada.
El adaptador serializa decimales exactos como números JSON válidos sin convertirlos a float.
El transporte admite `Decimal` finito de hasta 128 dígitos y exponente entre -128 y 128,
sin depender de la precisión global de Decimal. El escape de strings usa bloques de 4096 caracteres
y comprueba el acumulado UTF-8 antes de ampliar el cuerpo; no materializa toda la expansión de una
cadena antes del rechazo. El límite del cuerpo no incluye la memoria de entrada ni de Python.
Conserva strings como strings y no interpola
fragmentos JSON. Rechaza ciclos, claves no textuales, tipos desconocidos, números no finitos,
profundidad superior a 64 y cuerpos mayores de 32 MiB antes de abrir la conexión; el error público
es `fiscal_provider_payload_invalid`, sin contenido. Los floats finitos legacy siguen serializando
como antes: esta compatibilidad de transporte no acredita cálculo fiscal exacto del flujo antiguo.
La suma del total fiscal debe conservar el total autorizado; diferencias de redondeo se resuelven
de forma determinista por concepto y quedan en el snapshot, sin alterar el pedido original.

### 62.3 Comando durable, adaptador y estados

Cada emisión/recibo/cancelación requiere `Idempotency-Key`, payload estricto y hash canónico ligado
a actor, organización, recursos y operación. `fiscal_commands` conserva intención, relaciones
completas, referencia local, estado, proveedor, clave externa estable, intentos, lease de ejecución,
timestamps y resultado protegido; outbox e inbox conservan el avance. Snapshot/payload y respuesta
original sensibles se cifran; auditoría conserva IDs/códigos/estado sin RFC ni contenido.
`fiscal_command_orders` y `cfdi_invoice_orders` enlazan todos los pedidos y versiones, no sólo el
campo compatible order_id. Unique por organización/actor/operación/key impide duplicar intención.
Mismo key con otro payload falla; replay reautoriza antes de devolver el resultado.

Primer incremento de persistencia F03: `prepare_invoice` conserva en una transacción comando,
snapshot de pago/receptor cifrado, vínculos de todos los pedidos, reservas activas y outbox de
preparación. Gobierno y fila física de organización, actor, sucursal/emisor y pedidos se bloquean antes de
capturar evidencia; la confirmación incluye auditoría mínima. La clave se acota a 128 caracteres
ASCII visibles; el hash canónico incluye actor/organización/operación/sucursal, IDs ordenados y
receptor explícito. Un replay autorizado conserva el snapshot y la revisión del emisor originales,
aunque cambien las fuentes. Otra clave no elude una reserva activa; no impone exclusividad fiscal
perpetua. La revisión aditiva 0087 conserva las tablas previas y bloquea downgrade con intenciones.

Este snapshot inicial no es un payload enviable: `dispatch_ready=false` y el outbox identifica
`fiscal.issue.prepare`; falta materializar conceptos/impuestos exactos antes de habilitar dispatch.
No se conecta aún a rutas HTTP ni al PAC. El constraint del snapshot de pago sólo admite readiness
falsa y su lector sólo proyecta pending; otro estado/readiness sin evidencia final requiere revisión.
Una materialización fiscal completa deberá versionar ese contrato antes de permitir dispatch.
No se infiere IVA/receptor ni se fabrica una factura.
AES-GCM liga el snapshot a actor/scope/comando/revisión del emisor; se verifica antes del replay.
El sobre conserva el límite de 64 KiB del lector cifrado; un snapshot mayor rechaza antes de guardar.
Preguntas operativas: ¿se confirmó la intención completa? Command ID/estado/conteo de vínculos y
audit `invoicing.command.prepared`. ¿otro intento repite o cambia el efecto? Audit de replay y
códigos `fiscal_idempotency_conflict`/`fiscal_order_reserved`, sin clave/receptor/payload en logs.
La proyección de replay comprueba además vínculos/reservas/outbox íntegros; una reserva perdida
no permite otra clave mientras exista un vínculo a una intención activa. Las identidades usan
`FOR NO KEY UPDATE` en PostgreSQL para bloquear cambios de autoridad sin bloquear FK KEY SHARE
de un writer financiero que ya tomó el pedido y necesita auditar antes de confirmar. Los locks
fuente del snapshot mantienen su contrato existente. Replay toma también el lock físico de
organización compartido por desactivación de sucursal y la fila branch antes de autorizar.
Un fallo SQLAlchemy revierte la preparación y devuelve `fiscal_persistence_unavailable` sin
exponer statement, parámetros, clave de idempotencia ni ciphertext en la excepción pública.

Worker reclama en una transacción corta, libera locks antes de red y confirma evidencia en una
transacción nueva. Error de transporte después de enviar implica `unknown`, nunca rechazo definitivo.
Recupera por la misma clave o consulta el ID remoto; un proveedor sin recuperación verificable
queda en revisión autorizada, no se reintenta con otra identidad. Lease expirada no autoriza repetir
el efecto sin reconciliar. Dos workers compiten por un único claim y no sobrescriben resultados.

Facturapi documenta `idempotency_key` en el cuerpo de factura/recibo y `external_id` para correlación;
este último no garantiza unicidad. También documenta cancelación `pending`/`verifying` antes de
confirmación. El adaptador usa esos contratos y verifica las capacidades del proveedor; no promete
exactly-once externo universal. Fuentes verificadas el 2026-10-13:
[referencia oficial](https://docs.facturapi.io/en/api/) y
[cancelaciones](https://docs.facturapi.io/docs/guides/invoices/cancelaciones/).

Estados del comando: `pending`, `processing`, `unknown`, `succeeded`, `rejected`, `needs_review`.
La proyección fiscal distingue `pending`, `issued`, `cancellation_pending`, `cancelled`, `rejected`
y `needs_review`. UUID SAT es nullable: un ID local nunca lo sustituye. `issued` requiere identidad
remota, UUID válido y evidencia final de timbrado; respuesta incompleta/desconocida queda en revisión.
Cancelación solicitada conserva UUID/documento y su estado pendiente; sólo confirmación final
marca cancelled. Un rechazo conserva la emisión. Eventos inbox se deduplican y verifican firma;
polling autenticado ofrece recuperación cuando el proveedor lo admite. Estados finales no retroceden
por eventos duplicados o tardíos.

### 62.4 Migración, operación y evidencia

Revisiones nuevas aditivas conservan todas las filas/documentos legacy y su evidencia original.
No regeneran UUID, borran respuestas ni corrigen estados históricos automáticamente. Ambigüedad
de emisor o estado legacy se reporta para revisión, no se convierte en evidencia de timbrado.
El rollback detiene nuevas intenciones pero conserva consulta y recuperación con permisos actuales;
downgrade con comandos/documentos/relaciones se bloquea. Las nuevas APIs no usan mock implícito si
falta una credencial. Frontend conserva intención por cuenta y recurso y muestra estado pendiente
sin presentar enlaces finales o permitir una segunda emisión.

Preguntas operativas: ¿qué intención está pendiente o incierta y puede recuperarse?, ¿qué código
impide emitir antes del proveedor?, ¿se confirmó el mismo documento externo una sola vez?
Logs/métricas de estado, operación, resultado/código y proveedor responden las dos primeras;
relaciones de comando/outbox/inbox y referencia externa responden la tercera. Ninguna señal publica
payload, receptor, RFC, XML, claves, idempotency key o URLs con credenciales.

La evidencia exige adversarios de alcance/actor/config/elegibilidad, FakePAC con pérdidas antes y
después de la llamada/commit, payload cambiado, dos workers/lease, UUID ausente, cancelación
pending/verifying y evento duplicado/tardío. PostgreSQL verifica unicidad/locks/migración, SQLite
verifica atomicidad y frontend verifica recuperación/estado/descarga autorizada. CI, sandbox externo
y comportamiento productivo son gates independientes; documentar este contrato no los aprueba.


## 63. PROC-POLICY-001 — D05/D06 versionadas

La delegación del 14-10-2026 permite elegir diseño, no atribuir algoritmos no documentados a un
competidor. Soft Restaurant documenta stock mínimo/máximo, órdenes por stock y recetas; Oracle
ofrece referencia pública de posición de inventario, lead time y seguridad configurable. Las
fuentes y decisiones propias están en DECISIONES.md. D05_v1/D06_v1 son contratos objetivo:
`policy_reference.py` prueba aritmética sin SQL, red ni efectos. No acredita I03/I04, X01/X02,
A01/A02 o C02; la integración respeta sus dependencias del plan.

### 63.1 Demanda y disponibilidad — D05_v1

- Historial: 28 días calendario completos anteriores al inicio del día local de la sucursal;
  fechas locales se convierten a UTC con zona IANA, intervalo [inicio, fin). El día en curso se
  excluye. Promedio por día de semana sobre fechas abiertas con información completa; hacen falta
  dos observaciones completas por cada día de semana abierto del horizonte. Cierre programado
  no es cero de demanda; cero observado durante operación completa sí. Datos ausentes, cortes
  offline pendientes o venta censurada por desabasto requieren revisión/insuficiencia.
- Demanda: consumo confirmado normalizado a unidad base del artículo y versiones históricas,
  neto de recuperaciones vinculadas. Merma regular independiente puede integrarse una sola vez;
  registros que describen el mismo consumo no se suman otra vez. Transferencias, conteos,
  devoluciones al proveedor y ajustes extraordinarios no son demanda de venta. Unidades,
  movimientos originales y criterios de exclusión quedan trazables.
- Revisión: siete días calendario por defecto, configurable 1..90. El horizonte total es plazo
  de entrega explícito L (0..90 días) más revisión R, total 1..180; no se agrega L dos veces.
  Plazos fuera del dominio requieren revisión, no truncamiento. L procede de proveedor y
  presentación vigentes, sin inventarlo cuando falta. Se proyecta por fecha con el calendario
  futuro; cada día cerrado tiene demanda futura cero conocida.
- Seguridad: 20% de la demanda prevista durante L+R, Decimal exacto, configurable 0..100%.
  Es una elección inicial de RestaurantOS, no una norma universal ni una fórmula de Soft Restaurant.
  Debe revisarse según rotación, merma y confiabilidad del proveedor; cambios son versionados.
- Posición: stock utilizable físico menos reservas vigentes una vez; sumar sólo pendientes
  aprobados con ETA firme y cantidad residual después de recepciones/cierres/compensaciones.
  Borradores, cancelados, vencidos sin ETA reconfirmada y recibidos no vuelven a contarse.
  El corte de stock, consumo y reservas es el mismo instante UTC. En el día actual se resta
  consumo confirmado desde apertura del pronóstico diario (piso cero); después se resta la
  parte del pronóstico cubierta por reservas identificadas y se agrega la reserva una vez como
  compromiso firme. No se resta consumo de fechas futuras ni reservas de otra fecha/artículo.
  La demanda restante así derivada, no todo el día ya consumido, alimenta el cálculo.
  ETA al inicio del bucket puede cubrir ese día; una ETA intradía se asigna conservadoramente
  al siguiente día. Una llegada fuera del horizonte no reduce la necesidad. La simulación diaria
  muestra déficit por bucket; no acredita ausencia de faltantes intradía. Hora/calendario o
  atribución de consumo/reservas desconocidos requieren revisión.
- Necesidad: objetivo = max(demanda restante(L+R)*(1+seguridad), mínimo configurado o cero);
  compra base = max(0, objetivo+reservas-stock utilizable-pendientes elegibles), con origen de
  reservas documentado para no restarlas otra vez si el disponible ya es neto. Mínimo es un piso
  de cobertura, máximo es un límite de stock físico utilizable, no un objetivo para comprar.
  Ésta es una política híbrida propia, distinta del algoritmo min→max de Oracle. Mínimo mayor
  que máximo u objetivo mayor que máximo requiere revisión, nunca truncamiento silencioso.
  Con demanda cero y stock suficiente no se genera compra por una constante o por MOQ.
- Presentación: convertir por rendimiento congelado y redondear hacia arriba a múltiplo de lote
  comercial; después satisfacer MOQ sólo cuando haya déficit positivo. Si el lote resultante
  excede capacidad residual a ETA, caducidad o almacenamiento, devolver needs_review y no compra
  automática. Capacidad residual = max(0, máximo-stock físico proyectado justo antes de la nueva
  llegada), incluyendo otros pendientes recibidos y consumo previo, no sólo cantidad comprada.
  La proyección desconocida requiere revisión cuando existe máximo; no usar máximo absoluto
  como capacidad residual. Ejemplo: físico a ETA 9, máximo 10 y empaque 6 exige revisión.
  El excedente por empaque se muestra. Precio/proveedor/rendimiento ausentes siguen unknown;
  se usa precio confirmado o cotización explícita versionada del proveedor seleccionado.
- Captura: propuesta incluye branch, as_of, intervalo UTC/local, cobertura/calendario, versiones
  de política/receta/presentación, revisión de stock/pendientes y fingerprint. El consumidor
  reautoriza y revalida la revisión antes de crear DRAFT. Nunca confirma por recomendación.

### 63.2 Costos, impuestos y evidencia — D06_v1

- Perfil fiscal por razón social, impuesto y uso: recoverable_fraction Decimal 0..1 con evidencia,
  vigencia, autor y versión inmutable. Configuración exige admin.manage con autoridad organización;
  rol branch o permiso de compra no cambia por sí solo la clasificación fiscal de la empresa.
  unknown no se transforma en recuperable/no recuperable por defecto. Perfil v0 legacy conserva
  impuestos informativos originales; cambio a v1 sólo en documentos nuevos o ajuste autorizado.
- Costo = precio - descuentos aplicables + impuesto*(1-recoverable_fraction) + flete y manejo
  atribuibles. No se capitalizan impuestos recuperables, intereses, venta/distribución o pérdidas
  anormales. La elegibilidad potencial se separa del acreditamiento efectivo: IVA pendiente de
  pago puede estar pendiente de acreditar, sin contarlo dos veces en costo o declarar crédito fiscal.
  IEPS/retenciones requieren su propia clasificación; no se infiere una regla universal del IVA.
- Proveedor: obligación y pago conservan total documental exigible, incluyendo impuestos
  trasladados y restando retenciones aplicables al proveedor; la retención se representa aparte.
  Crédito confirmado nace en la recepción D04. Conciliar XML no recibe ni crea deuda por segunda vez.
- Descuento XML de conceptos/root se concilia, no se aplica dos veces. Flete neto y descuentos
  comerciales realmente globales se reparten por valor neto positivo de líneas elegibles;
  pesos explícitos alternativos necesitan motivo/evidencia. Pesos todos cero requieren revisión.
  Cantidades no comparables de distintos artículos no se usan como pesos implícitos.
- Reparto: micro-unidades 0.000001 para valuación; centavos/precisión de moneda para documento.
  Orden canónico de line_id y acumulados HALF_UP conservan exactamente el total, incluido residuo.
  No se redondea cada fragmento independientemente. No se modifica XML original para conciliar.
- XML: hash de bytes, evidencia privada e identidad fiscal/razón social/moneda preceden mapping.
  La coincidencia XML-documento es exacta a precisión de moneda: tolerancia de negocio inicial
  cero centavos y cero discrepancias de identidad/cantidad. Las reglas numéricas del esquema,
  moneda y versión fiscal se validan separadamente; no se usa porcentaje tolerado ni se confunde
  tolerancia SAT con permiso para cambiar un documento. Reglas no verificadas requieren revisión.
  Una diferencia legítima se registra y resuelve con ajuste explícito, no aceptación silenciosa.
- Historia: recibo, impuestos, costo original, caja y pagos permanecen inmutables. Corrección
  después de consumo exige D03 y un plan versionado con atribución autorizada de cantidad remanente
  y consumida. El delta de valor se reparte entre inventario remanente y gasto/variación de consumo;
  la suma conserva el delta y el signo. Cantidad faltante/no atribuible requiere revisión, nunca
  min(stock actual, recibido) como supuesto. Costeo/caja/CxP se compensan por referencias distintas
  dentro del comando atómico C02; promedio deriva del ledger y no se edita directamente.

### 63.3 Evidencia, implementación y operación

BDD685..688/TDD388..391 separan pruebas de referencia de integración. Un resultado de referencia
no habilita un endpoint ni declara conciliación fiscal, calendario o ledger listos. Antes de liberar
I03/I04 se requieren adaptadores y recorridos negativos/positivos con datos reales sintéticos por
sucursal; X01/A01/C02 requieren persistencia, concurrencia, replay y auditoría propias.
Preguntas operativas: ¿qué dato o configuración impidió la propuesta? Motivos estables y revisión
sin XML/secretos en logs. ¿qué saldo/costo se derivó y de qué versión? Fingerprint y referencias
inmutables. ¿se produjo un efecto duplicado o se descartó un resultado obsoleto? Command log y
ledger vinculados. Las señales responden estas preguntas; no se crean métricas sin propósito.

## 64. SUPPLIER-XML-001 — frontera sintáctica inicial X01

El primer incremento X01 es un parser puro sin rutas, persistencia, importación transaccional ni
efectos de inventario/deuda. Recibe bytes originales, no ruta/URL/archivo comprimido/objeto de
lectura. Acepta como máximo 1 MiB, 10.000 elementos, profundidad 32, 128 atributos y 128
declaraciones de namespace por elemento (URI máximo 32.768 caracteres),
nombre expandido de 512 caracteres y valor de atributo de 32.768 caracteres; texto acumulado
decodificado como máximo 1 MiB en UTF-8. Estos son límites operativos explícitos del adaptador,
no reglas fiscales SAT. Ningún parámetro de entrada puede ampliarlos.

Usa XMLParser/TreeBuilder de la biblioteca estándar con callbacks que rechazan toda declaración
DOCTYPE antes de expandir entidades y toda instrucción de procesamiento (excepto declaración XML,
que maneja el parser). No ejecuta XInclude ni carga DTD/esquemas/URLs y no admite gzip/zip. Antes de
parsear verifica libexpat >=2.7.2; versión ausente/incompatible produce parser_unavailable, nunca
fallback a parser vulnerable. La restricción responde a la [seguridad XML documentada por Python](https://docs.python.org/3/library/xml.html#xml-security);
no introduce dependencia crítica nueva. La [documentación Python 3.12](https://docs.python.org/3.12/library/xml.html#xml-vulnerabilities)
también advierte que las bibliotecas del sistema deben verificarse y recomienda defusedxml para
entradas no confiables. Esta elección de callbacks y límites debe someterse a refutación dirigida;
si requiere otra librería, se documenta ADR antes de introducirla.

Errores tienen código estable sin payload, rutas, descripción de concepto ni texto del parser
original. Entrada vacía/no bytes/excesiva, estructura inválida, DTD, PI, límites excedidos y motor
incompatible fallan sin entregar árbol parcial. UTF-16 con DTD se rechaza mediante callback, no
buscando una cadena UTF-8. Árbol devuelto es extracción en memoria, no evidencia durable; no se
reserializa para reemplazar el original ni se declara comprobante válido por nombre/namespace.

El consumidor futuro X01 debe verificar versión/identidad fiscal/RFC de receptor y emisor,
moneda/UUID, conservar bytes/hash privados, reautorizar scope y deduplicar concurrentemente.
Esos gates, validación del esquema/catálogos/sellos/estado SAT y X02 permanecen pendientes. El XSD
4.0 oficial incluye referencias a catálogos/tipos; no se permite resolver schemaLocation aportado
por un XML del usuario ni confundir parseo sintáctico con validación del esquema completo.
El adaptador futuro traducirá el error puro al error de negocio HTTP vigente tras autorización.

Preguntas operativas: ¿por qué no se pudo extraer? Código estable, tamaño y versión del parser,
sin XML en logs. ¿qué original corresponde al resultado? Hash/ID protegido de evidencia, no texto
serializado. Esta capa pura no escribe logs: la integración registrará las señales bajo autoridad.
Pruebas BDD-SC-689/TDD-TS-144/TC-392 verifican ataques, límites y parseo benigno; no cierran X01.

### 64.1 Captura de identidad declarada CFDI 4.0 / Timbre 1.1

Una función pura consume los bytes mediante el parser anterior y el RFC de receptor ya cargado
por un consumidor autorizado. Root QName debe ser Comprobante en namespace CFDI 4 con Version 4.0;
un Emisor, un Receptor y un Complemento directos, con un TimbreFiscalDigital 1.1 directo en el
Complemento y único en todo el árbol. Prefijos XML no otorgan identidad; se comprueba el QName expandido y
cardinalidad. RFC informado usa representación mayúscula (incluye Ñ/& cuando corresponda),
estructura 12/13 caracteres y coincidencia exacta con receptor explícito; no inventa RFC si falta
configuración. UUID declarado debe ser hexadecimal 8-4-4-4-12 y se normaliza a mayúscula.

Devuelve DTO congelado UnverifiedCfdiIdentity: UUID/RFC declarados, perfil de captura versionado
y SHA256 de bytes originales, con fiscal_validation=unverified fijo. No extrae ni calcula conceptos,
costos o impuestos; no certifica sellos, existencia/estado SAT, XSD completo ni titularidad del RFC.
Otro namespace, cardinalidad ambigua, receptor incompatible o versión no soportada falla con
código redactado. XML3.3/otros perfiles no se convierten implícitamente a 4.0. El consumidor futuro
reautoriza y carga entidad del servidor; pasar un RFC a la función pura no concede autoridad.

Referencia de forma/namespace: [XSD CFDI 4.0 SAT](https://www.sat.gob.mx/sitio_internet/cfd/4/cfdv40.xsd)
y [XSD Timbre 1.1 SAT](https://www.sat.gob.mx/sitio_internet/cfd/TimbreFiscalDigital/TimbreFiscalDigitalv11.xsd),
consultados el 14-10-2026. No se descarga ni resuelve un esquema desde el XML de usuario.
BDD-SC-690/TDD-TC-393 prueban identidad declarada, conflictos y hash inmutable, sin SQL ni red.

### 64.2 Captura privada, comandos y descarga — X01

Estado objetivo de este incremento: captura documental `unverified`, no validación fiscal ni
contabilización. Flag `supplier_xml_imports_enabled` apagado por defecto; activación/configuración
productiva conserva autorización separada. Se reutiliza keyring fiscal existente mediante
infraestructura común de resolución de clave; la envoltura JSON fiscal previa y su límite64KiB
no se amplían. XML usa AES-GCM con nonce aleatorio, key_id/version explícitos y envelope binario
representado como JSON/base64 acotado a1.5MiB. AAD liga propósito, org, branch, entidad, evidencia,
UUID y hash original; clave ausente, ciphertext alterado o hash/tamaño discordante falla cerrado.
No se generan claves ni se escribe texto plano como alternativa.

Tablas aditivas `supplier_document_imports`, `supplier_document_import_conflicts` y
`supplier_document_import_commands`: original/captura inmutables, conflictos append-only privados
y comandos por org/actor/key con request_hash de operación+branch+hash. FKs compuestas conservan
org/branch/entidad/actor y origen; UUID canónico único por organización. Conflicto no altera el
original, estado fiscal, stock, costo, caja ni deuda. Replay reautoriza y reproduce el resultado
persistido; mismo key con otro cuerpo/branch falla. Mismo UUID/hash con nuevo key es duplicado;
UUID/hash distinto en la misma branch guarda evidencia conflictiva y exige revisión. Otra branch
no recibe referencia original por un intento de captura; otra organización no revela existencia.

Gobernanza→actor→branch/entidad→key/UUID: locks se conservan hasta auditoría y commit. Actor activo,
`purchases.manage`, branch activa y contexto vigente V2 preceden parseo/cifrado/persistencia.
El receptor se carga de la razón social real de branch en el servidor bajo lock, nunca de body.
Ruta POST `/api/v1/purchases/xml-imports/branches/{branch_id}` recibe XML crudo application/xml
sin compresión, con Idempotency-Key y bearer/contexto. Preflight autoriza sin retener locks durante
la lectura: cuerpo máximo1MiB y deadline total5s, luego dominio reautoriza antes de efectos.
Una selección/revocación durante la carga impide persistencia con contexto anterior.
Las operaciones SQL síncronas de preflight (incluido rollback), captura y resolve se ejecutan
en worker del framework, sin bloquear el event loop ASGI por una espera de locks. Cada Session
se usa secuencialmente: nunca comparte operaciones concurrentes y la lectura de red empieza
después de liberar la transacción previa.
POST `/api/v1/purchases/xml-imports/resolve` recibe Idempotency-Key en cabecera y cuerpo vacío,
y recupera el resultado terminal
del actor/organización bajo permiso actual del recurso; funciona con captura apagada, sin
contexto operativo ni ejecutar una importación nueva. No acepta ni conserva credenciales de contexto.
Ambas rutas POST omiten sólo su buffering JSON previo en el middleware: los lectores propios
autorizan primero y limitan cuerpo/plazo. Resolve rechaza cualquier byte de cuerpo sin parsearlo.
Keys son ASCII visible sin espacios/control y de1..128 caracteres. Errores SQL se convierten en
código503 estable con rollback local sin traceback/parámetros; validación XML422 nunca refleja entrada.

GET `/api/v1/purchases/xml-imports/{id}` entrega metadata acotada; GET `/{id}/original` descarga
attachment privado con no-store/nosniff. Derivan branch del recurso y exigen actor activo y
`purchases.read` vigente, incluso para historia de branch inactiva bajo asignación/corporativo
autorizado; no dependen de una branch implícita. Auditoría precede liberar bytes y se confirma
atómicamente. DTO/log/auditoría omiten RFC, XML, claves, ciphertext, contexto e idempotency key;
campos permitidos son IDs internos, perfil, estado y tamaño. Original no se reserializa ni modifica.

Migración desde head0091 verificada al iniciar; upgrade SQLite/PostgreSQL, restricciones/índices
y downgrade vacío. Con cualquier importación/conflicto/comando el downgrade destructivo se bloquea.
No se adopta ni fabrica historia legacy; rollback de aplicación conserva evidencia y esquema.
Preguntas: ¿qué comando/original quedó y se repitió? IDs/resultados/replay. ¿qué impidió captura o
descarga? Códigos estables de autoridad/parser/crypto/conflicto. ¿hubo efectos contables por cargar?
Pruebas comparan ledgers intactos; métricas futuras nunca incluyen RFC/XML o dimensiones libres.
FullXSD/SAT, conceptos/impuestos, mapping, CxP y compensaciones siguen pendientes según X01/X02.

## 65. WHATSAPP-ASISTTO-001 — integración conversacional omnicanal y pedidos directos al POS

### 65.1 SDD-ADR-044 Aprobada — Adaptador simétrico con Asistto Tech Provider y pedidos desacoplados de caja

La integración con WhatsApp se formaliza mediante una arquitectura simétrica desacoplada con Asistto
como Meta Tech Provider y Kiwi como motor de inteligencia de restaurante y fuente de verdad transaccional.

1. **Frontera y autenticación simétrica**:
   - Asistto gestiona el onboarding de Meta WABA, el aprovisionamiento de números y la coexistencia con
     la app móvil de WhatsApp Business.
   - Para mensajes entrantes, Asistto realiza un `POST /api/v1/integrations/whatsapp/webhook` enviando el payload
     canónico del mensaje (`wa_id`, `text`, `timestamp`, `bot_id`, `message_id`) protegido mediante un token
     Bearer secreto configurado en Kiwi.
   - Para mensajes salientes, Kiwi despacha las respuestas conversacionales hacia la URL de retorno de Asistto
     (`POST https://asistto.bots2.me/webhooks/kiwi/{bot_id}`) autenticándose con el secreto de validación provisto
     por Asistto.
   - Cada solicitud entrante se procesa de forma idempotente mediante el `message_id` de WhatsApp para evitar
     duplicidad ante reintentos de red.

2. **Agente conversacional y Prompt Maestro en Administrador**:
   - En Kiwi Admin (`Hub de Integraciones`), se habilita la tarjeta `WhatsApp (Asistto)` donde un usuario con
     `admin.manage` configura credenciales de webhook, URL de retorno, mapeo de sucursal (`bot_id -> branch_id`),
     modelo LLM y el **Prompt Maestro**.
   - El agente ejecuta un ciclo conversacional que inyecta en cada turno el catálogo activo y vendible de la sucursal
     asignada, horarios de operación y estado de cocina, cotizando exclusivamente con precios vigentes en centavos
     (invariante de no-alucinación monetaria).
   - Se soportan preguntas de clarificación de modificadores obligatorios (ej: salsas, términos, tipos de pan) y
     recomendaciones de venta cruzada (`customer_ai.py`).

3. **Reconocimiento de cliente y direcciones (CRM en tiempo real)**:
   - Al recibir el `wa_id`, Kiwi normaliza el número telefónico y realiza una búsqueda exacta en `customer_phones`.
   - Si el cliente existe, el agente lo saluda por su nombre (`customers.name`), valida su dirección habitual
     (`customer_addresses`) mediante confirmación rápida y consulta su historial de productos favoritos (`order_lines`).
   - Si el cliente no existe, se registra automáticamente al confirmar su primer pedido.

4. **Registro directo en POS y desacoplamiento de caja**:
   - Todo pedido confirmado por el cliente en WhatsApp se persiste directamente en `models.orders` con
     `channel = "WHATSAPP"`, `status = "PENDING"`, folio oficial `#KIWI-XXXX` y `cash_shift_id = None`.
   - El pedido no requiere que exista un turno de caja abierto en el momento de la captura: los pedidos recibidos
     fuera de horario quedan registrados como pendientes programados y el bot notifica al cliente la hora de apertura.
   - El POS de la sucursal consulta periódicamente `/orders/pending-count` y muestra de inmediato las comandas
     pendientes de WhatsApp con alerta sonora y visual. Al aceptar el pedido, el cajero en turno confirma comanda,
     dispara impresión en cocina/KDS y lo vincula a la caja activa.

5. **Coexistencia y pausa humana**:
   - Si el cliente solicita atención humana mediante palabras clave configurables o el personal de la sucursal
     interviene enviando un mensaje desde el teléfono móvil físico vinculado a la línea, el bot entra en estado
     `PAUSED` de forma conservadora durante una ventana de tiempo configurable, preservando el estado del pedido
     sin colisionar con la conversación humana.

### 65.2 WHATSAPP-ORDER-BRIDGE-001 — Puente conversacional de confirmación de pedidos y visibilidad POS

Para cerrar la brecha entre la conversación de IA y la persistencia transaccional en POS (`PRD-FR-277`, riesgo `R3` sin migración de esquema):

1. **Confirmación estructurada vía tool calling (`WhatsAppAdapter.generate_ai_turn`)**:
   - `WhatsAppAdapter.generate_ai_turn` invoca el proveedor LLM con la herramienta OpenAI-compatible `register_whatsapp_order` (y soporta fallback `<KIWI_ORDER_CONFIRM>{...}</KIWI_ORDER_CONFIRM>`).
   - El prompt del sistema prohíbe explícitamente afirmar al cliente que un pedido quedó levantado o registrado sin haber invocado `register_whatsapp_order`.
   - `generate_ai_reply` delega en `generate_ai_turn` para preservar compatibilidad hacia atrás.

2. **Precios autoritativos en servidor y validación fail-closed (`IntegrationsService.process_webhook_order`)**:
   - El LLM nunca fija precios: cuando `provider == "WHATSAPP"` y `_authoritative_pricing=True` (o `unit_price_cents <= 0`), el servidor consulta `price_versions` (`valid_to IS NULL`) y `branch_modifier_options`/`modifier_options` en centavos enteros para recalcular `unit_price_cents`, `modifier_total_cents`, `line_total_cents` y `total_cents`.
   - Si falta un precio activo, un modificador obligatorio o se excede un límite máximo (`validate_whatsapp_line_modifiers`), o si la sucursal solicitada es `SOLO CONSULTA` o falta dirección en `delivery`, se rechaza fail-closed sin persistir órdenes ni líneas parciales.

3. **Enrutamiento de sucursal, modalidad e idempotencia**:
   - Se resuelve `channel_store_mappings` o `branch_id` explícito validado contra la sucursal autorizada para pedidos WhatsApp (`La Primavera` en lanzamiento) antes de cualquier fallback genérico.
   - `process_webhook_order` respeta `order_type` (`takeout` o `delivery`) y pasa ese `order_type` real a `require_compatible_channel` y a `models.orders`.
   - Cada confirmación conversacional usa `external_order_id = f"wa_msg_{event_id}"` verificado en `channel_orders_meta` para garantizar idempotencia ante reintentos del webhook.

4. **Visibilidad inmediata en POS (`apps/pos-web`)**:
   - Las órdenes `channel="WHATSAPP"`, `status="PENDING"`, `cash_shift_id=None` se contabilizan en `GET /api/v1/orders/pending-count`, aparecen en `Pedidos` (`GET /api/v1/orders/accounts`) con etiqueta `💬 WhatsApp`, y `_pos_module_availability` expone `"whatsapp"` para habilitar la bandeja dedicada `/whatsapp-orders` sobre `GET /api/v1/pos/whatsapp/orders` y `POST /api/v1/pos/whatsapp/orders/{order_id}/status` (respetando `OperationalChannelOrders` de `CORTE-CIEGO-001`).

5. **Preguntas operativas y señales**:
   - *¿Qué tasa de confirmaciones conversacionales se convierten en pedido `PENDING` vs rechazos fail-closed (modificador faltante, sucursal no autorizada, dirección faltante)?* → `integration_webhook_logs` (`event_type="conversational_order_created"` con `status="processed"` vs `event_type="conversational_order_rejected"` con `status="error"` y `error_message` acotado sin PII cruda en etiquetas).
   - *¿Se están deduplicando reintentos del mismo `message_id` sin crear órdenes duplicadas?* → `result["status"] == "already_processed"` y `external_order_id="wa_msg_<event_id>"`.
   - *¿Los pedidos `WHATSAPP` llegan a la sucursal correcta y aparecen inmediatamente en el POS sin requerir caja abierta?* → auditoría `channel.orders.read` + `orders.branch_id` + `orders.cash_shift_id IS NULL` + conteo `/orders/pending-count`.

### PILOT-UX-2026-10-15 — diagnóstico visible de selección

El perfil de sesión expone `scope.branch_selection_block_reason` nullable: `single_branch`,
`rollout_disabled` o `permission_denied`. Es diagnóstico; `can_select_branch`, permisos y comando
canónico siguen siendo la autoridad. Una sesión corporativa con varias sucursales ve el selector
incluso bloqueado; se explica el rollout, conexión o gateway. No se habilitan flags ni se omiten
bloqueadores. El hub `/inventory` y el catálogo `/inventory/items` no presentan la sucursal POS como
alcance corporativo; las pantallas operativas de stock conservan su contexto.

### ADMIN-BRANCH-SELECT-001 — selección administrativa de sucursal y acceso a Mi Cuenta (`PRD-FR-310`)

Riesgo `R3` (alcance de sucursal, concurrencia, idempotencia y auditoría) sin migración de esquema
Alembic (reutiliza `branch_workspace_sessions` y `branch_selection_commands`).

- **Proyección en `GET /api/v1/auth/session` (`operations.py`):**
  - `admin_capabilities["admin.branch.select"]` se evalúa como verdadero cuando el actor tiene
    `pos.branch.select`, autoridad corporativa (`organization`) o `organization_branch_workspaces`,
    y más de una sucursal activa autorizada (`len(allowed_branch_ids) > 1`), independientemente de
    `branch_scope_v2_enabled`. `scope.can_select_branch`, `scope.branch_selection_block_reason` y
    `POST /api/v1/auth/branch-selections` conservan sin cambios su contrato bajo
    `branch_scope_v2_enabled`.
  - Cuando `branch_scope_v2_enabled=False` y `branch_id is None`, `build_session_profile` consulta
    la fila vigente de `branch_workspace_sessions` (`state in ('active', 'recovery_only')`,
    `authorization_version` coincidente y `branch_id in allowed_branch_ids`, verificando primero
    existencia de tabla) para resolver `active_branch` antes de caer en `home_branch_id` o la
    primera sucursal autorizada.
- **Comando `POST /api/v1/auth/admin-branch-selection` (`branch_workspaces.py` / `api.py`):**
  - Exige actor autenticado (`Cache-Control: no-store`), `Idempotency-Key` (12–180 caracteres),
    `target_branch_id` UUID y `expected_authorization_version` entero `>= 1` (`current_branch_id`
    opcional). Rechaza campos extra (`branch_selection_payload_invalid`).
  - Adquiere `_authority_governance_lock` y `_lock_actor` (mismo orden de candados que
    `validate_branch_context` y `_select_branch_workspace`), valida versión de autorización
    (`409 authorization_version_conflict`), `admin_capabilities["admin.branch.select"]`, pertenencia
    de `target_branch_id` en `allowed_branch_ids` y `require_permission(..., "pos.branch.select", target)`.
  - Valida idempotencia en `branch_selection_commands` usando un hash con marcador de modo
    `_mode="admin_branch_selection"` para aislar su espacio de claves frente a
    `/auth/branch-selections`: un replay con payload distinto devuelve `409 idempotency_conflict`,
    un replay sobre contexto ya supersedido devuelve `409 idempotent_result_superseded` y un replay
    vigente devuelve el perfil actualizado sin exponer secretos en claro cuando `branch_scope_v2_enabled=False`.
  - Bloquea cambios si el actor tiene turno `OPEN`/`CLOSING` en otra sucursal
    (`409 branch_switch_open_shift`) y, cuando `branch_scope_v2_enabled=True`, aplica también las
    guardas V2 (`operational_intents` y `offline_authorization`) y rotación de secreto.
  - Supersedia el workspace previo, inserta el nuevo `active` en `branch_workspace_sessions`,
    registra auditoría `auth.branch_selected` (`payload.mode="admin"`) y revierte atómicamente ante
    cualquier error.
- **Panel administrativo (`apps/admin-web`):**
  - `AdminLayout.tsx`, `PurchasesList.tsx` y `ExpensesWorkspace.tsx` habilitan el selector de
    **Sucursal activa** cuando `session.scope.can_select_branch || session.admin_capabilities?.['admin.branch.select'] === true`.
  - `adminSession.tsx` (`selectActiveBranch`) enruta a `POST /auth/branch-selections` cuando
    `session.scope.can_select_branch` es verdadero y a `POST /auth/admin-branch-selection` en modo
    administrativo cuando sólo `admin.branch.select` está activo, limpiando cachés y consultas.
  - El botón inferior `Configuración` de `AdminLayout.tsx` abre `openProfileModal()` (`Mi Cuenta`)
    en lugar de navegar a `/branches`.

Preguntas operativas (`ADMIN-BRANCH-SELECT-001`):
1. ¿Qué actores corporativos o multisucursal cambian su sucursal activa desde Administración y qué origen/destino tuvieron? Señal: `audit_events.action == "auth.branch_selected"` con `payload.mode == "admin"`, `source_branch_id`, `target_branch_id`, `authorization_version` y `actor_user_id`.
2. ¿Se están bloqueando intentos de cambio de sucursal por turno abierto, versión obsoleta o falta de permisos sin exponer secretos? Señal: respuestas `409 branch_switch_open_shift` / `409 authorization_version_conflict` / `403 permission_denied` más `audit_events.action == "authorization.denied"`.
3. ¿Los reintentos concurrentes o repetidos preservan un único contexto activo por actor? Señal: fila única activa en `branch_workspace_sessions` por `(organization_id, actor_user_id)` y códigos `409 idempotency_conflict` / `409 idempotent_result_superseded`.

## 66. DRIVER-CASH-001 — liquidación exacta de efectivo por repartidor

Este diseño implementa `PRD-FR-059` y la primera versión exacta de `PRD-FR-129`.

### 66.1 Alcance y autoridad

`GET /api/v1/orders/accounts` acepta `driver_id` únicamente junto con
`service_type=delivery`. Autoriza `orders.read` sobre la sucursal, une la asignación inmutable y
proyecta `driver_id`, `driver_name`, `payment_method_intent` y `settlement_eligible`. El cursor liga
también al repartidor. Los intents web sin pedido aceptado nunca se atribuyen a un repartidor.

`GET /api/v1/driver-cash-settlements/drivers?branch_id=...` usa el mismo alcance y devuelve un DTO
acotado con ID, nombre, estado, cantidad e importe de cobros elegibles. Incluye repartidores activos
y, para no perder deuda histórica, inactivos o trasladados con efectivo todavía pendiente en la
sucursal de la asignación. Un traslado no mueve la deuda a la sucursal vigente. No expone teléfono,
domicilio del cliente, licencia ni otra PII.

`POST /api/v1/driver-cash-settlements` exige actor autenticado, `payments.confirm`, contexto vigente
de la sucursal cuando workspace V2 está activo e `Idempotency-Key`. El cuerpo contiene sólo
`branch_id`, `driver_id`, `register_id` y entre 1 y 100 `order_ids` UUID únicos. No acepta importe,
método, turno, estado de pago ni nombre. La caja seleccionada no es autoridad: Python deriva el único
turno `OPEN` bajo el guard compartido con pagos y cierre.

### 66.2 Modelo append-only y cálculo

La migración `0096_driver_cash_settlements` añade:

- `driver_cash_settlements`: organización, sucursal, repartidor y nombre snapshot, turno de cobro,
  caja snapshot, actor, cantidad, total exacto, moneda y fecha;
- `driver_cash_settlement_items`: un renglón único por pedido y pago, con folio e importe snapshot;
- `driver_cash_settlement_commands`: identidad org/actor/key, huella canónica y respuesta persistida.

El downgrade toma un lock PostgreSQL `ACCESS EXCLUSIVE` sobre las tres tablas antes de comprobar
que estén vacías; así ninguna inserción concurrente puede aparecer entre la guarda y el `DROP`.

La liquidación bloquea guard de caja y pedidos en orden estable; revalida que todos sean `delivery`,
pertenezcan a la sucursal y asignación indicada, tengan intención `cash`, importe positivo, no estén
`CANCELLED|CLOSED` y carezcan de pago `CONFIRMED`. El total se suma en enteros desde las órdenes. En
una sola transacción crea un pago cash y snapshot de venta por pedido, eventos, cabecera, renglones,
comando y auditoría agregada. No cambia cocina/entrega ni crea trabajos de impresión: el efectivo
recibido al regreso del repartidor no debe reenviar comandas ni tickets. Los pagos ya forman parte
del efectivo esperado; crear además un `cash_movement` duplicaría el ingreso y está prohibido.

No se admite diferencia en esta versión. Si cualquier fila cambió, el turno dejó de estar abierto o
falla una escritura, se revierte todo. La restricción única de pago confirmado y la asociación única
de renglón impiden doble contabilización. La misma clave y huella devuelve el snapshot confirmado;
la misma clave con otro actor, sucursal, caja, repartidor u órdenes falla cerrado. Una corrección
posterior conserva los pagos y usa el flujo compensatorio existente; nunca borra la liquidación.

El POS muestra Repartidor sólo con `A domicilio`. Tras elegirlo, las casillas sólo habilitan filas
elegibles; la cabecera selecciona todos los elegibles cargados y el resumen muestra cantidad y suma.
La confirmación conserva la misma clave mientras el conjunto no cambie. El flujo agrupado central se
oculta bajo gateway local hasta que exista un comando offline equivalente; no hay fallback cloud.

### 66.3 Operación y revisión R3

Preguntas operativas y señales asociadas:

1. ¿Cuántas operaciones que alcanzan el dominio terminan, son replay o son rechazadas? Log
   estructurado `driver_cash_settlement_total` envuelve autorización, validación de dominio,
   idempotencia y persistencia, con `result`, `reason_code`, sucursal, cantidad y total, sin PII.
   Los cuerpos que no cumplen el esquema cerrado se rechazan antes con una respuesta HTTP `422`,
   sin contarse como intención monetaria válida.
2. ¿Qué sucursal/caja/turno recibió el lote? Auditoría `driver.cash_settlement.confirmed` y cabecera
   persistida con IDs internos y snapshots operativos.
3. ¿Hubo conflicto por pedido ya pagado, turno cerrado o alcance incorrecto? Código estable y cero
   renglones/pagos del comando fallido, verificado mediante prueba de rollback.
4. ¿Un reintento duplicó efectivo? Comando por clave/huella, índices únicos de pago/renglón y prueba
   de replay/concurrencia; no se etiqueta por repartidor en métricas.

Afirmación: una liquidación es todo-o-nada. Evidencia: una transacción, locks estables y prueba con
fallo inyectado. Intento de refutación: fallo después del primer pago y pago competidor. Resultado
esperado: rollback completo o un único ganador. Riesgo residual: la concurrencia real PostgreSQL se
mantiene como gate separado cuando no exista URL de prueba.

Afirmación: no se duplica el efectivo esperado. Evidencia: cada pedido conserva un único pago
`CONFIRMED`; la liquidación no crea movimientos manuales. Intento de refutación: replay equivalente y
misma clave con cuerpo diferente. Resultado esperado: misma respuesta o conflicto sin nuevos pagos.
Riesgo residual: correcciones/diferencias distintas de cero quedan fuera de esta primera versión.

## 67. Seguimiento público del menú móvil

`GET /api/v1/public/order-intents/{public_reference}?tracking=true` amplía la lectura original;
sin el parámetro conserva sus cuatro campos actuales. Sólo resuelve referencias `PI-` con los
32 dígitos hexadecimales de un UUID v4. No admite folio operativo ni UUID interno. La referencia
es una capacidad de lectura: quien la conoce puede consultar únicamente este DTO mínimo.

La proyección conserva status/version de la intención, usa el total operativo vigente después
de la aceptación (antes, el capturado), y agrega branch_id, branch_name,
service_type, created_at, updated_at, operational_status, display_status, folio y terminal.
El pedido se resuelve por accepted_order_id más public_order_intent_id, organization_id y branch_id;
un vínculo incoherente falla como no encontrado. No expone cliente, domicilio, repartidor,
motivo interno, pagos, IDs operativos ni payloads de eventos. No escribe ni expira filas al leer.
Los timestamps UTC proceden de la intención y del máximo evento del pedido. CLOSED sólo se
presenta como entregado/devuelto si existe el evento correspondiente; sin él dice Finalizado.

Las respuestas de esta ruta, incluidos errores, llevan Cache-Control:no-store,
Referrer-Policy:no-referrer y X-Content-Type-Options:nosniff. El GET usa un limiter independiente
de captura, con bucket constante tracking:v1 e identidad derivada del peer ASGI, UA acotado y
referencia (máximo 64 caracteres) para no compartir cuota entre pedidos detrás del mismo proxy,
HMAC antes de Redis. Configuración global/client por minuto: 6000/240; Redis se usa cuando está
configurado con secreto y el modo local usa limiter en memoria por proceso, como captura.
Un limiter ausente o averiado devuelve 503, exceso 429 con Retry-After:60. No se confía en headers
forwarded enviados por el cliente. Estos límites no certifican capacidad medida de producción.

El menú guarda sólo referencias opacas y sucursal en storage versionado. No hay TTL que esconda
un pedido aún activo. Una única fuente de actualización alimenta modal y tarjeta; las consultas
secuenciales usan cinco segundos entre ciclos, timeout y backoff ante fallos/429, se suspenden
con la página oculta y terminan individualmente en estados terminales. Se abortan al desmontar
o cambiar de sucursal; un resultado tardío nunca contamina el nuevo contexto. Storage fallido
conserva seguimiento en memoria y avisa que no sobrevivirá a recarga. El folio es presentación,
nunca credencial. Eliminar una referencia local no escribe en el servidor.

La tarjeta emplea cuatro etapas accesibles. PENDING_REVIEW no completa ninguna; ACCEPTED completa
confirmación; producción marca preparación. READY muestra Listo para recoger para takeout/dine-in
y Listo para salir para delivery; sólo IN_DELIVERY marca En camino. DELIVERED completa entrega.
REJECTED/CANCELLED/EXPIRED/FAILED/RETURNED tienen presentación terminal específica. No se inventa
ETA ni posición GPS. La última sincronización local y el timestamp del servidor son distintos.
No se crea un enlace público por folio ni se modifica la captura legacy sin referencia opaca.

La migración aditiva `0097_public_tracking_event_index` crea el índice de eventos por
`(order_id, created_at, id)` para evitar recorrer el histórico completo en cada consulta. No
modifica filas; el downgrade sólo retira el índice. La construcción requiere una ventana aprobada
según volumen/bloqueo medido y autorización productiva separada. Una devolución posterior a
DELIVERED se vuelve a consultar al recargar: la primera versión detiene ese estado terminal.

## 68. INV-VIEW-001 — lectura administrativa independiente del POS

Estado: implementado y probado localmente; evidencia y límites en el plan INV-VIEW-2026-10-19.
Requisitos PRD-FR-279 y PRD-FR-280; CI y canary productivo pendientes.
No introduce proveedor, dependencia crítica ni fuente de inventario nueva. Reutiliza PostgreSQL,
RBAC, ledger, unidades, almacén canónico y política decimal de SDD-ADR-010.

### 68.1 Tres contextos separados

- `inventoryQueryScope`: estado de consulta Admin discriminado organization o branch con ID.
  Se inicia global sólo con autoridad y permiso organizacional de inventario verificados; el
  perfil local se inicia en su sucursal autorizada. No se infiere autoridad del nombre del rol.
- `configurationScope`: conserva el contrato heredable de §58.1; no se reutiliza para existencias.
- `active_branch` y workspace: conservan §58.2/58.3 para POS, caja y documentos operativos.

Rutas nuevas propuestas `/admin/inventory/stock` (Existencias) y consulta separada en
`/admin/inventory/thresholds`. Integrar en hub/subnavegación y `adminAccess`; Existencias requiere
`inventory.read`, Umbrales conserva su guarda vigente `catalog.manage`, además de lectura
autorizada en API. No ampliar permisos por mostrar el hub o por disponer de `pos.branch.select`.
El encabezado en estas rutas ofrece **Consulta de inventario**, no **Alcance de configuración**;
elimina la etiqueta POS redundante. El dashboard y los demás módulos conservan sus contratos.
La selección no llama comandos de cambio de sucursal ni modifica almacenamiento POS/Admin de
sucursal canónica. Es independiente de ambos flags BRANCH_SCOPE_V2 y debe funcionar con ellos apagados.

Agregar de forma compatible a `/auth/session` una proyección `inventory_query_capabilities` con
`organization_read` y `branches` (IDs/nombres/zonas autorizados para inventory.read), obtenida de
permisos/autoridad persistidos, nunca de los nombres de rol. `allowed_branches` sigue siendo el
contexto operativo existente y no prueba por sí mismo permiso global de inventario. La UI usa
esta proyección para el valor inicial y opciones; la API vuelve a autorizar cada consulta.
Si el backend aún no entrega la proyección, mostrar funcionalidad no disponible y no asumir
alcance global ni degradar silenciosamente a Centro. Desplegar primero compatibilidad API.
La proyección incluye nombre del almacén para identificar el destino de edición sin mostrar IDs
técnicos. La guarda de Existencias acepta la capacidad de consulta proyectada de otra sucursal
autorizada aunque `inventory.read` no sea efectiva en la sucursal POS activa; la API revalida.

### 68.2 Contrato aditivo y autorización

Diseñar `GET /api/v1/inventory/overview` sin modificar respuestas legacy de `/inventory/stock`,
`/inventory/kardex` ni `/admin-catalog/stock-thresholds`.

| Parámetro | Regla propuesta |
| --- | --- |
| `scope` | Obligatorio: organization o branch. Nunca fallback a primera sucursal. |
| `branch_id` | UUID obligatorio para branch; prohibido para organization. |
| `q` | Opcional, búsqueda por nombre/SKU; máximo 120 caracteres, consulta parametrizada. |
| `availability` | all (predeterminado), positive, zero o negative sobre disponible. |
| `unit_id` | UUID opcional de unidad base; no hace conversiones. |
| `limit`, `offset` | Enteros; limit 1..100, predeterminado 50; offset >= 0. |

Resolver actor y organización desde autenticación. Para organization exigir la autoridad y el
permiso organizacionales existentes, y resolver sucursales activas autorizadas en servidor; un
permiso de una sucursal no se convierte en lectura global. Para branch validar sucursal activa,
organización y permiso `inventory.read` del destino en cada petición. UUID inválido o combinación
ambigua -> 422; autoridad insuficiente -> 403 estable sin revelar datos; sesión inválida -> 401.
Un perfil sólo local no consulta otra sucursal mediante URL ni almacenamiento manipulado.

Respuesta: `scope`, `as_of` UTC del servidor, `items`, `total_rows`, `limit`, `offset` y conteos
de filas por disponibilidad para el conjunto filtrado completo, no sólo la página. Una fila es
un par item/sucursal/almacén e incluye IDs, SKU/nombre, tipo vigente, unidad ID/código,
sucursal ID/nombre/zona IANA, almacén ID/nombre, `physical_quantity`, `reserved_quantity`,
`available_quantity` como cadenas decimales y `last_movement_at` nullable. No incluir costos,
identidad de actores de movimientos ni datos de pedidos. Orden estable por nombre, item ID,
sucursal ID y almacén ID; la UI explica que una fila no equivale a un insumo distinto.

Construir pares de artículos activos aplicables por su catálogo global/local y almacén canónico
de cada sucursal activa; LEFT JOIN agregado acotado conserva ceros sin movimientos. Validar
organización, pertenencia branch/warehouse y alcance local del artículo en cada join. Una sucursal
sin almacén canónico válido produce error de configuración y no un cero ni omisión silenciosa.
No reutilizar directamente la consulta legacy global: sus joins no generan todos los pares cero.

### 68.3 Cantidades y consistencia

Reutilizar reglas existentes y probar su equivalencia: física teórica suma movimientos excluyendo
SALE_RESERVATION/RESERVATION_RELEASE; reserva pendiente es el negativo de la suma de esos dos tipos;
disponible suma el ledger completo, igual a física teórica menos reserva pendiente. No cambiar
signos, status, compensaciones ni semántica de movimientos para hacer coincidir pantallas.
No truncar negativos ni redondear antes de filtrar. Una reserva negativa incoherente se identifica
como inconsistencia a investigar, no se corrige ni se oculta mediante clamp.

Umbrales sigue comparando contra física teórica, conforme a su contrato vigente; la etiqueta
explica **Existencia teórica antes de reservas**. Disponible es cantidad comprometible según
movimientos, no promesa de existencia física contada. Mantener valores internos exactos; formatear
visualización a dos decimales sin convertir la cadena en float para cálculos o envíos.

Una lectura global obtiene filas, conteos y cantidades en un mismo snapshot PostgreSQL consistente
(aislamiento REPEATABLE READ desde la primera lectura de autoridad, READ ONLY tras autorizar).
La negativa se audita antes de READ ONLY; un destino inválido se registra con branch_id nulo
para no insertar una FK inexistente ni revelar la sucursal solicitada. Proyección agregada
de lectura sin locks de inventario por artículo; no llamar `_physical_inventory_quantity` en bucle,
pues adquiere advisory locks. No generar movimientos, selección workspace ni escrituras de dominio.
Las negativas de autorización conservan auditoría de seguridad existente. Timestamp de consulta
no representa hora del último movimiento ni snapshot permanente entre páginas; Actualizar inicia
una consulta nueva y se muestra la hora de esa respuesta. No anunciar tiempo real continuo.

### 68.4 UI y edición de umbrales

Usar componentes compartidos Input, Select, Button, Modal, Badge y formato decimal exacto existente.
Existencias ofrece búsqueda, sucursal, filtro de disponibilidad, unidad, paginación y Actualizar.
En global, las columnas identifican sucursal/almacén; no hay total de cantidades heterogéneas,
edición de stock ni acciones masivas. Estado inicial, carga, vacío, error, falta de permisos y
sesión vencida son explícitos. Una respuesta vieja no pisa otra selección: AbortController más
clave de caché por identidad, organización, scope y filtros; revalidar tras cambio de autoridad.
Limpiar/ocultar datos previos durante cambio de identidad; no mostrar datos viejos como actuales.
Admin continúa requiriendo conexión; no almacenar esta vista como inventario operativo offline.

Umbrales global se presenta como consulta/enlace a Existencias; para editar se elige sucursal
concreta y se usa GET/PUT/DELETE vigente con `branch_id` explícito y versión esperada. El modal
congela y muestra destino sucursal/almacén/unidad; no migra de destino si cambia el filtro.
Conflicto 409 exige refrescar y revisar; no reintenta sobrescribiendo. Guardar conserva auditoría
y stock. Captura nueva limita dos decimales con error visible; un umbral legacy más preciso se
conserva si el campo no fue modificado, aunque se presente a dos decimales. API mantiene precisión
y validaciones previas; no reducir su escala ni cambiar clientes existentes.

Fechas: consulta global en UTC explícito; último movimiento/detalle en zona IANA de su sucursal
con etiqueta de zona. Tabla con encabezados semánticos, teclado/foco visible, acciones con nombre,
campos con label/error y modal recuperando foco. QA a 390, 1024 y 1440 px; scroll horizontal
contenido a la tabla y acciones alcanzables, sin truncar sucursal ni unidades esenciales.

### 68.5 Operación y compatibilidad

No se prevé migración ni cambio de persistencia. Medir SQL con datos representativos antes de
decidir índices; cualquier índice necesario activa migración, reversión y autorización separada.
Consultas agregadas acotadas y paginación en servidor, sin N+1 ni descargar toda la cadena para
filtrar en navegador. Cabecera Cache-Control no-store; caché privada de UI separada por actor/alcance.
La latencia/paginación y conteos se validan con EXPLAIN ANALYZE en PostgreSQL aislado.
El fixture de siete sucursales/1000 artículos adicionales exige menos de 30 sentencias y una
lectura menor a 2 s local/5 s CI. Son presupuestos de regresión de ese fixture, no un SLA
productivo; hace falta medir ledger histórico representativo antes del release.

Preguntas operativas: ¿qué alcance y fecha respaldan lo visible? DTO/UI scope y as_of.
¿falla por permisos, configuración o base? códigos estables y métrica de resultado acotado.
¿la consulta global afecta la operación? latencia, tiempo SQL y cantidad de filas/sucursales;
sin SQL crudo, bearer, cuerpos ni cantidades de inventario en logs. Emitir sólo señales que
respondan esas preguntas; umbrales operativos de rendimiento se fijan con baseline previo al release.

El rollout POS es entrega independiente de PRD-FR-267/§58. No activar flags, emitir adopción,
cambiar permisos ni ejecutar migraciones por implementar este módulo. Una reversión de consulta
restaura rutas/UI anteriores sin deshacer historial; conservar posibilidad de recuperar comandos
de umbrales ya confirmados. La reversión de movilidad POS sigue su drenado/recovery_only, nunca
apagar el flag con operaciones pendientes suponiendo que eso revierte datos.


## 69. CRM-MOBILE-001/002 — cuenta móvil y enriquecimiento progresivo

### SDD-ADR-046 Acceso móvil separado con teléfono y contraseña

Riesgo R3: datos personales, autenticación, persistencia y frontera externa. Se agregan
birthday_day/month/year nullable a customers y una identidad móvil única por organización/teléfono.
Día/mes forman un par real validado (29/02 permitido sin año; con año se valida calendario y futuro).
La administración puede dejar cumpleaños vacío; la entrada móvil requiere completarlo.
No se reinterpretan clientes históricos ni se fusionan coincidencias telefónicas múltiples.
La vinculación, materialización móvil y alta CRM se serializan por organización en PostgreSQL.
La identidad se relee bajo bloqueo tras el I/O; cambios de teléfono obsoletos se rechazan.
Los escritores de domicilios CRM y móvil comparten bloqueo de cliente para el predeterminado.

La revisión CRM-MOBILE-002 sustituye el acceso habitual OTP por teléfono/contraseña.
Se reutilizan PBKDF2-SHA256 y sales aleatorias del módulo auth; nunca se almacena la contraseña.
Registro y cambio/creación de contraseña: exactamente 6 caracteres libres, sin truncar ni
recortar espacios; login y confirmación de contraseña actual aceptan 1..128 caracteres para
compatibilidad con cuentas previas.
Las credenciales viven en mobile_customer_credentials, separadas de usuarios empleados.
La cuenta nueva no reutiliza datos CRM por coincidencia telefónica: crea su propio cliente al
completar perfil y marca el teléfono como no verificado. No modifica perfiles ni historial ajenos.
Las identidades OTP existentes no admiten una contraseña nueva sin su sesión autenticada.
La compatibilidad OTP continúa sólo si un operador configura su adaptador; no es necesaria para
el acceso por contraseña. OTP productivo conserva el requisito Redis: sin él, falla cerrado antes
de llamar al proveedor, sin bloquear las rutas de contraseña y su throttle SQL. No se usa un límite
en memoria por proceso para autorizar envíos productivos. OTP no permite acceder ni cambiar el teléfono de cuentas con
contraseña, incluso si el reto se inició antes de establecerla. La recuperación sin sesión no se basa en conocer teléfono,
cumpleaños ni correo no verificado; requiere un proceso asistido externo a este paquete.

RESTAURANTOS_MOBILE_CUSTOMER_ACCESS_ENABLED pasa a true por defecto; false es apagado explícito.
No exige Twilio, Redis ni activar pedidos para consultar/perfilarse. Pedidos conservan su propio gate.
El throttle de credenciales usa incrementos atómicos PostgreSQL/SQLite en mobile_auth_attempts:
300 solicitudes/organización/minuto, 60/peer/10 minutos y 5/teléfono/15 minutos (ventana fija de 900 s); claves HMAC,
ventanas fijas, caducidad y limpieza sin PII. Se confirma antes de comprobar la contraseña para
que errores y reintentos no reviertan intentos. Error de almacenamiento falla cerrado.

Rutas /api/v1/mobile/branches/{public_key}: access/register, access/login, profile/password,
profile/phone, profile (GET/PUT), logout, catalog y order-intents. El public_key activo resuelve
organización; ningún body acepta customer_id, organización, permisos ni precio.
La cookie opaca conserva hash persistido, 30 días, HttpOnly, SameSite=Strict y Secure en producción.
Cambiar contraseña o teléfono exige reautenticación, relee credenciales bajo bloqueo, revoca
sesiones anteriores y entrega una nueva en la misma transacción. Una sesión OTP vigente puede
establecer su primera contraseña. Registro y login se serializan con los cambios de credenciales.
Toda escritura exige X-Mobile-Request: 1; validación y SQL nunca devuelven contraseñas ni payloads.
Los errores de login son iguales para cuenta inexistente, contraseña incorrecta y cuenta inactiva.
Sin sesión y perfil mínimo completo no hay catálogo ni pedido móvil. Fallos de disponibilidad se
muestran antes del formulario; nunca se presentan como acceso exitoso. Los endpoints públicos
existentes conservan su contrato para otros consumidores.

El perfil devuelve sólo campos de autoservicio y domicilios activos propios, nunca notas CRM,
datos fiscales, segmentación o perfiles ajenos. Email se valida sin asumir verificación de correo.
Un domicilio completo usa el esquema mexicano existente; creation_key estable deriva un ID
por cliente y permite reintentar sin duplicar, saved_address_id reconcilia el editor; las modificaciones se serializan con
el cliente, conservan una única dirección predeterminada y no reescriben pedidos anteriores.
Cambiar teléfono requiere contraseña actual; una coincidencia con otra cuenta o cliente se rechaza.
El número nuevo se guarda sin afirmar verificación y no reescribe snapshots de pedidos.

La captura móvil pasa customer_id como argumento interno al servicio de intenciones. La huella
idempotente incluye esa identidad; se persiste el vínculo antes de éxito y se propaga al pedido al
aceptarlo. La huella móvil usa el body original y el ID del cliente, sin contacto mutable; replay recupera
antes de rederivar perfil/domicilio. Los datos de contacto/domicilio se congelan al capturar. No se crea consumo por simples
visitas ni se confunde intención pendiente con venta. El carrito se conserva ante error/expiración.

Migración 0098 aditiva; downgrade bloqueado si hay perfiles/identidades/intenciones vinculadas,
para evitar pérdida de PII/historia. No se migra producción durante desarrollo.

Migración 0099 aditiva: credenciales y contadores; downgrade bloqueado si hay credenciales.
La enmienda de contraseña exacta de 6 caracteres y throttle 5/15 min no requiere nueva migración Alembic.
Las sesiones OTP y los clientes existentes se conservan sin generar contraseñas automáticas.

Operación: ¿se completan registros/logins/cambios bajo la política de 6 caracteres?, ¿el límite de 5 intentos/15 min bloquea ataques o hay error de almacenamiento?, ¿se revocan
sesiones al cambiar credenciales? Auditoría por acción/IDs sin contraseñas, teléfono ni tokens; códigos estables `mobile_password_policy`, `mobile_schema_invalid` y `mobile_rate_limited` sin eco de credenciales.
Auditoría mobile.access_verified, mobile.profile_updated, mobile.phone_changed y mobile.logout
sólo con IDs/campos modificados; errores SQL móviles devuelven 503 sin parámetros ni traceback;
requests móviles se limitan a 64 KiB antes del parseo; logs de proveedor sólo resultado estable, sin teléfono/código/token.
Contadores de límites existentes responden a la segunda pregunta; colisión tiene código estable
mobile_customer_ambiguous, sin publicar candidatos ni datos personales.

### 69.1 CRM-ADMIN-001 — Gestión administrativa de clientes (`PRD-FR-309`)

Riesgo `R3` (credenciales, autorización por rol/sucursal, integridad histórica y privacidad) sin
migración de esquema Alembic. Toda operación se implementa en el módulo de dominio
`apps/api/restaurant_os/customer_admin.py` y se expone vía HTTP autenticado en `api.py`:

- `POST /api/v1/customers/{customer_id}/mobile-password`: cuerpo `{branch_id?, password, confirm_phone_last4}`. Valida contraseña de exactamente `6` caracteres libres (`422 mobile_password_policy` sin eco del valor), cliente `active` (`409 customer_inactive`), teléfono activo y últimos 4 dígitos (`422 confirmation_mismatch`). Adquiere `mobile_customers._organization_lock(session, ORGANIZATION_ID)`. Resuelve la identidad vinculada por `customer_id == customer_id` o, si no existe, busca la identidad sin vínculo por `(ORGANIZATION_ID, phone)` (vinculándola), rechaza `409 mobile_identity_belongs_to_other_customer` si pertenece a otro cliente o crea una nueva identidad vinculada al cliente. Guarda hash PBKDF2-SHA256 (`mobile_passwords.store_password`), limpia la ventana actual del throttle telefónico (`mobile_passwords.clear_phone_throttle`), revoca todas las sesiones móviles de esa identidad y registra auditoría `customer.mobile_password_reset` sin secreto alguno.
- `DELETE /api/v1/customers/{customer_id}`: parámetro opcional `branch_id`. Bajo `_organization_lock`, verifica `0` filas en `orders` (cualquier estado, incluido `CANCELLED`), `public_order_intents` y `delivery_assignments`. Ante historial o `IntegrityError`, revierte y devuelve `409 customer_has_history`. Borra únicamente la identidad móvil vinculada explícitamente (`customer_id == customer_id`) junto con sus sesiones/retos/credenciales, `customer_tax_profiles`, `customer_addresses`, `customer_phones` y `customers`, auditando `customer.deleted` con resumen no sensible.
- `POST /api/v1/customers/{customer_id}/merge`: cuerpo `{branch_id?, source_customer_ids, dry_run?}`. Exige destino `active` (`409 customer_inactive`), al menos un origen distinto (`422 invalid_merge`) y autorización individual sobre destino y cada origen. Con `dry_run=true` calcula conteos exactos sin mutar base de datos ni emitir auditoría de fusión. Con `dry_run=false`, bajo `_organization_lock`, reasigna `customer_id` en historial sin modificar `customer_snapshot`, `delivery_address_snapshot` ni `customer_name_snapshot`; consolida teléfonos deduplicados por `normalized_number` (asignando `is_primary=True` sólo si el destino no tenía principal), domicilios (`is_default=True` sólo si el destino carecía de predeterminado), perfil fiscal (solo si el destino no tiene), campos vacíos (`email`, `notes` y la terna atómica `(birthday_day, birthday_month, birthday_year)` únicamente cuando el destino carece de día y mes) e identidad móvil (transfiere la de origen si el destino no tiene; desactiva y elimina credenciales/sesiones/identidades excedentes de origen si el destino ya tiene). Elimina los registros origen consolidados y audita `customer.merged` con todos los IDs involucrados para trazabilidad y reversibilidad operativa.
- Extensión de `PUT /api/v1/customers/{customer_id}`: adquiere `mobile_customers._organization_lock` antes de leer el cliente (respondiendo `404 customer_not_found` si fue eliminado o fusionado concurrentemente), valida alcance de sucursal de origen (`origin_branch_id` u alcance organizacional cuando es `null`) y exige `customers.manage` en dicho alcance para cambios de `phone` o `status` (`active`/`inactive`). Acepta `phone` opcional; normaliza `captured_number` a `10` dígitos (`ten_digit_phone`, compartido con `create_customer` y `_insert_phone`) y `normalized_number` a `+52XXXXXXXXXX`. Si el cliente tiene identidad móvil vinculada y cambia el número normalizado, rechaza colisión con `409 mobile_phone_in_use`, actualiza `mobile_customer_identities.phone` y revoca sesiones móviles previas.
- Proyección de `GET /api/v1/customers` (`operational=False`): consulta por lote `has_operational_history` (incluyendo `CANCELLED`, intenciones y entregas) y `mobile_access` (`has_identity`, `has_password`, `linked_to_other`, `phone_last4`, sin secretos). La rama `operational=True` (`CustomerOperationalPageV2`, `extra="forbid"`) no se modifica. Búsqueda `q` normaliza consultas numéricas o formateadas (`+52`, espacios, guiones, paréntesis) a dígitos comparables contra `captured_number` y `normalized_number`.
- Autorización y alcance: `_compatible_permission_codes("customers.manage")` resuelve `{"customers.manage", "admin.manage", "catalog.manage"}` (excluye `orders.cancel` para impedir acceso de `Líder`), proyectado en `/auth/session` bajo `admin_capabilities["customers.manage"]`. `require_permission` y `_actor_has_organization_scope` resuelven `organization_all_permissions` sobre `compatible_codes`. Todo cliente con `origin_branch_id != None` exige permiso en esa sucursal; todo cliente global (`origin_branch_id == None`) exige `_actor_has_organization_scope(session, actor_id, "customers.manage")`.

Preguntas operativas (`CRM-ADMIN-001`):
1. ¿Qué actores están ejecutando restablecimientos de contraseña móvil y se revocan correctamente las sesiones anteriores sin exponer secretos? Señal: `audit_events.action == "customer.mobile_password_reset"` (`entity_id=customer_id`, `payload.identity_id`, `payload.sessions_revoked=true`, `actor_user_id`, `branch_id`).
2. ¿Se están bloqueando intentos de eliminación sobre clientes con historial o por actores fuera de su alcance? Señal: códigos estables `409 customer_has_history` / `403 permission_denied` más `audit_events` de denegación (`authorization.denied`) y éxito (`customer.deleted`).
3. ¿Qué pedidos, teléfonos, domicilios e identidades móviles consolidó cada fusión para auditar o compensar manualmente? Señal: `audit_events.action == "customer.merged"` con `payload.moved`, `payload.filled` y `payload.sources` detallando IDs reasignados sin PII sensible ni credenciales.

## 70. DELIVERY-FEE-001 — catálogo y cargo de entrega

Estado: **núcleo POS online implementado y probado localmente; CI/release pendientes**.
Canales/offline permanecen cerrados; preparación fiscal parcial, emisión agregada bloqueada.
Evidencia y límites en `docs/implementation-plans/DELIVERY-FEE-001.md`. PRD-FR-283..288. Decisiones del usuario del
2026-10-21: una sola tarifa por pedido; umbral inclusivo sobre productos tras descuentos, sin
envío ni propina. El cargo inicial de Kiwi es $28.00 MXN con IVA 16% incluido. Precio inicial y
habilitación productiva se configuran sólo con autorización de operación, no al correr migraciones.

### SDD-ADR-047 Catálogo de servicios separado de productos productivos

Se acepta para este diseño un catálogo de tarifas y un agregado monetario de entrega dentro del
pedido. No se reutiliza `order_lines` de alimentos: hoy `_price_order_line` y creación se enlazan
con recetas, reservas y tareas. Tampoco se representa envío gratis como descuento de alimentos.
Una sola selección conserva identidad aun cuando el monto sea cero por umbral. Se descartan una
receta ficticia, precio libre enviado por UI, varias tarifas acumulables, recalcular desde catálogo
actual al cobrar historia y asumir que ingreso de envío equivale a pago del repartidor.
No incorpora dependencias críticas ni proveedor de mapas. Selección automática por distancia
queda para otra decisión; la selección manual de tarifas adicionales forma parte de este paquete.

### 70.1 Persistencia y autoridad

Modelo candidato a materializar mediante migración aditiva PostgreSQL y proyección SQLite:

| Recurso | Campos y restricciones del contrato |
| --- | --- |
| `delivery_tariffs` | `id`, `organization_id`, `code`, `name`, `active`; código único organizacional; archivar, nunca borrar una identidad usada. |
| `delivery_tariff_versions` | Identidad de tarifa, versión, vigencia UTC no solapada, nombre snapshot, `amount_cents >= 0`, moneda MXN, `tax_included=true`, tasa Decimal, referencia fiscal versionada por emisor. Captura monetaria hasta dos decimales; revisiones inmutables. |
| Política efectiva de entrega | Versiones con ámbito corporativo o sucursal explícita, tarifas elegibles, una predeterminada, `free_threshold_cents` nullable y estrictamente positivo si se activa. `NULL` desactiva, no significa cero. Usa resolución y herencia de §58, sin selector de workspace ni elección por primera fila. |
| Selección/cargo de pedido | Máximo una identidad de entrega por pedido, con revisiones enlazadas a `order_version`; `selection_mode`, estado efectivo, tarifa/versión, política efectiva, importe de lista, importe cobrado, base e impuesto exactos, base elegible, umbral, procedencia, actor y fecha. Snapshot suficiente sin consultar tarifas vigentes. |
| Eventos y compensaciones | Historial append-only de selección, retiro, exención, restauración y correcciones; relación al comando y a revisión anterior. Correcciones pagadas usan §38.2.6 / PRD-FR-217, no UPDATE del pago original. |

Alta/edición/publicación: `catalog.manage` corporativo y organización resuelta del actor. El ámbito
de configuración de sucursal se valida mediante §58; no se acepta `organization_id` del body.
Consulta POS sólo devuelve tarifas efectivas de su sucursal autorizada. Borrador usa `orders.create`;
pedido impago usa `orders.amend` sobre el pedido real, versión esperada y estados editables actuales.
Producción iniciada conserva la reapertura/autorización de FR-217 aun para una edición fee-only;
no se usa que el cargo no consume inventario para saltar esa restricción del pedido.
Quitar registra motivo estable `operator_removed` sin exigir texto libre ni aprobación de supervisor;
no concede alterar precio, umbral o claves fiscales. Deshabilitar una tarifa impide seleccionarla
en pedidos nuevos, no elimina ni cambia la seleccionada en pedidos ya confirmados.

Default, pertenencia de tarifas y vigencias se validan en una publicación atómica con versión
esperada y bloqueo de política/ámbito: no publicar default inactivo, ajeno, fuera de lista ni una
política habilitada sin default. Dos publicaciones concurrentes producen un ganador y un conflicto.
Una desactivación que invalide el default efectivo se rechaza, salvo publicar su reemplazo atómico.

### 70.2 Selección y reglas deterministas

Entrada de selección: `AUTO`, `SELECTED(tariff_id)` o `REMOVED`. No se aceptan arrays de tarifas,
cantidades, importes, impuestos ni exenciones afirmadas por el cliente. AUTO resuelve el default;
SELECTED exige tarifa elegible; REMOVED conserva la decisión sin volver a resolver el default.
La preferencia se conserva durante la vida del borrador, incluso al salir de domicilio y volver:
fuera de delivery se cobra cero, al regresar se restaura la elección/retiro previo. Un borrador nuevo
o repetir pedido inicia AUTO con configuración vigente; no hereda retiros/precios del original.

Precedencia de evaluación:

1. Tipo distinto de `delivery`: `NOT_APPLICABLE`, importe cero; rechazar selección explícita de
   tarifa en el comando de otro tipo. El borrador conserva su preferencia delivery separada.
2. Tipo delivery habilitado con política ausente/inválida: error de configuración; no default cero.
3. Selección `REMOVED`: `REMOVED`, importe cero, decisión auditable; prevalece sobre el umbral.
4. Resolver AUTO/SELECTED y versión; calcular la base elegible y comparar `base >= threshold`.
5. Si cumple: `WAIVED_THRESHOLD`, importe cobrado cero; de otro modo `CHARGED`, importe de tarifa.

`eligible_subtotal_cents = products_subtotal_cents - authorized_product_adjustments_cents`.
Incluye modificadores de precio y precios al público de productos/combo; no vuelve a sumar
componentes de un combo. Excluye envío y propina; ajustes inválidos fallan antes del cálculo.
`total_cents = eligible_subtotal_cents + delivery_charged_cents`, conservando los demás componentes
monetarios canónicos existentes, si aplican; nunca reinterpretar un impuesto informativo como cargo.
El umbral aplica a la única tarifa seleccionada; no existe “forzar cobro” que anule gratuidad.
Al bajar del umbral en una edición impaga válida se reactiva la tarifa, excepto REMOVED.
La política congelada al confirmar gobierna ediciones del mismo pedido; sustituir la tarifa
explícitamente cotiza una versión elegible actual y congela la nueva, sin cambiar la política
de gratuidad del pedido. Una tarifa histórica archivada se conserva si no se sustituye.

### 70.3 Cotización, comandos e idempotencia

Extender el servicio de precios Python compartido, con DTO nuevo `order-quote.v2` y proyección
`delivery_charge` que incluya modo, estado, etiqueta, importe de lista/cobrado, base/IVA propios,
tarifa/versión, política/versión, umbral/base elegible y errores estables. Mantener la semántica de
`subtotal_cents` como productos antes del ajuste, con `delivery_charged_cents` explícito.
No afirmar `tax_cents=0` o total fiscal determinado si los alimentos conservan impuestos desconocidos;
el impuesto conocido del envío es separado y no certifica el del resto del pedido.

Contrato a implementar bajo `/api/v1`:

- Administración: `/delivery-tariffs` y revisiones; `/delivery-policies` por destino explícito,
  lectura/publicación con autorización, idempotencia y control de versión. Paginación 1..100;
  no exponer datos de clientes en el catálogo.
- POS: `/delivery-options` de sucursal y extensión de `/orders/quote`, creación y enmienda.
  Incorporar tipo de servicio, selección y revisión de pedido al contrato de cotización. La creación
  y enmienda reciben referencia/hash de cotización y versiones esperadas; nunca el precio como autoridad.
- Detalle/recuperación: incluir selección y snapshot efectivo. Un cliente v1 puede conservar
  consulta de historia, pero no confirmar una venta delivery nueva con la política habilitada si
  no soporta el contrato v2; error `delivery_contract_upgrade_required`, antes del cobro.

La cotización devuelve una referencia verificable ligada a organización, actor/capacidad de canal,
sucursal, tipo, carrito exacto, ajuste autorizado, selección, revisiones y versiones. Debe poder
validarse sin confiar en el payload del navegador. Vigencia exacta y mecanismo de referencia se
fijan en D02 antes del RED; cambios de contexto invalidan la cotización. Cotizar no reserva ni vende.
Una publicación entre quote y creación produce `delivery_quote_stale`, nunca cobro mayor silencioso.
En pedidos existentes se valida snapshot/política congelada, no se invalida sólo por publicar otra
tarifa si la selección no cambió. `expected_version` serializa cambios de productos/envío/pago.

En creación/enmienda se guarda en una transacción selección, cálculo, total, snapshot, auditoría,
evento y outbox aplicable. Clave idempotente incluye selección/retiro y cotización; replay idéntico
recupera resultado histórico tras reautorizar, antes de reconsultar tarifa/configuración actual.
Misma clave con otra intención devuelve conflicto sin escritura. Bloqueo de pedido compartido con
`pay_order` y liquidación de repartidor: pago y retiro concurrentes no pueden confirmar versiones
monetarias diferentes. Respuesta tardía de una cotización no reemplaza el carrito/selección actual.

Errores candidatos: `delivery_policy_missing`, `delivery_default_invalid`, `delivery_tariff_ineligible`,
`delivery_quote_stale`, `delivery_selection_invalid`, `delivery_policy_version_conflict` y
`delivery_contract_upgrade_required`; reutilizar errores de autorización, pedido pagado y versión.
Mapear HTTP/DTO explícitamente en D02 y probarlos. No atrapar indiscriminadamente para devolver cero.

### 70.4 Comanda, ticket, cobro y reportes

Admin: Catálogos > Servicios de domicilio, separado de Productos/Recetas; lista de tarifas,
revisiones, activas y política por destino. Mostrar importe final con IVA incluido, predeterminada
y control “Envío gratis desde” con activación explícita; no guardar un cero ambiguo.
POS/comanda: bloque Envío con selector único, importe y Quitar; Restaurar envío tras retiro.
Mostrar “Gratis por monto”, importe original y umbral cuando corresponda, y “Retirado manualmente”
sin confundirlos. Ocultar cobro fuera de domicilio. Preservar selección al guardar/recuperar y
mostrar conflictos/error antes de confirmar. Controles de importe no editables desde comanda.

Ticket cliente/hoja entrega: concepto separado, cantidad de servicio 1, importe o gratuidad y total;
receta, unidades de alimentos y KDS no incluyen el cargo. Reimpresión usa el snapshot, no el catálogo.
Base exacta del cargo: `Decimal(gross_cents)/100/(1+rate)`; IVA es diferencia exacta. ROUND_HALF_UP
sólo para presentación conforme a ADR-010; $28 -> base $24.14, IVA $3.86. El adaptador fiscal
aplica su contrato de precisión/redondeo por concepto y documento sin alterar el total pactado.

Pago, saldo/recaudación del repartidor y corte incluyen el total canónico con envío una sola vez;
el reembolso/remuneración logística sigue independiente. Extender la imagen de §38.2.6 con
`delivery_charge` antes/después: conservar tarifa/política originales si no se cambia selección,
reevaluar umbral sobre la imagen corregida mediante la política histórica y calcular el delta
financiero con productos y cargo. Una modificación explícita del envío en una reapertura requiere
la misma solicitud/decisión del Dueño, no una escritura ordinaria. La corrección debe enlazar los
ajustes fiscales y de reporte correspondientes, sin mover pago ni corte originales. Una corrección
de alimentos tampoco puede perder o duplicar el fee original al recalcular su total.
Snapshots de asignación conservan el
valor que tenían al asignar; un cambio monetario posterior produce revisión/evento enlazado y la
deuda actual se deriva del pedido impago vigente, sin reescribir el historial del repartidor.
Extender snapshots de venta y conciliación con dimensiones de productos/envío/impuestos conocidos,
sin distribuir el envío entre alimentos. En historial sin captura distinguir `legacy_not_captured`:
no inventar impuesto/fee cero, no cobrar retrospectivamente ni inferir por nombre de los tres
productos eliminados. Excluir de unidades/ranking/consumo/food cost; permitir drill-down de envíos
cobrados, exentos, retirados y compensados por sucursal/turno/canal/repartidor.

CFDI/exportación: formar concepto de servicio desde snapshot cuando importe cobrado sea positivo,
con mapeo SAT/emisor aprobado por PRD-FR-276. Exento/retirado conserva evidencia operativa, sin
introducir concepto gravado ni impuesto sobre ingreso inexistente. El concepto de alimentos nunca
vuelve a incluir el importe del envío. El flujo legacy de recibos que agrupa todo en “Consumo en
restaurante” no es un atajo compatible: debe consumir el desglose canónico. Ausencia de información
fiscal bloquea emisión, no inventa claves; no altera permisos/OPEN-006/007 ni autoriza sandbox real.

### 70.5 Canales y offline

Primera entrega operativa: POS online en sucursal piloto. Crear un contrato común que permita
sumar canales propios después de verificar cada escritor real: intenciones públicas/móviles,
aceptación, Asistto y adaptadores de marketplaces. Un cliente externo sólo puede proponer tarifa
o transportar fee original según su contrato, no precio local ni exención no autorizada.
Conservar `charged_by`, `fulfilled_by`, importe externo/payload original y referencia de origen;
si pertenecen a un tercero, no volver a cobrar fee local. Modalidad ambigua se rechaza o pasa a
revisión explícita, nunca se suma por intuición. No permitir que un pedido evada política local
omitiendo el campo mientras otro canal de la sucursal ya la usa: bloquear el escritor incompatible
o mantenerlo fuera de esa política mediante alcance de canal explícito probado.

Offline es incremento dependiente, no una caché: proyectar catálogo/política versionados en SQLite,
reutilizar grants/fencing de §58/ORD-OFF, registrar selección/snapshot/outbox e identidad del comando.
La autorización firmada debe acotar las versiones/precios/políticas permitidos; la nube valida
esa evidencia histórica, no acepta importes arbitrarios ni los recalcula a precio vigente.
Política ausente, expirada o versión incompatible falla cerrado para esa operación. Antes de
habilitar delivery local, comprobar ida/vuelta PostgreSQL/SQLite, recuperación y gateway real.
Un gateway viejo no puede servir de ruta alternativa para omitir el fee de una sucursal activada.

### 70.6 Migración, reversión y operación

Asignar revisión Alembic libre en D00 sobre el head real; 0099 es sólo el head observado el
2026-10-21. No reservar un número como si no hubiera trabajo concurrente. Esquema aditivo, sin
restaurar productos eliminados ni backfill heurístico de historia. Ensayar upgrade desde head y
downgrade vacío; downgrade con cargos/revisiones/outbox o documentos asociados falla sin pérdida.
Rollback funcional: detener nuevas capturas del canal piloto, drenar pendientes y mantener lectores,
reimpresión, conciliación y recuperación compatibles. No volver a un binario que ignore cargos ya
persistidos ni poner precios en cero para simular reversión.

Preguntas y señales de operación del futuro runtime:

| Pregunta | Señal vinculada, sin PII |
| --- | --- |
| ¿Un delivery cobra la tarifa que corresponde, o una exención/retiro explicable? | Contadores por resultado, estado y canal acotados; auditoría por ID de pedido/política/revisión. |
| ¿Quote, pedido, pago, ticket y fiscal concilian? | Resultado de conciliación y código de diferencia; detalle autorizado por IDs, nunca cuerpos fiscales ni domicilios en logs. |
| ¿Reintentos/configuración obsoleta duplican o bloquean cargos? | Replay/conflicto/versiones incompatibles y cola/outbox del canal; latencia de comandos por resultado. |
| ¿El repartidor debe entregar efectivo o recibir una remuneración distinta? | Saldo de recaudación por asignación histórica y referencia de liquidación; remuneración separada, costo desconocido explícito. |

Afirmaciones, refutaciones y evidencia se registran en el plan DELIVERY-FEE-001. Una auditoría
independiente del diseño no sustituye la auditoría R3 del diff de implementación, las pruebas ni CI.


### 70.7 Contrato técnico ejecutado y límites del incremento online

- `delivery_fee.py` y DTO `order-quote.v2`: selección AUTO/SELECTED/REMOVED, sin precio libre.
  Referencia stateless firmada HMAC-SHA256 con separación de dominio, vigencia 120 segundos;
  vincula actor/sucursal/tipo/líneas/ajuste/cargo/total/pedido. El POS recotiza a los 90 segundos
  y ante `delivery_quote_stale`. No es una autorización fiscal ni un permiso transferible.
- Esquema aditivo Alembic `0100_delivery_fee` sobre `0099_mobile_password_access`: identidades,
  revisiones de tarifa/política/cargo, snapshots de venta e idempotencia de configuración.
  No hay seed de $28 ni habilitación automática. Downgrade con cualquier historia se bloquea.
- Configuración exige `catalog.manage` con ámbito organizacional real. Publicación y comandos
  usan lock transaccional de catálogo; escritores operativos toman primero sucursal, luego
  catálogo. Enmienda toma sucursal antes del pedido para compartir orden con cobro/recaudación.
- Catálogo acotado técnicamente a 100 tarifas; importes/versiones son enteros con máximo
  2,000,000,000; captura manual de precio/umbral admite dos decimales, sin redondeo silencioso.
  Publicación de tarifa sin cambios conserva versión. Una selección histórica mantiene snapshot;
  un pedido legacy sin snapshot no adquiere cargo por activar la sucursal posteriormente.
- Pago congela envío fuera de alimentos. Ajustes autorizados de productos se distribuyen en
  centavos por proporción y mayor residuo, desempate por orden estable de líneas; suma exacta
  preservada, cortesía separada de descuento. El envío nunca participa en ese prorrateo.
- Edición exclusiva de envío conserva IDs productivos y movimientos. Replay monetario devuelve
  la respuesta original capturada aunque luego se restaure el envío. Producción iniciada o pago
  confirmado conserva las restricciones de edición existentes.
- PCO-005B recalcula umbral desde tarifa/política históricas y conserva original; selección
  REMOVED/AUTO puede corregirse con la solicitud/decisión autorizadas. No cambia tarifa histórica
  por otra tarifa. **Carrito ya descontado que cambia productos y corrección pagada con descuento
  se bloquean** con `order_adjustment_reauthorization_required`: falta el contrato de nueva
  autorización/asignación de descuento para esos recorridos, no se pierde descuento en silencio.
- Ticket cliente lleva `delivery_charge` con estado/tarifa/importe/base/IVA; cocina conserva sólo
  alimentos activos. Reimpresión usa payload persistido. Evidencia cubre contrato de impresión,
  no una impresora física. Turno/caja/recaudación consumen el total del pedido una sola vez.
- API `/reports/delivery-fees` y panel en Monitor de ventas: sucursal/periodo UTC, pagos y deltas de
  corrección, paginación, cobrado/base/IVA/estado/canal y legacy sin desglose. Rango máximo 93 días,
  100 filas por página. El panel declara que no hereda filtros de familia/caja/turno del monitor;
  desglose adicional por repartidor/turno sigue pendiente, sin atribuciones históricas inventadas.
- Fiscal: `service_item` prepara concepto exacto con Decimal y mapeo SAT/emisor explícito; la
  preparación durable conserva cargo de pago/corrección. Falta evidencia fiscal canónica de
  alimentos/dispatch seguro en FISCAL-001: ambos métodos legacy de emisión se bloquean antes
  de enviar un agregado con envío. No se afirma CFDI completo ni se contacta PAC.
- Escritores públicos, integraciones y lease offline comparten exclusión con publicación y
  rechazan delivery incompatible antes de crear/cobrar. Activación rechaza lease no liberado.
  Es una guarda del piloto online; C01/O01 siguen pendientes, sin afirmar soporte offline.


Límite de compensaciones encadenadas del incremento online: una segunda corrección pagada de un
pedido con cargo de domicilio se rechaza con `delivery_correction_chain_pending`, conservando
la primera corrección y permitiendo replay de su mismo comando. Requiere contrato de saldo
compensado acumulado antes de habilitar otra corrección, no recalcular contra el pago original.
Regresión persistida: original3300/productos500/envío2800, retiro autorizado devuelve2800;
una nueva solicitud no puede devolver otros2800. RED causal: segunda corrección se aplicaba;
GREEN: una sola corrección. Es guarda técnica de compatibilidad, sin ampliar edición impaga.


Compatibilidad de lectura con esquemas históricos: antes de consultar una tabla de domicilio
inexistente, sólo se admite ausencia total de sus seis tablas en las revisiones Alembic conocidas
0077_pos_branch_selection, 0087_fiscal_commands y 0099_mobile_password_access. Esas lecturas
conservan la semántica legacy sin cargo. Revisión actual/desconocida o presencia parcial cuando
falta la tabla solicitada produce delivery_schema_incomplete; una tabla existente usa su consulta
normal (no es una validación global del esquema). Las escrituras de catálogo siguen requiriendo
la migración0100. No se permite habilitar una política mediante este fallback.

## 71. CORTE-CIEGO-001 — contrato aprobado de corte ciego

Estado: **diseñado, sin implementación ni activación**. Fuente: decisiones CC-D01..12
del [paquete](implementation-plans/CORTE-CIEGO-001.md), PRD-FR-289..300. Conserva §38.2.7,
autoridad scoped de §58, ledger inmutable, snapshots y compensación. Lo siguiente
precisa el contrato objetivo; no declara disponibles endpoints, tablas ni permisos nuevos.
La formalización es R3 por autoridad/dinero/offline, con alcance exclusivamente documental.

### SDD-ADR-048 Aceptada como especificación — separar declaración, conciliación y lectura

Extender UserCashCut en lugar de crear una segunda máquina de corte. Conservar
`DRAFT -> COUNTED -> FINALIZED`; separar estado de declaración, completitud operativa,
conciliación por medio y entrega de custodia. Un corte FINALIZED puede conservar
conciliaciones externas pendientes, pero nunca operaciones locales desconocidas.
La autoridad de finalizar no incluye leer resultados financieros. La corrección es
compensación enlazada exclusiva de Dueño; no hay segundo aprobador obligatorio.

Alternativas descartadas: ocultar importes sólo en UI (fuga en API/replay/exportación);
finalizar localmente y centralmente (doble autoridad); sustituir declaración al corregir
(destruye evidencia); bloquear por cualquier diferencia (confunde cierre con aprobación);
heredar autoridad por jerarquía nominal (evade revisión individual). No agrega dependencias.
Consecuencia: separar contratos de lectura y comandos, migración futura aditiva y
preflight por sucursal; runtime existente no certifica este diseño.

### 71.1 Autoridad financiera y proyecciones — CC-D01 / PRD-FR-289

Resolver en servidor actor activo, organización, sucursal y concesión vigente en cada
lectura, descarga, mutación y replay. Dueño tiene lectura financiera por defecto bajo
autoridad persistida; delegado financiero necesita alcance explícito y revocable de
datos/sucursales. No es un rol nuevo con autoridad de Dueño. Cajero/encargado reciben
proyección operativa antes/después de confirmar/finalizar: identidad del turno, estado,
declaración propia y acuse, nunca esperado, diferencia, componentes agregados, ventas,
ticket promedio, indicador de cuadratura o existencia de alerta financiera.

La proyección financiera incluye snapshot y conciliaciones para lectores autorizados;
no compartir DTO financiero para ocultarlo con CSS. Respuestas idempotentes se proyectan
con autoridad actual, sin devolver un cuerpo financiero almacenado bajo autoridad previa.
Cubrir summary, aliases, listas, detalle, pagos/movimientos, asistentes, exportación,
impresión, eventos, caché del navegador y logs/errores. Logs generales sólo identificadores,
acción/resultado/código y correlación, sin importes, evidencia, motivos libres o PII.

### 71.2 Composición de roles — CC-D02 / PRD-FR-290

Líder equivale a encargado dentro de alcance; Cajero jefe conserva perfil operativo y
Administrador/Supervisor no ganan lectura financiera por nombre. Revisar usuario por
usuario roles acumulados, especialidades, grants generales y compatibilidad legacy,
incluidos `organization_all_permissions` y `inventory.count`. Un grant que permita
evadir corte ciego debe resolverse antes de activar; no basta negar en una pantalla.
Conservar roles y registrar concesión/revocación y alcance. La [matriz CC-P01..18](implementation-plans/CORTE-CIEGO-001.md)
es la distribución funcional aprobada; los códigos y diseño de asignación están fijados
en el [SDD de fase 1](02-SDD-corte-ciego-fase-1.md), sin dar por aplicados grants.

### 71.3 Estados, captura y finalización — CC-D03 / PRD-FR-291

Turno operativo conserva `OPEN -> CLOSING -> OPERATIVELY_CLOSED`. Fuente canónica de
actor responsable, caja, sucursal y periodo `[opened_at, closed_at)` no viene del cliente.
Cajero captura/confirma turno propio cerrado; encargado sustituye al ausente registrando
capturista y motivo sin cambiar responsable. No se concede captura inicial a Dueño por
inferencia. COUNTED es ineditable y puede esperar finalizador. Encargado o Dueño finaliza
centralmente con autoridad vigente, completitud §71.10 y demás guardas; el mismo encargado
puede haber capturado por sustitución. Delegado de lectura y dispositivo no finalizan.

Revalidar bajo transacción versión, estado, alcance y operaciones elegibles; concurrencia
entre cierre y pago/retiro/entrega determina inclusión anterior al cierre o rechazo posterior.
Una asociación por operación no se libera nunca. Atomicidad de corte, detalles, command log,
asociaciones y auditoría; fallo antes del commit no deja éxito ni datos parciales. Mismo
comando reautoriza/reproduce un acuse permitido; payload distinto o versión vieja no reemplaza.
Ausencia de encargado/Dueño deja pendiente, no abre otro turno ni rebaja autoridad.

### 71.4 Declaración y custodia — CC-D04 / PRD-FR-292

MXN; valores monetarios en centavos enteros. Catálogo de denominaciones configurable sólo
por Dueño, piezas enteras no negativas y snapshot de denominación utilizado en cada línea.
Python calcula `counted_cash_cents = sum(denomination_cents * pieces)`; no acepta total
calculado por navegador como autoridad. Incluye fondo que permanece físicamente presente.
Medios habilitados: efectivo, débito, crédito, transferencia y plataformas, con importe,
cantidad de comprobantes/referencias cuando corresponda. Captura decimal manual respeta
PRD-NFR-012/ADR-010; conteos de piezas/comprobantes siguen enteros. Ningún vacío se rellena
con cero o esperado. Total propio y desglose visibles; borrador modificable con trazabilidad,
revisión explícita antes de única confirmación. Histórico de denominaciones no cambia al
editar catálogo. Identidad de conteo y entrega son distintas; entrega posterior añade
receptor y fecha/hora UTC sin alterar declaración ni inferir custodia por confirmar.

### 71.5 Conciliación por medio — CC-D05 / PRD-FR-293

Conservar importe declarado y fuente autoritativa/referencias por medio. Conciliación
con resultado conocido o pendiente motivado es una dimensión separada de FINALIZED.
`expected_cash_cents = opening_fund_cents + confirmed_inflows_cents - confirmed_outflows_cents`;
cada efecto se contabiliza una vez, sin sumar venta, pago y movimiento de una misma recepción.
`difference_cents[medio] = declared_cents[medio] - expected_cents[medio]` sólo si existe
fuente suficiente; desconocido no es cero. Snapshot de cálculo y componentes conservados.

| Medio/hecho | Fuente y tratamiento |
|---|---|
| Débito/crédito | Comparar con pagos confirmados por tipo; liquidación bancaria posterior separada del cajón. |
| Transferencia | Sólo confirmada/referenciada; comprobante no verificado no confirma cobro. |
| Plataforma | Cobrador real separado del canal; liquidación, comisiones y ajustes externos aparte. |
| Mixto | $500 con $200 efectivo/$300 tarjeta afecta efectivo por $200, sin duplicación. |
| Repartidor | Custodia pendiente no es efectivo recibido; recepción vinculada una vez al turno receptor, no reabre anterior ni duplica venta/pago. |
| Devolución | Sólo devolución/compensación confirmada afecta su medio; cancelación no es evidencia de devolución. |
| Propina | Separada de venta, entrada/entrega trazable si pasa por caja; no habilitar manejo integrado sin ese flujo. |

Finalización puede conservar pendientes externos explícitos; su resolución se enlaza
posteriormente sin sobrescribir declaración/snapshot originales. Acuse operativo no
filtra resultado ni alerta; detalle financiero exige §71.1. No cerrar definitivamente
con operaciones offline desconocidas aunque exista una excepción bancaria documentada.

### 71.6 Diferencias y evento para fase 3 — CC-D06 / PRD-FR-294

Tolerancia inicial cero, diferencia exacta por medio sin netear sobrantes/faltantes.
Una diferencia confirmada de ±1 centavo genera evento durable para aviso a Dueño; cero
no genera aviso y fuente incompleta queda pendiente sin inventar diferencia. Finalizar
no aprueba el faltante y la diferencia sola no bloquea. Guardar identidad del resultado,
actor, sucursal, corte y referencias de antes/después protegidas para consumo de fase 3.
La entrega de alertas no forma parte de fases 0..2: destinatarios concretos/canal quedan
sin configurar. Delegado sólo destinatario con alcance y designación. Fallo de canal
conserva pendiente/reintento sin bloquear cierre; reintento no representa nueva diferencia.
Cambiar umbral/resumen futuro requiere decisión y no modifica diferencias históricas.

### 71.7 Corrección compensatoria — CC-D07 / PRD-FR-295

Operador reporta error con motivo/evidencia bajo alcance, sin ver esperado ni crear
solicitud formal. Dueño solicita, aprueba/rechaza y aplica, pudiendo ser el mismo actor.
Conservar flujo `REQUESTED -> APPROVED|REJECTED` y `APPROVED -> COMPENSATED` de §38.2.7.
En COUNTED primero finalizar original con todas las guardas y luego compensar. Ajuste
enlazado guarda propuesta, motivo/evidencia protegidos, autor, original y delta por medio;
no edita captura ni libera asociaciones. Reautorizar replay y aplicar exactamente la
imagen aprobada. No crea dinero ni corrige ledger: errores de pago/retiro/venta van a
su flujo canónico. Lectura delegada no habilita solicitar, decidir ni compensar.

### 71.8 Autorizaciones de pedidos — CC-D08 / PRD-FR-296

Borrador propio permite edición/descarte bajo precios y reglas Python. Tras ACCEPTED,
cambio/cancelación incluso impago requiere encargado/Dueño con motivo; descuento/cortesía
también en borrador. Autorizar contenido exacto ligado a pedido, versión, acción y alcance,
con identidad propia y auditoría solicitante/autorizador/antes/después. Si cambia pedido
o contenido autorizado, obtener nueva autorización. Sin autorizador no aplicar. Nunca
compartir credenciales o dejar al cajero una sesión permanente de supervisor.

Esta autorización es necesaria, no suficiente: mantiene guardas productivas y del flujo
de correcciones pagadas, incluidos requisitos adicionales canónicos de Dueño cuando
apliquen. Estado incompatible bloquea; producción terminada exige merma/recuperación
autorizada, no restock automático. Pagos no se editan, se corrigen/compensan canónicamente.
No cambia autoridad de retiros ni habilita nuevos comandos offline de pedidos. Replay
idéntico no duplica descuento, cancelación, stock ni devolución.

### 71.9 Recepción e inventario — CC-D09 / PRD-FR-297

Proyección de recepción muestra cantidades/presentaciones contra compra autorizada,
parciales y diferencias con motivo; no costos/precios por defecto. Lectura de precio
necesita concesión explícita/limitada, independiente de administrar catálogo. No otorgar
`catalog.manage` para resolver acceso a recepción ni facultades de modificar conversiones.
Mantener captura/revisión/aprobación de inventario separadas: captura ciega no revela
teórico, costo o diferencias; enviar no mueve inventario. Dueño o responsable administrativo
autorizado revisa/aprueba; no obliga a dos personas ni dos aprobadores. Ser encargado o
delegado financiero no basta. Mantener movimientos trazables, cálculo canónico del ajuste
y protección de movimientos concurrentes; no sustituye el modelo existente de conteos.

### 71.10 Durabilidad y autoridad offline — CC-D10 / PRD-FR-298

SQLite de gateway almacena cierre, borrador/confirmación y comando de sincronización
durablemente con identidad y concesión válida; navegador no es fuente única. Reutilizar
outbox/inbox y leases de §58, sin nueva fuente central de verdad ni renovación local.
La confirmación local no es FINALIZED central: acuse provisional explícito sin esperado/
diferencia. Misma identidad de declaración/comando durante reinicios y reenvíos; no
recapturar al perder acuse ni desechar evidencia ante conflicto.

Completitud central requiere evidencia del cierre y recepción de operaciones de todas
las fuentes autorizadas del turno, sin huecos/conflictos pendientes. Cola vacía local
no es prueba suficiente. El diseño técnico deberá fijar inventario de fuentes, frontera
de cierre y evidencia de completitud del protocolo antes de habilitar el recorrido;
no asumir que protocolos cash/pedidos existentes ya la acreditan. Finalización únicamente
central por encargado/Dueño con autoridad vigente. Pendientes bancarios conocidos son
distintos de operaciones locales desconocidas y no sustituyen evidencia de completitud.

Lease vencida bloquea nuevos comandos sensibles; revocación no puede garantizarse
instantáneamente sin conexión. Al volver, revalidar autoridad/versión: conflicto conserva
declaración/evidencia pendiente, no aplicación automática ni compensación inventada.
Caída prolongada o gateway caído conserva lo recuperable y contingencia pendiente; no
amplía permisos ni acredita corte confirmado. Recuperación, expiración, revocación,
replay y carrera central/local se prueban antes de incluir este recorrido en piloto.

### 71.11 Transición e historia — CC-D11 / PRD-FR-299

Migración futura aditiva conserva original, asociaciones y snapshots; no asignar número
de migración ni ejecutar backfill en esta formalización. Legacy sin desglose queda marcado
como tal, sin inventar denominaciones, comprobantes, cajero o periodo. Las lecturas de
historia se autorizan con política actual sin alterar el hecho histórico.

Piloto por sucursal y versión entre turnos: revisar usuarios/grants, concluir y sincronizar
turnos previos, finalizar conteos confirmados mediante flujo compatible, resolver/agotar
concesiones offline anteriores y bloquear clientes incompatibles. Un pendiente incompatible
pospone activación, no fuerza cierre ni cambia declaración. Revalidar sesiones y descargas;
una respuesta tardía/caché antigua no restaura información ya restringida. Reversión conserva
historia y protección, nunca downgrade destructivo ni API que reexponga importes. Fallo
detiene ampliación. Sucursal/fecha/activación productiva requieren autorización posterior.

### 71.12 Reportes y consulta acotada — CC-D12 / PRD-FR-300

Encargado: número de tickets y top 10 de su sucursal por día/semana/mes. Ranking restringido
sólo nombre/posición, sin cantidades, precios, ingreso, costo o margen en DTO ni descarga.
Cajero no recibe este reporte. Conservar definición canónica de tickets, sin contar
reimpresiones como ventas nuevas; periodos presentados en zona de sucursal y límites UTC.
El [SDD de fase 1](02-SDD-corte-ciego-fase-1.md) §6 fija día local, semana ISO y mes
civil, preservando la fuente canónica de venta/ticket y sin usar últimos 30 días como mes.

Cajero consulta pedidos atendidos y encargado los necesarios en su sucursal para seguimiento/
autorizaciones, con importe individual. No habilitar listado/exportación monetaria masiva ni
reconstrucción directa por agregados prohibidos. El diseño de búsquedas/paginación deberá
probar esa restricción, no asumir que paginar un historial financiero completo la satisface.
Dueño/delegado ven agregados bajo §71.1; agentes/asistentes y descargas comparten protección.
El objetivo no es impedir que un humano estime ventas recordando importes individuales.

### 71.13 Verificación y límites de formalización

[BDD](03-BDD-corte-ciego.md) y [TDD](04-TDD-corte-ciego.md) definen los nuevos recorridos,
incluyendo fallos y carreras. Son especificación sin evidencia runtime, migración, CI o
piloto del nuevo contrato. La evidencia de PCO-006 permanece baseline, no se traslada a
CORTE-CIEGO-001. F1-02 concreta permisos, rutas, proyecciones, registro de delegación
y compatibilidad; límites de captura, persistencia del conteo, protocolo integral de
completitud y parámetros productivos se concretarán antes del incremento que los use.
Ningún pendiente técnico autoriza ampliar facultades, omitir guardas o declarar soporte.

Señales futuras, redactadas y dentro del mismo contrato: (1) ¿quién intentó leer resultado
financiero? actor/alcance/versión/resultado; (2) ¿una declaración tuvo más de un efecto?
correlación de comando/replay/conflicto; (3) ¿qué impide completitud? fuente/estado/código,
sin importes; (4) ¿la corrección preservó original? referencias original/compensación y
resultado atómico. Auditoría protegida conserva detalle; logs generales no lo reproducen.

### 71.14 Diseño técnico de permisos y lecturas — F1-01/02

[Inventario de accesos](implementation-plans/CORTE-CIEGO-001-ACCESOS.md) y
[SDD técnico de fase 1](02-SDD-corte-ciego-fase-1.md) completan el diseño de ADR-048:
capacidad de acción distinta de lectura, concesiones explícitas por dataset/sucursal,
DTO v2 con allowlist, replay reautorizado, reporte operativo y cierre de vías indirectas.
Se especifica migración futura aditiva; no hay grants, esquemas ejecutables ni rutas
nuevas instalados. Matriz conserva Disenado; evidencia baseline no prueba esta política.

## 72. MCP-001 — Servidor MCP gobernado para bots externos

### SDD-ADR-049 — MCP como adaptador sobre Agent Tools y servicios compartidos

Se adopta un único endpoint remoto `/mcp`, montado en la aplicación FastAPI mediante el SDK oficial
de Python y deshabilitado por defecto. MCP es una frontera de transporte y descubrimiento, no una
nueva autoridad de dominio. La implementación extrae o reutiliza un `AgentToolsService` tipado; las
rutas REST y cada herramienta MCP invocan el mismo servicio, con el mismo `AgentPrincipal`, esquema,
autorización, paginación, idempotencia, auditoría y resultado. No hay HTTP interno entre ambos
adaptadores ni una segunda implementación de reglas.

Se rechazan:

- acceso MCP directo a PostgreSQL o a repositorios de persistencia;
- una herramienta genérica `call_api`, SQL, URL o nombre de operación libre;
- generación automática de herramientas desde todas las rutas FastAPI/OpenAPI;
- bearer, cookies o sesiones humanas y una credencial maestra compartida por bots;
- comandos directos para aplicar propuestas, confirmar/recibir/pagar/cancelar compras, mover
  inventario, operar caja o administrar usuarios y permisos;
- duplicar lógica de negocio o llamar a Agent Tools por la red dentro del mismo proceso.

La decisión se apoya en MCP `2026-07-28`: núcleo stateless, solicitudes autocontenidas, nombres de
método/herramienta en headers y listas deterministas con cache hints. El servidor conserva una sola
aplicación Streamable HTTP. La compatibilidad con clientes de la era `initialize` se habilita sólo
si un cliente canary real la necesita y siempre bajo la misma autorización. Referencias normativas:
[especificación 2026-07-28](https://blog.modelcontextprotocol.io/posts/2026-07-28/),
[autorización del SDK Python](https://py.sdk.modelcontextprotocol.io/run/authorization/) y
[clientes legacy](https://py.sdk.modelcontextprotocol.io/run/legacy-clients/).

### 72.1 Componentes y flujo de autoridad

```text
Bot/host MCP
  -> servidor de autorización
  -> POST /mcp (Streamable HTTP)
     -> TokenVerifier OAuth
     -> registro allowlist de herramientas
     -> AgentPrincipal vigente
     -> AgentToolsService compartido
        -> servicios/proyecciones canónicos
        -> PostgreSQL + auditoría

REST /api/v1/agent-tools
  -> AgentPrincipal vigente
  -> mismo AgentToolsService
```

El prompt, argumentos y `_meta` nunca establecen organización, perfil, capacidades o sucursales. El
`TokenVerifier` valida firma, `iss`, resource/audience, expiración y scopes; después se vuelven a
consultar integración, identidad, `authorization_version`, capacidades y allowlist de sucursales en
cada `tools/list`, `tools/call` y recuperación. Una revocación impide llamadas nuevas y resultados
idempotentes aun cuando el catálogo haya sido cacheado por el cliente.

El endpoint publica protected-resource metadata conforme al contrato OAuth aplicable. El servidor
MCP es resource server y no emite tokens. La emisión y administración del cliente quedan en una
autoridad separada; issuer, resource/audience y scopes se fijan por configuración. Producción falla
cerrada ante configuración incompleta, autoridad indisponible, Redis ausente o incapacidad de
reautorizar. Nunca se rebaja a una identidad anónima o a un perfil predeterminado.

WorkOS AuthKit/Connect es la primera autoridad OAuth soportada para clientes MCP interactivos, sin
introducir su SDK ni llamadas a su API en el camino de cada request. Kiwi valida localmente el JWT
con el JWKS del dominio AuthKit, exige como `aud` el resource indicator exacto de `/mcp` y conserva
`restaurantos:mcp.read` como scope mínimo. WorkOS debe publicar ese scope como default del ambiente
para clientes CIMD/DCR o asignarlo a un cliente registrado; no se rebaja a `openid`. El canary usa
Authorization Code con PKCE. Los tokens M2M de WorkOS quedan fuera del primer rollout porque su
audience no es configurable por aplicación para representar el resource indicator MCP.
El `iss` canónico es exactamente el publicado por metadata de AuthKit, sin `/` final; la
normalización de URL de configuración no puede cambiar el valor comparado con el claim ni el valor
de `authorization_servers` publicado por protected-resource metadata.

Después de verificar firma y claims, Kiwi resuelve el tuple canónico `(iss, client_id, sub)` contra
un vínculo OAuth administrado y auditado. `sub`, `client_id`, `org_id`, scopes adicionales, prompt y
`_meta` nunca seleccionan por sí mismos organización, perfil, capacidades o sucursales. `org_id` se
trata sólo como contexto externo no autoritativo; la organización y política efectivas provienen de
la identidad interna vinculada. Un tuple no registrado, ambiguo o revocado falla cerrado. El vínculo
no guarda access tokens ni refresh tokens y sus identificadores no se registran en logs operativos.

### 72.2 Registro de herramientas y paridad

Un manifiesto interno versionado es la fuente de correspondencia entre nombre MCP, operación Agent
Tools, perfil, capacidad, scope de sucursal, esquema de entrada/salida, tipo read/write y política de
idempotencia. Contrato OpenAPI, manifiesto, runtime REST y runtime MCP deben coincidir; drift bloquea
el release. `tools/list` devuelve orden determinista y sólo el subconjunto autorizado, con caché
privada ligada a identidad y `authorization_version`; no usa caché compartida entre identidades.

Fase A expone estas dieciséis lecturas: `context`, `catalog_items`, `sales_summary`,
`expenses_summary`, `payments_by_method`, `cash_cuts`, `cash_daily_reconciliation`,
`inventory_items`, `inventory_stock`, `inventory_movements`, `recipes`, `suppliers`,
`purchase_presentations`, `purchase_history`, `purchase_needs` y `operation_status`. Cada resultado
estructurado conserva los schemas y códigos estables de Agent Tools. Una lectura MCP y su REST
equivalente, ejecutadas con el mismo principal y argumentos, producen la misma proyección canónica.

Fase C puede agregar cuatro herramientas de escritura: `propose_catalog`,
`propose_inventory_item`, `propose_recipe` y `create_purchase_draft`. Exigen una clave estable de
idempotencia suministrada por el cliente y conservada en retries; el adaptador no genera una nueva
después de timeout. Devuelven propuesta `READY_FOR_REVIEW`, compra `DRAFT` u operación recuperable,
nunca un efecto aplicado. `operation_status` sigue disponible durante drenado para intenciones
preexistentes y reautoriza antes de entregar el resultado.

### 72.3 Identidades independientes y migración

La fase A agrega `external_agent_oauth_bindings` como unión neutral al proveedor entre una identidad
existente y un tuple verificado `(issuer, subject, oauth_client_id)`. Cada identidad admite un vínculo
activo y el tuple completo es único. Crear, reemplazar o revocar el vínculo exige administrador
humano, `expected_authorization_version`, auditoría sin `subject` en payload y deshabilita la identidad;
la reactivación explícita conserva capacidades y sucursales. Una identidad puede habilitarse cuando
tiene una credencial Agent Tools vigente o un vínculo OAuth. La migración es aditiva y su downgrade
se bloquea si existe cualquier vínculo para no borrar autoridad o trazabilidad. Los valores
persistidos usan la forma ASCII canónica; `subject` y `oauth_client_id` se limitan a 255 caracteres
para mantener acotado y portable el índice único compuesto.

El modelo vigente de una identidad por `(integration_id, profile)` no satisface aislamiento de
varios bots del mismo perfil. Antes del canary multibot se agrega una revisión forward-only que
permite varias identidades por perfil y asigna a cada una un `client_key`/nombre estable, credenciales,
estado, versión, capacidades, sucursales y auditoría propios. La unicidad se mueve a
`(integration_id, client_key)`; perfil deja de ser identificador. El backfill crea una identidad
legacy por fila sin ampliar capacidades ni activar integraciones. Referencias de comandos,
credenciales y auditoría permanecen intactas.

La migración tiene preflight de duplicados, claves y referencias; ida/vuelta se prueba en SQLite y
PostgreSQL aislados. El downgrade estructural sólo se permite si no existen varias identidades del
mismo perfil ni historia MCP incompatible. Con historia, rollback es operativo hacia adelante:
revocar emisión, drenar recuperación, deshabilitar `/mcp` y preservar identidades, comandos y
auditoría.

### 72.4 Límites, observabilidad y rollout

El transporte limita bytes de body, profundidad/esquema, tiempo, concurrencia y tasa global/por
identidad con dimensiones seudonimizadas y acotadas. Verifica concordancia entre headers MCP, método
JSON-RPC y herramienta. Errores y logs omiten bearer, secretos, argumentos completos, texto libre,
PII, importes detallados e idempotency keys. Las métricas usan operación allowlist, resultado y código
estable; no usan IDs de bot, usuario o sucursal como labels sin límite.

Preguntas operativas:

1. ¿Qué cliente, perfil, herramienta y alcance intentaron operar, y cuál fue el resultado estable?
2. ¿Aumentan denegaciones, latencia o fallos de issuer, Redis o dependencia por herramienta?
3. ¿Cuántos replays, conflictos y operaciones inciertas existen sin duplicar efectos?
4. ¿Una revocación o drenado sigue permitiendo una herramienta o resultado que ya no corresponde?

El rollout es: (A) endpoint default-off, OAuth y dieciséis lecturas con un cliente Administrador y
una sucursal canary; (B) modelo multibot y administración independiente; (C) cuatro escrituras
mediadas. Cada fase exige contrato, pruebas focales, PostgreSQL cuando haya persistencia/concurrencia,
cliente MCP real, auditoría Sol independiente y CI aplicable. Despliegue, migración, secretos,
configuración de issuer/Redis y canary productivo conservan autorización separada.

## 73. MIXED-PAY-001 — Pagos mixtos atómicos con N métodos y regla SAT

Implementa `PRD-FR-305..308` bajo `SDD-ADR-050`. El riesgo es **R3** por afectar dinero,
pagos, turnos de caja, corte ciego, snapshots de venta, correcciones post-pago, regla SAT
CFDI 4.0 de `FormaPago`, sincronización offline SQLite/PostgreSQL, concurrencia y migración `0110`.

### 73.1 Modelo de datos y migración `0110_mixed_payments_atomic`

`payments` incorpora de forma aditiva `settlement_group_id` (`String(36)`, nullable para
compatibilidad de fixtures heredados con `leg_index = 0`) y `leg_index` (`Integer`,
`nullable=False`, `server_default="0"`), con constraints `ck_payments_leg_index_nonnegative`
(`leg_index >= 0`) y `ck_payments_mixed_leg_group` (`leg_index = 0 OR settlement_group_id IS NOT NULL`).
El índice único `uq_payments_confirmed_order` se reemplaza por:
- `uq_payments_confirmed_order_primary`: único sobre `(order_id)` donde `status = 'CONFIRMED' AND leg_index = 0`.
- `uq_payments_confirmed_order_leg`: único sobre `(order_id, leg_index)` donde `status = 'CONFIRMED'`.
- `ix_payments_settlement_group`: índice sobre `(settlement_group_id)`.

La migración `0110_mixed_payments_atomic` realiza preflight en línea para verificar que no
existan múltiples filas `CONFIRMED` previas para un mismo `order_id`, elimina
`uq_payments_confirmed_order` antes de `batch_alter_table("payments")` para compatibilidad
SQLite/PostgreSQL, agrega columnas y constraints, ejecuta backfill `settlement_group_id = id`
cuando `settlement_group_id IS NULL` y crea los tres índices. El `downgrade` bloquea con
`RuntimeError` si existe cualquier fila con `leg_index > 0`, `settlement_group_id != id` o
múltiples pagos confirmados por pedido.

### 73.2 Contratos HTTP, validación y transporte offline (`ORD-OFF001`)

- **`POST /api/v1/orders/{order_id}/payments`**: acepta el contrato heredado de pago único
  (`{amount_cents, method, register_id, received_cash?}`) o el arreglo atómico
  `{payments: [{method, amount_cents}, ...], register_id, received_cash?}` con `1..10` tramos,
  permitiendo repetir métodos (ej. dos tarjetas distintas). Mezclar campos top-level heredados
  (`method` o `amount_cents`) con `payments` se rechaza con `invalid_payment_split`.
  Cada tramo exige exactamente las llaves `{method, amount_cents}`, método en
  `{cash, card, debit_card, credit_card, transfer}` y `amount_cents` entero no booleano positivo
  `<= MAX_SAFE_CENTS`. La suma exacta de tramos debe igualar `order.total_cents` o falla cerrado
  con `payment_total_mismatch`. Un único `Idempotency-Key` protege el grupo completo; el
  `request_hash` canoniza todos los tramos, `register_id` y `received_cents` cuando aplica. En
  `IntegrityError` concurrente distingue replay idempotente, conflicto de intención
  (`payment_idempotency_conflict`) y carrera con otra clave (`payment_already_confirmed`).
- **`POST /api/v1/orders/{order_id}/payment-preview` y `POST /api/v1/orders/quote`**:
  aceptan `payments[]` opcional para que Python calcule `allocated_cents`, `remaining_cents`,
  `cash_total_cents`, `is_balanced` y `cash_tender` únicamente contra `cash_total_cents`.
  Si `cash_total_cents == 0` y se envía `received_cash`, rechaza con `cash_received_invalid`.
- **`Print` (`TicketPayload` v2 y `print-ticket-payload-v2.schema.json`)**: sólo el trabajo
  `ticket` incluye opcionalmente `payments: [{id, method, amount_cents}]`; el trabajo
  `kitchen` permanece estrictamente libre de importes, `payment_id` y `payments`.
- **Gateway (`edge-gateway`) y `offline_orders.py`**: `/orders/quote`,
  `/orders/{id}/payment-preview` y `ORD-OFF001` `command_type = "pay"` transportan `payments[]`,
  `register_id` y `received_cash` sin campos calculados, y mantienen paridad exacta de `_id()`
  usando `settlement_group_id = primary_payment_id` (sin llamadas extra a `_id()` en pagos simples).

### 73.3 Integridad contable, cortes, correcciones y reportes

- **Snapshots de venta y entrega**: `pay_order` crea exactamente **un** `sales_operation_snapshots`,
  una serie de `sales_operation_line_snapshots` y, cuando aplica entrega, **un**
  `delivery_sale_snapshots`, todos ligados al `primary_payment_id` (`leg_index = 0`) con
  `net_cents = total_amount_cents`. `delivery_fee_report` verifica ausencia de snapshot por
  pedido (`leg_index = 0`) para no reportar falsos faltantes en tramos secundarios.
- **Caja y corte ciego**: `calculate_expected_cash`, `_cash_summary_for_shift` y
  `UserCashCutService.finalize` filtran y suman únicamente las filas `payments` con
  `method == 'cash'`. `blind_cash_phase2` normaliza `debit_card -> debit`,
  `credit_card -> credit`, `transfer/bank_transfer/spei -> transfer` y `platform -> platform`.
  `reconciliation_reports` clasifica cada tramo confirmado por su método y valida integridad
  de sucursal/turno sin duplicar ventas.
- **Agent Tools (`get_agent_payments_by_method`)**: une `sales_operation_snapshots` con todas las
  filas `CONFIRMED` de `payments` por `(organization_id, branch_id, order_id)` verificando
  previamente que la suma de tramos por orden coincida con `snapshot.net_cents` (fallo cerrado
  503 `dependency_unavailable` ante inconsistencia), evitando atribuir el total al tramo primario.
- **Correcciones post-pago (`order_corrections`)**: `apply_order_correction` suma todas las
  filas `CONFIRMED` de `payments` del pedido (`original_paid_cents`) para calcular
  `settlement_delta_cents = corrected_total - original_paid_cents` y enlaza `original_payment_id`
  al tramo primario (`leg_index = 0`). `invoicing.eligibility.payment_snapshot` ya agrega
  todos los pagos confirmados y valida consistencia contra el tramo primario.

### 73.4 Regla SAT CFDI 4.0 de `FormaPago`

El módulo [`invoicing/sat_payment_form.py`](../apps/api/restaurant_os/invoicing/sat_payment_form.py)
implementa el mapeo canónico a claves `c_FormaPago`:
- `cash -> "01"` (Efectivo)
- `transfer`, `bank_transfer`, `spei` -> `"03"` (Transferencia electrónica de fondos)
- `credit_card`, `card_credit` -> `"04"` (Tarjeta de crédito)
- `debit_card`, `card_debit`, `card` -> `"28"` (Tarjeta de débito)
- `marketplace_uber`, `marketplace_rappi`, `marketplace_didi` -> `"31"` (Intermediario pagos)

Cualquier otro método en pagos confirmados o ajustes falla cerrado con
`fiscal_payment_method_unknown`. Para uno o múltiples pedidos seleccionados se agrupan los
importes netos por clave SAT (pagos confirmados más ajustes `CHARGE` menos ajustes `REFUND`
aplicados a la clave del método del ajuste) y se selecciona la clave con mayor importe neto
positivo. Ante empate exacto se aplica la prioridad determinista `03 > 04 > 28 > 31 > 01`.
`create_receipt_for_order` deriva `payment_form` exclusivamente desde pagos confirmados
(nunca desde `payment_method_intent`), `issue_invoice` la aplica cuando `receptor.payment_form`
se omite, viene vacío o vale `"auto"`, y `commands.prepare_issue` la resuelve y sella
en el snapshot cifrado cuando `payment_form == "auto"`.

### 73.5 Observabilidad operativa

Preguntas operativas sobre la señal estructurada `order_payment_confirm_total` (sin PII,
importes ni idempotency keys):
1. ¿Cuál es la tasa de éxito, replay idempotente y rechazo por código estable en cobros simples vs mixtos? (`result`, `is_mixed`, `reason_code`)
2. ¿Aumentan rechazos de validación o conflictos de concurrencia/idempotencia en POS? (`result="rejected"`, `reason_code` allowlist)
3. ¿Qué distribución de tramos (`leg_count`) confirman los cobros mixtos sin escrituras parciales? (`is_mixed`, `leg_count`)
4. ¿Existen fallos al derivar `FormaPago` SAT o conciliar métodos? (`fiscal_payment_method_unknown`, `dependency_unavailable`)

### 73.6 Afirmaciones adversariales R3

| Afirmación (Claim) | Evidencia (Evidence) | Intento de refutación (Disproof attempted) | Resultado (Result) | Riesgo residual (Residual risk) |
|---|---|---|---|---|
| Cobro mixto N métodos es atómico y crea 1 único snapshot de venta/entrega | `test_mixed_payments.py` (7 passed) y `test_mixed_payments_postgres.py` (2 passed, 0 skipped en PG16) | Inyección de fallo `after_payment_leg_insert` y `after_sales_snapshot`; carrera concurrente PG mismo registro, replay paralelo y colisión cruzada `CAJA-01`/`CAJA-02`; `SAVEPOINT` cuando `commit=False` | Verificado localmente | Ninguno tras gates locales; pendiente ejecución en CI remoto |
| Efectivo recibido/cambio y caja consideran sólo la suma de tramos `cash` | `test_mixed_payments.py` (`test_mixed_payment_cash_tender_uses_cash_legs_only`, `test_mixed_payment_cash_cuts_blind_reconciliation_and_agent_tools`) y `tests/frontend/test_pos_mixed_payments.mjs` | Pago no efectivo con `received_cash`, múltiples tramos `cash`, >2 decimales (`cash_received_invalid`), suma de caja esperada, corte ciego y apertura condicional de cajón | Verificado localmente | Ninguno adicional tras gates locales |
| Regla SAT CFDI 4.0 elige mayor importe agrupado y desempate determinista | `test_mixed_payments.py` (`test_sat_forma_pago_rule_single_mixed_tie_break_and_invoicing`) y `test_mixed_payments_postgres.py` | 2 tarjetas de crédito (`200+200`) vs efectivo (`300`), empates exactos (`03 > 04 > 28 > 31 > 01`), ajustes `REFUND` post-pago y sello cifrado `prepare_issue` con `payment_form="auto"` | Verificado localmente | Emisión en vivo Facturapi requiere autorización aparte (`GOV-REL-001`) |
| Migración `0110` preserva historia legacy y bloquea downgrade con historia mixta | `test_mixed_payments.py` y `test_mixed_payments_postgres.py` sobre SQLite y PostgreSQL 16 | Roundtrip `0110 <-> 0109` en BD limpia y bloqueo con `RuntimeError` tras insertar `leg_index > 0` | Verificado localmente | Ejecución productiva requiere autorización separada (`GOV-REL-001`) |

## 74. CASH-HUB-CUT-PRINT-001 — Hub de movimientos, bloqueo de compra sin nota, fondo retenido e impresión de cierre

### 74.1 Esquema y migración `0112_cash_cut_retained_fund`

- La migración `apps/api/alembic/versions/202612101000_0112_cash_cut_retained_fund.py` (revises
  `0111_branch_tz_and_primavera_hours`) agrega mediante `op.batch_alter_table("user_cash_cuts")` la
  columna `retained_fund_cents INTEGER NULL` y el constraint `ck_user_cash_cuts_retained_fund`:
  `retained_fund_cents IS NULL OR (retained_fund_cents >= 0 AND (counted_cash_cents IS NULL OR retained_fund_cents <= counted_cash_cents))`.
- `UserCashCutService.counted_cash` acepta `retained_fund_cents` opcional (entero no booleano) y
  valida el mismo invariante en Python; `_public` proyecta `retained_fund_cents` y
  `withdrawn_cash_cents = counted_cash_cents - retained_fund_cents` cuando ambos están presentes.
- `GET /api/v1/cash/shifts/current` proyecta `suggested_opening_cash_cents` desde el **último** corte
  `FINALIZED` de `(organization_id, branch_id, register_code_snapshot)` cuando no existe turno
  abierto; si ese corte no registró fondo retenido no hay sugerencia (nunca se toma un corte más
  antiguo). El POS no sobrescribe un fondo que el usuario ya editó.

### 74.2 Bloqueo de compra manual en caja

- `_create_cash_movement` verifica `_is_reserved_purchase_cash_concept(code, name, concept_id)` cuando
  `movement_type == "withdrawal"` y rechaza con `BusinessError("cash_purchase_requires_document", ...)`
  sin insertar movimiento. Un concepto es reservado si: (a) es el concepto sembrado por `0054`
  (`018f6f73-2d0a-74f0-8f1c-conc00000001`, código `001`), bloqueado por identidad aunque se
  versione su nombre; (b) su código normalizado es `CASH_PURCHASE`, `SUPPLY_PURCHASE`,
  `COMPRAS_EFECTIVO` o `COMPRA_EFECTIVO`; o (c) su código o nombre, tokenizado sin acentos ni
  signos, contiene un token `COMPRA*`/`PURCHASE` y uno de pago en efectivo (`EFECT*`, `EFVO`,
  `EFE`, `CONTADO`, `CASH`).
- `_cash_concept_values` rechaza con `cash_concept_reserved_purchase` crear o versionar conceptos
  `withdrawal`/`both` con código o nombre reservado; los conceptos de depósito no se afectan.
- Riesgo residual aceptado: un concepto con nombre semánticamente distinto (p. ej. `INSUMOS`) no
  puede detectarse por texto; queda como control de catálogo del Dueño y auditoría de movimientos.

### 74.3 Resumen de impresión de corte (`CORTE-CIEGO-001`)

- `GET /api/v1/cash/user-cuts/{cash_cut_id}/print-summary` exige permiso `cash.user_cut.read` y
  rechaza con `cash_cut_not_finalized` si `cut["status"] != "FINALIZED"`.
- Calcula en Python: `payments_by_method` (`cash`, `debit`, `credit`, `transfer`, `platform`,
  `other`), `cash_movements` (`opening_cash_cents`, `cash_sales_cents`, `deposits_cents`,
  `reversals_cents` —compensaciones y cancelaciones `COMPENSATION`/`PURCHASE_CANCELLATION`/
  `EXPENSE_CANCELLATION`/`cash_reversal`, mostradas aparte para no inflar depósitos—,
  `manual_withdrawals_cents`, `cash_expenses_cents`, `cash_purchases_cents`),
  `non_cash_purchases` informativas del periodo (`count`, `total_cents`, `by_method` con
  `transfer`/`card`/`other`; las compras no tienen método "crédito": el crédito con proveedor se
  captura como `other`) y `reconciliation`.
- Fondo, ventas en efectivo y arqueo se toman del snapshot congelado del corte. Si el ledger vivo
  no reproduce `cash_payment_cents`, `deposit_cents`, `withdrawal_cents` y `expected_cash_cents`
  congelados, falla cerrado con `cash_cut_print_inconsistent`. Toma `governance_lock` como
  `detail()` y emite la métrica `cash_cut_print_summary_total` (resultado y código, sin importes).
- En sucursales con política de corte ciego activa el guard legado bloquea los endpoints v1; el
  fondo retenido y la impresión quedan fuera de alcance del modo protegido hasta exponer v2.
- El POS formatea este resumen a 42 columnas ESC/POS (`formatCashCutTicket` / `buildCashCutEscPos`
  en `receiptFormatter.ts`) y lo envía al puente local o iframe térmico (`printCashCutReport`).

### 74.4 Observabilidad operativa (R3)

Preguntas operativas sobre las rutas afectadas:
1. ¿Cuántos intentos de retiro manual en caja son bloqueados por intentar registrar compra sin nota? (`cash_purchase_requires_document`)
2. ¿Cuántos cortes finalizados registran `retained_fund_cents` y emiten `print-summary` sin errores de puente térmico?
3. ¿Se rechaza todo acceso prematuro a `print-summary` antes de `FINALIZED`? (`cash_cut_not_finalized`)
4. ¿Aparecen cortes cuyo ledger ya no reproduce el snapshot? (`cash_cut_print_inconsistent`)

Runbook previo al despliegue: revisar la cola offline del gateway por retiros pendientes con
conceptos reservados; al sincronizar quedarán como conflicto `cash_purchase_requires_document`
(el efectivo ya salió del cajón) y se resuelven capturando la nota de compra correspondiente.

### 74.5 Afirmaciones adversariales R3 (auditoría Sol)

| Afirmación | Evidencia | Intento de refutación | Resultado | Riesgo residual |
|---|---|---|---|---|
| Ninguna compra en efectivo sale de caja sin nota | `test_cash_hub_retained_fund_and_print_report.py` (TC-513: legado, sembrado renombrado, creación y versión) | Sol F1: singular, abreviado, paréntesis, "de contado" y renombrado del concepto `001` | Corregido; reverificado | Nombres semánticamente distintos (control de catálogo) |
| Fondo retenido íntegro (0..contado, atómico, inmutable, idempotente) | TC-514 y prueba temporal Sol | Replay, conflicto, re-conteo, CHECK directo en BD | Se sostiene | Reapertura no reconcilia el fondo (se imprime el conteo original) |
| Reporte sólo en `FINALIZED`, sin fuga del corte ciego y fiel al snapshot | TC-515 | DRAFT/COUNTED, sin permiso, deriva posterior del ledger | Se sostiene; deriva falla cerrado | Modo protegido sin endpoint v2 |
| Migración `0112` reversible | Roundtrip SQLite autor y Sol | Downgrade con valores cargados | Se sostiene en SQLite | PostgreSQL no ejecutado localmente |

## 75. POS-ORDER-CRM-001 — Flujo de toma de pedidos por modalidad, CRM global, direcciones ágiles/temporales y cortesía de cumpleaños

### 75.1 Esquema y migración `0113_pos_order_crm_flow`

- La migración `apps/api/alembic/versions/202612131200_0113_pos_order_crm_flow.py` (`down_revision = "0112_cash_cut_retained_fund"`) agrega:
  - En `customers` (mediante `op.add_column` / `op.drop_column`): `marketing_opt_in BOOLEAN NOT NULL DEFAULT false`, `marketing_opt_in_at TIMESTAMPTZ NULL`, `privacy_notice_accepted_at TIMESTAMPTZ NULL`.
  - En `orders` (mediante `op.batch_alter_table`): `delivery_cash_tender_cents INTEGER NULL` (con `ck_orders_delivery_cash_tender_non_negative`: `IS NULL OR >= 0`) y `estimated_pickup_time VARCHAR(5) NULL` (con `ck_orders_estimated_pickup_time_len`: `IS NULL OR length = 5`).
  - Tabla `organization_birthday_policies`: clave primaria `organization_id` (FK `organizations.id`), `enabled`, `window_mode` (`day` | `week` | `month`), `benefit_type` (`percent` | `fixed` | `courtesy` | `product`), `benefit_value NUMERIC(12,2) >= 0`, `benefit_product_id` (FK nullable `products.id`), `benefit_description`, `requires_supervisor`, `updated_by_user_id`, `updated_at`.
  - Tabla `customer_birthday_redemptions`: `id`, `organization_id`, `branch_id`, `customer_id`, `order_id` (`UNIQUE`, FK `orders.id`), `redemption_year` (`2020..2100`), `status` (`REDEEMED` | `REVERSED`), `discount_cents >= 0`, `policy_snapshot` (JSON), `redeemed_by_user_id`, `redeemed_at`, `reversed_at`, `reversed_by_user_id`, `reversal_reason`.
  - Índice único parcial `uq_birthday_redemption_active_customer_year` sobre `(organization_id, customer_id, redemption_year)` donde `status = 'REDEEMED'` (soportado nativamente en SQLite y PostgreSQL).
- El `downgrade()` es seguro ante historia: si existen filas en `customer_birthday_redemptions`, aborta con `RuntimeError("Cannot downgrade 0113 while birthday redemption history exists")`.

### 75.2 Unicidad de celular, alcance multisucursal y endpoint operativo POS

- **Unicidad de celular (`_assert_unique_active_customer_phones`):** bajo bloqueo transaccional `SELECT ... FOR UPDATE` sobre `organizations`, `create_customer`, `update_customer` y `update_customer_pos_profile` rechazan con `409 customer_phone_already_exists` cualquier `normalized_number` que coincida con un `customer_phones` activo perteneciente a otro cliente `active` en la organización (incluso al reactivar clientes previamente `inactive`).
- **Cumpleaños ligado a celular:** `create_customer`, `update_customer` y `update_customer_pos_profile` rechazan con `422 customer_birthday_requires_phone` si se envían `birthday_day`/`birthday_month` cuando el cliente no posee teléfono activo válido.
- **Compatibilidad `CORTE-CIEGO-001` y búsqueda multisucursal:**
  - `GET /api/v2/customers` (`operational=True`) conserva por defecto el filtro de `origin_branch_id` para preservar el aislamiento de directorio de `CORTE-CIEGO-001`.
  - `GET /api/v1/customers` conserva `financial_read_guard("sales", organization_scope=True)` y agrega el parámetro opcional `shared: bool = False` para lecturas administrativas organizacionales.
  - Nuevo endpoint operativo **`GET /api/v1/pos/customers/lookup`** (`branch_id`, `phone`): exige `orders.create` en `branch_id`, funciona idénticamente con o sin política de corte ciego activa, consulta todos los clientes `active` de la organización sin filtrar `origin_branch_id`, y proyecta únicamente columnas operacionales de contacto, teléfonos, domicilios activos, `legacy_address_reference` y `birthday_status` (sin `order_summary`, `customer_segment` ni importes agregados).
- **Edición operativa en POS (`PUT /api/v1/customers/{customer_id}/pos-profile`):** autorizada con `orders.create` en `branch_id` sobre cualquier cliente `active` de la organización para corregir nombre, correo, cumpleaños y consentimiento de promociones; si modifica el celular y el cliente ya posee `mobile_customer_identities`, exige adicionalmente `customers.manage` en el alcance correspondiente.
- `add_customer_address` permite agregar domicilios desde cualquier sucursal de la organización a un cliente `active`, mientras `customer_admin.py` mantiene el alcance estricto por `origin_branch_id` / organización para `reset_mobile_password`, `delete_customer` y `merge_customers`.

### 75.3 Direcciones ágiles, dirección temporal, pago en domicilio y hora de recolección

- **Captura ágil de domicilio:** `add_customer_address` y `update_customer_address` exigen únicamente `alias`, `street`, `exterior_number` y `neighborhood`. Si faltan `city`, `municipality` o `state`, se prellenan automáticamente desde la sucursal (`branches`); `postal_code`, `cross_streets`, `references`, `delivery_instructions`, `latitude` y `longitude` son opcionales.
- **Dirección temporal (`delivery_address_override`):** en `create_local_order` y `offline_orders` (sólo cuando `order_type == "delivery"` y es mutuamente excluyente con `delivery_address_id` -> `422 delivery_address_conflict`), construye `delivery_address_snapshot` con `"one_off": True` sin insertar filas en `customer_addresses`.
- **Método previsto y cambio en reparto:** `delivery_cash_tender` / `delivery_cash_tender_cents` sólo se acepta cuando `order_type == "delivery"`, `payment_method_intent == "cash"` y `not is_scheduled`; valida decimal máximo 2 decimales (`PRD-NFR-012`) y `>= total_cents` (`422 delivery_cash_tender_invalid`), almacenando `delivery_cash_tender_cents` y proyectando `delivery_change_cents = delivery_cash_tender_cents - total_cents`.
- **Hora aproximada de recolección:** `estimated_pickup_time` acepta exclusivamente `HH:MM` (`00:00..23:59`) cuando `order_type == "takeout"` y `not is_scheduled` (`422 invalid_estimated_pickup_time`).
- **Offline (`edge-gateway`):** `offline_orders.py` permite `delivery_address_override`, `delivery_cash_tender_cents` y `estimated_pickup_time`, y falla cerrado (`409 birthday_courtesy_requires_online`) si llega `apply_birthday_courtesy=True`.
- **Contratos v2 sincronizados:** `CustomerOperationalV2` (`operational-customers-page-v2.schema.json`) añade `marketing_opt_in`, `marketing_opt_in_at` y `privacy_notice_accepted_at`; `OrderDetailV2` (`attended-order-detail-v2.schema.json`) añade `delivery_cash_tender_cents`, `delivery_change_cents`, `estimated_pickup_time`, `birthday_courtesy_applied` y `birthday_discount_cents`.

### 75.4 Motor de cortesía de cumpleaños, aritmética exacta y reversión

- Implementado en `apps/api/restaurant_os/birthday_courtesy.py`:
  - `is_birthday_in_window`: evalúa `today_local` en la zona horaria de la sucursal (`branches.timezone`, respaldo `America/Mazatlan`), mapeando `29/02` al `28/02` en años no bisiestos, y ventana circular de ±3 días para `window_mode == "week"` incluso en cruce diciembre-enero.
  - `calculate_birthday_discount_cents`: usa `Decimal` con máximo 2 decimales en configuración (`percent`: `ROUND_HALF_UP`, `0 < v <= 100`; `fixed`: `v * 100` acotado al subtotal; `courtesy`: 100% del subtotal; `product`: precio unitario vigente de 1 unidad del producto configurado en el carrito o `422 birthday_product_not_in_cart`).
  - No acumulable: usar `apply_birthday_courtesy=True` junto con `adjustment_authorization_id` se rechaza con `409 birthday_courtesy_adjustment_conflict`.
  - Redención atómica: toma `_organization_lock`, revalida elegibilidad y ausencia de `REDEEMED` en `redemption_year`, inserta en `customer_birthday_redemptions` y captura `IntegrityError` -> `409 birthday_courtesy_already_redeemed`.
  - Cancelación e historial: `_cancel_order` llama `reverse_birthday_redemption_for_order` en la misma transacción (`status = 'REVERSED'`). `delete_customer` bloquea borrado si existen redenciones (`409 customer_has_history`) y `merge_customers` consolida redenciones marcando como `REVERSED` duplicados del mismo año antes de reasignar.

### 75.5 Flujo POS, impresión térmica, reporte de cumpleañeros y repetir pedido

- **POS (`PointOfSale.tsx` + módulos):** `OrderModeStartPanel.tsx` presenta `A domicilio`, `Para recoger` y `En tienda` al iniciar cuenta nueva y despliega sólo los campos de la modalidad elegida; `AgileAddressForm.tsx` ofrece etiquetas `Casa`/`Oficina`/`Otro` y toggle *Guardar en perfil* vs *Solo este pedido*; `CustomerInlineEditModal.tsx` permite editar datos del cliente sin limpiar el carrito; `CustomerRecentOrdersModal.tsx` consulta `GET /api/v1/customers/{id}/recent-orders` y clona líneas disponibles recalculando precios en servidor; `cashierCapture.ts` (`showsCheckoutPaymentMethods`) omite la captura de método de pago en `takeout`; `cashierDrafts.ts` persiste el contexto ampliado de borrador de manera retrocompatible.
- **Impresión térmica y Pedidos (`History.tsx`):** `buildReceiptData.ts` y `receiptFormatter.ts` imprimen `CANTIDAD A RECIBIR` / `CAMBIO REPARTIDOR` para reparto en efectivo y `PASA APROX.: HH:MM` cuando existe `estimated_pickup_time`.
- **Admin Web (`CustomersList.tsx`):** incluye pestaña de **Cumpleañeros del mes** (`GET /api/v1/customers/birthdays`, JSON y CSV con escape contra inyección de fórmulas `=,+,-,@`), enlace directo a WhatsApp, configuración de política (`GET/PUT /api/v1/customers/birthday-policy`) y captura de consentimiento `marketing_opt_in`.

### 75.6 Observabilidad operativa (R3)

Preguntas operativas que responden las señales estructuradas (sin PII, teléfonos ni nombres en logs):
1. ¿Cuántos intentos de registro/edición colisionan con un teléfono celular ya asignado? -> Log estructurado `customer_phone_conflict` (`action`, `branch_id`, `outcome=conflict`).
2. ¿Cuántas cortesías de cumpleaños se aplican, rechazan por reuso anual o se revierten por cancelación? -> Auditorías `customer.birthday_courtesy_redeemed`, `customer.birthday_courtesy_reversed` y eventos `birthday_courtesy_outcome` (`status=redeemed|already_redeemed|reversed|offline_blocked`, `year`, `branch_id`).
3. ¿Qué proporción de pedidos usa dirección temporal, cambio en efectivo para repartidor u hora aproximada de recolección? -> Campos persistidos en `orders` (`delivery_cash_tender_cents`, `estimated_pickup_time`, `delivery_address_snapshot.one_off`) y métrica estructurada de creación de orden sin PII.
4. ¿Cuántas repeticiones rápidas desde historial reciente y bloqueos por productos no disponibles ocurren por sucursal? -> Log estructurado en `get_customer_recent_orders` (`branch_id`, `orders_returned`, `unavailable_lines`).

### 75.7 Afirmaciones adversariales R3

| Afirmación (Claim) | Evidencia (Evidence) | Intento de refutación (Disproof attempted) | Resultado (Result) | Riesgo residual (Residual risk) |
|---|---|---|---|---|
| Un celular activo identifica como máximo a un cliente activo por organización | `test_pos_order_crm_flow.py` (TC-517/518), `test_customer_admin.py` y `test_pos_order_crm_flow_postgres.py` (2 hilos + `Barrier(2)` sobre PG 16) | Variantes `+52`/espacios/10 dígitos, reactivación de inactivo con teléfono reasignado, limpieza de teléfono en cuenta móvil (`409 customer_phone_required`) y colisión concurrente PG 16 | Se sostiene (`130 passed` SQLite, `12 passed` PG 16, `1 passed` `test_platform_api`) | CI remoto pendiente tras push; concurrencia multi-nodo adicional depende de `SELECT FOR UPDATE` sobre `organizations` en PG |
| Cortesía de cumpleaños se aplica a lo sumo 1 vez/año y se revierte al cancelar | `test_pos_order_crm_flow.py` (TC-523/526) y `test_pos_order_crm_flow_postgres.py` sobre PG 16 | Doble redención concurrente en PG 16, inserción SQL directa duplicada bloqueada por `uq_birthday_redemption_active_customer_year` (`IntegrityError`), cancelación -> `REVERSED` + re-canje válido, bloqueo offline (`birthday_courtesy_requires_online`) y cambio de tipo `product` limpiando `benefit_product_id` | Se sostiene; errores mapeados 409/422/403 con paridad POS | QA visual interactivo en navegador no ejecutado localmente; revisión R3 ejecutada en modo planeación sobre diff completo tras límite de cuota del subagente Sol |
| Lookup POS multisucursal y edición inline respetan aislamiento financiero `CORTE-CIEGO-001` | `test_pos_order_crm_flow.py` (TC-517/525), `test_corte_ciego_f106.py`, `test_corte_ciego_f106_operational.py` y `test_corte_ciego_f106_postgres.py` | Lectura en sucursal B (`orders.create`) con `CashWorld` ciego activo: `/api/v2/customers?branch_id=B` permanece vacío, `/api/v1/pos/customers/lookup` omite `order_summary`/`customer_segment`/`total_cents` y rechazo `403` sin alcance | Se sostiene | Endpoint REST completo en staging/CI y pruebas visuales en navegador pendientes de CI/despliegue |
| Migración `0113` preserva historia y bloquea downgrade con redenciones | `test_pos_order_crm_flow.py` (TC-526), `test_pos_order_crm_flow_postgres.py` (Alembic 0113 sobre PG 16) y `test_alembic_version_capacity.py` (`11 passed, 1 deselected`) | `upgrade head` -> verificación de tablas/índice parcial en `pg_indexes` -> `downgrade 0112` limpio -> `upgrade head` -> inserción en `customer_birthday_redemptions` y `downgrade 0112` abortado con `RuntimeError` | Se sostiene en SQLite y PG 16 | Migración productiva `0113` no ejecutada aún (`GOV-REL-001`) |

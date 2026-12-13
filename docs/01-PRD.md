# PRD — Product Requirements Document

## 1. Propósito

Construir una plataforma web, offline-first, para controlar la operación comercial, productiva, logística, financiera e inventariable de una cadena mexicana de restaurantes de comida rápida.

El producto deberá sustituir procesos fragmentados y reducir la dependencia de software local monolítico, manteniendo continuidad operativa ante fallas de internet.

## 2. Objetivos de negocio

1. Unificar ventas, cocina, inventario, compras, reparto y exportaciones.
2. Mantener operación local durante hasta dos horas sin internet.
3. Centralizar información de siete sucursales y varias razones sociales.
4. Obtener costo teórico y real con recetas y subrecetas.
5. Integrar canales propios y marketplaces sin recaptura.
6. Mejorar tiempos de preparación y despacho.
7. Reducir errores de caja, mermas y diferencias de inventario.
8. Preparar información consistente para facturación individual y global.
9. Crear una base técnica que permita convertir el producto en SaaS posteriormente.

## 3. Usuarios y roles

### PRD-ROLE-001 Administrador corporativo
Configura organización, razones sociales, sucursales, catálogos, permisos, integraciones y reportes.

### PRD-ROLE-002 Gerente de sucursal
Supervisa operación, caja, inventario, mermas, producción y repartidores en la sucursal activa
autorizada.

En la operación POS este perfil se mostrará como `Supervisor de sucursal`. Su autoridad se
resuelve mediante permisos y alcance de sucursal, no mediante el nombre del rol.

El Supervisor de sucursal opera un centro de administración mediante los permisos
`branch.admin.access`, `branch.staff.read` y `catalog.branch.manage`. Puede seleccionar una sucursal
activa autorizada para trabajar en POS, pero esa selección no amplía sus permisos, no lo convierte en
administrador corporativo y no le permite modificar catálogos centrales, roles, sucursales o unidades
de negocio.

### PRD-ROLE-003 Cajero
Abre turno, captura pedidos, cobra, imprime y ejecuta cortes autorizados.
Para CORTE-CIEGO-001 captura/confirma el conteo propio; no finaliza ni consulta
agregados financieros. Rigen PRD-FR-289..300 al activar la política.

### PRD-ROLE-004 Operador de cocina
Consulta KDS, inicia preparación, marca componentes terminados y reporta incidencias.

### PRD-ROLE-005 Operador de bebidas
Atiende componentes asignados a bebidas.

### PRD-ROLE-006 Operador de empaque
Consolida componentes y libera pedidos a entrega.

### PRD-ROLE-007 Despachador
Asigna repartidores, aprueba rutas sugeridas y registra estados de entrega.

### PRD-ROLE-008 Repartidor
Actor operativo registrado, sin aplicación móvil en la versión 1.

### PRD-ROLE-009 Encargado de inventarios
Registra recepciones, lotes, conteos, traspasos, mermas y producción.

### PRD-ROLE-010 Cuentas por pagar
Gestiona documentos, vencimientos, pagos y saldos de proveedores.

### PRD-ROLE-011 Auditor
Consulta eventos, movimientos, cierres y modificaciones sin capacidad de alteración.

### PRD-ROLE-012 Receptor de traspaso
Confirma cantidades recibidas y registra diferencias en la sucursal destino, sin facultad para
crear ajustes generales de inventario.

### PRD-ROLE-013 Cajero jefe
Opera caja y funciones acumulativas autorizadas en una sola sucursal asignada. En este paquete,
`Cajero jefe` es el perfil canónico correspondiente al “jefe de sucursal” operativo mencionado por
producto; no puede seleccionar otra sucursal por sí mismo.

### PRD-ROLE-014 Administrador operativo
Supervisa operación y reportes en la sucursal activa autorizada. Puede cambiar el contexto de trabajo
del POS sin adquirir autoridad corporativa ni permisos que no estén persistidos en sus perfiles.

### PRD-ROLE-015 Dueño
Posee autoridad organizacional persistida y puede seleccionar cualquier sucursal activa de su
organización. La etiqueta visible no concede autoridad: el backend exige la concesión y los permisos
persistidos correspondientes.

### PRD-ROLE-016 Líder
Acumula capacidades operativas superiores a Cajero jefe dentro de una única sucursal asignada. No
recibe `pos.branch.select` en este paquete; su eventual movilidad o reasignación requiere una decisión
funcional separada.
Es el equivalente funcional del encargado en CORTE-CIEGO-001; esa equivalencia no se
extiende automáticamente a Cajero jefe, Supervisor o Administrador.

## 4. Alcance funcional

### 4.1 Organización y configuración

- `PRD-FR-001`: El sistema debe administrar una organización con varias razones sociales.
- `PRD-FR-002`: Cada sucursal debe pertenecer a una sola razón social.
- `PRD-FR-003`: Cada sucursal debe tener un solo almacén formal.
- `PRD-FR-004`: Debe permitir ubicaciones internas dentro del almacén.
- `PRD-FR-005`: Debe administrar usuarios, roles y permisos por organización y sucursal.
  - El rol operativo de caja se denomina `Cajero`.
  - El acceso a Admin, POS y acciones sensibles debe resolverse por permisos, no por nombre visual del rol.
  - Las acciones de caja, pedidos POS, pagos y dashboard requieren actor autenticado.
  - Un 401 de la sesión vigente en Admin solicita autenticación de nuevo y detiene los reintentos
    de consultas protegidas; un 403 conserva la sesión. Una respuesta de una sesión anterior no
    puede invalidar una autenticación nueva.
  - Un usuario operativo sin `pos.branch.select` sólo puede operar o consultar una única sucursal
    asignada; una asignación ausente o ambigua falla cerrada.
  - Supervisor, Administrador y Dueño reciben `pos.branch.select` mediante sus perfiles canónicos y
    pueden trabajar únicamente en sucursales activas incluidas en el alcance persistido que resuelve
    el backend. El nombre del rol nunca sustituye permiso ni alcance.
  - Un Supervisor accede a un centro de administración operativa con `branch.admin.access`,
    `branch.staff.read` y `catalog.branch.manage` aplicado a la sucursal activa autorizada; no
    equivale a administrador corporativo ni recibe por ello `admin.manage` o `catalog.manage`.
- `PRD-FR-006`: Debe registrar dispositivos, cajas, KDS e impresoras.
- `PRD-FR-007`: Debe conservar auditoría de acciones administrativas y operativas.
- `PRD-FR-008`: Debe soportar configuración heredada desde corporativo con excepciones por sucursal.
  - La herencia central se aplica salvo excepción explícita por sucursal; volver a "heredar"
    elimina la excepción local de forma segura y restablece el valor central.
- `PRD-FR-009`: La estructura organizacional debe modelar Grupo, Razón social, Unidad de negocio,
  Sucursal y Almacén. Una unidad de negocio debe distinguir restaurantes Kiwi de otras unidades;
  cada sucursal debe pertenecer a una unidad de negocio y conservar una sola razón social y un solo
  almacén operativo en esta etapa.
  - El tipo de unidad de negocio (`unit_type`) distingue `restaurant`, `bakery`, `production` y
    `other`, sin duplicar catálogos ni crear registros productivos automáticamente.

### 4.2 Catálogo y menú

- `PRD-FR-010`: Debe administrar categorías, productos, variantes, modificadores, extras y combos.
- `PRD-FR-011`: Un producto debe poder dividir componentes entre varias estaciones.
- `PRD-FR-012`: El menú debe ser común entre canales, salvo disponibilidad por sucursal.
- `PRD-FR-013`: Debe manejar horarios de venta y disponibilidad.
- `PRD-FR-014`: Debe permitir marcar productos agotados por sucursal.
- `PRD-FR-015`: Debe versionar precios y conservar el precio aplicado en cada pedido.
- `PRD-FR-016`: Debe mantener equivalencias entre productos internos y productos de canales externos.
- `PRD-FR-017`: Productos, categorías, insumos, sucursales y usuarios deben conservar una fuente
  central única y aparecer consistentemente en las superficies autorizadas. La ausencia de una
  excepción por sucursal hereda el estado central; sólo una excepción explícita puede ocultar un
  producto en esa sucursal. Un producto sin precio vigente debe seguir visible en administración,
  marcado como no vendible, y no puede ofrecerse ni cobrarse en POS.
  - La administración operativa por sucursal muestra la disponibilidad efectiva y distingue si
    proviene de herencia central o de una excepción local, sin permitir modificar el catálogo central.
- `PRD-FR-278`: Un Administrador o Supervisor autorizado debe poder decidir por producto y sucursal
  si un producto vendible se muestra en el menú digital público. La visibilidad digital está marcada
  por defecto y es independiente de la disponibilidad operativa: desmarcarla conserva la venta en
  POS, pero oculta y rechaza el producto en el canal público. Un producto no disponible permanece
  fuera de POS y menú digital sin eliminar identidad, precio, receta, inventario ni historia. La
  disponibilidad tiene precedencia sobre la visibilidad digital y ambas configuraciones sobreviven
  de manera independiente. Una cuenta con alcance corporativo puede seleccionar cualquiera de sus
  sucursales autorizadas o aplicar disponibilidad y visibilidad a todas las sucursales activas
  actuales mediante una operación atómica y confirmada. La acción masiva no establece una política
  para sucursales futuras: éstas conservan disponibilidad heredada y visibilidad digital por defecto.
- `PRD-FR-018`: El POS debe distinguir entre administración corporativa y administración operativa
  por sucursal, con acceso controlado por permisos granulares en lugar de un único permiso o
  comparación de nombres de rol.
  - La administración corporativa (`admin.manage` y `catalog.manage`) administra productos,
    insumos, sucursales, usuarios, roles, proveedores, recetas/producción, unidades de negocio y
    permisos a nivel central.
  - La administración operativa por sucursal (`branch.admin.access`, `branch.staff.read`,
    `catalog.branch.manage`) permite al Supervisor consultar la sucursal activa autorizada, su
    personal y catálogos centrales, y modificar únicamente disponibilidad y excepciones de esa
    sucursal, sin alterar catálogos centrales, roles, sucursales o unidades de negocio. La
    reasignación acotada de Cajero y Cajero jefe se rige separadamente por `PRD-FR-268`.
  - El acceso al centro administrativo requiere al menos una función consultable autorizada.
    Las tarjetas, rutas y acciones utilizan las capacidades efectivas de la sesión del servidor;
    un permiso de consulta nunca habilita comandos de escritura.
  - Ninguna cuenta puede entrar a la aplicación POS sin el permiso efectivo `pos.operate`, aunque
    tenga otros permisos administrativos u operativos.
  - Administración del POS es un lanzador filtrado hacia las mismas pantallas y comandos de Admin.
    Conserva identidad, sucursal validada y regreso a caja con captura protegida. No mantiene
    implementaciones paralelas ni concede autoridad corporativa al abrir Admin. Checador y reportes
    que sólo existen en POS conservan sus pantallas operativas.
  - La disponibilidad local se gestiona en las pantallas canónicas correspondientes con permisos
    de sucursal y `branch_id` explícito; no modifica el catálogo central.
- `PRD-FR-019`: Admin y POS deben compartir un contexto canónico de sucursal. Para usuarios con
  alcance restringido prevalece la única sucursal asignada; los usuarios con `pos.branch.select`
  conservan una selección válida entre sus sucursales autorizadas. Cambiarla debe aplicarse a todos
  los módulos operativos dependientes de sucursal.
  - El contexto canónico se resuelve en backend; el cliente no es autoridad. Cajero, Cajero jefe y
    Líder permanecen fijados a su sucursal. Supervisor, Administrador y Dueño pueden seleccionar una
    sucursal activa autorizada mediante la capacidad persistida, sin inferencia por nombre de rol.
  - Al cargar una sesión de alcance sucursal, `active_branch.id` reemplaza cualquier sucursal local
    obsoleta. Una selección de alcance organización sólo se persiste y aplica después de que
    `POST /api/v1/auth/branch-selections` valida bloqueadores, rota el contexto ligado a la sesión y
    devuelve la misma sucursal como `active_branch`. `GET /api/v1/auth/session` sólo hidrata el
    contexto vigente y nunca cambia de sucursal.
  - Una sucursal solicitada no autorizada se rechaza sin fallback silencioso. Durante revalidación
    no se cargan módulos ni se habilitan comandos con el contexto anterior.

- `PRD-FR-213`: Una categoría puede requerir un único selector previo de selección única (por
  ejemplo, **Tamaño**) antes de mostrar productos concretos en POS. Elegir su valor no agrega una
  línea al carrito; sólo limita el menú a productos concretos, activos, disponibles en la sucursal y
  con precio vigente positivo. La asignación producto–valor es explícita: no se deriva de nombres,
  presentaciones ni sufijos. Una categoría configurada falla cerrada en POS cuando un producto
  vendible carece de asignación válida, mientras Administración corporativa lo conserva visible como
  configuración incompleta. El pedido, KDS, comanda y precio conservan siempre el `product_id` y
  snapshot concretos; el valor elegido no es modificador ni precio. Cambiar de categoría u opción
  sólo limpia personalización transitoria, nunca el carrito. La búsqueda no evita el selector.
  Administración debe mostrar cuántos productos activos están asignados a cada subgrupo y advertir
  cuando un subgrupo vacío no aparecerá en POS. Desde ese estado debe ofrecer un acceso al alta de
  Productos con grupo y subgrupo preseleccionados; la navegación sólo transporta IDs canónicos y no
  sustituye la validación transaccional del backend al guardar. Administración permite eliminar un
  subgrupo sólo cuando no tiene asignaciones, retirar una configuración completa de subgrupos sólo
  después de ocultarla en POS, y eliminar un grupo de productos sólo cuando no contiene productos.
  Estas eliminaciones son confirmadas, transaccionales, autorizadas y auditadas; nunca eliminan
  productos, pedidos ni sus snapshots históricos de forma implícita.

### 4.3 Pedidos

- `PRD-FR-020`: Debe crear pedidos de mostrador, para recoger y a domicilio.
  - Los pedidos creados desde POS requieren permiso `orders.create`, una sucursal autorizada y un turno de caja abierto.
  - Un pedido a domicilio exige cliente seleccionado y un domicilio activo perteneciente a ese cliente.
  - Crear un pedido desde POS exige `Idempotency-Key`. Repetir la misma intención devuelve el mismo
    pedido sin duplicar reservas, tareas, eventos ni auditoría; reutilizar la clave con otra intención
    falla sin escritura parcial.
- `PRD-FR-021`: Debe aceptar pedidos desde POS, WhatsApp, chatbot y marketplaces.
- `PRD-FR-022`: Todo pedido externo debe ser idempotente.
- `PRD-FR-023`: Debe conservar el payload original de pedidos externos.
- `PRD-FR-024`: Debe registrar cliente, dirección, zona, costo, promesa y canal.
  - El checkout del POS debe permitir agregar un domicilio estructurado sin cerrar la venta y seleccionarlo automáticamente.
- `PRD-FR-025`: Debe calcular totales, descuentos, impuestos informativos y formas de pago.
  - El backend es la fuente de verdad del total del pedido y POS debe cobrar el `total_cents` devuelto por la API.
- `PRD-FR-026`: Debe impedir que una modificación de catálogo altere pedidos históricos.
- `PRD-FR-027`: Debe registrar eventos y transiciones de estado del pedido.
- `PRD-FR-028`: Debe permitir cancelaciones con reglas según estado productivo y de pago.
- `PRD-FR-029`: Debe soportar notas por pedido, producto y estación.
- `PRD-FR-030`: Debe generar un folio único sin depender de conectividad continua.
- `PRD-FR-031`: Cada cliente debe tener un ID interno inmutable y puede registrar varios
  teléfonos. El teléfono normalizado es un criterio operativo de búsqueda, no una llave primaria,
  y una coincidencia no debe fusionar clientes automáticamente.
  - En el checkout del POS, el teléfono mexicano normalizado es el criterio primario y exacto de
    búsqueda. Nombre y correo permanecen disponibles en el directorio administrativo, pero no
    sustituyen la identificación telefónica durante el cobro.
  - Si varios clientes comparten el mismo teléfono, el POS debe mostrar todos sus nombres y nunca
    fusionarlos automáticamente.
- `PRD-FR-032`: Un cliente puede tener cualquier cantidad de direcciones de entrega, con alias,
  referencias, instrucciones, coordenadas, zona, preferencia y estado.
  - Un domicilio heredado de un sistema externo se muestra sólo como referencia pendiente de confirmación; nunca se convierte automáticamente en un domicilio operativo.
- `PRD-FR-033`: Los datos fiscales del cliente deben mantenerse separados de las direcciones de
  entrega para futura exportación o integración.
- `PRD-FR-034`: Al usar cliente o dirección en un pedido, se debe guardar un snapshot histórico;
  las modificaciones posteriores del directorio no alteran pedidos previos.
  - El POS debe conservar el cliente seleccionado aunque cambien o se limpien los resultados de búsqueda.
- `PRD-FR-035`: Repetir un pedido debe crear una orden nueva y validar precios, receta,
  disponibilidad, promociones y modificadores vigentes.

### 4.4 Producción y KDS

- `PRD-FR-040`: Debe generar tareas por estación.
- `PRD-FR-041`: Debe soportar cocina, bebidas, empaque y entrega.
- `PRD-FR-042`: Debe mostrar tiempos, prioridad, promesa y retrasos.
- `PRD-FR-043`: Un pedido solo podrá marcarse listo cuando todas las tareas obligatorias concluyan.
- `PRD-FR-044`: Debe permitir reimpresión y reapertura autorizadas.
- `PRD-FR-045`: Debe registrar incidencias, faltantes y agotados.
- `PRD-FR-046`: Debe imprimir automáticamente sin diálogo del navegador.
- `PRD-FR-047`: Debe dirigir cada impresión a una impresora configurada.
- `PRD-FR-048`: Debe registrar cada intento y resultado de impresión.

### 4.5 Caja y pagos

- `PRD-FR-050`: Debe manejar turnos por caja.
  - Abrir, consultar y cerrar turnos requiere permisos explicitos de caja y alcance sobre la sucursal.
- `PRD-FR-051`: Debe registrar fondo inicial.
- `PRD-FR-052`: Debe registrar ingresos, retiros, gastos y depósitos.
- `PRD-FR-053`: Debe registrar efectivo, tarjeta y transferencia.
  - El POS debe distinguir tarjeta de débito y tarjeta de crédito en la selección previa a confirmar
    el cobro y conservar esa distinción en el registro inmutable del pago.
  - Confirmar pagos requiere permiso `payments.confirm` y debe auditar al actor.
  - Confirmar un pago desde POS exige `Idempotency-Key`; repetir la misma intención devuelve el
    mismo pago y no duplica snapshots, eventos, impresiones ni auditoría. Reutilizar la clave con
    pedido, actor, caja, método o importe distintos falla con conflicto explícito.
- `PRD-FR-054`: Los pagos confirmados deben ser inmutables.
- `PRD-FR-055`: Debe permitir corte parcial.
- `PRD-FR-056`: Debe realizar arqueo y calcular diferencias.
- `PRD-FR-057`: Debe realizar corte final irreversible salvo reapertura autorizada.
- `PRD-FR-058`: Debe mantener evidencia y auditoría de reaperturas.
- `PRD-FR-059`: Debe conciliar cobros entregados por repartidores.
  - En Pedidos, seleccionar `A domicilio` debe habilitar un filtro por repartidor de la sucursal.
  - Tras elegir repartidor, el Cajero puede seleccionar uno, varios o todos los pedidos elegibles
    visibles, consultar cantidad e importe acumulado y confirmar la recepción exacta del efectivo.
  - Sólo son elegibles pedidos asignados a ese repartidor, con intención `cash`, pago pendiente y
    estado distinto de cancelado o cerrado. La liquidación confirma todos los pagos o ninguno.
  - Cambiar al repartidor de sucursal o inactivarlo no traslada ni oculta la deuda: los cobros
    pendientes siguen liquidándose en la sucursal de la asignación histórica.

### 4.6 Inventarios

- `PRD-FR-060`: La existencia debe derivarse de un libro de movimientos.
- `PRD-FR-061`: Debe manejar unidades de compra, almacenamiento, producción y consumo.
- `PRD-FR-062`: Debe usar conversiones exactas y auditables.
- `PRD-FR-063`: Debe reservar inventario al aceptar un pedido.
- `PRD-FR-064`: Debe convertir la reserva en consumo al confirmar producción.
- `PRD-FR-065`: Debe liberar reservas canceladas antes de producción.
- `PRD-FR-066`: Cancelaciones posteriores deben generar merma o recuperación autorizada.
- `PRD-FR-067`: Debe manejar lotes y caducidades.
- `PRD-FR-068`: Debe soportar sesiones de conteo físico con fotografía teórica, captura ciega,
  envío a revisión, cálculo `físico - teórico`, autorización, movimientos `COUNT_ADJUSTMENT` y
  cierre. La diferencia de conteo no se clasifica automáticamente como merma. Si el libro cambia
  después de la fotografía, el ajuste autorizado se calcula contra la existencia vigente para no
  sobrescribir movimientos intermedios. Los ajustes confirmados son inmutables e idempotentes. El
  alcance puede limitarse por grupos o artículos y queda congelado al abrir la sesión. Cajeros y
  responsables operativos pueden capturar y enviar un conteo sin conocer fotografía, costo ni
  diferencia; revisar valores, aprobar ajustes y cerrar exige autoridad administrativa separada.
  La captura admite unidad base y presentaciones comerciales, conserva las cantidades originales,
  el rendimiento congelado y la conversión exacta que forma el total físico.
- `PRD-FR-069`: Debe soportar traspasos entre sucursales.
- `PRD-FR-070`: Debe ofrecer kardex y existencia teórica.
  - La pantalla de inventario del POS muestra existencia teórica derivada del ledger de la sucursal canónica, distinguiendo positivo, cero y negativo.
- `PRD-FR-071`: Una merma real debe registrarse separada de merma estándar, diferencia de conteo y
  cancelación producida, con sucursal, artículo, cantidad, unidad, motivo, etapa, fecha, notas y
  evidencia opcional.
- `PRD-FR-072`: Los motivos de merma deben ser configurables y conservar código, nombre, estado y
  clasificación para reportes; desactivar un motivo no altera registros históricos.
- `PRD-FR-073`: Capturar una merma crea un borrador sin afectar existencias. Confirmarla requiere
  `inventory.waste`, existencia suficiente e idempotency key, y crea una salida `WASTE_REAL` con el
  costo promedio vigente y los actores de captura y autorización.
- `PRD-FR-074`: Una merma confirmada es inmutable. Su corrección requiere motivo e idempotency key y
  crea `WASTE_REVERSAL` referenciado; nunca elimina ni sobrescribe el movimiento original.
- `PRD-FR-075`: La merma y su reversa deben actualizar el estado de costo por sucursal sin cambiar el
  costo promedio unitario, y aparecer en kardex, auditoría y conciliación con su documento de origen.
- `PRD-FR-076`: Un traspaso debe tener sucursal y almacén de origen y destino distintos, líneas en
  unidad base, actor, fechas y estados `draft`, `sent`, `received`, `received_with_difference` o
  `cancelled`; un borrador no afecta existencias.
- `PRD-FR-077`: Enviar requiere `inventory.transfer.send`, existencia suficiente e idempotency key;
  crea `TRANSFER_OUT` en origen y un saldo documentado en tránsito al costo promedio congelado.
- `PRD-FR-078`: Recibir requiere `inventory.transfer.receive` en destino e idempotency key; crea
  `TRANSFER_IN` únicamente por la cantidad confirmada y nunca convierte automáticamente el envío
  completo en entrada.
- `PRD-FR-079`: Una recepción menor debe registrar cantidad y costo de diferencia, motivo o daño y
  estado `received_with_difference`. El costo de origen se incorpora al promedio ponderado del
  destino y no se clasifica como compra; líneas y movimientos confirmados son inmutables.

### 4.7 Recetas, subrecetas y producción por lotes

- `PRD-FR-080`: Debe soportar recetas multinivel.
- `PRD-FR-081`: Debe impedir ciclos.
- `PRD-FR-082`: Debe versionar recetas de venta y de producción, con borrador, activación,
  retiro, vigencia y alcance central o por sucursal. Una operación conserva la versión aplicada.
- `PRD-FR-083`: Debe registrar rendimiento esperado y real.
- `PRD-FR-084`: Debe registrar merma planeada y real. La merma estándar se calcula como pérdida
  sobre cantidad bruta: `bruta = neta / (1 - merma)` y no genera una salida duplicada.
- `PRD-FR-085`: Debe producir insumos elaborados por lote: producción consume materias primas,
  genera existencia del elaborado y la venta posterior consume solamente el elaborado.
- `PRD-FR-086`: Debe conservar trazabilidad de lotes consumidos.
- `PRD-FR-087`: Debe calcular costo real del lote.
- `PRD-FR-088`: Debe calcular costo teórico por producto y porción con desglose por componente,
  costo antes de merma, costo de merma, costo total, sucursal y fecha del cálculo.
- `PRD-FR-089`: Debe usar costo promedio ponderado para inventario.
- `PRD-FR-090`: Debe usar costo estándar para análisis y presupuesto.
- `PRD-FR-091`: Debe administrar proveedores centralmente con identidad fiscal, condiciones
  comerciales, moneda, crédito, días y tiempos habituales de entrega.
- `PRD-FR-092`: Un proveedor debe admitir varios contactos clasificados para pedidos,
  facturación y cobranza, con alcance y disponibilidad por sucursal.
- `PRD-FR-093`: Un artículo inventariable debe admitir presentaciones de compra específicas por
  proveedor, con unidad comercial, contenido bruto, neto y aprovechable, rendimiento en unidad
  base, impuestos, código de barras y sucursales habilitadas.
  El administrador puede corregir proveedor y unidad comercial del catálogo central, conservando
  insumo, unidad base y código. La corrección conserva los snapshots de compras/conteos, el historial
  previo y los costos de inventario; registra antes/después y rechaza una edición desactualizada.
  Una discrepancia heredada entre contenido y costo se informa y se corrige explícitamente;
  cambiar sólo referencias o nombre no recalcula silenciosamente el costo guardado.
- `PRD-FR-094`: Capturar o editar el precio base de una presentación debe conservar historial y
  calcular su equivalencia por unidad base. La recepción confirmada conserva precio/costo efectivo e
  historial en la sucursal de la compra y nunca cambia el valor efectivo de otra sucursal; donde no
  exista historia local se usa el baseline corporativo identificado. Editar la presentación no debe
  alterar el costo promedio contable ni el costo de recetas hasta confirmar una recepción.
- `PRD-FR-095`: Debe administrar grupos de modificadores por producto con obligatoriedad, mínimo,
  máximo, estación, orden y alcance central o por sucursal.
  - Debe permitir editar y retirar grupos y opciones ordinarios. El retiro es lógico para ventas
    futuras, conserva pedidos y snapshots históricos, y no puede dejar un grupo activo con menos
    opciones que su mínimo; la administración usa la vista central completa aunque una sucursal
    deshabilite opciones, y comentarios e ingredientes adicionales mantienen su catálogo canónico.
- `PRD-FR-096`: Una opción debe poder quitar, agregar, sustituir o cambiar cantidad de un componente,
  elegir una variante o conservar una instrucción libre, con precio adicional y texto para cocina.
  La edición corporativa con `catalog.manage` puede consultar las identidades y unidades base de
  insumos activos de su organización dentro del alcance del producto (corporativos, y locales
  de su sucursal si el producto es local) para configurar estos efectos; no concede lectura de
  existencias, movimientos ni costos. Editar nombre o precio conserva el indicador de inventario
  y texto de cocina existentes, salvo que el administrador los cambie explícitamente. Cambiar
  entre efectos ordinarios compatibles conserva sus referencias y cantidades; una instrucción
  elimina referencias y cantidades de inventario. Las cantidades deben caber en su representación
  persistente y las referencias no disponibles requieren reemplazo antes de guardar.
- `PRD-FR-097`: Al aceptar el pedido debe validar las cardinalidades del grupo y congelar opciones,
  precio, texto y consumo final; cambios posteriores del catálogo no alteran la orden.
- `PRD-FR-098`: Reserva, preparación y liberación deben usar el consumo final modificado. Una
  instrucción libre nunca cambia inventario automáticamente.
- `PRD-FR-099`: El backend calcula el precio adicional de modificadores vigentes y lo multiplica por
  la cantidad de la línea; POS no puede enviar un importe confiable como fuente de verdad.
- `PRD-FR-245`: Debe conservar y ejecutar configuraciones existentes de producto compuesto seleccionable mediante grupos
  ordenados cuyas opciones puedan referenciar productos vendibles corporativos simples. Cada grupo
  define mínimo, máximo y número de selecciones incluidas; las selecciones posteriores aplican el
  precio adicional canónico de su opción en el orden elegido por el operador. Un componente
  seleccionable debe pertenecer a la misma organización, estar activo, tener receta efectiva y no
  ser combo ni contener a su vez otra opción `product_component`. Puede pertenecer a otra estación
  y conservar grupos ordinarios propios; al elegirlo, POS debe solicitar esas selecciones hijas antes
  de agregar la línea.
  La aceptación congela identidad, nombre, cantidad, precio y receta del componente, y agrega su
  consumo al snapshot de la línea sin sumar el precio propio del producto componente. El servicio
  conserva la configuración completa con versión esperada e idempotencia y no acepta una escritura ante
  conflicto y nunca mezcla comentarios o ingredientes adicionales administrados por catálogos
  canónicos. Sólo un rol de alcance organización con `catalog.manage` puede modificarla; un rol de
  sucursal no adquiere autoridad corporativa por compartir ese permiso. Todo precio adicional debe
  ser un entero no negativo en centavos y cualquier escritor heredado del mismo árbol participa en
  sus bloqueos, versión y auditoría. Los combos fijos de `PRD-FR-242` permanecen como un
  comportamiento separado.
  - Las configuraciones existentes conservan compatibilidad de dominio y API para ventas e historia,
    pero **Productos** no ofrece un submenú ni un segundo editor de modificadores. La administración
    visible se realiza exclusivamente desde **Catálogo y Menú > Modificadores**, incluido el alta de
    opciones `product_component`; Python permanece como única autoridad de precio, selecciones
    incluidas, consumo y validación del catálogo y de los modificadores hijos.

### 4.8 Compras y cuentas por pagar

- `PRD-FR-100`: Debe registrar recepciones sin requerir orden de compra.
- `PRD-FR-101`: Debe registrar proveedor, presentación, cantidad, costo, lote y caducidad.
- `PRD-FR-102`: Debe importar XML de CFDI mediante una frontera segura y acotada; parsear no
  acredita validez SAT, conciliación ni efectos de recepción/pago. Conserva evidencia original
  privada y separa extracción documental de validación fiscal y contabilización.
- `PRD-FR-103`: Debe impedir XML duplicados por UUID declarado dentro de la organización,
  con comandos idempotentes y referencia al original sólo bajo alcance autorizado. Mismo UUID
  con bytes distintos conserva evidencia privada de conflicto y requiere revisión; nunca
  reemplaza el original ni contabiliza otra recepción.
- `PRD-FR-104`: Debe mapear conceptos de proveedor a productos internos.
- `PRD-FR-275`: La asistencia de compras y merma debe exigir un actor activo, permisos vigentes
  de compras o inventario según los datos consultados y una sucursal activa autorizada. La extracción
  de facturas, notas, listas escritas o documentos de compra (texto, XML CFDI, PDF o imagen multimodal)
  es un borrador para revisión humana: no inventa proveedor, folio, cantidades ni precios;
  conserva cantidades decimales exactas e importes en centavos, concilia sugerencias contra el catálogo
  activo de proveedores y presentaciones de la sucursal sin ocultar conceptos no conciliados, y reporta
  entradas insuficientes o inválidas. La extracción no confirma compras ni genera inventario, caja,
  deuda o efectos fiscales.
  Las recomendaciones seguirán D05_v1 de SDD §63: consumo confirmado y calendario completo,
  plazo del proveedor explícito, seguridad configurable, pendientes residuales por ETA, reservas
  contadas una vez y empaques/mínimos con capacidad máxima comprobada. Datos desconocidos,
  desabasto censurado o proyección incoherente requieren revisión. La propuesta explica período,
  corte y versiones; revalidar precede crear borrador. Diseño y referencia aritmética no acreditan
  implementación I03/I04; la demanda constante del runtime actual debe sustituirse en esas tareas.
- `PRD-FR-105`: Debe generar la cuenta por pagar al confirmar una recepción a crédito.
  La recepción física y el pago son procesos separados. La conciliación de un XML con una
  recepción ya contabilizada no vuelve a crear la obligación ni recibe inventario nuevamente.
- `PRD-FR-106`: Debe registrar vencimientos, pagos, saldos y devoluciones.
- `PRD-FR-107`: Debe conservar bytes originales de XML y evidencia de importación cifrados,
  con hash y descarga reautorizada/auditada. Captura unverified no acredita validez fiscal ni
  crea inventario, costo, deuda o pago; no existe fallback a almacenamiento público o texto plano.
- `PRD-FR-108`: Una compra directa debe manejar borrador, confirmación y cancelación controlada.
  Mientras siga en borrador, una persona autorizada de la misma sucursal puede consultar todas sus
  partidas, corregir sus datos y descartarla antes de confirmar. Cada corrección debe ser versionada,
  idempotente y auditada; un descarte conserva la evidencia como cancelada y no borra físicamente el
  documento. Ninguna de estas acciones genera inventario, costo o caja. La confirmación genera
  entradas de inventario y, si se pagó desde caja, un retiro inmutable vinculado sin duplicar el
  egreso.
- `PRD-FR-109`: El costo promedio ponderado móvil debe actualizarse únicamente al confirmar una
  recepción, por sucursal, almacén y artículo. Editar cotizaciones o presentaciones no lo modifica.
- `PRD-FR-110`: Compras, retiros y movimientos de recepción deben aceptar claves de idempotencia,
  conservar actor/documento y corregirse mediante compensaciones referenciadas, nunca borrado.
- `PRD-FR-111`: D06 v1 de SDD §63 define costo inventariable como precio neto de descuentos,
  impuestos no recuperables y costos de adquisición directamente atribuibles. La recuperabilidad
  se determina mediante un perfil versionado de la razón social y evidencia, no por una tasa fija.
  Se separan valuación, deuda bruta y acreditamiento efectivo. Perfil desconocido requiere revisión,
  nunca costo/impuesto cero inventado. Costos extra se distribuyen de forma exacta y conservativa;
  la corrección histórica requiere compensación autorizada y conserva originales. El runtime
  legacy conserva su perfil informativo v0; no se reinterpreta ni migra historia automáticamente.
  Existencia negativa sigue rechazándose; D06 no habilita promedios o compensaciones ficticias.

### 4.9 Reparto y rutas

- `PRD-FR-120`: Debe administrar zonas, cobertura, mínimos, costos y tiempos.
- `PRD-FR-121`: Debe geocodificar direcciones.
- `PRD-FR-122`: Debe calcular distancia y ETA.
- `PRD-FR-123`: Debe optimizar simultáneamente pedidos y repartidores.
- `PRD-FR-124`: Debe permitir varios pedidos por repartidor.
- `PRD-FR-125`: Debe considerar ventanas de entrega y tiempo de preparación.
- `PRD-FR-126`: Debe permitir modificar manualmente la recomendación.
- `PRD-FR-127`: Debe soportar despacho manual cuando el optimizador no esté disponible.
- `PRD-FR-128`: Debe registrar estados de entrega desde la estación de despacho.
- `PRD-FR-129`: Debe liquidar efectivo y diferencias por repartidor.
  - La primera versión liquida únicamente el importe exacto: una diferencia no confirma pagos y
    requiere un flujo posterior explícito de autorización/compensación.
  - Cada liquidación debe conservar sucursal, turno de cobro, caja, repartidor, actor, pedidos,
    pagos, total, moneda y fecha; reintentos no duplican pagos ni efectivo esperado.

### 4.10 Integraciones

- `PRD-FR-140`: Debe exponer APIs versionadas para canales.
- `PRD-FR-141`: Debe recibir webhooks idempotentes.
- `PRD-FR-142`: Debe registrar salud y errores por integración.
- `PRD-FR-143`: Debe reintentar operaciones seguras.
- `PRD-FR-144`: Debe permitir pausar una sucursal en canales compatibles.
- `PRD-FR-145`: El chatbot debe consultar menú, disponibilidad, zona, costo y tiempo en el sistema.
- `PRD-FR-146`: El chatbot no debe inventar productos, precios o tiempos.
- `PRD-FR-147`: Cada proveedor externo debe implementarse mediante adaptador.
- `PRD-FR-232`: El panel de administración corporativo (`admin-web`) debe proveer un Hub de Integraciones desacoplado para configurar credenciales seguras, mapeo de sucursales, vinculación de productos y monitoreo de webhooks de marketplaces externos (Uber Eats, DiDi Food, Rappi).
- `PRD-FR-233`: La terminal POS (`pos-web`) debe proveer una vista dedicada de pedidos de marketplaces externos (Uber Eats, DiDi Food, Rappi) accesible desde su barra de navegación principal debajo de Pedidos, con actualización en tiempo real, alertas sonoras, gestión de estados (aceptar, en cocina, listo para repartidor, rechazar) y reimpresión de comandas.
  Cada acceso sólo aparece cuando el conector está habilitado y existe un mapeo activo para la
  sucursal de trabajo; Facturación sólo aparece cuando su configuración organizacional está
  habilitada. La ausencia, desactivación o error al resolver configuración falla cerrado y no muestra
  el módulo ni permite abrirlo por URL directa.
- `PRD-FR-234`: El panel de administración debe permitir configurar por cada sucursal física un enlace directo a su ficha de Google Reviews (`google_review_url`), exponiéndolo en la API pública de sucursales.
- `PRD-FR-235`: La aplicación web móvil (`mobile-web`) debe presentar un componente Smart Rating de 1 a 5 estrellas al confirmar el pedido, dirigiendo calificaciones de 4-5 estrellas a Google Reviews y capturando calificaciones de 1-3 estrellas como retroalimentación privada interna.
- `PRD-FR-236`: Antes de enviar una intención pública, `mobile-web` puede mostrar hasta cuatro
  sugerencias de venta cruzada calculadas exclusivamente sobre el catálogo efectivo de la sucursal.
  Un carrito sólo de alimentos admite bebidas; uno sólo de bebidas admite alimentos; uno mixto
  admite únicamente productos con coocurrencia histórica suficiente. La clasificación usa estación
  y categoría canónicas, nunca coincidencias parciales del nombre. La sugerencia excluye productos
  ya presentes, inactivos, sin precio o no disponibles, ordena de forma determinista y, ante contexto
  inválido, falta de evidencia o error, devuelve una lista vacía sin alterar carrito, importe,
  checkout, intención pública, inventario ni pago. Cada motivo debe identificar si procede de una
  compra conjunta o de popularidad complementaria y no debe presentarse como IA generativa.
- `PRD-FR-269`: El Hub de Integraciones debe ofrecer un conector GrokBot deshabilitado por defecto,
  separado de los conectores de marketplaces. Un Administrador corporativo o Dueño con
  `admin.manage` puede configurar su URL base/callback, referencia de secreto, estado,
  allowlist de red cuando exista y prueba de conexión; la interfaz muestra salud y eventos
  redactados, nunca el secreto persistido. La configuración no concede por sí sola acceso a datos.
- `PRD-FR-270`: Kiwi debe admitir cuatro identidades de servicio independientes para GrokBot:
  `administrator`, `kitchen`, `inventory` y `purchasing`. Cada identidad tiene credencial rotatoria,
  estado, capacidades explícitas y sucursales permitidas. Su autoridad efectiva es la intersección
  entre capacidades del perfil, organización, sucursales habilitadas y política de aprobación; no
  hereda una sesión humana, el nombre de un rol ni permisos de otra identidad. La experiencia puede
  presentar un único bot Administrador que coordina especialistas privados, pero cada herramienta
  debe autenticarse y auditarse con la identidad técnica del especialista que realmente la ejecuta;
  el orquestador no recibe una credencial maestra ni puede declarar por sí mismo otro perfil.
- `PRD-FR-271`: La API versionada de agentes debe exponer lecturas mínimas y paginadas de contexto,
  catálogo, insumos, existencias resumidas, recetas, proveedores y necesidades de compra según la
  identidad. La lectura de existencias incluye los umbrales mínimo y máximo configurados por insumo
  y sucursal en su almacén, en la misma unidad base que la existencia, con ausencia explícita cuando
  no hay configuración. Se mantiene sólo lectura bajo `agent.inventory.read`, incluido el perfil
  `inventory`, sin conceder edición de umbrales. La identidad Inventarios puede leer además
  movimientos de una sucursal en un periodo
  UTC acotado; aunque otras identidades lean existencias, esta proyección queda reservada a ese
  perfil. La identidad Compras puede leer presentaciones con precio de compra vigente e historial de
  compras confirmadas de una sucursal en un periodo UTC acotado, incluida la composición de costos
  por línea; estas proyecciones quedan reservadas a ese perfil y capacidad explícita. Debe excluir
  de ellas método de pago, caja, evidencia, notas, actores y referencias fiscales. Los movimientos
  de inventario deben excluir costos,
  referencias o texto libre de los movimientos, clientes, teléfonos, credenciales, pagos, caja,
  nómina, auditoría cruda y
  datos de otra organización o sucursal. El perfil Administrador puede consultar además resúmenes
  agregados de ventas confirmadas por una sucursal y periodo UTC acotado, construidos exclusivamente
  desde snapshots inmutables; la respuesta separa correcciones posteriores y no expone folios,
  pedidos, pagos ni clientes. Ese mismo perfil puede leer cortes de caja finalizados de una sucursal
  y periodo UTC acotado sólo mediante una capacidad financiera habilitada explícitamente. La
  proyección de cortes debe usar importes enteros en centavos, incorporar la compensación más
  reciente sin reescribir el corte original y excluir identidad del cajero, usuarios autorizadores,
  operaciones, notas, evidencias y datos de otra sucursal. El mismo perfil puede leer, sólo con
  capacidades apagadas por defecto y habilitación humana explícita, gastos operativos confirmados
  por concepto del catálogo en un periodo UTC de hasta 31 días; ventas confirmadas por método de
  pago usando la misma definición de neto del resumen de ventas, con IVA, envío y pedidos externos
  incluidos; y la conciliación diaria v2 por día local de la sucursal, hasta 31 días. Nombres y
  teléfonos de esa conciliación exigen una segunda capacidad, también apagada por defecto; sin ella
  la respuesta contiene sólo totales. El historial de compras y sus costos siguen reservados al
  perfil Compras. Estas lecturas no crean, editan, pagan ni compensan documentos, pagos ni caja.
  Toda consulta revalida identidad, capacidad y alcance.
- `PRD-FR-272`: Los bots pueden registrar únicamente intención controlada: el bot Administrador
  puede crear propuestas de catálogo; el Cocinero, propuestas de nueva versión de receta; el de
  Inventarios, propuestas de alta de insumo; y el de Compras, borradores de compra. Una propuesta o
  borrador no cambia catálogo efectivo, receta activa, existencias, costo promedio, cuentas por
  pagar ni caja hasta que un humano autenticado con el permiso de dominio revise y ejecute el
  servicio canónico. Ningún bot confirma, recibe, paga o cancela compras, aprueba conteos, aplica
  ajustes, altera movimientos, administra usuarios/permisos ni lee o escribe secretos.
- `PRD-FR-273`: Todo comando de agente externo debe usar una clave de idempotencia y conservar
  identidad de servicio, organización, sucursal, operación, hash de solicitud, estado, correlación y
  UTC. Un replay idéntico devuelve el mismo resultado mínimo después de reautorizar la identidad; la
  misma clave con otro cuerpo falla. Los callbacks se firman con key ID, se verifican contra
  timestamp/ventana de replay y sólo notifican cambios de estado redactados. Deshabilitar o rotar una
  identidad corta nuevas llamadas sin convertir operaciones inciertas en éxito.
- `PRD-FR-301`: Kiwi debe ofrecer un único servidor MCP remoto, deshabilitado por defecto y
  desacoplado de proveedores de bots, sobre la autoridad existente de Agent Tools. El servidor
  publica exclusivamente herramientas declaradas en una allowlist versionada; no expone todas las
  rutas internas ni acepta una operación HTTP, ruta, perfil, organización, capacidad o sucursal
  arbitrarios. Su primera habilitación es de sólo lectura, para una identidad y sucursal canary.
- `PRD-FR-302`: Cada bot o cliente MCP debe tener identidad técnica, credencial, estado, versión de
  autorización y auditoría independientes, incluso cuando dos bots compartan el mismo perfil
  `administrator`, `kitchen`, `inventory` o `purchasing`. Revocar un cliente no debe revocar ni
  atribuir llamadas a otro. La autoridad efectiva sigue siendo la intersección entre organización,
  integración, identidad, perfil, capacidades y sucursales vigentes.
- `PRD-FR-303`: El catálogo MCP de lectura debe corresponder uno a uno con las dieciséis lecturas
  aprobadas de Agent Tools: contexto, catálogo, resumen de ventas, gastos, pagos por método, cortes,
  conciliación diaria, insumos, existencias, movimientos, recetas, proveedores, presentaciones,
  historial de compras, necesidades de compra y consulta de operación. `tools/list` sólo muestra las
  herramientas autorizadas para la identidad vigente; cada llamada reautoriza y conserva paridad de
  esquema, minimización, sucursal, paginación y errores con la operación REST equivalente.
- `PRD-FR-304`: Una fase posterior puede exponer sólo cuatro escrituras MCP mediadas: propuesta de
  catálogo, propuesta de insumo, propuesta de receta y borrador de compra. Mantienen
  `Idempotency-Key`, recuperación de operación y los estados `READY_FOR_REVIEW` o `DRAFT`; MCP no
  agrega comandos para aplicar propuestas, confirmar, recibir, pagar o cancelar compras, mover
  inventario, operar caja, administrar usuarios o ampliar permisos.
- `PRD-FR-277`: Kiwi debe admitir la integración bidireccional con Asistto Tech Provider para atender
  clientes por WhatsApp en modo coexistencia con la app móvil de WhatsApp Business. El conector expone
  un webhook entrante autenticado mediante secreto de validación, despacha respuestas hacia la URL de retorno
  de Asistto con cabecera de autorización, e implementa un agente conversacional interno gobernado por un
  Prompt Maestro configurable desde el Administrador corporativo. El agente debe identificar automáticamente
  al cliente mediante su número de teléfono en la base de datos de clientes, recuperar su nombre, direcciones
  previas y consumos habituales, cotizar exclusivamente con precios vigentes de venta al público en centavos
  y registrar pedidos confirmados en estado PENDING con folio oficial para la sucursal mapeada, admitiendo
  captura con turno de caja cerrado sin exigir cash_shift_id y mostrándose inmediatamente en el POS. Si el
  cliente solicita atención humana o el personal interviene en la app de WhatsApp Business móvil, el bot debe
  pausarse de forma conservadora sin perder la comanda.

### 4.11 Exportación y facturación

- `PRD-FR-160`: Debe preparar facturas individuales sólo para pedidos con pago completo;
  los pedidos cancelados quedan excluidos aunque hubieran recibido pagos.
- `PRD-FR-161`: Debe preparar factura global únicamente con pedidos elegibles según PRD-FR-160.
- `PRD-FR-162`: Debe separar exportaciones por razón social.
- `PRD-FR-163`: Debe exportar documentos, conceptos, clientes, pagos y control.
- `PRD-FR-164`: Debe prevenir doble exportación.
- `PRD-FR-165`: Debe permitir reexportación autorizada.
- `PRD-FR-166`: Debe soportar adaptadores configurables para variantes de CONTPAQi.
- `PRD-FR-167`: Debe conservar historial y conciliación de lotes exportados.
- `PRD-FR-276`: La facturación directa y los recibos facturables deben usar un adaptador,
  permisos fiscales explícitos y configuración habilitada del emisor. Cada pedido debe existir,
  pertenecer a la organización y sucursal autorizadas, tener pago completo y no estar cancelado.
  Un conjunto con pedidos desconocidos, repetidos, de diferente sucursal, emisor o moneda se
  rechaza íntegro; no se descartan IDs silenciosamente. La intención se conserva de forma durable
  e idempotente, con relación completa de pedidos, importes exactos y tratamiento fiscal aprobado,
  sin asumir tasas ni datos del receptor/emisor. Un resultado incierto se recupera con la misma
  intención; UUID y estados finales sólo se publican con evidencia final del proveedor. Lectura,
  emisión, cancelación, creación de recibos y configuración tienen permisos separados.
  Recuperar el contexto fiscal de la sucursal autorizada no exige conceder operación de POS ni
  habilita venta, caja, selección de otra sucursal o concesiones offline.
  La lectura fiscal corporativa consulta detalle y documentos de su organización sin requerir
  contexto operativo. Desactivar una sucursal conserva la consulta histórica bajo permisos
  fiscales vigentes sobre ella; no habilita nuevas emisiones ni recibos en esa sucursal.
  Credenciales y payloads sensibles no se exponen en listas, auditoría, errores ni logs. La factura global
  automática conserva OPEN-006 y no se habilita mediante un conjunto arbitrario de pedidos.

### 4.12 Offline y continuidad

- `PRD-FR-180`: Cada sucursal debe operar mediante gateway local.
- `PRD-FR-181`: El gateway debe coordinar cajas, KDS e impresoras.
- `PRD-FR-182`: Debe soportar hasta dos horas sin internet.
- `PRD-FR-183`: Debe soportar varias cajas desconectadas simultáneamente.
- `PRD-FR-184`: Debe usar outbox, inbox e idempotencia.
- `PRD-FR-185`: Debe reconciliar operaciones al recuperar conexión.
  Los comandos aún no confirmados revalidan la autoridad vigente; el gateway autenticado para la
  misma sucursal/dispositivo puede recuperar el acuse mínimo ya persistido de la misma intención,
  aunque cambie la autoridad humana. Ese acuse no ejecuta ni autoriza una operación nueva.
  El cierre de caja se bloquea mientras existan pedidos o cobros sin confirmar en central,
  incluidos conflictos. Si el gateway conserva autoridad y no hay prueba completa de drenaje,
  tampoco se permite cerrar desde nube; la caducidad o desconexión no prueban ausencia de pendientes.
  La devolución explícita de autoridad requiere congelar nuevas escrituras y confirmar toda la
  evidencia local. Decisión del usuario al aprobar continuar ORD-OFF-001.
- `PRD-FR-186`: Debe mostrar estado de sincronización.
- `PRD-FR-187`: Debe evitar pérdida o duplicación de pedidos.
- `PRD-FR-188`: Debe continuar impresión y KDS dentro de la red local.
- `PRD-FR-189`: La recepción de canales externos requiere conectividad principal o de respaldo.

### 4.13 Migración de catálogos heredados por sucursal

- `PRD-FR-190`: Debe importar catálogos heredados mediante lotes idempotentes, conservar el archivo y la fila de origen como evidencia lógica y registrar resultado, rechazo y destino por fila.
- `PRD-FR-191`: Productos, categorías e insumos conforman un catálogo corporativo compartido por
  todas las sucursales. La sucursal sólo limita existencias, disponibilidad y operación local. Los
  clientes importados conservan alcance de su sucursal de origen.
- `PRD-FR-192`: Un producto heredado sin estación operativa debe quedar en revisión y no debe
  venderse hasta que un administrador complete su configuración, salvo una migración aprobada que
  pueda asignarla de forma determinista por categoría y nombre sin inventar precio ni receta.
- `PRD-FR-193`: Una presentación heredada sin proveedor y una receta sin componentes o cantidades deben quedar en revisión; el sistema no debe inventar relaciones, rendimientos ni costos operativos.
- `PRD-FR-194`: El costo heredado de un insumo o presentación es sólo referencia de migración y no puede modificar existencia, costo promedio ni movimientos de inventario.
- `PRD-FR-195`: El directorio de clientes debe consultar por sucursal con búsqueda y paginación, sin cargar el padrón completo ni ejecutar consultas por cliente.
  - La búsqueda del checkout debe ser remota, paginada y exacta por teléfono mexicano válido;
    no consulta con un número incompleto y cancela solicitudes anteriores.
- `PRD-FR-196`: El administrador corporativo debe poder revisar y completar los registros
  importados; la bandeja debe agrupar los pendientes por tipo, identificar el registro por nombre y
  clave, explicar el dato faltante y dirigir a la acción canónica correspondiente. El Supervisor
  sólo puede administrar disponibilidad del catálogo compartido en su sucursal dentro de los
  permisos locales definidos.
- `PRD-FR-197`: La importación debe aceptar reintentos sin duplicar registros canónicos y debe producir auditoría por lote y por cambio sensible.

### 4.14 Identificación telefónica en checkout

- `PRD-FR-198`: Cuando un teléfono válido no tenga coincidencias en la sucursal, el POS debe
  permitir registrar un cliente con nombre y ese teléfono sin abandonar ni reiniciar la venta.
  El cliente creado queda seleccionado y, para entrega a domicilio, permite capturar y seleccionar
  inmediatamente un domicilio estructurado. Una clave heredada no puede convertirse en teléfono
  si la fuente no declara que lo sea.

### 4.15 Variaciones y cambios preestablecidos

- `PRD-FR-199`: Debe administrar un catálogo corporativo único de comentarios o indicaciones
  predefinidas —incluidos “Sin azúcar”, “Sin lechuga”, “Sin cebolla” y “Azúcar de dieta”— y
  relacionar cada comentario con uno o varios productos. El administrador corporativo puede pegar
  comentarios separados por coma, salto de línea o dos o más espacios, depurarlos antes de guardar
  y asignarlos masivamente marcando una o varias subcategorías dentro de categorías operativas
  desplegables. La selección incluye todos los productos activos que componen esas subcategorías y
  muestra su alcance antes de confirmar.
  Los comentarios no tienen disponibilidad ni excepción por sucursal. En POS se muestran como
  controles táctiles únicamente para los productos relacionados y se congelan en la línea, KDS y
  comanda. Un comentario nunca modifica precio, receta, inventario, reserva, consumo ni costo. La
  administración debe permitir archivar en una sola acción todos los comentarios activos cuando la
  organización decida configurar esas instrucciones únicamente mediante Modificadores. La limpieza
  es lógica y auditable: conserva relaciones, pedidos y snapshots históricos, oculta los archivados
  por defecto y permite inspeccionarlos o reactivarlos de forma explícita. Un Administrador puede
  eliminar definitivamente uno o todos los comentarios mediante una confirmación diferenciada. La
  eliminación masiva incluye las indicaciones heredadas de los grupos históricos dedicados, retira
  únicamente presets, opciones y relaciones del catálogo, conserva una instantánea suficiente en
  auditoría y nunca modifica pedidos ni snapshots históricos. La siguiente renovación del catálogo
  offline debe retirar también los presets eliminados para impedir que una sucursal desconectada los
  siga ofreciendo. En administración, botones, selectores y tarjetas de esta superficie deben usar
  una jerarquía visual redondeada y táctil, sin controles nativos rectangulares incongruentes.
- `PRD-FR-200`: Debe administrar ingredientes adicionales corporativos a partir del catálogo de
  insumos, con cantidad exacta en unidad base, estación y precio de venta explícito. Un ingrediente
  adicional activo queda disponible para cualquier producto sin relación previa producto-insumo; en
  POS se agrega a una línea concreta elegida durante la venta. Su costo proviene del estado de costo
  de la sucursal, pero nunca determina automáticamente el precio cobrado. Al aceptar el pedido debe
  modificar snapshot, costo teórico, reserva y consumo, y congelar cantidad, precio y texto.
- `PRD-FR-201`: El sistema debe separar explícitamente los comentarios del pedido de los
  ingredientes adicionales en administración corporativa, administración de sucursal y POS. Las
  acciones históricas de retiro de POS-VAR-002 se conservan para auditoría, pero no se ofrecen ni
  aceptan en ventas nuevas.
- `PRD-FR-261`: El Administrador corporativo debe poder inspeccionar los productos activos incluidos
  por cada subcategoría al configurar comentarios del pedido, seleccionar o excluir productos
  individuales y reconocer visualmente selecciones completas, parciales o vacías antes del preview.
  El catálogo vigente de comentarios debe desplegar los productos relacionados con nombre y SKU y
  permitir reemplazar el conjunto exacto después de mostrar altas y retiros. Cada comentario conserva
  al menos un producto activo; el alta masiva continúa siendo aditiva y las desvinculaciones se hacen
  únicamente desde controles individuales del comentario. Al desplegar sus productos, cada chip debe
  ofrecer una `X` de retiro rápido al pasar el cursor, enfocarlo o usar una pantalla táctil; el retiro
  sólo se refleja después de persistir el conjunto restante y nunca permite quitar el último producto.
  Ninguna operación admite excepciones por sucursal ni altera pedidos, snapshots, precio, receta o
  inventario históricos.
- `PRD-FR-202`: Debe depurar el catálogo heredado con una migración reversible y auditable. Los
  insumos con SKU distinto de dígitos ASCII y las categorías cuyo nombre no esté completamente en
  mayúsculas se retiran del catálogo operativo. Un producto sólo se conserva cuando, después de
  quitar comillas iniciales de importación, su SKU contiene únicamente dígitos ASCII y su nombre
  está completamente en mayúsculas. Los productos conservados quedan activos, con SKU normalizado,
  alcance corporativo y estación `drinks`, `kitchen` o `packing` según reglas explícitas. Los
  registros retirados no se muestran en catálogos, pero sus identificadores se conservan archivados
  cuando existan referencias históricas. La migración no modifica movimientos, existencias, costos,
  pagos, pedidos ni snapshots históricos.
- `PRD-FR-203`: El catálogo POS debe mostrar una sola representación seleccionable de cada producto:
  las tarjetas dentro de la categoría activa; no debe duplicar los mismos productos en una banda
  superior. El carrito debe permitir reducir cantidad y retirar por completo una línea antes de
  crear el pedido, mediante controles táctiles accesibles y sin dejar cantidades en cero.
- `PRD-FR-204`: La sección **Pedidos** debe abrir el detalle de cualquier pedido de la sucursal. Un pedido sin
  pago confirmado puede modificarse únicamente mientras su estado sea `ACCEPTED` y todas sus tareas
  productivas estén pendientes. Agregar, sustituir o retirar líneas crea una enmienda versionada,
  compensa reservas, actualiza tareas pendientes y conserva eventos y snapshots anteriores. Un
  pedido pagado o con producción iniciada permanece disponible sólo para consulta. En escritorio,
  seleccionar una fila mantiene visible la lista y abre el detalle en una columna derecha estable,
  alineada con el patrón de cuenta del Punto de Venta; no debe interrumpir la revisión con un popup.
  **Editar pedido** debe conservar el identificador del pedido seleccionado en una ruta explícita y
  abrir el Punto de Venta en modo edición, nunca como una venta nueva. El carrito editable debe
  mostrar todas las líneas activas del pedido; si un producto ya no forma parte del catálogo visible,
  debe reconstruirlo con el snapshot histórico de la línea en vez de descartarlo.
  La navegación lateral debe mostrar junto a **Pedidos** un contador visible y accesible con el total
  exacto de pedidos `PENDING` (**Por aceptar**) de la sucursal activa. El contador se oculta cuando el
  total es cero, no incluye otros estados ni otras sucursales y se actualiza al recuperar foco,
  periódicamente durante la sesión y después de aceptar un pedido.
- `PRD-FR-205`: Antes del pago se puede reducir el importe cobrable mediante un ajuste de cortesía
  autorizado por un Supervisor de la misma sucursal. El subtotal calculado de líneas no se
  sobrescribe: cada cambio agrega un ajuste inmutable con importe anterior, nuevo importe, delta,
  solicitante, autorizador, justificación y fecha. El total no puede ser negativo y el pago debe
  coincidir con el total calculado por el backend después de los ajustes.
- `PRD-FR-206`: El Supervisor puede consultar el catálogo corporativo de proveedores y registrar un
  proveedor nuevo desde la administración de su sucursal. El alta es corporativa, evita duplicados
  por código o RFC, queda habilitada para la sucursal de origen y produce auditoría. El Cajero no
  puede crear proveedores ni modificar su identidad fiscal o condiciones de otras sucursales.
- `PRD-FR-207`: El Supervisor debe registrar compras directas de su sucursal seleccionando proveedor,
  una o varias presentaciones de insumos, cantidades, precios y método de pago. Efectivo es el valor
  predeterminado y, al confirmar con turno abierto, crea un retiro inmutable de caja vinculado. Los
  demás medios no afectan caja. La recepción, costo promedio, idempotencia, cancelación y
  compensaciones siguen las reglas de `PRD-FR-108` a `PRD-FR-111`. La lista de compras pendientes
  permite ver el detalle, reabrir el editor y retirar un borrador; una cuenta de sólo lectura puede
  consultar el detalle, pero no modificarlo ni descartarlo.
  Incremento `PUR-CASH-001` (diseñado, pendiente de implementación): el editor compartido de
  Administración y POS muestra Efectivo, Transferencia, Tarjeta y Otro en un único selector;
  Efectivo significa efectivo de caja, no dinero personal del comprador. La sucursal procede del
  contexto activo autorizado de la cuenta. Antes de confirmar efectivo se muestran sucursal, caja,
  turno abierto e importe del retiro. Se propone la caja del POS sólo después de validarla en esa
  sucursal; sin una preferencia válida se propone la única caja abierta disponible, y con varias
  se exige elegir explícitamente. Sin caja/turno válido o sin permiso de retiro se permite guardar
  borrador, pero no confirmar efectivo. Cambiar cuenta o sucursal invalida la selección previa.
  Un turno cerrado no se sustituye silenciosamente por otro: se revisa de nuevo antes de confirmar.
  Guardar y previsualizar no retiran dinero; la confirmación descuenta el total una sola vez a
  través del ledger existente. Transferencia, Tarjeta y Otro no implican crédito ni cuentas por pagar.
- `PRD-FR-208`: Los pedidos `takeout` (**Cobrar al entregar**) deben poder aceptarse sin método de pago
  previsto obligatorio (o con uno opcional) sin crear todavía un pago confirmado, mientras `delivery`
  conserva método previsto obligatorio. En **Pedidos** se muestran como **Pendiente de pago**,
  pueden abrirse y, mientras cumplan las reglas de `PRD-FR-204`, editarse. Al entregar y
  verificar el cobro, un actor con `payments.confirm` registra el pago inmutable por el total vigente
  y el método realmente recibido (con Efectivo preseleccionado por defecto y editable en el diálogo
  de cobro). La confirmación exige la caja de cobro y se atribuye al turno `OPEN` de esa caja en el
  momento del pago, aunque el pedido se haya capturado en un turno anterior. Pago, movimientos de
  efectivo, compras cash y cierre operativo compiten bajo el mismo guard: si el pago gana, queda
  incluido en el resumen del turno; si el cierre gana, el pago falla sin escritura y debe
  reintentarse en un turno nuevo. Los pedidos `dine-in` conservan el cobro inmediato del POS.
- `PRD-FR-209`: El Punto de Venta debe concentrar su navegación lateral en la operación de caja:
  no presenta Panel Principal ni Inventario. Inventario permanece disponible dentro de
  Administración de sucursal. La navegación superior del catálogo presenta siempre cinco grupos:
  **Todo**, **Alimentos**, **Bebidas**, **Otros** y **Favoritos**. **Todo** contiene todas las
  categorías con productos activos y disponibles; **Alimentos**, **Bebidas** y **Otros** las agrupan
  por su estación operativa vigente. **Favoritos** es la excepción: muestra directamente los
  productos concretos que el Cajero marcó en ese navegador, guardados localmente por `product_id`,
  usuario y sucursal. Marcar una variante/tamaño no marca otras variantes; IDs obsoletos simplemente
  no producen tarjeta. Al cambiar a Todo, Alimentos, Bebidas u Otros, el cuadro intermedio sustituye
  sus opciones por las categorías correspondientes, conservando tarjetas grandes, claras, con iconos
  y sin paginación. Cada tarjeta de producto concreto permite marcar o retirar su favorito mediante
  un control accesible independiente; quitarlo desde Favoritos sólo retira esa tarjeta y no modifica
  carrito ni búsqueda.
- `PRD-FR-210`: Administración corporativa debe incluir un catálogo de repartidores propios. Cada
  registro conserva nombre, licencia, placas de la motocicleta, sucursal asignada, teléfono,
  domicilio y persona de contacto. El administrador puede consultar, crear, editar y desactivar
  registros; la desactivación no elimina historial y cada cambio produce auditoría sin duplicar
  teléfono ni domicilio dentro del evento.
- `PRD-FR-211`: El modal de cobro debe respetar el tipo de pedido seleccionado previamente y no
  volver a solicitarlo. Sólo para pedidos a domicilio puede asignarse un repartidor activo de la
  misma sucursal. Al crear el pedido desde POS o al aceptar una intención del menú digital, la
  asignación conserva un registro inmutable con repartidor, pedido, cliente, domicilio de entrega,
  total, número de líneas, cantidad de productos, moneda, actor y fecha. Un pedido a domicilio ya
  aceptado y todavía no despachado puede recibir su primera asignación desde el detalle de Pedidos;
  repetir la misma selección no duplica historia y una selección distinta no sobrescribe la
  asignación existente. Administración permite consultar este historial por repartidor.
- `PRD-FR-212`: El POS debe ofrecer **Checador** entre **Pedidos** y **Administración**. Al abrirlo
  muestra la hora actual y solicita únicamente la clave del empleado. La clave se valida contra un
  identificador laboral de exactamente seis caracteres alfanuméricos, normalizado a mayúsculas y
  asignado de forma única a una sola persona en toda la organización, sin importar si pertenece al
  catálogo de Usuarios o al de Repartidores. Este código no sustituye el UUID técnico interno. Una
  clave inexistente, con formato inválido o perteneciente a un registro inactivo no genera checada.
  Cada checada conserva de forma inmutable persona, tipo de catálogo, sucursal,
  actor, hora UTC y día local de la sucursal. Se permiten como máximo dos checadas por persona y día
  local: con una sola, el reporte la muestra en azul; con dos, muestra la primera en verde como
  entrada y la segunda en rojo como salida. Dentro de Administración de sucursal, un actor con
  `branch.staff.read` puede consultar el reporte y filtrarlo por código de empleado, día o mes y
  sucursal, siempre dentro de su alcance autorizado. Todo Usuario o Repartidor nuevo requiere su
  código; los registros existentes sin código se conservan, pero no pueden usar el checador hasta
  que un administrador les asigne uno.
- `PRD-FR-214`: En la cuadrícula del POS, una tarjeta de producto concreto sin fotografía utilizable
  debe usar un fallback visual compacto y un nombre legible de hasta tres líneas. Una tarjeta con
  fotografía conserva su imagen, texto alternativo y tratamiento actual. El selector previo de una
  categoría (por ejemplo, Tamaño Chica/Grande) no es un producto concreto y conserva su apariencia
  y conducta. Este ajuste de presentación no cambia selección, precio, carrito, complementos ni
  ningún contrato de venta.
- `PRD-FR-229`: El catálogo POS debe guiar la captura en etapas progresivas: grupos fijos de menú,
  categorías, selector previo de categoría cuando aplique, productos concretos y compositor de
  modificadores. Al avanzar, la etapa anterior queda disponible como contexto compacto para cambiar
  o regresar, sin competir visualmente con la etapa actual. Elegir un grupo fijo reinicia el flujo
  transitorio; cambiar categoría u opción y confirmar una personalización preservan carrito y
  búsqueda conforme a sus contratos vigentes. Los modificadores se muestran por grupos como pestañas
  grandes y sólo las opciones de la pestaña activa se presentan a la vez. El POS comunica si cada
  grupo es Obligatorio u Opcional y sus límites existentes; sólo habilita Agregar al pedido cuando
  todos los mínimos ya se cumplen. Un producto sin modificadores se agrega directamente. Esta
  presentación no cambia catálogo, precios, reglas operativas, selección de modificadores, carrito,
  pedido ni contratos API.

### 4.17 POS-CASH-OPS-001 — operación de caja, cuentas y perfiles acumulativos

**Estado documental:** Decisiones de producto aprobadas el 2026-08-10. `PCO-001` completó la
transición de autorización, perfiles y alcance. `PCO-002` completó el catálogo corporativo
versionado de conceptos y su lectura efectiva. `PCO-003` implementó y activó el ledger de
depósitos/retiros, compensaciones y efectivo esperado. `PCO-004` implementó y activó el cierre
operativo separado del corte, los snapshots históricos y el monitor trazable. Corte por usuario,
reapertura, venta por insumos/reportes y operación offline conservan sus incrementos separados en el
plan (`PCO-005` a `PCO-008`).

La jerarquía de producto confirmada es acumulativa: **Cajero** vende y registra retiros;
**Cajero jefe** hereda Cajero y maneja caja, modifica pedidos, compras y mermas; **Líder** hereda
Cajero jefe y puede sacar corte por usuario y cancelar pedidos; **Supervisor** hereda Líder y
modifica recetas, consulta venta por insumos, inventario y reporta merma; **Administrador** hereda
Supervisor y consulta reportes de ventas y gastos; **Dueño** tiene acceso total en todas las
sucursales. La herencia describe capacidad de producto: la autorización efectiva se resuelve sólo
por permisos granulares persistidos y alcance, nunca por comparar nombres en la UI.

- `PRD-FR-215`: Debe asignar capacidades acumulativas a los seis perfiles nuevos mediante permisos
  persistidos y alcance. Dueño recibe explícitamente el conjunto completo de permisos persistidos
  vigente en su organización (incluidos permisos corporativos y especializados), además de alcance
  organización/todas las sucursales; no usa wildcard confiado desde cliente ni cruza organizaciones.
  Cajero, Cajero jefe y Líder operan exclusivamente sobre su única sucursal asignada. Supervisor y
  Administrador operan sobre la `active_branch` seleccionada entre los workspaces autorizados conforme
  a `PRD-FR-267`; no obtienen alcance organizacional por su nombre. Todos fallan cerrado si falta una
  asignación/base explícita, activa y válida; una asignación branch `NULL` heredada tampoco autoriza. No elimina los perfiles especializados
  vigentes de cocina, bebidas, empaque, despacho, reparto, inventarios, cuentas por pagar, auditoría
  ni recepción de traspaso. La transición de roles semilla debe ser reversible: el Administrador
  corporativo existente no se convierte silenciosamente en Dueño: el mapeo es individual, explícito,
  reversible y auditable; el rol legacy sigue compatible hasta mapearlo. La asignación o revocación
  de Dueño exige un actor que ya tenga la misma autoridad persistida en la organización. Si no hay
  Dueño, sólo el bootstrap inicial aprobado puede resolver la primera asignación; no se inventa ni
  ejecuta contra datos reales en PCO-001. Un rol con `organization_all_permissions` conserva alcance de organización:
  no se puede borrar, reducir por reemplazo de permisos ni cambiar a `branch`; su etiqueta puede
  cambiarse sólo por un actor con la misma autoridad y nunca define autorización. Crear un rol
  organizacional u otorgarle el permiso ordinario `access.organization.all_branches` no crea la
  concesión dinámica ni equivale a Dueño. El bootstrap inicial aprobado es una operación de
  mantenimiento sin endpoint HTTP, explícita y única: recibe organización, actor operacional y
  procedencia, y acepta únicamente los dos correos configurados como entrada
  `aniacuestas@gmail.com` y `mangoex@gmail.com`. Sólo puede asignar el rol con grant persistido a
  usuarios ya existentes y activos de esa organización; la precondición verificada por lectura indica
  que ambos conservan Administrador corporativo legacy, que el bootstrap preserva sin convertir ni
  borrar. No crea cuentas, contraseñas, organizaciones ni roles,
  y rechaza ausencia, duplicidad, mezcla de organización, asignación parcial o Dueño preexistente no
  aprobado. La ejecución es atómica y el rerun idéntico devuelve resultado estable/auditado sin nueva
  asignación. Un rechazo revierte primero toda escritura pendiente del llamador y persiste sólo su
  auditoría de denegación. La migración no ejecuta el bootstrap ni lee datos reales.
  El mapeo individual usa `PENDING -> MAPPED -> REVERSED`, con snapshot de roles sin PII,
  idempotency keys por etapa y auditoría. Aplicar agrega el perfil destino sin borrar especialidades;
  aplicar falla si el rol legacy ya no está asignado exactamente en la sucursal capturada en el
  snapshot. Revertir sólo retira la asignación exacta
  (perfil y sucursal) creada por el mapping; si fue retirada o reasignada, falla sin marcar
  `REVERSED`. Un actor inexistente, inactivo o de otra organización es denegado sin confirmar
  escrituras ajenas y genera auditoría en la organización objetivo; actor inexistente se registra
  como `NULL`. Todo dry-run, creación, aplicación o reversión de mapping exige primero que la
  organización exista y esté activa; de lo contrario responde
  `profile_transition_organization_invalid` sin mapping ni auditoría. El replay concurrente compara
  payload/procedencia completos antes de responder.
  Ninguna operación convierte automáticamente
  Administrador corporativo legacy en Dueño.
- `PRD-FR-216`: Debe registrar depósitos y retiros manuales de efectivo durante turno abierto, con
  tipo, concepto de catálogo versionado, referencia obligatoria y evidencia obligatoria para todo
  movimiento manual.
  Cada movimiento es append-only, idempotente, auditable y se corrige sólo mediante compensación;
  se incluye una vez y de manera determinista en el efectivo esperado. La inferencia actual define
  retiro como retiro manual de efectivo con turno abierto. El Dueño administra conceptos; el actor
  sólo puede seleccionar un concepto efectivo devuelto por backend; nunca puede
  inventar texto o código. Una compra en efectivo se clasifica una sola vez como retiro por su
  documento/razón y no puede duplicar el efectivo esperado.
  `PCO-002` cubre la precondición de catálogo: crear la identidad inmutable de un concepto,
  publicar nuevas versiones con vigencia, archivar sin borrar historia y consultar desde backend la
  versión efectiva por tipo y fecha. No habilita todavía `POST /cash/movements`, compensaciones ni
  efectivo esperado; esas operaciones pertenecen a `PCO-003`. PCO-003 exige que el cliente envíe
  sucursal/caja, tipo, concepto, importe positivo en centavos, referencia y una o más referencias de
  evidencia; el backend deriva actor, organización, turno `OPEN`, versión efectiva, snapshot y signo.
  Sólo Dueño puede compensar y la compensación es única, exacta, opuesta y enlazada al original. Las
  compras en efectivo y sus cancelaciones usan el mismo ledger sin requerir un concepto manual y sin
  crear un segundo término contable. El POS debe exponer al Dueño una acción de compensación sobre
  originales elegibles, pedir sólo motivo y evidencia, mostrar el vínculo original-compensación y
  refrescar ledger y efectivo esperado después de crear o compensar. Un actor sin
  `cash.movement.compensate` no ve ni puede invocar esa acción. PCO-003 no declara éxito offline ni
  cambia cierre/corte.
- `PRD-FR-217`: Debe permitir consultar cuentas/pedidos por turno, día, caja, sucursal y tipo de
  servicio, buscar folio o cliente y abrir un detalle histórico con snapshots de líneas, cantidades,
  productos y pago. La reapertura de una cuenta se limita inicialmente a solicitud, autorización y
  enmienda auditables. Un pedido pagado, cerrado o con producción iniciada permanece sólo lectura
  hasta solicitud de Cajero jefe o superior, autorización de Dueño y aplicación auditable/
  compensatoria conforme a invariantes; no se habilita reapertura implícita. `PCO-005A` entrega la
  consulta, solicitud y decisión sin mutar pedido, pago, inventario, producción, cierre o snapshots;
  incluso una solicitud aprobada conserva la aplicación cerrada con
  `order_reopen_policy_pending`. Conforme a `SDD-ADR-027`, `PCO-005B` habilita
  `APPROVED -> APPLIED` mediante una corrección enlazada y append-only: la cuenta, pago, snapshot,
  turno y corte originales no se reescriben. Dueño aplica la imagen exacta; Python deriva el delta
  financiero y productivo. Delta positivo crea cargo adicional, delta negativo reembolso y delta
  cero sólo conciliación. Producción `PENDING` puede liberar/reemplazar, `IN_PROGRESS` bloquea y una
  reducción `COMPLETED` exige `waste|recovery`; las adiciones crean reserva y tarea nuevas. Toda la
  aplicación es atómica, idempotente y auditable.
- `PRD-FR-218`: Debe permitir abrir, consultar y cerrar operativamente turnos, y separar ese cierre
  del corte final. Apertura y cierre son comandos idempotentes; el cierre transaccional conserva
  `OPEN -> CLOSING -> OPERATIVELY_CLOSED`, actor y resumen congelado, sin aceptar efectivo contado,
  esperado o diferencia y sin crear un corte. Debe proveer un monitor de ventas por periodo UTC,
  turno/caja, categorías o familias y tipo de servicio, con importes en centavos, impuestos,
  descuentos/cortesías, conteos y drill-down trazable hacia operaciones. El backend Python calcula
  los agregados desde pagos confirmados y snapshots históricos de líneas; cada indicador financiero
  distingue monto conocido y número de operaciones sin dato canónico, sin consultar el catálogo
  vigente, inferir IVA ni sustituir faltantes por cero. Filtros por estación, salida a
  pantalla/impresora/Excel y formato especial de folio/nota de consumo son candidatos visuales del
  video, no requisitos confirmados. La UI sólo convierte el día local cuando ya tiene una sucursal
  autorizada con zona horaria válida; el API recibe límites UTC con zona y rechaza periodos ingenuos.
  Las listas y drill-down usan límites de 1 a 100 y cursores opacos, estables y estrictamente
  validados. La migración histórica falla cerrada si no puede conservar una moneda ISO de tres letras
  coherente entre pago y pedido; nunca inventa una moneda para publicar una venta. Como excepción
  exclusiva de lectura histórica de `0038`, un pago confirmado cuyo pedido conserva el código legado
  exacto `takeaway` se proyecta como `takeout` en el snapshot sin modificar el pedido. Las rutas y
  comandos vigentes aceptan únicamente `dine-in|takeout|delivery`; cualquier otro valor histórico
  bloquea el preflight.
- `PRD-FR-219`: Debe realizar corte por usuario con autorización, alcance inequívoco por cajero,
  caja, turno y periodo, efectivo contado, efectivo esperado, diferencia/tolerancia configurada,
  reporte inmutable, historial y eventual reapertura sólo compensatoria. Debe impedir cortes
  concurrentes, duplicados o periodos solapados sobre una misma operación y nunca contar una
  operación dos veces. Una operación asociada a un corte `FINALIZED` nunca se reasigna a otro corte,
  aun si aquél recibe reapertura/compensación; ésta crea artefactos enlazados sin liberar la asociación.
  Periodo/día operativo se almacenan UTC y se presentan en zona local; la zona, tolerancia,
  autorizador del baseline PCO-006 es Líder o superior dentro de sucursal asignada;
  CORTE-CIEGO-001 precisa captura, finalización y lectura mediante PRD-FR-289..295:
  finalizan encargado (Líder) o Dueño, sin elevación automática por jerarquía de roles.
  Sólo Dueño reabre por compensación.
  La tolerancia inicial es cero centavos; una excepción futura por sucursal requiere autorización de
  Dueño.
- `PRD-FR-220`: Debe permitir a Supervisor y perfiles superiores consultar venta por insumos dentro
  de su alcance y a Administrador/Dueño reportes de ventas y gastos según su alcance. El backend
  Python deriva resultados con `Decimal` desde líneas, snapshots y versiones de receta aplicadas;
  una receta actual nunca recalcula una operación histórica. Gastos se derivan de documentos y
  movimientos con clasificación canónica por documento, sin sumar por separado una compra y su retiro
  enlazado; los impuestos se separan. El día operativo usa inicialmente la zona horaria de sucursal,
  de 00:00 a 23:59 local. Admin ofrece una superficie de reportes históricos con selector de una
  sucursal autorizada o, sólo cuando el permiso de esa pestaña tiene alcance organizacional, toda la
  organización. Una sucursal usa su día local; el consolidado histórico organizacional usa un período
  calendario UTC explícito para no atribuir un único huso horario a toda la cadena. React/TypeScript
  sólo presenta el resultado autoritativo.
  Al activar CORTE-CIEGO-001, toda lectura que revele agregados financieros requiere
  PRD-FR-289/300; ni estos perfiles ni el monitor de PRD-FR-218 ni asistentes o
  exportaciones conceden acceso por nombre de rol o por un permiso operativo.
- `PRD-FR-221`: Toda ruta operacional o de mantenimiento debe fallar cerrada. Sembrar catálogos o
  sucursales será una operación interna idempotente y auditada, no una ruta HTTP pública. KDS,
  sincronización y gestión de trabajos de impresión exigirán una identidad humana o de dispositivo,
  permiso/capacidad granular y alcance de organización/sucursal resueltos en backend. La ausencia de
  actor, credencial, alcance o política explícita devuelve denegación sin ejecutar efectos.
- `PRD-FR-222`: Imprimir y reimprimir debe crear un trabajo persistente, idempotente y auditable. Una
  solicitud aceptada sólo confirma que el trabajo quedó encolado; únicamente el acuse verificable del
  agente de impresión puede marcarlo `PRINTED`. Reintentar conserva el trabajo e historial originales,
  crea o reactiva un intento enlazado y nunca presenta éxito si la API no lo persistió. Los totales
  del POS, modificadores, extras y recetas se calculan en Python y React sólo presenta el DTO. Confirmar
  un pago no cierra el pedido: KDS conduce producción hasta `READY` y los comandos idempotentes de
  fulfillment, autorizados por sucursal, realizan entrega y cierre con auditoría.
- `PRD-FR-223`: El sitio web público móvil puede capturar pedidos sin autenticación de empleado, pero
  debe resolver la sucursal desde una clave pública opaca configurada en servidor, exigir
  `Idempotency-Key`, validar catálogo, disponibilidad, cantidades y precios en backend Python, y
  persistir exactamente una intención canónica. Nunca aceptará un UUID interno de sucursal como
  autoridad ni fabricará folio o éxito ante rechazo, timeout o indisponibilidad.
  Un actor autenticado con `orders.create` y alcance de sucursal puede rechazar de forma terminal
  una intención pendiente, con versión esperada, idempotencia, motivo y auditoría, sin crear pedido
  ni efectos operativos. `EXPIRED` permanece reservado: este alcance no define TTL ni expiración
  automática.
- `PRD-FR-224`: Una intención pública aceptada debe entrar al mismo dominio de pedidos, reservas,
  producción, eventos, auditoría y outbox que el resto de los canales. La captura pública no crea,
  elige ni reutiliza turnos de caja y no confirma pagos. Si la política operativa exige revisión, la
  intención queda `PENDING_REVIEW` hasta que un actor autorizado de la sucursal la acepte; sólo esa
  transición puede crear el pedido operativo y su reserva exactamente una vez.
- `PRD-FR-225`: Debe generar automáticamente el reporte de conciliación y corte diario de sucursal
  (corte Z extendido, desglose multicanal de cobros y partidas de egresos, cálculo de balance y
  sobrante/faltante) a partir de turnos y movimientos reales. El saldo agrupa los turnos abiertos
  en el día local y su ledger completo; un cierre usa su snapshot inmutable. La actividad por fecha
  de evento se presenta por separado, con límites [medianoche local, siguiente medianoche local)
  convertidos a UTC desde la zona IANA de la sucursal. Contado y diferencia permanecen nulos,
  con estado Pendiente de arqueo, hasta existir conteo físico explícitamente vinculado a la misma
  población completa. Apertura, cierre operativo y cortes parciales por usuario no equivalen a
  arqueo; cero contado real sí es un conteo. Requiere dashboard.read y alcance de sucursal.
- `PRD-FR-226`: Debe permitir a Administradores corporativos y Dueño consultar el consolidado multi-sucursal
  diario y mensual sin solapamiento entre días, persistir de forma inmutable en base de datos
  (`reconciliation_audit_logs`) el estado de auditoría gerencial con notas y revisor, y exportar el
  libro de cálculo en Excel (.xlsx) con el formato oficial de Kiwi protegido por RBAC. Consolidado
  y Excel separan saldo por apertura de turnos y actividad calendario; si algún turno carece de
  arqueo equivalente, el total contado y su diferencia permanecen nulos. La revisión gerencial
  no certifica un conteo físico. El alcance “todas” agrega únicamente sucursales activas autorizadas;
  una sucursal inactiva conserva su historia pero no invalida ni participa en el consolidado vigente.
  D-01/D-02 aprobadas el 2026-10-09 mediante «Adelante».
- `PRD-FR-227`: Debe proveer una interfaz web responsiva de autoservicio para clientes móviles
  (`apps/mobile-web`) y endpoints públicos de consulta de catálogo y captura de pedidos en línea
  (`/api/v1/public/*`), asignando precios vigentes de catálogo sin fallbacks artificiales y registrando
  dirección de entrega o retiro. Conforme a ADR-031, la captura pública persiste una intención
  idempotente y no crea, selecciona ni reutiliza turnos de caja; sólo una aceptación autenticada puede
  crear el pedido operativo.
  El cliente debe poder seguir su solicitud persistida y, después de la aceptación, su pedido
  operativo desde el menú móvil. El seguimiento distingue confirmación, preparación, listo,
  salida y entrega según modalidad; conserva estados de rechazo, cancelación, fallo y devolución.
  Consultar o esconder la tarjeta no cambia el pedido. La consulta pública usa exclusivamente la
  referencia opaca y no revela datos personales, motivos internos ni datos del repartidor.
- `PRD-FR-228`: El Cajero con `orders.create` debe poder abrir **Captura asistida** desde el encabezado
  del POS, escribir o dictar una solicitud en español de México y obtener un borrador revisable que
  proponga cliente, teléfono, tipo de servicio y líneas del pedido usando exclusivamente el catálogo
  efectivo y la sucursal canónica. Aplicar el borrador sólo llena el carrito y los datos editables del
  checkout: nunca crea, cobra, acepta, reserva inventario ni presenta folio. Una coincidencia telefónica
  única puede seleccionar al cliente; cero o múltiples coincidencias requieren confirmación humana.
  Productos, comentarios o modificadores ambiguos/no disponibles permanecen sin resolver y no se
  sustituyen ni inventan. Si el producto exige tamaño, pan, aderezo u otro grupo obligatorio, la
  captura debe formular una pregunta concreta y ofrecer únicamente opciones efectivas de la sucursal;
  no puede aplicar la línea hasta satisfacer todas las cardinalidades. El cajero puede corregir o
  descartar todo antes de usar el checkout canónico. El acceso visual se presenta como un botón de
  icono de persona, con nombre accesible pero sin texto visible en el encabezado. El dictado puede
  continuar internamente hasta 3000 ms de silencio desde el último resultado, incluso si el navegador
  corta una sesión técnica; Detener, cerrar o un fallo permanente lo cancelan de inmediato. Reiniciar
  Dictar agrega texto sin duplicar resultados ni reemplazar una corrección manual.
- `PRD-FR-230`: El Administrador corporativo con `catalog.manage` debe poder abrir desde el
  encabezado de Admin un asistente de inteligencia artificial exclusivo del backoffice. El
  asistente consulta conocimiento canónico sobre organización, catálogo, pedidos, recetas,
  inventario, caja, permisos, auditoría y operación, y debe identificar las fuentes usadas sin
  presentarse como autoridad del dominio. Para configuración sólo puede preparar una propuesta
  revisable de una acción por vez: crear o actualizar producto, crear insumo, crear grupo u opción
  de modificador, o versionar receta usando productos, grupos, insumos y unidades existentes.
  En consultas de diagnóstico, **precio de venta**, **precio de compra** y **costo promedio** son
  conceptos distintos: el primero corresponde a la versión vigente del producto; el segundo, a una
  presentación activa del insumo y su historial de proveedor; el tercero, al estado contable por
  sucursal, almacén e insumo después de recepciones confirmadas. Una solicitud ambigua como
  “insumos sin precio” debe pedir al usuario que elija el concepto y no puede inferirlo, mezclar
  productos con insumos ni entregar como resultado identificadores internos sin etiqueta legible.
  La aclaración debe continuar dentro de una conversación visible y acotada: una respuesta breve
  como “de compra” se interpreta sólo contra la pregunta pendiente autenticada, sin exigir que el
  usuario reformule la solicitud completa. Para insumos ofrece únicamente precio de compra y costo
  promedio; no ofrece precio de venta de producto como una salida ejecutable. Cada turno conserva
  sucursal, actor y propuesta padre, revalida permisos contra la sucursal solicitada y nunca concede
  autoridad de escritura. Cada padre admite un solo seguimiento; las respuestas previas del usuario
  necesarias para una aclaración genérica viajan como contexto efímero acotado, no se persisten, y
  cerrar el modal termina esa sesión visible. Cada seguimiento usa una clave idempotente para poder
  recuperar el mismo hijo si la respuesta HTTP se pierde, sin volver a consumir el padre.
  Un diagnóstico explícito sólo se responde cuando la proyección canónica de ese concepto y alcance
  está habilitada; de lo contrario queda `DRAFT` con una explicación, sin propuesta aplicable. Las
  proyecciones habilitadas de precio de compra y costo promedio deben calcularse en Python, devolver
  sólo estado faltante, nombre, SKU, unidad y alcance, y nunca exponer al proveedor de IA importes,
  existencias, proveedores, movimientos o historial de compras. Consultar costo promedio exige
  `inventory.read` para la sucursal seleccionada. Ambos diagnósticos exigen una sucursal explícita y
  respetan `catalog_scope/source_branch_id`. Precio de compra revalida la autoridad canónica
  `purchases.read`, cuya compatibilidad vigente admite `catalog.manage`; costo promedio revalida el
  grant independiente `inventory.read` al crear, consultar o revisar la respuesta persistida.
  Valores materiales como nombre, SKU, precio, cantidades y cardinalidades deben proceder de la
  solicitud humana; datos faltantes se preguntan y nunca se inventan. Una propuesta lista dirige a
  la pantalla administrativa correspondiente, muestra estado actual, valor propuesto, advertencias
  y fuentes, y no modifica nada hasta que un usuario autorizado la acepte explícitamente. Aceptar
  vuelve a resolver identidad, permisos, alcance, expiración y fingerprint del catálogo, y delega
  al servicio canónico de la acción con idempotencia y auditoría. Rechazar o expirar no escribe
  configuración. El MVP excluye órdenes, pagos, caja, compras, movimientos físicos de inventario,
  producción operativa, usuarios, roles y cualquier borrado o archivado automático.
  Hasta que exista evidencia vigente de que sus respuestas se sustentan en las proyecciones
  canónicas autorizadas, el acceso frontend permanece suspendido mediante una compuerta separada,
  deshabilitada por defecto. En ese estado Admin no muestra el disparador, no monta el diálogo y no
  abre una revisión por `admin_ai_proposal`; el avatar de perfil conserva su funcionamiento. La
  suspensión no habilita acceso directo a tablas ni amplía el contexto permitido al proveedor.

- `PRD-FR-231`: La ruta pública `/` debe presentar la portada institucional de Kiwi Natural en
  navegadores de escritorio y redirigir los accesos identificados como teléfono a `/menu/` antes de
  cargar el video u otros recursos pesados de la portada. La selección de presentación no concede
  autenticación ni cambia el comportamiento de `/admin/`, `/pos/`, `/kds/`, `/menu/`, `/api/` o los
  health checks. La respuesta de la raíz debe impedir mezcla de variantes por caché y la portada debe
  usar enlaces relativos para conservar el mismo destino bajo cualquiera de los dominios públicos.

### 4.18 ADMIN-RETRO-001 — administración inspirada en el sistema de referencia

- `PRD-FR-237`: La aplicación `admin-web` debe conservar la imagen moderna, clara y minimalista
  de Kiwi: superficies claras, tipografía legible y bordes discretos. En la fase visual actual,
  POS, Administración, KDS y móvil usan blanco, gris y negro con tipografía formal de sistema;
  los acentos de marca quedan pendientes de definición. Las selecciones conservan texto,
  iconos y contraste. En el catálogo POS los nombres se centran y pasan a renglones de palabras
  completas; los grupos y opciones de complementos usan tarjetas grandes de proporción cuadrada.
  Esta base compartida no cambia dependencias, contratos ni cálculos. La
  familiaridad con el sistema anterior se obtiene mediante el flujo, barras de herramientas,
  pestañas y tablas con selección explícita, sin reproducir su apariencia retro.
  Debe conservar rutas, sesión, permisos y sucursal canónica. La apariencia incluye login,
  navegación, catálogos y diálogos administrativos y no modifica las aplicaciones POS, KDS,
  móvil ni el sitio público. Éxito, error, selección y estado deshabilitado se distinguen por
  texto, icono y contraste; no dependen sólo de colores. Debe funcionar con teclado, foco visible,
  zoom y vista estrecha sin perder acciones ni campos.
  El menú principal termina con Administración, Agentes y Punto de Venta POS, en ese orden.
  Agentes sustituye el nombre Panel Principal y conserva su destino actual; el cambio de nombre
  no activa nuevas capacidades de agentes ni modifica permisos.

- `PRD-FR-238`: Administración corporativa debe configurar dos órdenes independientes de
  categorías para su consulta administrativa y su impresión de catálogo. Los dos órdenes son
  corporativos, incluyen categorías activas y conservan estado cuando se modifica el otro.
  No alteran los cinco grupos fijos del POS ni el orden de tareas KDS o comandas de pedidos.
  La impresión administrativa debe usar la prioridad de impresión, identificando su propósito.
- `PRD-FR-239`: Un actor autorizado para versionar recetas debe poder seleccionar varios
  productos del mismo alcance y aplicarles una composición común como nuevas versiones,
  previa vista de diferencias y confirmación. Se exige la versión activa esperada de cada
  destino. La operación es atómica e idempotente; un destino inválido o modificado cancela
  todo el cambio. No modifica recetas históricas, pedidos, reservas, existencias ni costos
  contables; cantidades, merma y cálculos siguen la autoridad Python vigente.
- `PRD-FR-240`: Administración debe permitir a un actor con `catalog.manage` y acceso a la
  sucursal configurar por insumo umbrales mínimo y máximo en unidad base para su almacén.
  Ambos son no negativos y máximo no menor que mínimo; se pueden retirar sin cambiar stock.
  La consulta autorizada de inventario compara esos umbrales con la existencia teórica canónica
  del libro de movimientos, identifica Bajo mínimo, En rango y Sobre máximo y muestra cantidad,
  unidad y fecha de consulta. La igualdad pertenece al rango. Sin configuración se muestra
  Sin umbrales. Las alertas se consultan dentro de Admin, sin mensajes externos ni reposición
  automática. No modifica ledger, reservas, costo promedio o política de venta.
- `PRD-FR-241`: Un actor autorizado para consultar recetas debe poder abrir desde un insumo
  sus usos directos en recetas de venta vigentes efectivas para el alcance seleccionado,
  identificando producto, versión, cantidad y unidad, con acceso al detalle. La consulta debe
  respetar organización y sucursal y la precedencia de receta local sobre central. No incluye
  históricos, dependencias indirectas ni costos sin el permiso correspondiente. La ausencia
  de usos se diferencia de un error de lectura.

- `PRD-FR-242`: Administración debe definir combos de componentes fijos como una composición
  versionada de productos vendibles y cantidades enteras positivas de unidades de producto.
  Las cantidades fraccionarias de insumos se expresan en sus recetas exactas. El combo conserva su propio
  precio vigente canónico; no suma ni distribuye precios de componentes. Al aceptar un pedido se
  congelan composición, cantidades y recetas efectivas, se reserva el consumo de los componentes
  y se generan tareas para sus estaciones conforme a BDD-SC-004. Preparación, edición y cancelación
  usan esos snapshots y las compensaciones existentes, sin doble consumo ni modificación histórica.
  Empaque espera todas las tareas necesarias. Este alcance no incluye combos anidados,
  sustituciones ni elecciones de componentes. Versionar la composición no altera pedidos previos.
  La operación local y la sincronización conservan la misma identidad y semántica del pedido.
  Entrega acordada el 2026-09-18: ADMIN-RETRO-001 cubre administración y operación online;
  pedidos offline y su sincronización se retomarán como incremento separado tras probar esta entrega.

### 4.19 ADMIN-PROD-001 — alta confiable y verificable de productos

- `PRD-FR-243`: Un Administrador corporativo con `catalog.manage` debe crear o actualizar la
  configuración canónica de un producto mediante una única intención idempotente. Nombre, clave
  numérica, grupo, subgrupo cuando corresponda, precio vigente, estación operativa, imagen y estado
  deben validarse y persistirse en Python como una sola transacción; un dato inválido, conflicto de
  versión o fallo de asignación no puede dejar producto, precio o subgrupo parcialmente guardados.
  Repetir la misma intención devuelve el mismo resultado y reutilizar su clave con otro contenido
  falla sin escribir. La actualización conserva versiones históricas de precio y no crea una nueva
  versión cuando el importe no cambia. La interfaz no puede presentar como editable ni confirmar
  como guardado un campo que carezca de contrato y persistencia canónicos.

- `PRD-FR-244`: La administración de Productos debe conservar el recorrido familiar de lista,
  detalle y barra de acciones, pero organizar la captura en etapas comprensibles y accesibles. Un
  registro nuevo se identifica como **Borrador sin guardar**, nunca recibe una clave aleatoria del
  navegador y sólo muestra valores predeterminados procedentes de una política canónica. Las
  estaciones se presentan con etiquetas operativas, pero envían códigos estables del dominio. La
  receta muestra únicamente la versión efectiva obtenida del backend o un estado vacío verificable;
  no usa ingredientes, costos ni márgenes demostrativos. Después de guardar, el administrador puede
  comprobar el producto contra la proyección real del POS para una sucursal autorizada, conocer por
  qué no es vendible y abrir su grupo/subgrupo sin crear pedido ni modificar disponibilidad.

### 4.20 CAT-CLASS-001 — clasificación comercial independiente

- `PRD-FR-246`: La administración corporativa debe asignar a cada grupo una clasificación
  comercial explícita y presentar Clasificación → Grupo → Subgrupo opcional → Producto.
  La clasificación se hereda del grupo; no se captura de nuevo en cada producto ni se deduce de su
  estación operativa. Cambiar clasificación no modifica preparación, impresión, precios, recetas,
  inventario, permisos, disponibilidad ni pedidos históricos. El catálogo inicial aprobado para este incremento es
  Alimentos, Bebidas y Otros; la asignación a grupos reales requiere revisión antes de cargar datos. La administración libre de clasificaciones adicionales queda fuera de este incremento.
- `PRD-FR-247`: La adopción debe conservar la operación online y offline, exigir autoridad
  corporativa con `catalog.manage`, proteger contra actualizaciones concurrentes y reintentos,
  y auditar los cambios. La migración no asigna clasificaciones por estación o nombre sin revisión:
  los grupos existentes quedan pendientes hasta una asignación explícita validada. La activación
  exige cobertura completa, clientes compatibles y reconciliación del catálogo; ante un fallo se
  conserva el último catálogo válido y existe reversión sin borrar historia ni reclasificar ventas
  pasadas. Los datos pendientes no deben desaparecer del POS durante la transición.

### 4.21 RECIPES-UX-001 — continuidad de Producto a Receta

- `PRD-FR-248`: Un usuario con `recipes.manage` debe poder configurar la receta del producto que
  acaba de crear o que ya tiene seleccionado sin abandonar el contexto de Productos ni volver a
  buscarlo. Cuando ese contexto resuelve una sola receta efectiva, la pestaña **Receta** presenta
  inmediatamente el editor canónico, sin una tarjeta ni acción intermedia para volver a elegirla.
  La acción **Guardar y configurar receta** confirma primero el producto mediante su comando
  canónico y sólo después abre esa pestaña para el ID persistido y la sucursal autorizada. La
  pestaña omite campos aparentes sin contrato y conserva el espacio independiente de Recetas para
  administración masiva e historia versionada.

  El editor debe presentar rendimiento con cantidad y unidad, permitir filtrar insumos por nombre,
  capturar la merma como porcentaje y mostrar cantidad bruta y costos como vistas previas claramente
  no autoritativas. Al guardar espera la respuesta versionada del backend, mantiene abierto el
  editor con una confirmación explícita y conserva la captura ante validación, red, idempotencia o
  conflicto. React no decide cantidades, costo, margen, versión ni alcance: Python revalida el
  payload, calcula con `Decimal` y continúa siendo la única autoridad. La ayuda por IA permanece
  opcional y sólo propone un borrador editable.

### 4.22 SR-WORKSPACE-001 — captura documental y configuración relacionada

- `PRD-FR-249`: Admin corporativo y Administración de sucursal deben capturar una nota completa
  con una cabecera y una o más partidas bajo el mismo contrato. Buscar presentaciones y agregar,
  corregir o quitar filas es posible antes de guardar. Guardar crea un solo borrador; confirmar
  recibe todas las partidas atómicamente. Una respuesta perdida debe recuperarse sin duplicar
  documentos. Al seleccionar proveedor, cada partida lista los insumos relacionados y sus
  presentaciones con nombres inequívocos. Cambiar proveedor exige resolver filas incompatibles,
  salvo una excepción urgente explícita conforme a FR-251; cambiar sucursal no reutiliza captura
  ni datos ajenos. Se conservan cancelaciones compensatorias. No se amplía edición de
  borradores persistidos, modalidades de pago, almacenes, fletes, crédito ni importaciones.
  Una nota nueva propone como fecha documental el día vigente de la zona horaria de la sucursal,
  sin sustituir una fecha ya capturada o recuperada. Puede registrar de forma opcional y separada
  el nombre de la persona externa que entrega; ese texto no sustituye al actor interno que crea,
  recibe o confirma. Cada partida ofrece agregar inmediatamente después y quitar mediante controles
  accesibles en el mismo renglón; el último renglón no puede eliminarse. El editor conserva acceso
  por desplazamiento a toda la captura y sus acciones en alturas reducidas. Desde el mismo editor
  documental, el actor autorizado puede subir una foto/imagen, PDF o XML CFDI de nota/factura o pegar
  una lista en papel/texto de las compras realizadas para prellenar cabecera y partidas editables
  conforme a `PRD-FR-275`, marcando conceptos conciliados y pendientes de revisión humana antes de
  guardar o confirmar. La cabecera admite opcionalmente un **descuento general en porcentaje**
  (`0..100`, máximo dos decimales en captura manual) excluyente respecto al descuento individual
  por partida: al capturar un porcentaje mayor a cero se bloquean y limpian los descuentos manuales
  por partida, el descuento se aplica sobre el total bruto de la cuenta (`subtotal + impuestos`) y
  se prorratea proporcionalmente al costo de inventario y costo por unidad base de cada partida.

- `PRD-FR-250`: Las vistas previas de cantidades, conversiones, merma, importes y costos de compras,
  presentaciones, insumos y recetas deben proceder de Python con `Decimal` y fórmulas canónicas.
  React captura cadenas decimales y presenta resultados, sin aritmética de dominio. Un preview no
  persiste ni produce existencias, versiones o caja. Se identifica fuente y vigencia; guardar y
  confirmar revalidan y recalculan. Un resultado ausente, fallido u obsoleto no constituye costo
  confirmado ni habilita una operación por sí mismo.

- `PRD-FR-251`: La ficha de insumo/presentaciones distingue insumo base, empaque, proveedor,
  equivalencia autorizada, precio informativo y costo promedio contable del almacén. Un alta
  contextual autorizada desde compras vuelve al mismo borrador; cancelarla conserva la captura.
  Catálogo y recepción son comandos independientes: crear presentación no recibe inventario.
  Proveedor inválido o ausente no se sustituye silenciosamente. Una compra urgente puede activar
  **Compra excepcional con presentación de otro proveedor**, exigir un motivo explícito y usar una
  presentación canónica activa de otro proveedor sólo como referencia de insumo, empaque y
  conversión. La excepción queda congelada y auditada por partida, no crea ni modifica la relación
  de catálogo ni atribuye al proveedor de catálogo el precio pagado al proveedor real. Sin la
  casilla o sin motivo, la incompatibilidad se rechaza sin efectos. Cero explícito no se reemplaza
  por una tasa/precio predeterminado ni se inventa una equivalencia faltante. El servidor valida
  todas las relaciones y Python conserva la autoridad de cálculos y recepción.

- `PRD-FR-252`: Configuración de compuesto conserva grupos ordenados, mínimos, máximos, incluidos y
  recargos vigentes, diferenciando comentario, insumo adicional, componente consumible y combo fijo.
  Copiar una configuración seleccionable completa a otro producto es explícito, atómico,
  idempotente y versionado, con revisión de destino/dependencias. No admite autorreferencias,
  componentes incompatibles o anidamientos prohibidos ni reescribe snapshots históricos. La
  confirmación humana autoriza reemplazar únicamente grupos/opciones seleccionables del destino;
  no copia precio base, receta, combo fijo ni disponibilidad.

### 4.22 POS-CAJERO-001 — operación de caja familiar y clara

- `PRD-FR-253`: El POS presenta sólo **Recoger en caja** y **Domicilio**, sin mesas. Recoger
  conserva dos modalidades explícitas: **Cobrar ahora** usa el contrato `dine-in` vigente y
  **Cobrar al entregar** usa `takeout`. El pedido nuevo inicia como recoger con cobro al entregar;
  en esa modalidad el modal de confirmación muestra los métodos de pago como opcionales (permite
  confirmar directo sin elegir método, o seleccionar/desmarcar uno si el cliente lo indica),
  mientras **Domicilio** y **Cobrar ahora** conservan el método requerido. Cambiar esa modalidad no
  modifica una orden confirmada. La cuenta, total y siguiente acción
  permanecen visibles. Se mantienen los cinco grupos, favoritos y categorías/opciones; la búsqueda
  puede encontrar productos concretos desde cualquier nivel sin eludir sus complementos. Cada
  sugerencia de venta cruzada para el cliente seleccionado puede descartarse individualmente y el
  bloque completo puede cerrarse desde su encabezado, sin alterar el carrito, el total ni el pedido.
  Agregar un producto desde la sugerencia también la oculta; los descartes individual y global se
  conservan durante la captura vigente aunque se vuelvan a solicitar recomendaciones y se reinician
  al cambiar o limpiar el cliente.
- `PRD-FR-254`: Cada línea permite cantidad entera positiva, eliminación previa a confirmación y
  nota de cocina de hasta 500 caracteres. Los complementos obligatorios aparecen primero y no
  pueden omitirse; extras indican recargo. Recuperar o editar conserva notas y selecciones por
  línea. La enmienda mantiene ID y versión y no ofrece editar cliente/domicilio si el comando no
  soporta esos campos. No se fusionan variantes personalizadas perdiendo instrucciones.
- `PRD-FR-255`: **Dejar en espera** conserva un borrador completo en este navegador, identificado
  por usuario autenticado, sucursal, caja y transporte operativo. Navegar o recargar conserva la
  captura activa. Borradores no son órdenes, no reservan inventario, no imprimen y no generan pagos
  ni tareas. Recuperar vuelve a cotizar/validar con Python; un total guardado nunca autoriza cobro.
  Cerrar sesión limpia los borradores locales; un contexto distinto no puede recuperarlos. Fallo de
  almacenamiento informa y no muestra un guardado exitoso. Un intento de confirmación incierto
  debe recuperarse antes de permitir tratar esa captura como otra venta.
- `PRD-FR-256`: Pedidos inicia en la pestaña **Todos** filtrado automáticamente al **día de hoy**
  en la zona horaria IANA de la sucursal activa; **Limpiar filtros** vacía el campo Día para consultar
  todo el historial, y la pestaña **Programados** omite el filtro de fecha de creación de hoy para no
  ocultar programados previos. Muestra separadamente estado operativo y pago; `ACCEPTED` con tareas
  pendientes significa **Cocina pendiente**, no producción iniciada. El detalle muestra teléfono,
  domicilio, referencias, instrucciones y personalizaciones desde los snapshots históricos
  canónicos, con compatibilidad legacy. Método previsto, pago confirmado y entrega son distintos.
- `PRD-FR-257`: Cobrar abre una confirmación dedicada con total vigente Python y método realmente
  recibido. En efectivo, **Importe recibido** y **Cambio** provienen de cálculo exacto Python; un
  importe insuficiente o inválido bloquea confirmar. El pago permanece por el total exacto del
  pedido; recibido/cambio no incrementan ventas ni generan un segundo pago. Reintentos preservan
  la identidad del comando y una respuesta incierta se recupera antes de repetir. La modalidad de
  cobro de FR-208 y la atribución al turno abierto vigente permanecen.
- `PRD-FR-258`: Confirmar un pedido con pago diferido indica que pasa a cocina (KDS) y queda por
  cobrar; recuperar no lo reenvía. Impresión en cola no se presenta como impresión completada.
  Despachar/entregar sólo se ofrece con `orders.fulfill` y las transiciones existentes; cancelar
  mantiene `orders.cancel` y compensaciones existentes, sin añadir un botón nuevo en este paquete
  hasta verificar concurrencia frente a pago/cocina. Cajero no recibe permisos adicionales.
  No se incorpora tarifa de entrega ni pago mixto sin especificación funcional independiente (actualizado posteriormente por MIXED-PAY-001 en PRD-FR-305..308).

### 4.23 UIX-USABILITY-001 — densidad visual configurable del catálogo POS

- `PRD-FR-259`: Un usuario con `admin.manage` debe configurar por sucursal si el área central del
  POS muestra iconos/imágenes de grupos, subgrupos y productos. El valor predeterminado es mostrar
  visuales. Al ocultarlos, los nombres centrales aumentan de tamaño y conservan selección,
  favoritos, precios y accesibilidad. Los iconos de la barra superior de clasificaciones siempre
  permanecen visibles. La preferencia se persiste y audita en servidor; un cliente sin el nuevo
  campo conserva el comportamiento vigente y un gateway existente debe aceptar su incorporación
  aditiva al renovar el catálogo offline.
- `PRD-FR-260`: El menú superior del catálogo POS debe distinguir **Todo**, **Alimentos**,
  **Bebidas**, **Otros** y **Favoritos** mediante etiquetas e iconos legibles en la base clara
  en blanco, gris y negro vigente. El área central conserva superficies claras para grupos,
  subgrupos y productos. Selección, hover y foco usan contraste y bordes junto a `aria-pressed`;
  esta presentación no modifica clasificación, disponibilidad, favoritos, precio ni carrito.

### 4.24 MODIFIER-SCOPE-001 — modificadores compartidos por alcance de productos

- `PRD-FR-262`: Un Administrador corporativo con `catalog.manage` debe poder crear y mantener una
  configuración de modificadores una sola vez desde **Catálogo y Menú > Modificadores**, asignarla
  explícitamente a uno o más productos activos mediante selección por categoría y producto, y hacer
  que sus cambios posteriores rijan las ventas nuevas de todos los productos todavía relacionados.
  El alcance compartido conserva grupos, orden, obligatoriedad, mínimos, máximos, selecciones
  incluidas, opciones, recargos exactos, instrucciones de cocina y efectos de inventario. Python
  valida el catálogo, las cardinalidades, el precio y los insumos; la escritura es atómica,
  versionada, idempotente y auditada. Retirar un producto sólo afecta ventas futuras y nunca
  reescribe pedidos ni snapshots históricos.

  **Comentarios del pedido**, **Ingredientes adicionales** y combos fijos mantienen sus autoridades
  actuales. Una configuración compartida puede crear grupos de `product_component` para modelar
  combos elegibles y cada producto elegido conserva sus modificadores ordinarios; no se permite una
  segunda profundidad de productos componentes. Un producto interno elegido no requiere precio de
  venta independiente: debe estar activo, disponible en la sucursal y tener receta efectiva; el
  precio comercial continúa siendo el del combo más el recargo configurado en la opción. El
  administrador puede renombrar la configuración o eliminarla de ventas futuras; eliminar archiva
  atómicamente cabecera, relaciones, grupos y opciones, conserva auditoría y snapshots históricos y
  permite reutilizar el nombre visible. Las configuraciones históricas
  por producto permanecen compatibles para lectura operativa e historia, pero **Productos** no
  muestra resumen, enlace, submenú ni editor alterno: el catálogo central es la única superficie
  administrativa visible de modificadores.

  El catálogo offline transporta los sets compartidos, sus asignaciones y opciones de producto con
  una versión aditiva; un gateway que no entiende esa versión debe rechazarla. La venta nunca omite
  grupos requeridos, modificadores hijos, recargos ni consumo por operar sin conexión.

### 4.25 EXP-001 — Gastos operativos sin inventario

Estado: implementado localmente, riesgo R3; evidencia en plan EXP-001. Es independiente de Compras.

- `PRD-FR-263`: Debe existir un catálogo **Conceptos de gasto**, con código, nombre, descripción y
  estado activo/archivado por organización, utilizable por sus sucursales autorizadas. Ejemplos:
  Luz, Renta, Agua, Repartidor, Teléfono, Contador y Basura. No son proveedores ni conceptos de
  movimientos manuales de caja. Se conserva la identidad y el nombre histórico de cada gasto;
  archivar impide nuevas confirmaciones sin borrar registros. Acceso: Dueño administra
  este catálogo; Supervisor, Administrador y Dueño pueden consultar los conceptos para registrar
  gastos dentro de su alcance. No se concede acceso por tener permisos de Compras.
- `PRD-FR-264`: Debe registrar **Gastos** por sucursal autorizada, concepto, fecha del comprobante,
  importe y medio de pago explícito: efectivo, transferencia, tarjeta u otro. Incluye referencia,
  observaciones y evidencia; no exige ni admite vínculos a proveedor, presentación, insumo, almacén
  o receta. Borrador no mueve caja ni integra estadísticas de gastos confirmados. Confirmar efectivo
  exige permiso de retiro y caja/turno OPEN de la misma sucursal, produce un retiro inmutable único
  vinculado al gasto y lo incluye en estadísticas. Los demás medios registran el gasto sin turno ni
  movimiento de caja. Ningún método altera inventario, costos de insumos ni historial de proveedores.
  Acceso: Supervisor o superior registra; Dueño anula confirmados con motivo y
  compensación, sin borrar historia. Una anulación de efectivo exige devolución física acreditada
  y turno original abierto; no simula un reembolso ni cambia un cierre. La funcionalidad registra
  pagos ya realizados: no transfiere dinero bancario, genera deuda, nómina o gastos recurrentes.
- `PRD-FR-265`: Las estadísticas deben distinguir gastos operativos, compras y otros retiros
  históricos, con filtros de periodo, sucursal, concepto y medio de pago. Todo gasto confirmado,
  efectivo o no, cuenta una sola vez como documento; su retiro y depósito compensatorio no se
  suman como otro gasto. Se muestran importe confirmado, anulaciones y neto, más separación efectivo
  y otros medios. Borradores se excluyen. Anulación crea un evento inverso en su fecha, conservando
  el periodo original. Permiso de reportes sigue `reports.expenses.read`; operar gastos no lo concede.
  La conciliación de efectivo sólo incluye movimientos reales de caja, nunca gastos no efectivos.

### 4.26 BRANCH-SCOPE-001 — alcance corporativo y contexto seguro de sucursal

- `PRD-FR-266`: El Administrador debe abrir la configuración de insumos, proveedores,
  presentaciones, recetas, productos y precios con alcance **Todas las sucursales** por defecto. Ese
  alcance representa la definición corporativa heredable por sucursales actuales y futuras, no una
  copia masiva de filas. Cuando la pantalla sólo permite configuración corporativa no muestra un
  selector ni una etiqueta redundante de sucursal; el título y el contenido explican el efecto
  heredable. Sólo una superficie con una excepción local realmente implementada ofrece selector de
  sucursal. Elegirla exige confirmación explícita con su nombre y mantiene un aviso persistente de
  “Sólo esta sucursal” hasta abandonar ese alcance. Nunca se convierte la primera sucursal disponible
  ni `active_branch` en valor predeterminado. Cancelar conserva el alcance corporativo. Cada escritura
  envía un alcance discriminado explícito; un payload ausente, ambiguo o
  incompatible falla cerrado sin guardar. La identidad central de insumos, proveedores,
  presentaciones y productos no se clona: las diferencias locales se representan únicamente en el
  contrato de excepción/versionado autorizado para cada módulo. Una sucursal sin excepción hereda el
  valor corporativo vigente.

### 4.28 CORP-PUR-001 — compra corporativa distribuida

- `PRD-FR-274`: Dueño y Administrador corporativo con permiso organizacional explícito deben poder
  crear una orden de compra corporativa para una sola razón social, proveedor y moneda, con una o más
  partidas y asignaciones exactas hacia almacenes de sucursales activas de esa misma razón social.
  La orden corporativa es un compromiso de abastecimiento: crearla o aprobarla no recibe inventario,
  no modifica costos y no retira caja. Cada recepción es parcial o total, identifica una única
  sucursal y su almacén canónico, muestra insumo/SKU/presentación/unidades y exige cantidad positiva
  explícita y confirmación del destino antes de enviar. Una cantidad vacía no equivale al pendiente.
  No excede lo pendiente y genera movimientos inmutables, costo
  promedio e historial de precio en ese destino. Reintentos y carreras no pueden duplicar ni
  sobrerrecibir. La intención del navegador conserva clave y cuerpo exactos antes del envío; una
  respuesta perdida, recarga o reautenticación permite recuperar la misma intención sin editarla
  ni crear otra mientras su resultado es incierto. Un destino ajeno, inactivo, de otra razón social o cuyo almacén no corresponde se
  rechaza sin efectos. La orden transita `DRAFT → APPROVED → PARTIALLY_RECEIVED → RECEIVED`; sólo un
  borrador sin recepciones puede cancelarse. Una corrección posterior conserva originales mediante
  compensación explícita, nunca edición o borrado. Si parte del insumo ya se consumió, la corrección
  requiere revisión autorizada y un ajuste compensatorio explícito, vinculado al recibo original.
  Las compras directas continúan separadas y ligadas
  a la sucursal activa; efectivo conserva su requisito de caja/turno abierto. El POS no aloja el
  editor corporativo: puede elegir sucursal para operación y abrir Administración, donde se elige
  entre **Compra corporativa** y **Compra de sucursal**. No existe almacén central implícito ni se
  inventan cuentas por pagar, transferencias bancarias o efectos fiscales fuera del documento.
- `PRD-FR-267`: En el POS, Cajero, Cajero jefe y Líder deben resolver exactamente una sucursal asignada
  y no mostrar ni aceptar un selector. Supervisor, Administrador y Dueño deben poder elegir una sucursal
  activa autorizada cuando posean `pos.branch.select`; la respuesta canónica del servidor determina
  `active_branch` y las capacidades efectivas. La selección es sólo contexto temporal de trabajo: no
  reasigna usuarios ni traslada caja, carrito, borradores, pedidos inciertos, concesiones offline,
  caja/dispositivo o datos de otra sucursal. Un turno abierto, comando incierto o concesión offline
  incompatible bloquea el cambio con una razón estable. Sin conexión, el POS permanece fijado a la
  sucursal del bundle firmado y no cambia de sucursal. Toda operación dependiente de sucursal exige
  además el contexto de workspace vigente ligado al actor, sucursal y versión; enviar directamente
  otro `branch_id`, reutilizar un contexto supersedido o operar desde otra pestaña no evita los
  bloqueadores del cambio. Si una respuesta confirmada se pierde o el navegador recarga, el actor
  puede reemitir de forma autenticada un secreto rotado para el mismo contexto vigente, sin guardar
  secretos planos ni revivir autoridad revocada; una versión monotónica impide que una respuesta de
  reemisión tardía reemplace el secreto más nuevo. Al desactivar movilidad, un contexto no base con
  pendientes entra a `recovery_only`: sólo cierra/recupera el estado existente y rechaza operaciones
  nuevas hasta completar el drenado o aplicar corrección hacia adelante. La adopción de una
  organización existente exige retiro verificado de emisores sin registro, confirmado de forma
  explícita por autoridad organizacional protegida. El servidor inicia un drenado conservador de
  dos horas desde esa confirmación; una migración o tabla vacía no acredita preparación. La misma
  intención recupera su acuse sin reiniciar el plazo, y ninguna adopción fabrica versiones legacy.
  Los comandos centrales de pedido, pago y caja se registran antes de enviarse. Un resultado
  incierto se resuelve con evidencia durable del servidor, nunca por una casilla del cliente ni
  por vencimiento. El actor autenticado puede recuperar su acuse mínimo aunque perdió el permiso
  de ejecutar; la recuperación no autoriza nuevos efectos ni expone el contenido financiero.
- `PRD-FR-268`: Supervisor, Administrador y Dueño con `staff.branch.reassign` deben poder reasignar de
  forma explícita un Cajero o Cajero jefe a otra sucursal activa autorizada. La operación recibe la
  versión observada y una clave de idempotencia, bloquea las asignaciones afectadas y cambia en una
  sola transacción todos los perfiles operativos de sucursal del objetivo. Debe rechazarse si el
  objetivo tiene turno abierto, comando incierto o concesión offline vigente; no se presenta como
  aplicada hasta que el backend confirma. La auditoría conserva actor, objetivo, sucursal anterior y
  nueva, versión, motivo y resultado, sin credenciales. Pedidos, pagos, movimientos, cortes,
  inventario, snapshots e historial previo conservan su sucursal original. Una sesión obsoleta queda
  sin autoridad sobre la sucursal anterior desde la siguiente validación online. Toda concesión
  offline nueva se registra con identidad/hash, actor, sucursal, versión, emisión, expiración y
  revocación; emisión, selección y reasignación comparten el mismo lock de autoridad para impedir una
  carrera. Los grants legacy deben expirar o quedar invalidados antes de habilitar la reasignación.

### 4.29 INV-VIEW-001 — consulta administrativa de existencias

Estado: implementado y probado localmente; CI y habilitación productiva pendientes. Complementa
PRD-FR-060..070, PRD-FR-240, PRD-FR-266 y PRD-FR-267; no sustituye sus invariantes.

- `PRD-FR-279`: Un actor con autoridad y permiso organizacional de lectura de inventario debe abrir
  **Existencias** en **Todas las sucursales** activas autorizadas y filtrar una sucursal sin cambiar
  `active_branch`, caja, turno, carrito, workspace POS ni alcance de configuración corporativa.
  Un actor de alcance local sólo consulta su sucursal autorizada. La vista desglosa por insumo,
  unidad base, sucursal y almacén canónico; incluye insumos aplicables sin movimientos con cero,
  búsqueda, filtros y paginación. Distingue existencia teórica antes de reservas, reserva pendiente
  y disponible derivadas del mismo libro, sin alterar fórmulas ni confundirlas con conteo físico.
  No suma insumos o unidades heterogéneos ni calcula valoración monetaria en este incremento.
  Identifica alcance, fecha de consulta y errores; una consulta incompleta nunca se presenta como
  inventario total ni un fallo como cero. El contexto se revalida en el servidor y respuestas
  tardías o datos de otra identidad no sustituyen la consulta vigente.
- `PRD-FR-280`: **Umbrales de existencias** conserva la configuración por insumo, sucursal y
  almacén de PRD-FR-240. Usa un selector administrativo independiente del POS y permite editar sólo
  con permiso vigente, destino explícito y versión esperada; Todas las sucursales es consulta,
  nunca edición masiva. Desde Existencias se abre el destino concreto. La pantalla diferencia
  Sin umbrales de Sin existencia; usa controles compartidos accesibles, cantidades a dos decimales
  y fechas legibles en la zona de cada sucursal, preservando precisión interna y valores sin
  modificar según PRD-NFR-012. No cambia stock, auditoría ni historial al configurar umbrales.

### 4.30 CORTE-CIEGO-001 — decisiones formalizadas, implementación pendiente

Fuente de aprobación: [paquete CORTE-CIEGO-001](implementation-plans/CORTE-CIEGO-001.md),
CC-D01..12 aprobadas por Miguel Gonzalez el 2026-10-21. Esta sección establece el
contrato objetivo; no afirma que el runtime lo cumpla. PRD-FR-289..300 complementan
PRD-FR-005/007/050..058/218/219 y, en su alcance, precisan las autorizaciones anteriores
al activar la política según PRD-FR-299. Mantienen inmovilidad histórica, movimientos
de inventario, reserva al aceptar/consumo al preparar y compensaciones canónicas.
No autorizan código, cambios de cuentas, migraciones ejecutadas ni despliegue.

- `PRD-FR-289`: CC-D01. Dueño accede por defecto al esperado, componentes agregados,
  venta monetaria, diferencias y ticket promedio; un delegado financiero sólo consulta
  bajo concesión explícita, limitada por información/sucursal y revocable. Cajero y
  encargado no reciben esos datos antes ni después del conteo, tampoco indicador de
  cuadratura o alerta financiera. Importe del pedido atendido y declaración propia
  siguen visibles bajo alcance. Administrador/Supervisor no reciben acceso por su
  etiqueta; la delegación no concede correcciones, pagos, permisos ni operación.
- `PRD-FR-290`: CC-D02. Conservar roles existentes, con Líder equivalente a encargado;
  Cajero jefe no hereda esa autoridad. Revisar individualmente permisos efectivos,
  roles combinados, especialidades, compatibilidad legacy y grants generales antes
  de aplicar la política. No retirar facultades indiscriminadamente ni dejar un
  grant general que evada las restricciones. Las excepciones financieras deben ser
  explícitas; ninguna aprobación del paquete asigna personas o sucursales concretas.
- `PRD-FR-291`: CC-D03. Cajero cierra operativamente su turno y captura/confirma el
  conteo. Encargado puede sustituir al ausente con identidad y motivo sin cambiar
  responsable del turno. Sólo encargado o Dueño finaliza; si no están disponibles,
  queda contado, pendiente e ineditable. No se exige distinta persona si el encargado
  capturó por sustitución. Acuse operativo sin esperado/diferencia/cuadratura;
  finalizar no aprueba un faltante. No concede captura inicial al Dueño por inferencia.
- `PRD-FR-292`: CC-D04. Captura MXN por denominaciones configurables sólo por Dueño,
  conservadas en cada conteo; piezas enteras no negativas, total exacto calculado en
  servidor, incluido fondo que permanezca. Débito, crédito, transferencias y plataformas
  habilitadas se declaran por separado con importe y comprobantes/referencias cuando
  corresponda. Vacío no equivale a cero explícito. Borrador editable trazable, revisión
  y confirmación única ineditable; mostrar total propio sin precargar esperado.
  Conteo y custodia son hechos distintos: entrega posterior registra receptor y hora.
- `PRD-FR-293`: CC-D05. Conciliar cada medio sin duplicar efectos. Efectivo esperado
  deriva de fondo más entradas confirmadas menos salidas confirmadas; tarjetas y
  transferencias contra pagos confirmados, sin tratar comprobante no verificado como
  cobro. Separar cobrador real de plataforma/canal y conciliación de depósitos,
  comisiones y liquidaciones posteriores. En pagos mixtos cada parte pertenece a
  su medio. Dinero pendiente del repartidor no entra al cajón: al recibirlo se vincula
  una vez al turno receptor sin reabrir el previo ni duplicar venta/cobro. Cancelar
  no prueba devolución; sólo devolución/compensación confirmada afecta su medio.
  Propinas separadas y sin manejo integrado hasta existir entradas/entregas trazables.
  Fuente insuficiente conserva declaración y pendiente motivado, nunca esperado cero
  supuesto. Puede finalizarse con conciliaciones externas explícitas pendientes;
  resultados posteriores se vinculan sin sobrescribir historia. Operaciones locales
  desconocidas bloquean finalización conforme a PRD-FR-298.
- `PRD-FR-294`: CC-D06. Tolerancia inicial $0.00 MXN por medio, diferencias exactas
  positivas/negativas sin compensarlas entre medios. Cualquier diferencia confirmada
  no cero genera aviso al Dueño; delegado necesita autorización y designación como
  destinatario. La diferencia no bloquea finalizar ni implica aprobarla. Datos
  insuficientes no generan faltante inventado. Cajero/encargado no ven existencia de
  alerta financiera. En fase 3, fallo de canal conserva aviso/reintento sin bloquear
  corte. El umbral no altera diferencias; futuros umbrales/resúmenes necesitan decisión.
- `PRD-FR-295`: CC-D07. Operador reporta error con motivo/evidencia en su alcance;
  sólo Dueño solicita formalmente, decide y aplica corrección, sin segundo aprobador.
  Conservar original, corrección, delta y asociaciones; nunca editar declaración
  confirmada ni duplicar pagos. Si aún está COUNTED se finaliza primero con todas
  sus guardas y después se compensa. Corregir conteo no cambia ledger, venta, pago
  ni retiro; errores de operaciones usan sus flujos canónicos. Lectura delegada
  no concede estas acciones.
- `PRD-FR-296`: CC-D08. Cajero edita/descarta borrador propio con precios y reglas
  del servidor; toda modificación/cancelación tras aceptar, incluso sin pago,
  exige autorización de encargado o Dueño y motivo. Descuentos/cortesías requieren
  esa autorización incluso en borrador. Autorización individual sobre acción y
  contenido exactos, credenciales propias, solicitante/autorizador y antes/después
  auditados; cambio de pedido/contenido requiere nueva autorización, replay idéntico
  no duplica. Sin autorizador queda pendiente. No evade estados ni guardas productivas:
  cancelación permitida tras producir exige merma/recuperación, sin reposición automática.
  Pagos originales inmutables y correcciones/devoluciones por flujos canónicos;
  esta decisión no modifica autoridad de retiros ni amplía comandos offline.
- `PRD-FR-297`: CC-D09. Encargado recibe cantidades contra compra autorizada, parciales
  y diferencias justificadas, sin costos por defecto; precios sólo por concesión
  explícita y limitada. Recepción no concede editar precios, presentaciones,
  conversiones ni catálogo. Cajero/encargado autorizado captura inventario ciego;
  enviar conteo no mueve existencias. Dueño o responsable administrativo expresamente
  autorizado revisa/aprueba ajustes con capacidades separadas; no exige dos aprobadores
  ni personas distintas. Ser encargado o delegado financiero no concede aprobación.
  Ajustes trazables preservan movimientos concurrentes e historia.
- `PRD-FR-298`: CC-D10. Con identidad y autorización offline válidas, gateway permite
  cierre operativo/conteo durable en SQLite y confirmación única con acuse provisional,
  nunca corte definitivo local. Central verifica cierre y todas las operaciones de
  fuentes autorizadas antes de finalización por encargado/Dueño con autoridad vigente;
  cola vacía no basta. Vencimiento bloquea nuevos comandos sensibles sin borrar
  evidencia; no renovar permisos localmente ni prometer revocación instantánea offline.
  Conflictos quedan pendientes sin sobrescribir ni compensar automáticamente. Reinicio,
  reenvío y acuse perdido no duplican efectos. Caída prolongada/gateway caído no amplían
  permisos ni convierten contingencia en corte confirmado. Habilitación sólo con
  recuperación y autoridad verificadas; recorrido no comprobado queda fuera del piloto.
- `PRD-FR-299`: CC-D11. Transición por sucursal entre turnos, primero piloto con fecha
  y versión de política; revisar usuarios y delegaciones individualmente. Concluir y
  sincronizar turnos anteriores y finalizar conteos confirmados por flujo compatible,
  sin segunda captura ni denominaciones inventadas. Pendientes incompatibles posponen
  activación; resolver/agotar concesiones offline anteriores y bloquear clientes
  incompatibles con revalidación de autoridad. Historia inmutable, identificada como
  legacy sin desglose cuando corresponda; nuevas restricciones rigen consulta/exportación
  histórica desde activar. Reversión conserva historia y confidencialidad; fallo del
  piloto detiene ampliación. Sucursal/fecha/activación productiva requieren autorización
  posterior; no se fuerza cierre ni se habilita un turno nuevo por inferencia.
- `PRD-FR-300`: CC-D12. Encargado consulta número de tickets y top 10 por sucursal,
  día, semana y mes; ranking sólo nombres/posiciones, sin cantidades, precios,
  ingresos, costos ni márgenes. Cajero no recibe ese reporte. Conservar definición
  canónica de tickets sin contar reimpresión como venta. Consulta individual:
  Cajero en pedidos que atiende y encargado en su sucursal para seguimiento/autorización;
  sin historial/listados/exportaciones monetarias masivas para sumar ventas. Agregados
  financieros sólo Dueño/delegado según PRD-FR-289. La misma restricción rige API,
  asistentes y descargas. Evitar reconstrucción directa por reportes; no se promete
  impedir estimaciones humanas a partir de importes individuales conocidos.

El envío de alertas pertenece a fase 3; compras sugeridas, márgenes, fidelización y
fiscal no se implementan dentro de fases 0..2. La recepción/inventario/pedidos aquí
precisan permisos colaterales, sin sustituir sus reglas de dominio. El conjunto
de decisiones está cerrado; parámetros técnicos y asignaciones pendientes no son
facultades concedidas (incluida captura inicial por Dueño).

## 5. Requisitos no funcionales

- `PRD-NFR-001 Disponibilidad`: Operación local durante falla de internet.
- `PRD-NFR-002 Consistencia`: No perder ni duplicar comandos.
- `PRD-NFR-003 Rendimiento`: Una sucursal debe soportar 100 pedidos por hora con margen mínimo de 5x.
- `PRD-NFR-004 Latencia local`: Acciones POS críticas menores a 300 ms en red local en condiciones normales.
- `PRD-NFR-005 Latencia nube`: Respuestas API interactivas menores a 800 ms p95, excluyendo proveedores externos.
- `PRD-NFR-006 Seguridad`: Autenticación, autorización por rol y sucursal, cifrado en tránsito y secretos fuera del repositorio.
  - Ninguna acción sensible debe usar un administrador semilla por omisión cuando falte token o actor.
  - Tokens de sesión y perfiles de usuario nunca viajan en query string ni fragmentos. El traspaso
    entre Admin y POS usa un código opaco de un solo uso, con expiración máxima de 60 segundos; el
    fragmento se elimina antes del canje y el backend vuelve a resolver usuario, permiso y alcance.
- `PRD-NFR-007 Auditoría`: Registro inmutable de acciones sensibles.
- `PRD-NFR-008 Recuperación`: Respaldos automáticos y procedimientos de restauración probados.
- `PRD-NFR-009 Observabilidad`: Logs estructurados, métricas, trazas y alertas.
- `PRD-NFR-010 Mantenibilidad`: Arquitectura modular y adaptadores. Los identificadores PRD,
  BDD y TDD deben tener una sola definición formal; cada escenario BDD debe tener un identificador
  propio, y la matriz debe conservar tipos de referencia correctos sin aceptar un caso TDD en la
  columna BDD ni un escenario BDD en la columna TDD. El gate de pull request debe analizar sólo el
  diff propuesto y bloquear nuevos silenciamientos de tipos/lint/cobertura o pruebas desactivadas,
  salvo una excepción local explícitamente justificada; la deuda histórica no modificada no falla el
  gate y los hallazgos no exponen el contenido de la línea.
- `PRD-NFR-011 Portabilidad`: Despliegue por contenedores en Easypanel.
- `PRD-NFR-012 Precisión`: Dinero y cantidades con aritmética decimal exacta. La captura manual
  de magnitudes decimales de negocio (costos, precios, cantidades de inventario y similares)
  admite como máximo dos decimales; su visualización usa exactamente dos. Los cálculos,
  conversiones, almacenamiento y APIs conservan su precisión vigente. Mostrar un valor redondeado
  no debe modificar el original ni sobrescribirlo al guardar sin cambios. La ampliación se aplica
  en el editor canónico de recetas (RECIPES-DEC-001); su extensión a las demás interfaces sigue pendiente.
- `PRD-NFR-013 Evolución`: Preparación para multiempresa futura sin exponer autoservicio.
- `PRD-NFR-014 Privacidad`: Minimización y protección de datos personales.
- `PRD-NFR-015 Compatibilidad`: Navegadores modernos y Windows en gateways.
- `PRD-NFR-016 Calidad`: Todo cambio en Admin, POS, KDS o paquetes TypeScript compartidos debe superar en integración continua una instalación reproducible con lockfile, typecheck estricto y builds de producción. API y gateway deben instalar sus dependencias Python desde resoluciones versionadas y verificables para el runtime objetivo, sin depender de paquetes globales ni del estado previo del entorno. CI debe ejecutar los gates PostgreSQL activados y fallar si su configuración falta o las pruebas obligatorias se omiten. Una falla debe bloquear la integración. El incremento AUD-CORE-001 de reproducibilidad Python y cobertura efectiva de CI está diseñado, pendiente de implementación.
- `PRD-NFR-017 Migraciones`: La cadena de migraciones debe admitir identificadores de revisión versionados sin truncamiento, conservar una sola línea de descendencia y poder avanzar o revertirse de manera reproducible en PostgreSQL y SQLite.
- `PRD-NFR-018 Localización operativa`: Toda cadena visible para cajeros y supervisores dentro del POS debe presentarse en español de México. Los códigos internos del dominio permanecen estables, pero nunca se muestran como etiquetas sin traducción.
- `PRD-NFR-019 Autorización reforzada`: Una acción de cortesía solicitada desde una sesión de Cajero
  debe exigir reautenticación de un Supervisor autorizado para la misma sucursal mediante validación de
  PIN/código en backend. La contraseña no se persiste ni aparece en logs; la autorización emitida es de
  un solo uso, expira y queda limitada a la acción, sucursal y pedido indicados.
- `PRD-NFR-020 Autorización de caja`: Toda ruta y comando de POS-CASH-OPS debe requerir actor real,
  permiso granular, alcance canónico y, cuando proceda, autorización reforzada. La UI oculta opciones
  no autorizadas pero el backend falla cerrado y audita también el intento denegado.
- `PRD-NFR-021 Exactitud y no repudio`: Importes se conservan en centavos enteros y cantidades/cálculos
  derivados se ejecutan con `Decimal` en Python. Pagos, cortes, movimientos de caja, inventario y
  sus correcciones son append-only o compensatorios, conservando actor, correlación y UTC.
- `PRD-NFR-022 Continuidad`: Los comandos de caja definidos para offline deben llevar actor,
  idempotency key, outbox/inbox y reconciliación servidor; una denegación posterior no se presenta
  como éxito definitivo local.
- `PRD-NFR-023 Observabilidad`: Caja, corte, reapertura, reporte y autorización deben producir logs
  estructurados sin secretos ni PII innecesaria, métricas de éxito/denegación/conflicto y trazas por
  correlation id, sucursal y caja.
- `PRD-NFR-024 Migración segura`: El cambio de perfiles, permisos y modelos de caja debe migrar y
  revertir de forma reproducible en PostgreSQL y SQLite, sin alterar historia financiera, pagos,
  inventario, auditoría ni roles especializados existentes.
  PCO-001 valida la migración reversible de perfiles en SQLite y en PostgreSQL aislado de integración;
  los esquemas de caja posteriores permanecen sin implementar ni verificar.
- `PRD-NFR-025 Corrección compensatoria segura`: Aplicar una reapertura debe bloquear solicitud,
  pedido y turno afectado, revalidar versión, organización, alcance, moneda, snapshots y producción,
  y confirmar corrección, ajustes, eventos, auditoría y estado `APPLIED` en una sola transacción.
  Carreras o fallos dejan cero escritura parcial; replay idéntico devuelve la misma respuesta y una
  clave con plan distinto falla. Los importes se calculan en Python con centavos enteros, las
  cantidades con `Decimal`, y logs/DTO omiten evidencia, motivo libre, PII e idempotency keys.
- `PRD-NFR-026 Higiene de repositorio y secretos`: Bases de datos, respaldos, credenciales, hashes,
  sales y datos operativos no se versionan ni se publican como artefactos. CI bloquea contenido
  sensible y archivos prohibidos. Retirar un archivo del árbol actual no equivale a sanear su
  historia: cambio de visibilidad, rotación de credenciales y reescritura histórica son operaciones
  separadas, verificables y con autorización humana explícita.
- `PRD-NFR-027 Resultado autoritativo`: Ninguna UI declara éxito, limpia datos pendientes ni muestra
  un folio definitivo antes de recibir una respuesta autoritativa persistida. Ante timeout o resultado
  incierto conserva el estado local, la misma clave idempotente y una acción segura de consulta o
  reintento; TypeScript no sustituye una falla por un resultado simulado.
- `PRD-NFR-028 Protección de escritura pública`: Las escrituras públicas usan esquema estricto,
  límites de tamaño y cantidad, rate limiting por señales no sensibles, idempotencia, correlación y
  observabilidad redactada. Los datos personales se minimizan y nunca aparecen completos en logs,
  métricas, hashes de idempotencia o respuestas de error.
- `PRD-NFR-029 Privacidad y autoridad de captura asistida`: La interpretación semántica puede usar
  OpenRouter sólo desde un adaptador de backend explícitamente habilitado. Nombre y teléfono se
  extraen y redactan antes de la solicitud externa; la clave nunca llega al navegador y ni el texto
  original ni la PII se registran o persisten. El dictado se ofrece cuando el navegador implementa
  `SpeechRecognition` y sólo inicia después de la acción del Cajero y del permiso de micrófono; esa
  implementación puede procesar audio mediante servicios de su fabricante y no utiliza OpenRouter.
  Si falta capacidad o se deniega permiso, siempre existe captura manual. La resolución usa IDs del catálogo efectivo; precios, cardinalidades, disponibilidad y
  creación del pedido permanecen bajo las autoridades Python vigentes. El proveedor opera con salida
  JSON estructurada, timeout acotado y fallo cerrado; una respuesta inválida, ID desconocido o proveedor
  no configurado no modifica la venta y mantiene disponible la captura manual del POS.
- `PRD-NFR-030 Privacidad y autoridad del asistente Admin`: El proveedor de IA opera únicamente
  desde backend, detrás de un flag Admin separado y deshabilitado por defecto, con clave fuera del
  navegador, salida JSON Schema estricta, temperatura cero y timeout finito. Sólo recibe el prompt
  administrativo y un contexto allowlist mínimo de IDs/nombres/versiones del catálogo, unidades y
  reglas canónicas; nunca recibe clientes, teléfonos, pedidos, pagos, credenciales, personal,
  movimientos, auditoría completa ni datos productivos ajenos al alcance. Prompt y transcript no se
  persisten ni se registran. La salida del modelo se considera no confiable: el backend rechaza
  fuentes desconocidas, IDs inexistentes, campos sin evidencia humana, acciones fuera de allowlist,
  propuestas múltiples, cambios obsoletos o respuestas inválidas. Proveedor ausente o fallido sólo
  permite orientación local fail-closed y nunca produce una propuesta aplicable.
- `PRD-NFR-031 Aislamiento de contexto de sucursal`: Toda selección, cambio o reasignación de
  sucursal debe fallar cerrada ante alcance inválido, estado operativo incompatible, respuesta tardía,
  sesión obsoleta o indisponibilidad de autoridad. El backend revalida actor, permiso, contexto de
  workspace, versión y sucursal en cada operación dependiente de sucursal; caches, URL y
  almacenamiento local son sólo preferencias. La emisión de autoridad offline y las transiciones de
  sucursal se serializan sobre el mismo actor. Los eventos y métricas
  usan razones estables y dimensiones acotadas, sin tokens, credenciales, payloads, notas de pedido ni
  datos personales.
- `PRD-NFR-032 Seguridad y privacidad de agentes externos`: GrokBot sólo accede a Kiwi mediante un
  adaptador backend y tokens de servicio de vida corta emitidos a credenciales almacenadas como hash
  o referencia de secreto; no reutiliza cookies, bearer humanos, credenciales de dispositivos ni el
  encabezado de pruebas `X-Actor-User-Id`. Los cuerpos se validan con esquema estricto, límites y
  allowlists por operación; el backend falla cerrado ante token vencido, scope ambiguo, integración
  deshabilitada, firma inválida o dependencia indisponible. Logs, métricas, trazas y callbacks omiten
  secretos, tokens, cuerpos completos, texto libre, PII e idempotency keys. La retención de payloads
  externos conserva sólo el original cifrado y de acceso restringido cuando sea necesaria para
  auditoría, con un resumen redactado para operación. Toda URL de callback debe usar HTTPS y pasar
  controles SSRF en configuración y en cada conexión: sin redirects, loopback, redes privadas,
  link-local, metadata, hosts internos ni resolución DNS que cambie a un destino prohibido. Toda
  ruta externa aplica límites globales y por identidad con claves seudonimizadas; producción exige
  Redis y un secreto HMAC dedicado y falla cerrada si el limitador no está disponible.
- `PRD-NFR-033 Seguridad, compatibilidad y operación MCP`: El endpoint remoto `/mcp` actúa como
  resource server OAuth y valida firma, emisor, audiencia/recurso, expiración y scopes antes de
  construir un `AgentPrincipal`; no emite tokens ni reutiliza sesiones humanas. El transporte
  principal es Streamable HTTP stateless conforme a MCP `2026-07-28`, con límites de cuerpo,
  tiempo, concurrencia y tasa, catálogos deterministas de caché privada y compatibilidad legacy sólo
  cuando un cliente canary la requiera. Headers, body y nombre de herramienta deben concordar. La
  configuración productiva falla cerrada sin issuer, resource/audience, autoridad, Redis o secretos
  requeridos. Logs, métricas y trazas no incluyen bearer, credenciales, cuerpos completos, texto
  libre, PII, datos financieros detallados ni claves de idempotencia.

## 6. Métricas de éxito

- Más de 99.9% de pedidos sin duplicidad.
- Cero pérdida de pedidos durante una desconexión controlada.
- Menos de 1% de impresiones con error no recuperado.
- Reducción de recaptura de pedidos externos.
- Diferencia de inventario identificable por movimiento.
- Tiempo medio de resolución de conflicto de sincronización menor a 10 minutos.
- 100% de pagos y movimientos sensibles auditables.
- 100% de requisitos críticos con pruebas automatizadas.

## 7. Fuera de alcance de versión 1

- Mesas, reservaciones y meseros.
- CFDI emitido desde el sistema.
- Pago en línea pasarela bancaria.
- Aplicación móvil nativa en tiendas de apps (se entrega canal web móvil responsivo bajo PRD-FR-223).
- Aplicación móvil nativa del repartidor.
- Geolocalización en tiempo real del repartidor.
- Producción centralizada.
- Nómina.
- Contabilidad general.
- Inteligencia de demanda avanzada.
- Portal de proveedores.
- Alta multiempresa por autoservicio.

## 8. Decisiones abiertas

- `OPEN-001`: Producto y versión exacta de CONTPAQi.
- `OPEN-002`: Tipo de integración actual con cada marketplace.
- `OPEN-003`: Proveedor definitivo de geocodificación y optimización.
- `OPEN-004`: Matriz de impresoras certificadas.
- `OPEN-005`: Método de autenticación corporativa.
- `OPEN-006`: Política exacta de factura global.
- `OPEN-007`: Reglas fiscales y layouts definitivos.
- `OPEN-008`: Política de venta cuando inventario reservado queda negativo.
- `OPEN-009`: Política de reapertura de cierres y periodos.
- `OPEN-010`: Topología de respaldo 4G/5G por sucursal.

### Decisiones resueltas — trazabilidad POS-CASH-OPS

- `OPEN-011` — **RESUELTO 2026-08-10:** Administrador corporativo no se convierte automáticamente
  en Dueño; el mapeo individual es explícito, reversible y auditable, preservando el rol legacy.
- `OPEN-012` — **SUPERSEDIDO 2026-10-10 por BRANCH-SCOPE-001:** Cajero, Cajero jefe y Líder conservan
  una única sucursal asignada; Supervisor, Administrador y Dueño pueden seleccionar sucursales activas
  autorizadas mediante `pos.branch.select`. Falta, ambigüedad o alcance inválido siguen fallando
  cerrados y ningún perfil cruza organizaciones.
- `OPEN-013A/013B` — **RESUELTO 2026-08-10:** Cajero jefe o superior solicita reapertura de pedido
  pagado/cerrado; Dueño autoriza y la aplicación es auditable/compensatoria. PCO-001 no implementa
  ese workflow.
- `OPEN-014` — **RESUELTO 2026-08-10:** Líder o superior finaliza corte por usuario dentro de su
  alcance; sólo Dueño reabre por compensación, sin liberar operaciones históricas; tolerancia inicial
  cero.
- `OPEN-015` — **RESUELTO 2026-08-10:** Dueño administra conceptos; referencia siempre obligatoria
  y evidencia obligatoria en movimientos manuales. PCO-001 sólo siembra permisos, no rutas.
- `OPEN-016` — **RESUELTO 2026-08-10:** Supervisor o superior versiona recetas únicamente para sus
  sucursales; Dueño administra recetas corporativas y nunca se reescribe historia.
- `OPEN-017` — **RESUELTO 2026-08-10:** gastos se clasifican por documento canónico sin duplicar
  compra/retiro, impuestos separados y día operativo 00:00–23:59 en zona de sucursal.

## 9. Criterio de aceptación del producto

La versión 1 podrá declararse operativa cuando una sucursal piloto pueda:

1. Vender y preparar pedidos.
2. Imprimir y operar KDS.
3. Trabajar sin internet.
4. Sincronizar sin duplicados.
5. Descontar inventario con receta versionada.
6. Registrar caja y corte.
7. Recibir compras y XML.
8. Preparar reparto y rutas.
9. Exportar un lote validado.
10. Producir auditoría completa.


## CRM-MOBILE-001 Registro y perfil del menú digital

- `PRD-FR-281`: Sólo la web app móvil del menú digital exige acceso antes de consultar
  el menú o pedir. El alta mínima solicita nombre, teléfono mexicano y cumpleaños (día y mes;
  año opcional) y contraseña. El acceso habitual usa teléfono y contraseña sin proveedor de SMS.
  El alta y la creación o cambio de contraseña exigen exactamente 6 caracteres libres (sin truncar
  ni recortar espacios) indicando en pantalla que son 6 dígitos o caracteres; el inicio de sesión
  y la validación de contraseña actual conservan compatibilidad con contraseñas previas de hasta
  128 caracteres, y el límite por teléfono se endurece a 5 intentos cada 15 minutos.
  El teléfono capturado no acredita posesión ni permite reclamar datos de clientes existentes.
  El perfil permite completar y editar nombre, cumpleaños, correo y domicilios; cambiar teléfono
  exige la contraseña actual y no admite otro teléfono con cuenta. No cambia el acceso de Admin, POS, KDS ni integraciones existentes.
- `PRD-FR-282`: El CRM conserva cumpleaños parcial sin inventar año y reutiliza domicilios
  estructurados. El registro por contraseña crea un perfil propio, sin vincular automáticamente
  coincidencias telefónicas históricas. Las identidades verificadas existentes conservan su vínculo.
  Delivery móvil exige correo y domicilio propio completo. Los pedidos aceptados se vinculan al
  ID del cliente para consumo; los snapshots históricos no cambian al editar perfil.

## DELIVERY-FEE-001 — catálogo de tarifas de entrega a domicilio

Alcance solicitado y precisado por Miguel el 2026-10-21. Implementación R3 del núcleo POS online verificada localmente; CI y release pendientes;
no habilita cobros, migraciones ni configuración productiva. Una tarifa es un servicio monetario
del pedido, separado del catálogo de alimentos y de la remuneración del repartidor.

- `PRD-FR-283`: Administración corporativa debe mantener un catálogo de tarifas de domicilio con
  identidad, nombre, estado y versiones de precio/vigencia. Reutiliza `catalog.manage`, el alcance
  organizacional y la configuración por destino de PRD-FR-266: no cambia el workspace POS ni
  concede autoridad por nombre de rol. Cada política efectiva de sucursal habilitada define las
  tarifas elegibles, una única predeterminada y un umbral opcional de envío gratis. Precio inicial
  propuesto: $28.00 MXN con IVA 16% incluido; umbral inicialmente desactivado. Publicar una revisión
  no modifica pedidos previos. El catálogo admite posteriormente más tarifas para distancias/zonas;
  este paquete permite elegirlas manualmente, sin calcular kilómetros ni contratar geocodificación.
- `PRD-FR-284`: Una comanda a domicilio debe sugerir la tarifa predeterminada y permitir elegir
  exactamente una de las tarifas disponibles o quitar el envío. No acumula varias tarifas ni
  cantidades del mismo servicio. En borrador aplica la autoridad `orders.create`; en un pedido
  persistido, `orders.amend` y las condiciones de edición vigentes. Quitar no exige un permiso
  administrativo adicional: registra actor, motivo operativo y valores anteriores/nuevos. La
  selección o retiro explícitos se conservan al recotizar, recuperar el borrador o reconectar;
  restaurar la sugerencia es una acción explícita. Otros tipos de servicio no cobran envío.
  Ninguna edición ordinaria reescribe un pedido pagado ni amplía estados editables; producción
  iniciada conserva la reapertura autorizada de PRD-FR-217, incluso para cambios sólo del envío.
- `PRD-FR-285`: Cuando se configure un umbral de envío gratis, se compara de forma inclusiva con
  el subtotal de productos después de descuentos/cortesías válidos, con sus precios al público e
  incluyendo modificadores cobrables; se excluyen envío y propinas. Un subtotal igual o mayor
  exenta íntegramente la tarifa seleccionada; uno menor vuelve a cobrarla en un borrador o pedido
  impago editable, salvo retiro manual persistente. Se conserva la tarifa elegida y se muestra
  “Envío gratis por monto”, distinto de “Envío retirado”. Sin umbral no hay exención automática.
- `PRD-FR-286`: El servidor debe determinar selección efectiva, precio, base, IVA incluido y total
  mediante un mismo contrato de cotización/creación/enmienda. Cada revisión de pedido congela
  tarifa, precio, política, base elegible, exención/retiro y tratamiento fiscal. Dinero exacto y
  visualización de dos decimales conforme a NFR-012; $28.00 se presenta como base $24.14 e IVA $3.86,
  sin sumar nuevamente el impuesto ni usar importes mostrados para recalcular. Cambios del catálogo
  no reprecian historia; reintentos y concurrencia no duplican cargos. El cargo no exige receta,
  estación, reserva, consumo ni tarea productiva.
- `PRD-FR-287`: Ticket y detalle de entrega deben identificar el servicio, tarifa e importe o la
  causa de gratuidad; cocina no lo presenta como alimento. Reportes separan ingresos por envío,
  base, IVA, exenciones, retiros y compensaciones sin aumentar unidades/ranking/food cost de
  alimentos ni duplicar ventas. Cobro al cliente, recaudación de efectivo del repartidor y costo o
  remuneración del reparto son dimensiones diferentes. El concepto fiscal separado y sus importes
  proceden del snapshot y de claves SAT aprobadas por emisor, mediante PRD-FR-276; no se inventan
  claves, impuestos de alimentos desconocidos ni evidencia de emisión. OPEN-006/007 permanecen.
- `PRD-FR-288`: POS, canales propios e integraciones deben identificar quién presta/cobra el envío
  y preservar su procedencia. No se suman $28 locales a un cargo externo sin una regla explícita
  compatible con la modalidad de entrega. El gateway conserva selección/retiro, versiones y precio
  confirmado sin repricing al sincronizar. Una versión o política incompatible falla de forma
  explícita antes del cobro; no se transforma en envío gratis. La activación de cada canal y offline
  requiere pruebas reales de su contrato y autorización productiva separada. La habilitación POS
  no autoriza activar conjuntamente canales externos u offline.

## MIXED-PAY-001 — Pagos mixtos atómicos con N métodos y regla SAT

Alcance aprobado por el usuario para `R3` (cobro atómico, N métodos, regla SAT CFDI 4.0).

- `PRD-FR-305`: El sistema debe permitir cobrar un pedido mediante un pago mixto atómico con N
  métodos (`cash`, `debit_card`, `credit_card`, `transfer`; manteniendo compatibilidad con `card`
  heredado) en un único comando idempotente de `1` a `10` tramos, admitiendo métodos repetidos
  (por ejemplo, dos tarjetas distintas). La suma exacta de los tramos en centavos enteros positivos
  sin `float` debe coincidir exactamente con `order.total_cents`; no existen pagos parciales ni
  estados `PARTIALLY_PAID`. Cada tramo persiste su fila inmutable en `payments` bajo el mismo
  `settlement_group_id` y `leg_index` dentro de una única transacción atómica; en caja, cortes y
  conciliación cada tramo impacta únicamente su medio sin duplicar ventas ni efectivo esperado.
- `PRD-FR-306`: Cuando un cobro mixto incluye uno o más tramos `cash`, el efectivo recibido
  (`received_cash`, captura decimal máxima de dos decimales conforme a `PRD-NFR-012` y
  `SDD-ADR-010`, sin redondeo silencioso) se valida y calcula cambio en servidor únicamente contra
  la suma de los tramos `cash` del cobro, nunca contra el total de la orden ni contra los medios
  no efectivo. Si ningún tramo es `cash`, enviar `received_cash` se rechaza con
  `cash_received_invalid`. La entrada al cajón y el efectivo esperado de turno suman
  exclusivamente los tramos `cash` confirmados.
- `PRD-FR-307`: Cada cobro mixto atómico genera exactamente un `sales_operation_snapshot` y,
  cuando aplica envío, un único `delivery_sale_snapshot`, sin duplicar ventas, líneas ni entregas.
  `payments_by_method` de Agent Tools y el corte ciego (`blind_cash_phase2`) atribuyen cada tramo
  a su medio real (`debit_card` a `debit`, `credit_card` a `credit`, `transfer`, `cash`). Las
  correcciones post-pago (`order_corrections`) calculan `settlement_delta_cents` contra la suma
  confirmada de todos los tramos del pedido. El ticket del cliente desglosa los N métodos sin
  exponer importes en la comanda de cocina. Para CFDI 4.0 (regla SAT de `FormaPago`), se suman
  importes netos confirmados agrupados por clave SAT `c_FormaPago` (`01`, `03`, `04`, `28`, `31`) y
  se elige la de mayor importe; ante empate exacto aplica el desempate determinista
  `03 > 04 > 28 > 31 > 01`.
- `PRD-FR-308`: El POS debe permitir alternar entre pago único y pago dividido (N métodos) tanto
  en cobro inmediato (`PointOfSale`) como en cobro diferido (`CashierPaymentDialog`), preservando
  compatibilidad hacia atrás con clientes de pago único. Python conserva autoridad exclusiva sobre
  balance, faltante/excedente y cambio (`/orders/quote`, `/orders/{id}/payment-preview`,
  `/orders/{id}/payments`); el POS congela la intención completa bajo un único `Idempotency-Key`
  para recuperación ante fallos, dispara apertura del cajón únicamente cuando existe algún tramo
  `cash` y sincroniza deterministamente de SQLite local (`edge-gateway`) a PostgreSQL central.

## CRM-ADMIN-001 Administración de clientes, contraseña móvil, eliminación y fusión

- `PRD-FR-309`: Sólo actores con capacidad `customers.manage` (`admin.manage` o `catalog.manage`,
  cubriendo Dueño/Administrador y Gerente/Supervisor y excluyendo `Líder`, `Cajero Jefe`, `Cajero`
  y roles de inventario), validada en servidor y acotada por sucursal (`origin_branch_id`,
  exigiendo alcance organizacional cuando `origin_branch_id` es `null`), pueden ejecutar en el
  directorio administrativo de clientes:
  1. **Restablecimiento/creación de contraseña móvil**: establecer una contraseña de exactamente
     `6` caracteres libres (sin truncar ni recortar espacios) para un cliente `active`, previa
     confirmación escrita de los últimos 4 dígitos del teléfono. Revoca sesiones móviles activas,
     limpia el throttle telefónico vigente, nunca expone ni registra la contraseña, rechaza
     clientes inactivos sin reactivarlos y bloquea la captura si la identidad móvil pertenece a
     otro cliente duplicado. Si el cliente sólo tiene teléfono registrado y no tiene identidad móvil
     vinculada ni en uso por otro cliente, crea y vincula dicha identidad móvil.
  2. **Eliminación exclusiva sin historial**: eliminar permanentemente un cliente únicamente cuando
     tiene `0` registros de historial operativo (`orders` incluyendo `CANCELLED`,
     `public_order_intents` y `delivery_assignments`), removiendo sus teléfonos, domicilios, perfil
     fiscal e identidad/credenciales/sesiones móviles explícitamente vinculadas y registrando
     auditoría `customer.deleted`; ante cualquier historial rechaza con `409 customer_has_history`.
  3. **Fusión de duplicados con vista previa**: fusionar uno o más clientes duplicados sobre un
     cliente destino `active` tras vista previa de sólo lectura (`dry_run: true`). Reasigna
     `customer_id` en el historial sin modificar snapshots históricos (`customer_snapshot`,
     `delivery_address_snapshot`, `customer_name_snapshot`), consolida teléfonos sin duplicados,
     domicilios y perfil fiscal sin sobreescribir el destino, completa sólo campos vacíos (`email`,
     `notes` y cumpleaños completo de forma atómica sin mezclar año con día/mes ajenos), conserva
     la identidad móvil del destino desactivando/eliminando duplicadas de origen (o transfiere la
     de origen cuando el destino carece de identidad) y registra auditoría `customer.merged` con
     todos los identificadores afectados.
  4. **Normalización telefónica a 10 dígitos sin `+52`**: almacenar `captured_number` y mostrar en
     captura/edición administrativa los teléfonos mexicanos como `10` dígitos sin `+52`,
     conservando `+52XXXXXXXXXX` en `normalized_number` y búsqueda compatible con ambos formatos,
     signos o espacios, sin alterar registros históricos existentes en producción.

## ADMIN-BRANCH-SELECT-001 Selección administrativa de sucursal y acceso a Mi Cuenta

- `PRD-FR-310`: Un actor con permiso `pos.branch.select`, autoridad corporativa (`organization`) o
  de workspaces multisucursal (`organization_branch_workspaces`) y más de una sucursal activa
  autorizada debe poder cambiar su sucursal activa desde el panel administrativo (`admin-web`) aun
  cuando `BRANCH_SCOPE_V2_ENABLED` esté deshabilitado para POS:
  1. **Selección administrativa gobernada**: el perfil de sesión proyecta
     `admin_capabilities["admin.branch.select"]` sin alterar `scope.can_select_branch` ni
     `scope.branch_selection_block_reason="rollout_disabled"` para POS V2. La transición usa el
     comando autenticado `POST /api/v1/auth/admin-branch-selection` con `Idempotency-Key`,
     `expected_authorization_version`, bloqueo ante turno de caja `OPEN`/`CLOSING` en otra sucursal
     (`409 branch_switch_open_shift`), persistencia en servidor (`branch_workspace_sessions`),
     auditoría `auth.branch_selected` y recarga del contexto de `active_branch` en `/auth/session`.
  2. **Botón Configuración en el panel administrativo**: la entrada inferior `Configuración` del
     menú lateral de `admin-web` debe abrir el modal `Mi Cuenta` del usuario autenticado en lugar
     de redirigir al catálogo de sucursales (`/branches`).

## CASH-HUB-CUT-PRINT-001 Hub de movimientos en POS, bloqueo de compra sin nota, fondo retenido e impresión de cierre

- `PRD-FR-311`: La vista `Movimientos de caja` en POS debe funcionar como un centro operativo
  ordenado con accesos diferenciados para **Retiro de efectivo**, **Depósito a caja** y, únicamente
  cuando el actor posea capacidades vigentes (`expenses.manage` o `purchases.manage` —Dueños,
  administradores y jefes de sucursal—), accesos directos al flujo canónico de **Gastos** (con
  catálogo oficial de conceptos), **Compra en efectivo (con nota obligatoria)** y **Compra a
  crédito o sin caja** (transferencia, tarjeta u otro —incluido el crédito con proveedor—, sin
  afectar el saldo de efectivo).
- `PRD-FR-312`: El backend debe rechazar (`409` / `BusinessError`) cualquier retiro manual en
  `cash_movements` que utilice un concepto reservado de compra en efectivo (`COMPRAS EN EFECTIVO`,
  `CASH_PURCHASE`, `SUPPLY_PURCHASE`), exigiendo que toda salida de efectivo por compra se origine
  únicamente al confirmar una nota de compra con partidas (`confirm_purchase_document`).
- `PRD-FR-313`: En el conteo del corte por usuario (`user_cash_cuts`), el actor debe poder capturar
  opcionalmente el **fondo que se deja en caja** (`retained_fund_cents`, `0 <= retained_fund_cents <= counted_cash_cents`);
  el servidor calcula `withdrawn_cash_cents = counted_cash_cents - retained_fund_cents` y, al
  consultar el turno cerrado de la misma `(branch_id, register_id)`, proyecta
  `suggested_opening_cash_cents` desde el último corte `FINALIZED` para prellenar el fondo inicial
  del siguiente turno.
- `PRD-FR-314`: El reporte térmico de cierre de caja (`GET /api/v1/cash/user-cuts/{id}/print-summary`)
  debe respetar `CORTE-CIEGO-001`: sólo está disponible y se imprime cuando el corte está
  `FINALIZED` (nunca en `DRAFT` ni `COUNTED`), presentando en 42 columnas el desglose autoritativo
  de ventas por método (`cash`, `debit`, `credit`, `transfer`, `platform`), movimientos de efectivo
  (fondo inicial, depósitos, cancelaciones/compensaciones, retiros manuales, gastos en efectivo,
  compras en efectivo), compras sin pago de caja informativas del periodo por método y arqueo
  completo (esperado, contado, diferencia, fondo que se deja y efectivo retirado), fiel al
  snapshot congelado del corte.

## POS-ORDER-CRM-001 Flujo guiado de pedidos por modalidad, CRM global por celular único y programa de cumpleaños

- `PRD-FR-315`: Al tomar un pedido nuevo en POS (`PointOfSale`), la pantalla inicial debe presentar
  primero la selección de las tres modalidades (**A domicilio** / `delivery`, **Para recoger** /
  `takeout`, **En tienda** / `dine-in`) y desplegar únicamente los datos requeridos para la modalidad
  elegida. La identificación o alta del cliente es un paso obligatorio inmediato después de elegir la
  modalidad (`A domicilio` y `Para recoger`: búsqueda por celular de 10 dígitos; `En tienda`: nombre
  obligatorio para llamarlo sin frenar la fila, más invitación opcional para registrarse con celular
  y cumpleaños). Las acciones finales de cierre (*Descuento*, *Dejar en espera*, *Confirmar / Cobrar*)
  no deben mostrarse con la cuenta vacía ni sin contexto de cliente; además, el cajero puede editar
  los datos del cliente inline o cambiar de modalidad sin perder los productos ya capturados.
- `PRD-FR-316`: El padrón de clientes es único por celular dentro de la organización y compartido
  entre todas las sucursales:
  1. **Unicidad de celular**: un número celular activo (normalizado a 10 dígitos / `+52XXXXXXXXXX`)
     pertenece como máximo a un cliente `active` de la organización; todo intento de alta, cambio de
     teléfono o reactivación que colisione con otro cliente activo se rechaza con
     `409 customer_phone_already_exists` bajo lock organizacional.
  2. **Prohibición de cumpleaños sin celular**: el sistema rechaza (`422 customer_birthday_requires_phone`)
     guardar `birthday_day`/`birthday_month` cuando el cliente no tiene teléfono celular válido (y
     `birthday_day`/`birthday_month` son obligatorios juntos mientras `birthday_year` es opcional).
  3. **Búsqueda y operación multisucursal**: el POS consulta clientes en toda la organización mediante
     `GET /api/v1/pos/customers/lookup` (autorizado por `orders.create` en la sucursal activa,
     operando tanto en modo legacy como bajo `CORTE-CIEGO-001` sin fuga financiera) y puede agregar
     direcciones o editar perfil operativo (`PUT /api/v1/customers/{id}/pos-profile`) desde cualquier
     sucursal activa, preservando `origin_branch_id` como dato histórico de captación y las guardas de
     `customers.manage` para eliminación, fusión y reseteo de contraseña móvil.
  4. **Consentimiento de privacidad y promociones**: los clientes registran `marketing_opt_in`
     (casilla explícita de *"acepta recibir promociones"*), `marketing_opt_in_at` y
     `privacy_notice_accepted_at`.
- `PRD-FR-317`: En pedidos **A domicilio** (`delivery`), el cajero debe poder elegir una dirección
  guardada con un toque (con etiquetas rápidas *Casa*, *Oficina* u *Otro*, mostrando primero la
  predeterminada), capturar una dirección ágil en el perfil (obligatorios sólo `alias`, `street`,
  `exterior_number` y `neighborhood`; `city`, `municipality` y `state` prellenados desde la sucursal
  cuando falten; `postal_code`, `cross_streets`, `references`, `delivery_instructions` y coordenadas
  opcionales), o capturar una dirección temporal **sólo para este pedido** (`delivery_address_override`)
  que se congela en `delivery_address_snapshot` (`one_off: true`) sin insertarse en `customer_addresses`.
- `PRD-FR-318`: La captura del método de pago previsto (`payment_method_intent`) durante la toma de
  pedido aplica únicamente a **A domicilio** (no programado); en **Para recoger** el pedido se
  confirma sin preguntar método de pago y se cobra cuando el cliente pasa en caja, mientras **En tienda**
  cobra al finalizar el pedido en caja (efectivo, tarjeta, transferencia o pago mixto). Cuando un pedido
  **A domicilio** tiene método previsto `cash`, el cajero puede capturar opcionalmente con cuánto paga
  el cliente (`delivery_cash_tender` / `delivery_cash_tender_cents`, máx. 2 decimales y `>= total_cents`),
  calculando el servidor `delivery_change_cents` para imprimir `CANTIDAD A RECIBIR` y `CAMBIO REPARTIDOR`
  en el ticket térmico y mostrarlo en despacho/historial.
- `PRD-FR-319`: La programación de pedidos (`scheduled_for` -> estado `SCHEDULED`) se integra dentro de
  las modalidades **A domicilio** y **Para recoger** reutilizando el celular capturado en el perfil del
  pedido sin duplicar campos telefónicos; para **Para recoger** inmediato se habilita opcionalmente la
  hora aproximada de recolección (`estimated_pickup_time` en formato `HH:MM`), proyectada en Historial,
  comanda y ticket térmico.
- `PRD-FR-320`: Las tres modalidades preservan intactos los invariantes de inventario por receta: la
  reserva (`SALE_RESERVATION`) ocurre únicamente al confirmar el pedido inmediato (nunca al cobrar y
  nunca en borradores *En espera* ni pedidos `SCHEDULED`); cancelar antes de preparar libera la reserva
  (`RESERVATION_RELEASE`) y cancelar tras producir exige merma o recuperación (`WASTE`/`RECOVERY`).
- `PRD-FR-321`: La organización puede configurar una **política de cortesía de cumpleaños**
  (`organization_birthday_policies`: `enabled`, `window_mode` en `day`/`week`/`month`, `benefit_type` en
  `percent`/`fixed`/`courtesy`/`product`, `benefit_value` con máx. 2 decimales, `benefit_product_id`,
  `benefit_description`, `requires_supervisor`). Al identificar a un cliente elegible según la fecha
  local de la sucursal, el POS muestra el aviso de cortesía; su aplicación descuenta en servidor antes de
  tarifa de envío (no acumulable con ajuste manual) y registra una fila inmutable en
  `customer_birthday_redemptions` con índice único parcial `(organization_id, customer_id, redemption_year)`
  en estado `REDEEMED` para garantizar un máximo de una cortesía por año calendario. En modo offline se
  rechaza de forma segura (`birthday_courtesy_requires_online`). Cancelar el pedido revierte la redención
  a `REVERSED` dentro de la misma transacción, rehabilitando la elegibilidad del año.
- `PRD-FR-322`: Administración debe ofrecer un **reporte mensual de cumpleañeros**
  (`GET /api/v1/customers/birthdays`, formatos JSON y CSV seguro con filtro de `marketing_opt_in`,
  estado de uso anual y acceso directo a WhatsApp), y el POS debe consultar los **últimos pedidos del
  cliente** (`GET /api/v1/customers/{id}/recent-orders`) para repetir un pedido con un toque en el
  carrito actual, recalculando precios vigentes y señalando productos no disponibles en la sucursal.

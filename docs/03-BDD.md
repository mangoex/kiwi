# BDD — Behavior-Driven Development

CORTE-CIEGO-001: [contrato aprobado de corte ciego](03-BDD-corte-ciego.md),
BDD-SC-767..794. Especificado sin evidencia runtime; amplía y precisa PCO-006 según SDD §71.

## Convenciones

- Lenguaje Gherkin.
- Cada escenario debe incluir identificador.
- Etiquetas obligatorias: requisito, módulo, prioridad y tipo.
- Los escenarios críticos deben automatizarse.
- No describir implementación interna en BDD.

## BDD-FEAT-001 Operación offline de pedidos

```gherkin
@PRD-FR-180 @PRD-FR-182 @critical @offline
Feature: Operación de pedidos sin internet

  Background:
    Given la sucursal tiene un gateway local activo
    And el catálogo vigente está sincronizado
    And la caja tiene un turno abierto

  @BDD-SC-001
  Scenario: Crear un pedido mientras la sucursal no tiene internet
    Given la conexión con la nube está interrumpida
    When el cajero crea y acepta un pedido para recoger
    Then el gateway asigna un identificador único
    And el pedido aparece en el KDS local
    And el comando queda pendiente de sincronización
    And el usuario ve que el pedido está operando en modo offline

  @BDD-SC-002
  Scenario: Sincronizar un pedido creado offline
    Given existe un pedido local pendiente de sincronización
    When la conexión con la nube se recupera
    Then el gateway envía el comando una sola vez de forma efectiva
    And la nube registra el pedido
    And el gateway recibe confirmación
    And el pedido conserva su identidad y folio
```

## BDD-FEAT-002 Idempotencia

```gherkin
@PRD-FR-022 @PRD-FR-187 @critical
Feature: Evitar pedidos duplicados

  @BDD-SC-003
  Scenario: Reintento del mismo webhook externo
    Given la plataforma externa envió un pedido con identificador externo X
    And el pedido X ya fue aceptado
    When el mismo webhook se recibe nuevamente
    Then el sistema responde de forma idempotente
    And no crea un segundo pedido
    And registra el reintento
```

## BDD-FEAT-003 Producción por estaciones

```gherkin
@PRD-FR-011 @PRD-FR-040 @PRD-FR-043 @production
Feature: Separación de componentes por estación

  @BDD-SC-004
  Scenario: Un combo genera tareas en cocina y bebidas
    Given un combo contiene una hamburguesa asignada a cocina
    And contiene una bebida asignada a bebidas
    When el pedido se envía a producción
    Then cocina recibe la tarea de hamburguesa
    And bebidas recibe la tarea de bebida
    And empaque no puede liberar el pedido hasta que ambas tareas terminen
```

## BDD-FEAT-004 Inventario reservado y consumido

```gherkin
@PRD-FR-063 @PRD-FR-064 @inventory @critical
Feature: Reserva y consumo de inventario

  @BDD-SC-005
  Scenario: Reservar al aceptar y consumir al producir
    Given existe inventario disponible para una receta
    When el pedido es aceptado
    Then el sistema crea reservas por los componentes requeridos
    And la existencia física no disminuye todavía
    When la producción es confirmada
    Then las reservas se convierten en movimientos de consumo
    And la existencia disminuye
```

## BDD-FEAT-005 Cancelación

```gherkin
@PRD-FR-028 @PRD-FR-065 @PRD-FR-066 @critical
Feature: Cancelación de pedido

  @BDD-SC-006
  Scenario: Cancelar antes de producir
    Given un pedido aceptado tiene inventario reservado
    And ningún componente ha sido producido
    When un usuario autorizado cancela el pedido
    Then las reservas se liberan
    And no se genera merma

  @BDD-SC-007
  Scenario: Cancelar después de producir
    Given un pedido tiene componentes confirmados como producidos
    When un usuario autorizado cancela el pedido
    Then el sistema solicita clasificar recuperación o merma
    And genera movimientos compensatorios
    And conserva auditoría
```

## BDD-FEAT-006 Recetas multinivel

```gherkin
@PRD-FR-080 @PRD-FR-081 @costing
Feature: Recetas y subrecetas

  @BDD-SC-008
  Scenario: Calcular costo de producto con aderezo por lote
    Given una ensalada utiliza una porción de aderezo
    And el aderezo tiene una receta vigente
    When se calcula el costo estándar de la ensalada
    Then el costo del aderezo se obtiene recursivamente
    And se suma al resto de componentes

  @BDD-SC-009
  Scenario: Rechazar ciclo de recetas
    Given la receta A contiene la receta B
    When se intenta agregar A como componente de B
    Then el sistema rechaza el cambio
    And explica que se generaría un ciclo
```

## BDD-FEAT-007 Producción por lote

```gherkin
@PRD-FR-083 @PRD-FR-085 @PRD-FR-087
Feature: Producción de aderezos por lote

  @BDD-SC-010
  Scenario: Registrar rendimiento real menor al esperado
    Given una orden planea producir 10 litros de aderezo
    When el operador registra 9.4 litros reales
    Then el sistema calcula la diferencia de rendimiento
    And registra la merma real
    And calcula el costo real por litro
    And crea un lote con caducidad
```

## BDD-FEAT-008 Caja

```gherkin
@PRD-FR-050 @PRD-FR-056 @PRD-FR-057 @cash @critical
Feature: Turno y corte de caja

  @BDD-SC-011
  Scenario: Cerrar turno con diferencia
    Given una caja tiene ventas y movimientos registrados
    When el cajero captura el efectivo contado
    Then el sistema calcula el efectivo esperado
    And muestra la diferencia
    And requiere autorización si supera el límite
    And al cerrar genera un corte inmutable
```

## BDD-FEAT-009 Pagos inmutables

```gherkin
@PRD-FR-054 @cash
Feature: Corrección de pagos

  @BDD-SC-012
  Scenario: Corregir una forma de pago confirmada
    Given un pago fue confirmado como tarjeta
    When un usuario autorizado detecta que debía ser efectivo
    Then el sistema no edita el pago original
    And crea movimientos compensatorios
    And registra motivo y autorización
```

## BDD-FEAT-010 Compras XML

```gherkin
@PRD-FR-102 @PRD-FR-103 @purchasing
Feature: Importación de XML de proveedor

  @BDD-SC-013
  Scenario: Importar CFDI nuevo
    Given un XML válido corresponde a la razón social de la sucursal
    When el usuario lo importa
    Then el sistema extrae proveedor, conceptos e impuestos
    And propone equivalencias
    And permite crear recepción y cuenta por pagar

  @BDD-SC-014
  Scenario: Rechazar XML duplicado
    Given el UUID fiscal ya fue importado
    When el usuario intenta importar el mismo XML
    Then el sistema lo rechaza
    And muestra la importación original
```

## BDD-FEAT-011 Traspasos

```gherkin
@PRD-FR-069 @inventory
Feature: Traspaso entre sucursales

  @BDD-SC-015
  Scenario: Confirmar recepción parcial
    Given una sucursal origen envió 20 unidades
    When la sucursal destino recibe 19
    Then el sistema registra salida de 20 en origen
    And entrada de 19 en destino
    And mantiene una diferencia pendiente de conciliación
```

## BDD-FEAT-012 Optimización de reparto

```gherkin
@PRD-FR-123 @PRD-FR-124 @delivery
Feature: Optimización simultánea

  @BDD-SC-016
  Scenario: Agrupar pedidos compatibles
    Given existen tres pedidos próximos en ubicación
    And dos estarán listos dentro de la misma ventana
    And hay un repartidor con capacidad suficiente
    When el despachador solicita optimización
    Then el sistema propone una ruta con los pedidos compatibles
    And muestra secuencia y ETA
    And deja visible cualquier pedido no asignado

  @BDD-SC-017
  Scenario: Operar manualmente sin proveedor de rutas
    Given el proveedor de optimización no responde
    When el despachador abre el tablero
    Then puede asignar pedidos manualmente
    And el sistema registra que la asignación fue manual
```

## BDD-FEAT-013 Impresión

```gherkin
@PRD-FR-046 @PRD-FR-048 @printing
Feature: Impresión automática

  @BDD-SC-018
  Scenario: Reintentar una impresión fallida
    Given una comanda fue enviada a una impresora sin papel
    When el agente detecta el error
    Then el trabajo queda en estado fallido o reintentable
    And no se duplica silenciosamente
    When la impresora vuelve a estar disponible
    Then un usuario puede reintentar
    And el sistema conserva el historial
```

## BDD-FEAT-014 Facturación y exportación

```gherkin
@PRD-FR-160 @PRD-FR-164 @exports
Feature: Exportación de tickets

  @BDD-SC-019
  Scenario: Crear lote de exportación individual
    Given existen tickets elegibles de una razón social
    When el usuario crea un lote
    Then el sistema genera documentos, conceptos, clientes y pagos
    And marca los tickets como incluidos
    And evita incluirlos en otro lote activo

  @BDD-SC-020
  Scenario: Reexportar con autorización
    Given un lote fue rechazado por el sistema contable
    When un usuario autorizado corrige el layout
    Then el sistema crea una nueva versión de exportación
    And conserva el archivo anterior
    And registra motivo y usuario
```

## BDD-FEAT-015 Permisos

```gherkin
@PRD-FR-005 @security
Feature: Permisos por sucursal

  @BDD-SC-021
  Scenario: Impedir ajuste de inventario a cajero
    Given un usuario tiene rol de cajero
    When intenta crear un ajuste de inventario
    Then el sistema rechaza la operación
    And registra el intento
```

## BDD-FEAT-016 Conectividad externa

```gherkin
@PRD-FR-189 @offline
Feature: Continuidad de canales externos

  @BDD-SC-022
  Scenario: Continuar con enlace de respaldo
    Given la conexión principal falla
    And el enlace 4G está disponible
    When llega un pedido externo
    Then el pedido se entrega a la sucursal
    And el sistema informa que opera con respaldo

  @BDD-SC-023
  Scenario: Pérdida total de conectividad
    Given fallan la conexión principal y el respaldo
    When la nube detecta que la sucursal no confirma recepción
    Then intenta pausar la sucursal en canales compatibles
    And alerta a operación corporativa
    And la sucursal continúa con pedidos locales
```

## BDD-FEAT-060 Integridad de especificaciones y trazabilidad

```gherkin
@PRD-NFR-010 @architecture @documentation
Feature: Rechazar ambigüedades estructurales del harness

  @BDD-SC-195
  Scenario: El gate detecta definiciones duplicadas y referencias mal ubicadas
    Given los documentos PRD, BDD, TDD y la matriz de trazabilidad
    When el gate de arquitectura analiza sus definiciones formales
    Then cada identificador tiene una sola definición
    And cada escenario BDD tiene un identificador propio
    And cada requisito tiene una sola fila en la matriz
    And las columnas BDD y TDD contienen referencias de su tipo correcto
    And toda referencia de la matriz apunta a una definición existente
    And cada escenario BDD y suite TDD definidos aparece en la matriz

  @BDD-SC-420
  Scenario: El quality ratchet rechaza degradación nueva sin heredar deuda histórica
    Given un pull request con su base Git disponible y deuda histórica fuera del diff
    When el gate analiza las líneas añadidas en fuentes Python, TypeScript y JavaScript
    Then rechaza silenciamientos de tipos, lint o cobertura y pruebas desactivadas sin justificación
    And acepta una excepción local con una razón visible para revisión
    And no falla por líneas históricas no modificadas
    And informa sólo ruta, línea y categoría sin reproducir el contenido
    And falla cerrado cuando no puede resolver la base del pull request
```

## BDD-FEAT-150 Captura y visualización de magnitudes decimales

Aplicado en el editor canónico de recetas mediante RECIPES-DEC-001; extensión a las demás interfaces
pendiente. Regido por PRD-NFR-012 y SDD-ADR-010.

```gherkin
@PRD-NFR-012 @ui @precision
Feature: Usar dos decimales sin perder precisión interna

  @BDD-SC-720
  Scenario: Capturar un valor con hasta dos decimales
    Given un campo de costo, precio o cantidad de inventario
    When el usuario ingresa 12, 12.5 o 12.50
    Then la captura admite el valor conforme a las demás validaciones del campo
    And su visualización usa 12.00, 12.50 o 12.50 respectivamente

  @BDD-SC-721
  Scenario: Rechazar exceso de decimales en captura manual
    Given un campo de magnitud decimal de negocio
    When el usuario ingresa 12.345
    Then ve un error que indica un máximo de dos decimales
    And no se envía el formulario ni se redondea silenciosamente su entrada

  @BDD-SC-722
  Scenario: Mostrar dos decimales sin sobrescribir un valor interno exacto
    Given un costo almacenado de 12.345678
    When el usuario abre el formulario y lo guarda sin modificar ese campo
    Then el costo se muestra como 12.35
    And el valor original 12.345678 se conserva para cálculos y almacenamiento
    And una modificación explícita válida a 12.34 usa el nuevo valor capturado
```

## BDD-FEAT-159 Combos seleccionables con productos configurables

```gherkin
@PRD-FR-245 @PRD-FR-262 @inventory @offline @production
Feature: Elegir productos reales dentro de un combo

  @BDD-SC-797
  Scenario: Elegir un medio baguette y completar sus modificadores
    Given un combo con un grupo compartido obligatorio "Medio baguette"
    And la opción elegida referencia un producto con grupos ordinarios de pan y queso
    When el cajero elige el producto componente
    Then POS sustituye la lista de baguettes por tarjetas de pan y queso
    And conserva visibles arriba las tarjetas Ensalada y Baguette
    When el cajero toca nuevamente una de esas tarjetas superiores
    Then vuelve a los productos de ese grupo conservando las selecciones ya capturadas
    And POS valida pan y queso antes de agregar la línea
    And Python calcula los recargos, congela ambas selecciones y aplica la receta modificada
    And producción recibe una tarea del componente en su estación con sus instrucciones

  @BDD-SC-798
  Scenario: Rechazar anidación de productos o una selección hija incompleta
    Given una opción componente cuyo producto contiene otra opción de producto o un grupo requerido
    When se guarda la configuración o se cotiza sin completar el grupo requerido
    Then el backend rechaza la operación con un código estable
    And no crea pedido, reserva, tarea ni versión parcial

  @BDD-SC-799
  Scenario: Conservar el mismo contrato durante operación offline
    Given un gateway con el catálogo compatible de sets compartidos y productos componentes
    When el POS cotiza y acepta el combo sin conexión
    Then aplica las mismas cardinalidades, recargos, snapshots y tareas que la autoridad central
    And un gateway incompatible rechaza el catálogo en vez de omitir opciones

  @BDD-SC-800
  Scenario: Mostrar un producto componente interno sin precio independiente
    Given un combo contiene una opción que referencia un producto activo con receta efectiva
    And el producto componente no tiene precio de venta independiente
    When el cajero abre los modificadores del combo en una sucursal donde el componente está disponible
    Then POS muestra la opción y sus modificadores hijos
    And cotización usa el precio del combo más los recargos configurados sin exigir precio al componente

  @BDD-SC-801
  Scenario: Renombrar y eliminar una configuración compartida
    Given una configuración compartida activa con productos, grupos y opciones
    When el administrador cambia su nombre con la versión vigente
    Then el nombre nuevo aparece en Administración sin cambiar pedidos anteriores
    When confirma eliminar la configuración con la versión vigente
    Then cabecera, relaciones, grupos y opciones quedan archivados y desaparecen de ventas nuevas
    And la auditoría y los snapshots históricos permanecen
    And el nombre visible puede reutilizarse en una configuración nueva
```

### BDD-FEAT-163 Hub de movimientos, bloqueo de compra sin nota, fondo retenido e impresión de cierre

```gherkin
Feature: Hub de movimientos en POS, compra con nota obligatoria, fondo retenido e impresión de corte

  @BDD-SC-843
  Scenario: Rechazar retiro manual en caja con concepto de compra en efectivo sin nota
    Given un turno de caja abierto y un concepto de caja de compras en efectivo
    When el operador intenta registrar un retiro manual con ese concepto en Movimientos de caja
    Then el sistema rechaza la operación con el código estable cash_purchase_requires_document
    And no altera el ledger ni el efectivo esperado en caja

  @BDD-SC-844
  Scenario: Capturar fondo que se deja en caja y prellenar el siguiente turno
    Given un corte por usuario en estado DRAFT
    When el operador captura el efectivo contado y el fondo que se deja en caja
    Then el servidor valida que el fondo retenido no exceda el contado y persiste ambos valores
    And al finalizar el corte y consultar el turno actual cerrado de la misma caja se devuelve suggested_opening_cash_cents

  @BDD-SC-845
  Scenario: Bloquear resumen de impresión antes de finalizar y emitir desglose completo tras FINALIZED
    Given un corte por usuario en estado DRAFT o COUNTED
    When se solicita el resumen de impresión del corte
    Then el servidor rechaza con cash_cut_not_finalized
    When el corte pasa a FINALIZED
    Then el resumen de impresión devuelve ventas por método, movimientos de efectivo clasificados, compras a crédito informativas y arqueo con fondo retenido

  @BDD-SC-846
  Scenario: Mostrar accesos de gastos y compras en POS sólo a perfiles autorizados
    Given una sesión POS con o sin capacidades expenses.manage y purchases.manage
    When el usuario abre Movimientos de caja
    Then los accesos directos a Gasto, Compra en efectivo y Compra a crédito sólo son visibles para actores con esas capacidades
```

### BDD-FEAT-164 Flujo guiado de pedidos por modalidad, CRM global y cortesía de cumpleaños

```gherkin
Feature: Flujo guiado de pedidos por modalidad, padrón único por celular y cortesía de cumpleaños

  @BDD-SC-847
  Scenario: Selección inicial de modalidad, captura contextual y preservación del carrito
    Given un cajero que inicia un pedido nuevo en el POS
    When abre la toma de pedido
    Then ve primero los tres botones A domicilio, Para recoger y En tienda sin acciones finales sobre cuenta vacía
    And al elegir En tienda solicita únicamente el nombre y permite invitación opcional de cumpleaños con celular
    And al cambiar de modalidad o editar datos del cliente los productos del carrito se conservan

  @BDD-SC-848
  Scenario: Unicidad de celular, prohibición de cumpleaños sin celular y búsqueda multisucursal
    Given un cliente registrado en la sucursal A con un celular de 10 dígitos y fecha de nacimiento
    When otra sucursal B busca ese celular mediante el lookup operativo del POS
    Then recupera al cliente existente sin exponer información financiera ni romper el directorio de CORTE-CIEGO-001
    When se intenta crear o editar otro cliente activo con el mismo celular
    Then el sistema rechaza la operación con customer_phone_already_exists
    When se intenta guardar cumpleaños sin un teléfono celular válido
    Then el sistema rechaza la operación con customer_birthday_requires_phone

  @BDD-SC-849
  Scenario: Captura ágil de domicilio y dirección temporal sólo para este pedido
    Given un cliente activo en un pedido A domicilio
    When el cajero registra un domicilio ágil con alias, calle, número exterior y colonia
    Then el servidor prellena ciudad, municipio y estado desde la sucursal si se omiten
    When el cajero captura una dirección con la opción sólo para este pedido
    Then el pedido congela el snapshot con one_off igual a true y no modifica customer_addresses del cliente

  @BDD-SC-850
  Scenario: Método de pago previsto y cambio exclusivo en domicilio; sin pregunta previa en recoger
    Given un pedido A domicilio inmediato con método previsto efectivo
    When el cajero captura con cuánto paga el cliente y confirma el pedido
    Then el sistema calcula delivery_change_cents y lo incluye en el ticket térmico y detalle del pedido
    And en un pedido Para recoger el POS omite preguntar método de pago durante la captura
    And en En tienda el cobro se realiza al finalizar en caja

  @BDD-SC-851
  Scenario: Programar integrado en domicilio o recoger y hora aproximada de recolección
    Given un cliente identificado por celular en modalidad A domicilio o Para recoger
    When el cajero marca el pedido como Programar
    Then reutiliza el celular del cliente sin duplicar campo telefónico
    When un pedido Para recoger inmediato incluye hora aproximada HH:MM
    Then el pedido persiste estimated_pickup_time y lo muestra en Pedidos, ticket y comanda

  @BDD-SC-852
  Scenario: Invariantes de inventario al confirmar, esperar, programar y cancelar en las tres modalidades
    Given productos con receta activa en una sucursal con inventario inicial
    When el cajero guarda un borrador En espera o un pedido SCHEDULED
    Then no se generan reservas ni movimientos de inventario
    When confirma pedidos inmediatos A domicilio, Para recoger o En tienda
    Then todos reservan insumos al confirmar y liberar o mermar al cancelar según el avance de producción

  @BDD-SC-853
  Scenario: Política de cortesía de cumpleaños, aviso en POS y uso único anual
    Given una política organizacional de cumpleaños vigente y un cliente elegible dentro de la ventana
    When el cajero selecciona al cliente y aplica la cortesía de cumpleaños en un pedido
    Then el servidor aplica el descuento antes de tarifa de envío y registra la redención REDEEMED para ese año
    When se intenta aplicar otra cortesía de cumpleaños para el mismo cliente en el mismo año
    Then el servidor rechaza la operación con birthday_courtesy_already_redeemed

  @BDD-SC-854
  Scenario: Reversión de cortesía de cumpleaños al cancelar y bloqueo en modo offline
    Given un pedido con una cortesía de cumpleaños aplicada en estado aceptado
    When un actor autorizado cancela el pedido
    Then la redención pasa a REVERSED y el cliente recupera su elegibilidad para ese año
    And si un comando offline intenta aplicar cortesía de cumpleaños se rechaza con birthday_courtesy_requires_online

  @BDD-SC-855
  Scenario: Reporte mensual de cumpleañeros con consentimiento y descarga CSV
    Given clientes registrados con distintas fechas de nacimiento y preferencias de marketing_opt_in
    When un usuario autorizado consulta el reporte de cumpleañeros de un mes filtrando por promociones
    Then recibe únicamente los cumpleañeros que cumplen el filtro junto con su celular y estado de cortesía
    And la exportación CSV neutraliza fórmulas peligrosas y un usuario sin permiso recibe 403

  @BDD-SC-856
  Scenario: Historial reciente del cliente y repetir pedido en POS con precios vigentes
    Given un cliente con pedidos anteriores donde un producto ya no está disponible en la sucursal actual
    When el cajero consulta los últimos pedidos del cliente y pulsa Repetir
    Then carga al carrito los productos disponibles con precios vigentes y señala el producto no disponible omitido
```

## Regla de expansión

Cada historia nueva deberá incluir:

- escenario feliz,
- validaciones,
- permisos,
- fallo de proveedor,
- reintento,
- offline cuando aplique,
- auditoría,
- reversión o compensación,
- concurrencia cuando aplique.

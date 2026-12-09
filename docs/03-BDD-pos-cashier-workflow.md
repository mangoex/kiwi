# BDD — POS de Cajero

## BDD-FEAT-121 Operación de recoger y domicilio

@PRD-FR-253 @PRD-FR-254 @pos
Feature: Captura clara conservando contratos
  @BDD-SC-566
  Scenario: Recoger distingue cobro inmediato y al entregar
    Given un Cajero inicia un pedido nuevo
    Then ve Recoger en caja con Cobrar al entregar y Domicilio, sin mesas
    When elige Cobrar ahora para recoger
    Then se conserva el contrato dine-in de cobro inmediato
    And Cobrar al entregar conserva takeout sin pago confirmado
  @BDD-SC-567
  Scenario: Buscar y personalizar desde inicio
    Given el menú tiene productos con opciones y grupos obligatorios
    When busca un producto desde el inicio del catálogo
    Then puede seleccionarlo sin recorrer categorías
    And debe completar las opciones obligatorias
    And puede capturar cantidad y nota por línea sin perder extras ni instrucciones
    And el detalle del carrito muestra el nombre completo en letra grande sin icono de producto
    And precio base e importe cotizado se muestran en renglones separados del nombre
    And los controles de cantidad se ordenan verticalmente: sumar, cantidad editable y restar
    And Eliminar queda separado de esos controles y se conservan notas y complementos legibles
    And puede quitar individualmente una sugerencia sin modificar el carrito ni el total
    And puede cerrar todo el bloque de sugerencias desde su encabezado sin modificar la cuenta
    And agregar desde una sugerencia la oculta y una actualización de recomendaciones no la restaura
    And una actualización tampoco restaura un bloque cerrado globalmente para el cliente actual
    And cambiar o limpiar el cliente permite iniciar un contexto nuevo de sugerencias y reabre el bloque
    And una nota histórica mayor de 500 sólo se conserva con su fuente activa original
    And borrar o reordenar otras líneas conserva esa fuente, sin copiarla ni repetirla

  @BDD-SC-836
  Scenario: Cobrar al entregar permite confirmar sin método previsto manteniendo domicilio y cobrar ahora
    Given un Cajero captura un pedido en Recoger en caja con Cobrar al entregar
    When abre Revisar pedido sin seleccionar método de pago
    Then el bloque de método de pago aparece como opcional y Confirmar pedido está habilitado
    When confirma el pedido sin elegir método
    Then el sistema crea la orden ACCEPTED con pago pendiente y sin método previsto, reservando inventario y creando tareas KDS
    And aparece en Pedidos como Pago pendiente y permite cobrarse después con Efectivo preseleccionado o cualquier otro método
    And si elige opcionalmente un método en Cobrar al entregar puede desmarcarlo antes de confirmar
    And un pedido a Domicilio sin método previsto sigue rechazándose con payment_method_intent_required

## BDD-FEAT-122 Espera sin efectos operativos

@PRD-FR-255 @pos @recovery
Feature: Borradores distintos de órdenes aceptadas
  @BDD-SC-568
  Scenario: Navegar y recuperar captura
    Given un carrito con cantidades, notas, complementos y domicilio seleccionado
    When navega a Pedidos y vuelve o recarga el POS
    Then recupera la captura activa en el mismo usuario, sucursal, caja y transporte
    And vuelve a cotizar con Python antes de confirmar
  @BDD-SC-569
  Scenario: Dejar en espera sin enviar
    Given una captura que todavía no se confirmó
    When la deja en espera y empieza otra
    Then recupera el borrador sin crear órdenes, reservas, pagos, tareas ni impresión
    And un contexto distinto no puede recuperarlo
    And cerrar sesión elimina los borradores locales
  @BDD-SC-570
  Scenario: Fallo de almacenamiento o confirmación incierta
    Given el navegador rechaza almacenamiento o hay un checkout sin respuesta definitiva
    When intenta guardar o recuperar como otra venta
    Then se informa el fallo sin afirmar éxito
    And el intento incierto se recupera antes de permitir duplicar la captura

## BDD-FEAT-123 Seguimiento y pago preciso

@PRD-FR-256 @PRD-FR-257 @PRD-FR-258 @payments @security
Feature: Estados independientes y cobro autorizado
  @BDD-SC-571
  Scenario: Datos históricos canónicos de domicilio y personalización
    Given una orden con teléfonos estructurados, domicilio y notas en su snapshot
    When abre su detalle
    Then ve teléfono, dirección, referencias, instrucciones y notas de sus líneas
    And editar el catálogo del cliente no altera esa presentación histórica
    And el enlace de contacto conserva el teléfono normalizado con su código de país
    And ACCEPTED con tareas pendientes muestra Cocina pendiente y Pago pendiente separadamente
  @BDD-SC-572
  Scenario: Efectivo recibido suficiente con cálculo Python
    Given un pedido por 19000 centavos
    When captura 200.00 como efectivo recibido
    Then Python devuelve recibido 20000 y cambio 1000
    And un recibido menor, booleano, float, negativo o fracción inválida bloquea confirmar
    And el pago se mantiene por 19000 y reintentar conserva la misma identidad
    And si otra caja ya confirmó el pago se consulta el mismo pedido antes de mostrar Pagado
    And una consulta fallida conserva la intención pendiente sin volver a recibir dinero
    And no se muestra cambio inventado para el pago confirmado por otra intención
  @BDD-SC-573
  Scenario: Entrega y cancelación dependen de autoridad y estado
    Given un Cajero sin orders.fulfill ni orders.cancel
    When abre una orden pagada o pendiente
    Then pagar no la marca entregada y no se ofrecen acciones no autorizadas
    And un actor con orders.fulfill sólo ve transiciones vigentes con confirmación física
    And no se añade cancelación hasta verificar concurrencia con pago y cocina
    And recuperar no duplica envío a cocina ni confunde impresión en cola con impresa
    And tareas CANCELLED históricas no bloquean READY cuando todas las activas completan tras enmendar
    And ninguna tarea activa pendiente puede omitirse para habilitar entrega

  @BDD-SC-837
  Scenario: Pedidos inicia filtrado al día de hoy sin ocultar programados ni bloquear historial completo
    Given un Cajero abre la sección Pedidos en una sucursal con su zona horaria local
    When carga la pestaña Todos por defecto
    Then el filtro Día inicia en la fecha actual de la sucursal y consulta sólo el rango UTC de hoy
    When cambia a la pestaña Programados
    Then no se envía filtro de fecha de creación de hoy y se muestran todos los pedidos programados pendientes
    When regresa a Todos y pulsa Limpiar filtros
    Then el campo Día queda vacío y puede consultar pedidos de cualquier fecha

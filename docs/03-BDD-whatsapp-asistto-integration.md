# BDD-FEAT-143 Integración conversacional de WhatsApp vía Asistto Tech Provider

Feature: Integración omnicanal con Asistto para atención de clientes y pedidos WhatsApp en Kiwi

  @BDD-SC-695
  Scenario: Autenticación simétrica e idempotencia del webhook Asistto
    Given la integración de WhatsApp está habilitada con un secreto de webhook configurado
    When Asistto envía un mensaje con encabezado Authorization Bearer válido y message_id único
    Then Kiwi valida la credencial y procesa la solicitud
    And una repetición idéntica con el mismo message_id devuelve la respuesta previa sin duplicar turnos ni comandas
    But una solicitud con token inválido o ausente es rechazada con código 401 sin consultar el dominio

  @BDD-SC-696
  Scenario: Reconocimiento de cliente existente, historial y validación de domicilio
    Given un cliente con teléfono registrado en customer_phones y domicilio habitual en customer_addresses
    When el cliente envía un mensaje desde su WhatsApp
    Then el agente lo saluda por su nombre registrado
    And si solicita servicio a domicilio el agente le ofrece validar su dirección habitual
    And si solicita sugerencias el agente consulta sus favoritos en el historial de order_lines

  @BDD-SC-697
  Scenario: Generación de comanda conversacional con catálogo vigente sin alucinación de precios
    Given una sucursal activa con catálogo de productos y precios oficiales en centavos
    When el cliente pide platillos en lenguaje natural a través de WhatsApp
    Then el agente resuelve exclusivamente productos y modificadores disponibles en esa sucursal
    And si el platillo exige modificadores obligatorios formula una pregunta de clarificación
    And cotiza el total exacto usando los precios de la base de datos sin inventar importes

  @BDD-SC-698
  Scenario: Registro directo de orden en POS con caja cerrada sin exigir cash_shift_id
    Given la sucursal mapeada tiene la caja cerrada y no existe turno de caja activo
    When el cliente confirma su orden a través de WhatsApp
    Then Kiwi persiste el pedido en models.orders con channel WHATSAPP, status PENDING y cash_shift_id nulo
    And asigna un folio correlativo oficial de la sucursal
    And al iniciar el cajero su turno en el POS la orden aparece inmediatamente en el conteo de pedidos pendientes

  @BDD-SC-699
  Scenario: Coexistencia con WhatsApp Business móvil y pausa ante intervención humana
    Given un chat activo atendido por el bot de Kiwi en modo coexistencia
    When el cliente solicita hablar con un humano o el personal responde desde la app móvil de WhatsApp Business
    Then Kiwi transiciona el estado de la conversación a PAUSED durante la ventana de tiempo configurada
    And el bot no interfiere con la conversación humana mientras el estado permanezca pausado

  @BDD-SC-825
  Scenario: Validación de horarios por sucursal, zona horaria local, aviso de sucursal cerrada, precedencia del fallback y cobertura de pedidos de lanzamiento
    Given sucursales activas cuyos horarios provienen exclusivamente de branch_operating_hours (incluyendo La Primavera SUC06) evaluados en la zona horaria IANA de cada sucursal (America/Mazatlan UTC-7 por defecto para Culiacán/Sinaloa)
    When un cliente consulta horarios, ubicación, teléfono o solicita levantar un pedido por WhatsApp
    Then el contexto del agente incluye la ubicación completa (dirección, número interior y entre calles cuando existan), teléfono registrado (o `Tel: No registrado` cuando falte), la hora local actual, el estado ABIERTA o CERRADA de cada sucursal, su próxima apertura, sus horarios exactos sin overrides fijos en prompt y su disponibilidad de pedidos por WhatsApp (`DISPONIBLE` para La Primavera SUC06 y `SOLO CONSULTA` para las demás sucursales activas)
    And tanto el prompt del sistema como el fallback conversacional comparten ubicación, teléfono y horarios de todas las sucursales activas sin inventar datos, pero aclaran que durante la etapa de lanzamiento el servicio para levantar pedidos por WhatsApp está disponible exclusivamente para la sucursal La Primavera (SUC06)
    And el aviso y flujo para levantar pedidos cuando la sucursal está cerrada aplica específicamente cuando La Primavera se encuentra CERRADA, instruyendo informar sus horarios y registrar el pedido pendiente para considerarlo en cuanto abran
    And si responde el fallback conversacional ante consultas de horario, ubicación o teléfono, las consultas de horario mantienen precedencia sobre saludos, sucursales y menú (incluyendo mensajes combinados como "Hola, ¿cuáles son sus horarios?" y formas verbales en singular como "abre" o "cierra")

  @BDD-SC-834
  Scenario: Interrogación completa de modificadores por producto (obligatorios, opcionales y anidados) y validación fail-closed al registrar pedidos WhatsApp
    Given productos activos con grupos de modificadores directos y compartidos (obligatorios como tipo de pan/tortilla y opcionales de personalización como tipo de queso, aderezo, extras y comentarios), opciones con modificadores anidados (product_component hacia component_product_id) y overrides de disponibilidad/precio por sucursal (branch_modifier_options / branch_product_availability) para La Primavera
    When un cliente solicita uno o varios productos con modificadores por WhatsApp o envía un pedido estructurado por webhook
    Then el contexto del catálogo para KiwiBot refleja la autoridad vigente de la sucursal de pedidos (La Primavera o sucursal activa de respaldo), aplicando branch_modifier_options (ocultando opciones con is_enabled=False y usando price_delta_cents de sucursal), excluyendo opciones legadas de ingredientes (ingredient_variation_products.add_option_id/remove_option_id) y duplicados de preset_instruction, e incluyendo modificadores anidados de componentes seleccionables (component_product_id)
    And tanto render_system_prompt como el fallback conversacional de generate_ai_reply preguntan por cada producto solicitado todos sus grupos de modificadores configurados (obligatorios y opcionales) enumerando todas las opciones disponibles y sus costos extra, así como los modificadores anidados de componentes elegibles, extras y comentarios
    And al registrar una orden WhatsApp (process_webhook_order), si falta algún modificador obligatorio (directo, compartido o anidado de un componente elegido) o se excede el máximo de selecciones de un grupo, Kiwi rechaza fail-closed sin persistir órdenes ni líneas parciales y registra el error en la bitácora del webhook

  @BDD-SC-857
  Scenario: Confirmación conversacional de pedido por WhatsApp registra orden PENDING en POS con precios autoritativos e idempotencia
    Given una sucursal autorizada para pedidos WhatsApp (La Primavera) sin turno de caja abierto y productos activos con precios y modificadores en BD
    When el cliente confirma su pedido en la conversación de WhatsApp y el agente invoca la herramienta de registro estructurado
    Then Kiwi recalcula los precios de productos y modificadores en centavos desde la base de datos ignorando importes alucinados
    And persiste la orden en models.orders con channel WHATSAPP, status PENDING, order_type real (takeout o delivery) y cash_shift_id nulo
    And si falla algún modificador obligatorio, la dirección en delivery o la sucursal no está autorizada, rechaza fail-closed sin crear órdenes parciales
    And un reintento idéntico con el mismo message_id no duplica el pedido y devuelve la referencia existente

  @BDD-SC-858
  Scenario: Visibilidad inmediata de pedidos WhatsApp en el POS y bandeja dedicada /whatsapp-orders
    Given la integración WHATSAPP está habilitada y mapeada a la sucursal activa en channel_store_mappings
    When el POS consulta el perfil de sesión, el conteo de pendientes, la vista Pedidos y la bandeja /whatsapp-orders
    Then _pos_module_availability expone whatsapp en True
    And la orden WHATSAPP en estado PENDING se refleja en /orders/pending-count, en /orders/accounts con etiqueta WhatsApp y en /pos/whatsapp/orders

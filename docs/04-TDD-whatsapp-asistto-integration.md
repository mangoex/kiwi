# TDD - Integración conversacional WhatsApp Asistto

### TDD-TS-145 Suite de integración conversacional WhatsApp Asistto

Verificación dirigida del adaptador de WhatsApp (Asistto Tech Provider), el agente conversacional,
el reconocimiento de clientes, el registro de pedidos desacoplado de turnos de caja y la configuración
en el panel de administración.

### TDD-TC-398 Verificación de autenticación y payload del webhook Asistto
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc398_whatsapp_webhook_authentication_and_idempotency`
- Propósito: Verificar que `POST /api/v1/integrations/whatsapp/webhook` rechace solicitudes sin token o con token inválido con 401, acepte payloads válidos de Asistto con Bearer token configurado y maneje la idempotencia mediante `message_id`.

### TDD-TC-399 Resolución de cliente, direcciones y favoritos por teléfono normalizado
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc399_customer_identification_and_address_lookup`
- Propósito: Verificar que al recibir un número telefónico en el webhook, el adaptador normalice el número a 10 dígitos, identifique el registro en `customer_phones`, recupere el nombre del cliente en `customers`, sus direcciones en `customer_addresses` y sus platillos frecuentes en `order_lines`.

### TDD-TC-400 Persistencia de orden en POS con canal WHATSAPP y cash_shift_id nulo
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc400_whatsapp_order_persistence_with_closed_shift`
- Propósito: Verificar que la confirmación de un pedido por WhatsApp persista la orden en `models.orders` con `channel="WHATSAPP"`, `status="PENDING"`, folio oficial de la sucursal `#KIWI-XXXX`, total en centavos exacto y `cash_shift_id=None`, y que `/orders/pending-count` lo contabilice inmediatamente.

### TDD-TC-401 Configuración en Admin con Master Prompt y despacho de respuesta a Asistto
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc401_whatsapp_admin_config_and_outbound_dispatch`
- Propósito: Verificar que un usuario con `admin.manage` pueda guardar y recuperar la configuración de WhatsApp en `IntegrationsService` (incluyendo `master_prompt`, `webhook_secret`, `return_url`, `auth_token`, `coexistence_enabled`), protegiendo secretos y enviando respuestas formateadas a la URL de retorno de Asistto.

### TDD-TC-496 Horarios por sucursal desde BD, zona horaria America/Mazatlan, cobertura de lanzamiento (solo pedidos La Primavera) y precedencia de fallback
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc496_whatsapp_branch_schedules_closed_notice_and_la_primavera`, `apps/api/tests/test_whatsapp_integration.py::test_tc496c_whatsapp_launch_scope_info_all_branches_orders_only_la_primavera`
- Propósito: Verificar que `WhatsAppAdapter.build_runtime_context` y `render_system_prompt` lean exclusivamente `branch_operating_hours` para todas las sucursales incluida La Primavera (sin override fijo), expongan dirección completa (`interior_number`, `cross_streets`), teléfono registrado o `Tel: No registrado`, disponibilidad por sucursal (`DISPONIBLE` en La Primavera vs `SOLO CONSULTA` en las demás), evalúen apertura y cierre en la zona horaria por defecto `America/Mazatlan` (UTC-7 vs UTC-6), restrinjan la toma de pedidos por WhatsApp (incluido el aviso de sucursal cerrada para atender al abrir) exclusivamente a La Primavera, y que el fallback de `generate_ai_reply` atienda consultas de ubicación/teléfono/horarios para todas las sucursales priorizando horarios y aclarando la cobertura exclusiva de pedidos en La Primavera.

### TDD-TC-505 Cobertura completa de modificadores en KiwiBot (prompt, fallback, overrides de sucursal, componentes anidados y validación fail-closed al registrar pedido)
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc505a_whatsapp_context_applies_branch_overrides_excludes_legacy_and_includes_nested_component_modifiers`, `apps/api/tests/test_whatsapp_integration.py::test_tc505b_whatsapp_prompt_and_fallback_ask_all_groups_and_options_per_product`, `apps/api/tests/test_whatsapp_integration.py::test_tc505c_whatsapp_order_registration_enforces_required_direct_shared_and_nested_modifiers_atomically`
- Propósito: Verificar que `build_runtime_context` aplique overrides de `branch_modifier_options` y disponibilidad de productos de la sucursal de pedidos, excluya opciones legadas de ingredientes y duplicados de `preset_instruction`, incluya modificadores anidados de `component_product_id`, que `render_system_prompt` y el fallback de `generate_ai_reply` pregunten por cada producto todos sus grupos de modificadores (obligatorios y opcionales) enumerando todas sus opciones, y que `process_webhook_order` valide de forma fail-closed y atómica los modificadores obligatorios y límites máximos antes de persistir órdenes.

### TDD-TC-527 Puente conversacional WhatsApp → Pedido PENDING en POS con precios autoritativos, validación fail-closed e idempotencia
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc527a_whatsapp_conversational_confirmation_persists_pending_order_with_db_prices_and_idempotency`, `apps/api/tests/test_whatsapp_integration.py::test_tc527b_whatsapp_conversational_order_fails_closed_on_missing_required_modifier_or_wrong_branch`
- Propósito: Verificar que al confirmar un pedido en el flujo conversacional de `POST /api/v1/integrations/whatsapp/webhook` mediante tool calling `register_whatsapp_order`, Kiwi recalcule precios de producto y modificadores desde BD, persista `models.orders` con `channel="WHATSAPP"`, `status="PENDING"`, `cash_shift_id=None` y `order_type` real, deduplique reintentos del mismo `message_id`, y rechace fail-closed modificadores obligatorios faltantes, sucursales `SOLO CONSULTA` o `delivery` sin domicilio.

### TDD-TC-528 Disponibilidad de módulo POS WhatsApp y bandeja /whatsapp-orders en pos-web
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc528_pos_module_availability_exposes_whatsapp_when_enabled_and_mapped`, `tests/frontend/test_pos_whatsapp_channel.mjs`
- Propósito: Verificar que `_pos_module_availability` exponga `whatsapp=True` cuando la integración y el mapeo de sucursal están activos, y que el frontend `pos-web` exponga la ruta `/whatsapp-orders`, el ítem de navegación `WhatsApp` con conteo y la etiqueta WhatsApp en `History.tsx`.

### TDD-TC-529 Alineación con Prompt Maestro ágil, defaults de modificadores, observabilidad de errores LLM y pausa humana
- Archivo: `apps/api/tests/test_whatsapp_integration.py::test_tc529a_whatsapp_agile_master_prompt_respects_no_variation_asking_and_applies_default_required_modifiers`, `apps/api/tests/test_whatsapp_integration.py::test_tc529b_whatsapp_logs_openrouter_error_and_fallback_stays_concise_under_4096`, `apps/api/tests/test_whatsapp_integration.py::test_tc529c_whatsapp_conversation_pause_on_escalation_media_team_and_reopen_on_new_order`, `apps/api/tests/test_whatsapp_integration.py::test_tc529d_whatsapp_included_selections_pricing_and_free_default_modifiers`, `apps/api/tests/test_whatsapp_integration.py::test_tc529e_whatsapp_agile_confirmation_hides_internal_fields_and_fallback_escalates`, `apps/api/tests/test_whatsapp_integration.py::test_tc529f_whatsapp_history_resets_after_order_created_or_escalation`, `apps/api/tests/test_whatsapp_integration.py::test_tc529g_whatsapp_delivery_order_with_enabled_tariff_policy_applies_and_captures_delivery_fee`
- Propósito: Verificar que el Prompt Maestro ágil suprima las preguntas forzadas de variaciones, filtre descripciones internas (`Producto creado desde Admin.`), aplique modificadores obligatorios predeterminados sin costo extra (`fritura`, `panela`, `integral`, `cilantro`), respete `included_selections` en el cálculo de precios de modificadores, oculte campos internos (`Folio`, `PENDING`, `POS`) en la confirmación ágil, escale de forma limpia ante fallos/timeouts de OpenRouter en modo ágil, reinicie el historial conversacional tras registrar un pedido o escalar, resuelva y capture la tarifa de envío vigente (`delivery_fee`) en pedidos WhatsApp a domicilio, registre errores de OpenRouter como `ai_provider_error` sin exponer secretos, y gestione pausa/reapertura por intervención humana, quejas/escalado o multimedia no solicitada.

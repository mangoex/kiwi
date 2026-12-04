# TDD-TS-164 Pagos mixtos atómicos, conciliación, offline y regla SAT

Cubre `PRD-FR-305..308`, `SDD-ADR-050` y `SDD §73` sobre SQLite, PostgreSQL 16, `edge-gateway`
y POS web.

## TDD-TC-497 Cobro mixto atómico N métodos, snapshot único y rechazos de frontera

Suite: `apps/api/tests/test_mixed_payments.py`.

Verifica cobro de 2 métodos (`20000 cash + 30000 debit_card`) y 3 métodos (`15000 credit_card +
15000 credit_card + 20000 cash`) vía `POST /api/v1/orders/{id}/payments`: valida N filas en
`payments` con mismo `settlement_group_id` y `leg_index = 0..N-1`, exactamente 1 fila en
`sales_operation_snapshots` y 1 fila en `delivery_sale_snapshots` en pedidos a domicilio.
Verifica rechazo fail-closed (`invalid_payment_split`, `invalid_payment_amount`,
`invalid_payment_method`, `payment_total_mismatch`) y rollback total ante fallos inyectados
`after_payment_leg_insert` y `after_sales_snapshot`.

## TDD-TC-498 Efectivo recibido y cambio sobre suma de tramos cash

Suite: `apps/api/tests/test_mixed_payments.py`.

Verifica `/orders/quote`, `/orders/{id}/payment-preview` y `/orders/{id}/payments`: valida
`received_cash` únicamente contra la suma de los tramos `cash` (incluyendo múltiples tramos
`cash`), rechaza más de dos decimales (`cash_received_invalid`), importe menor al efectivo
del cobro (`cash_received_insufficient`) y `received_cash` cuando ningún tramo es efectivo.

## TDD-TC-499 Idempotencia exacta, conflicto, recibos cerrados y carrera concurrente

Suites: `apps/api/tests/test_mixed_payments.py` y `apps/api/tests/test_mixed_payments_postgres.py`.

Verifica replay idempotente sin duplicados, `payment_idempotency_conflict` ante cualquier
mutación de tramos/orden/montos/caja/recibido, `OrderCommandReceiptV2` y `operational_intents`
bajo política activa de corte ciego, y barrera concurrente en PostgreSQL 16 garantizando un
único ganador (`payment_already_confirmed` al perdedor) y cero duplicados ante replay paralelo.

## TDD-TC-500 Conciliación de caja, corte ciego, reportes y Agent Tools por método

Suites: `apps/api/tests/test_mixed_payments.py` y `apps/api/tests/test_mixed_payments_postgres.py`.

Verifica que `calculate_expected_cash`, `_cash_summary_for_shift`, `UserCashCutService.finalize`,
`blind_cash_phase2` (`debit_card -> debit`, `credit_card -> credit`), `reconciliation_reports`,
`delivery_fee_report` y `get_agent_payments_by_method` atribuyen exactamente cada tramo a su
medio sin duplicar ventas ni marcar falsos snapshots faltantes.

## TDD-TC-501 Reapertura, corrección post-pago y elegibilidad fiscal con pago mixto

Suites: `apps/api/tests/test_mixed_payments.py` y `apps/api/tests/test_mixed_payments_postgres.py`.

Verifica solicitud, aprobación y aplicación de `order_correction` sobre un pedido pagado con
dos o más métodos: valida `settlement_delta_cents` contra la suma total de tramos, enlace al
tramo primario y elegibilidad fiscal posterior en `invoicing.eligibility.payment_snapshot`.

## TDD-TC-502 Regla SAT CFDI 4.0 de FormaPago por mayor importe y desempate

Suites: `apps/api/tests/test_mixed_payments.py` y `apps/api/tests/test_mixed_payments_postgres.py`.

Verifica `invoicing/sat_payment_form.py`, `create_self_invoice_receipt`, `issue_invoice` y
`commands.prepare_fiscal_command`: agrupación por clave SAT `c_FormaPago` (dos tarjetas de
crédito suman antes de comparar), prioridad determinista de empate `03 > 04 > 28 > 31 > 01`,
ajuste neto tras `order_payment_adjustments`, factura multi-pedido y fallo cerrado
`fiscal_payment_method_unknown`.

## TDD-TC-503 Migración 0110, tickets térmicos y paridad offline edge-gateway

Suites: `apps/api/tests/test_mixed_payments.py` y `apps/api/tests/test_mixed_payments_postgres.py`.

Verifica `alembic upgrade/downgrade` `0110_mixed_payments_atomic` en SQLite y PostgreSQL 16
(permitido sin historia mixta y bloqueado con `RuntimeError` ante historia mixta), proyección
`print_device_views.py` contra `print-ticket-payload-v2.schema.json` conservando la comanda
de cocina libre de dinero, y flujo local/sync en `edge-gateway` + `offline_orders.py`.

## TDD-TC-504 UI POS, congelación de intento, tickets térmicos y autofactura frontend

Suite: `tests/frontend/test_pos_mixed_payments.mjs`.

Verifica `parseMxnToCents` (máximo dos decimales, sin `float`), `cashierPayment.ts` esquema v2
(congelación de `payments[]`, compatibilidad v1, errores definitivos), `buildTicketPrintData` /
`formatTicketText` con desglose de métodos y contratos estáticos de `SplitPaymentEditor.tsx`,
`PointOfSale.tsx`, `CashierPaymentDialog.tsx`, `History.tsx` y `InvoicingView.tsx`.

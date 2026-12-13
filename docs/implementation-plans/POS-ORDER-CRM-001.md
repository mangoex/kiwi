# POS-ORDER-CRM-001 — Plan de implementación y mapeo de Historias de Usuario

**Riesgo:** `R3` (dinero/descuentos, clientes/PII, inventario, migración de esquema `0113`, concurrencia, offline y permisos).
**Especificaciones autoritativas:** `PRD-FR-315..322` (`docs/01-PRD.md`), `SDD §75` (`docs/02-SDD.md`), `BDD-FEAT-164` / `BDD-SC-847..856` (`docs/03-BDD.md`), `TDD-TS-167` / `TDD-TC-517..526` (`docs/04-TDD.md`).

## Mapeo de Historias de Usuario (HU-01..HU-10)

| Historia | Requisito PRD | Escenario BDD | Caso TDD | Alcance principal |
|---|---|---|---|---|
| **HU-01** Selección inicial de 3 modalidades y flujo progresivo sin cuenta vacía | `PRD-FR-315` | `BDD-SC-847` | `TDD-TC-520` | `OrderModeStartPanel.tsx`, `PointOfSale.tsx`, `posOrderFlow.ts` |
| **HU-02** Celular único (10 dígitos), búsqueda multisucursal y alta/edición inline | `PRD-FR-316` | `BDD-SC-848` | `TDD-TC-517`, `TDD-TC-518` | `GET /api/v1/pos/customers/lookup`, `PUT /api/v1/customers/{id}/pos-profile`, `CustomerInlineEditModal.tsx` |
| **HU-03** Captura ágil *En tienda* (sólo nombre + invitación cumpleaños con celular) | `PRD-FR-315`, `PRD-FR-316` | `BDD-SC-847`, `BDD-SC-848` | `TDD-TC-517` | `OrderModeStartPanel.tsx`, bloqueo cumpleaños sin celular |
| **HU-04** Direcciones múltiples ágiles y dirección "sólo para este pedido" | `PRD-FR-317` | `BDD-SC-849` | `TDD-TC-519` | `AgileAddressForm.tsx`, `delivery_address_override`, defaults de sucursal |
| **HU-05** Método de pago previsto y cambio exclusivo en *A domicilio* | `PRD-FR-318` | `BDD-SC-850` | `TDD-TC-520` | `cashierCapture.ts`, `delivery_cash_tender_cents`, `receiptFormatter.ts`, `History.tsx` |
| **HU-06** Programar integrado + hora aproximada *Para recoger* | `PRD-FR-319` | `BDD-SC-851` | `TDD-TC-521` | `estimated_pickup_time`, `OrderModeStartPanel.tsx`, `OrderDetailV2` |
| **HU-07** Invariantes de inventario (confirmar / espera / cancelar) en 3 modalidades | `PRD-FR-320` | `BDD-SC-852` | `TDD-TC-522` | `create_local_order`, `_cancel_order` regresión |
| **HU-08** Política y cortesía de cumpleaños 1 vez/año con reversión al cancelar | `PRD-FR-321` | `BDD-SC-853`, `BDD-SC-854` | `TDD-TC-523`, `TDD-TC-526` | `birthday_courtesy.py`, migración `0113`, `offline_orders.py` |
| **HU-09** Reporte mensual de cumpleañeros, WhatsApp y consentimiento de privacidad | `PRD-FR-316`, `PRD-FR-322` | `BDD-SC-855` | `TDD-TC-524` | `GET /api/v1/customers/birthdays`, `CustomersList.tsx`, `Customers.tsx` |
| **HU-10** Historial reciente del cliente en POS y repetir pedido a un toque | `PRD-FR-322` | `BDD-SC-856` | `TDD-TC-525` | `GET /api/v1/customers/{id}/recent-orders`, `CustomerRecentOrdersModal.tsx` |

## Tareas y criterios de salida

1. **T1 — Cadena documental y trazabilidad:** PRD, SDD, BDD, TDD y matriz actualizados sin colisiones en `tests/architecture/test_traceability.py`.
2. **T2 — Esquema y migración `0113`:** tablas `organization_birthday_policies`, `customer_birthday_redemptions`, columnas en `customers`/`orders`, schemas v2 sincronizados y `HEAD_REVISION` validado.
3. **T3 — Backend y contratos:** dominio de unicidad celular, lookup multisucursal seguro (`CORTE-CIEGO-001`), direcciones ágiles/temporales, cambio de reparto, hora aproximada, cortesía de cumpleaños, reporte CSV/JSON e historial reciente (`pytest`, `ruff`, `mypy`, PostgreSQL 16).
4. **T4 — Frontend POS, Impresión, Historial y Admin:** flujo guiado por 3 modalidades, edición inline, tickets térmicos 42 columnas, pestaña de cumpleañeros y política en Admin (`pnpm typecheck`, `test:frontend-semantic`, builds `pos-web` y `admin-web`).
5. **T5 — Auditoría independiente R3 (Sol):** revisión fresca de seguridad, concurrencia, privacidad, reversibilidad e integridad histórica antes del cierre local (`GOV-REL-001`: sin push ni deploy productivo).

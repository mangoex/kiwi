# BDD — Pagos mixtos atómicos con N métodos y regla SAT

## BDD-FEAT-161 Pagos mixtos atómicos con N métodos y regla SAT

@PRD-FR-305 @PRD-FR-306 @PRD-FR-307 @PRD-FR-308 @payments @mixed-payments
Feature: Cobro mixto atómico, conciliación por medio, offline y FormaPago SAT

  @BDD-SC-826
  Scenario: Cobro mixto atómico con 2 y N métodos y snapshot único de venta
    Given existe un turno abierto y un pedido confirmado de 50000 centavos (con y sin envío)
    When el cajero confirma un cobro mixto con 20000 en cash y 30000 en debit_card o con 3 tramos (15000 credit_card, 15000 credit_card y 20000 cash)
    Then todas las filas en payments comparten settlement_group_id con leg_index secuencial 0..N-1 en una sola transacción
    And se crea exactamente un sales_operation_snapshot por el total neto de 50000 y a lo sumo un delivery_sale_snapshot sin duplicar ventas ni entregas

  @BDD-SC-827
  Scenario: Validación fail-closed ante suma incorrecta, límites, tipos inválidos o mezcla ambigua
    Given un pedido pagable de 50000 centavos
    When se envía payments vacío, mayor a 10 tramos, monto 0/negativo/float/booleano, método inválido, suma distinta al total o mezcla de method/amount_cents con payments
    Then el servidor rechaza con invalid_payment_split, invalid_payment_amount, invalid_payment_method o payment_total_mismatch sin confirmar filas ni mutar caja

  @BDD-SC-828
  Scenario: Efectivo recibido y cambio calculados sólo sobre la suma de tramos cash
    Given un pedido de 50000 centavos con 30000 debit_card y 20000 cash (o dos tramos cash de 10000 cada uno)
    When el cajero cotiza o confirma con received_cash "500.00"
    Then Python calcula cambio de 30000 centavos únicamente contra la porción en efectivo de 20000
    And un recibido menor a 20000 falla con cash_received_insufficient, >2 decimales falla con cash_received_invalid y enviar received_cash sin tramo cash falla con cash_received_invalid

  @BDD-SC-829
  Scenario: Idempotencia exacta, conflicto, atomicidad y concurrencia en pagos mixtos
    Given un pedido aceptado y un turno abierto
    When se repite el cobro mixto con el mismo Idempotency-Key y payload idéntico
    Then devuelve la misma respuesta sin duplicar pagos, snapshots, eventos ni impresiones
    And cambiar cualquier tramo, método, orden de tramos, caja o received_cash con la misma clave devuelve payment_idempotency_conflict
    And ante fallo inyectado tras insertar tramos o snapshot no persiste ningún tramo y en carrera concurrente sólo gana una intención devolviendo payment_already_confirmed a la otra

  @BDD-SC-830
  Scenario: Caja, corte ciego, conciliación, entregas y Agent Tools atribuyen cada tramo a su medio
    Given un turno con un pedido de 50000 cobrado 20000 cash y 30000 debit_card
    When se calculan expected_cash, corte por usuario, corte ciego, reporte de conciliación, reporte de envío y payments_by_method
    Then expected_cash y user_cash_cut_operations reciben únicamente 20000 de efectivo
    And blind_cash_phase2 concilia debit_card en debit por 30000 y cash en cash por 20000
    And get_agent_payments_by_method reporta 20000 en cash y 30000 en debit_card con order_count 1 y total 50000 sin falsos faltantes en delivery_fee_report

  @BDD-SC-831
  Scenario: Reapertura y corrección post-pago sobre pedido con pago mixto
    Given un pedido de 50000 pagado con 20000 cash y 30000 debit_card
    When se solicita, aprueba y aplica una reapertura reduciendo el pedido a 40000 con reembolso de 10000
    Then apply_order_correction calcula settlement_delta_cents -10000 contra la suma de todos los tramos y enlaza original_payment_id al tramo primario
    And invoicing.eligibility.payment_snapshot acredita paid_cents 40000 igual al total corregido

  @BDD-SC-832
  Scenario: Regla SAT CFDI 4.0 de FormaPago por mayor importe y desempate determinista
    Given pedidos pagados con uno o N métodos (incluyendo dos tramos credit_card agrupados, empates exactos y ajustes post-pago)
    When se solicita autofactura o factura CFDI con payment_form automático o no especificado
    Then el servidor agrupa los importes netos por clave SAT c_FormaPago y elige la de mayor monto
    And ante empate exacto aplica prioridad 03 > 04 > 28 > 31 > 01 y falla cerrado con fiscal_payment_method_unknown si algún método no está mapeado

  @BDD-SC-833
  Scenario: Paridad POS online/offline, recuperación, apertura de cajón y ticket térmico
    Given un cajero operando en POS online o en edge-gateway offline
    When captura un cobro dividido con N métodos, imprime el ticket o recupera un intento tras fallo de red
    Then PointOfSale y CashierPaymentDialog congelan el payload mixto completo con un único Idempotency-Key
    And SQLite del edge-gateway sincroniza hacia PostgreSQL central preservando todos los tramos
    And la apertura de cajón ocurre sólo si existe algún tramo cash y el ticket térmico desglosa los métodos mientras la comanda de cocina permanece libre de importes

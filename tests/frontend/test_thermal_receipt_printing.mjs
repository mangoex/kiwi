import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const temporaryDirectory = mkdtempSync(join(tmpdir(), 'restaurantos-thermal-receipt-'));
const require = createRequire(import.meta.url);

try {
  // Transpilar archivos TypeScript de impresión a CommonJS para Node
  execFileSync(
    process.execPath,
    [
      join(root, 'node_modules/typescript/bin/tsc'),
      '--target', 'ES2022',
      '--module', 'CommonJS',
      '--moduleResolution', 'node',
      '--esModuleInterop',
      '--outDir', temporaryDirectory,
      join(root, 'apps/pos-web/src/features/printing/numberToWordsMxn.ts'),
      join(root, 'apps/pos-web/src/features/printing/receiptFormatter.ts'),
      join(root, 'apps/pos-web/src/features/printing/buildReceiptData.ts'),
      join(root, 'apps/pos-web/src/features/printing/printerService.ts'),
    ],
    { cwd: root, stdio: 'pipe' }
  );

  const numModule = require(join(temporaryDirectory, 'numberToWordsMxn.js'));
  const { numberToWordsMxn, enteroALetras } = numModule;

  const fmtModule = require(join(temporaryDirectory, 'receiptFormatter.js'));
  const {
    formatTicketText,
    formatKitchenText,
    generateEscPosTicket,
    generateEscPosKitchen,
    ESCPOS,
  } = fmtModule;

  const buildModule = require(join(temporaryDirectory, 'buildReceiptData.js'));
  const { buildTicketPrintData, buildKitchenPrintData } = buildModule;

  const printerServiceModule = require(join(temporaryDirectory, 'printerService.js'));
  const {
    DEFAULT_PRINTER_CONFIG,
    loadPrinterConfig,
    savePrinterConfig,
    buildThermalPrintHtml,
    buildWindowsPrintBridgeBat,
    buildPythonPrintBridgeScript,
    uint8ToBase64,
  } = printerServiceModule;

  console.log('1. Probando conversión de número a letras en MXN...');
  assert.equal(enteroALetras(0), 'CERO');
  assert.equal(enteroALetras(1), 'UN');
  assert.equal(enteroALetras(21), 'VEINTIUN');
  assert.equal(enteroALetras(100), 'CIEN');
  assert.equal(enteroALetras(360), 'TRESCIENTOS SESENTA');
  assert.equal(enteroALetras(1000), 'UN MIL');
  assert.equal(enteroALetras(2500), 'DOS MIL QUINIENTOS');

  assert.equal(numberToWordsMxn(0), 'SON: CERO PESOS 00/100 M.N.');
  assert.equal(numberToWordsMxn(100), 'SON: UN PESO 00/100 M.N.');
  assert.equal(numberToWordsMxn(36000), 'SON: TRESCIENTOS SESENTA PESOS 00/100 M.N.');
  assert.equal(numberToWordsMxn(31034), 'SON: TRESCIENTOS DIEZ PESOS 34/100 M.N.');
  assert.equal(numberToWordsMxn(152450), 'SON: UN MIL QUINIENTOS VEINTICUATRO PESOS 50/100 M.N.');

  console.log('2. Probando formateo de Ticket térmico con el diseño idéntico al de Kiwi Soft Restaurant...');
  const ticketData = {
    folio: '102778',
    orderNumber: 68,
    createdAt: '06/11/2026 02:06:04 PM',
    customerName: 'VERONICA COTA',
    customerPhone: '6673030384',
    colonia: 'KIWI PASAN POR EL',
    zone: 'PASA POR EL',
    serviceTypeLabel: 'PASA POR EL',
    lines: [
      { quantity: 1, productName: 'AGUA MINERAL', totalCents: 3000 },
      { quantity: 1, productName: 'CHILE JALAPEÑO EXTR', totalCents: 2800 },
      { quantity: 1, productName: 'ENSALADA DE ARANDAN', totalCents: 13000 },
      { quantity: 1, productName: 'ENSALADA DE ARANDAN', totalCents: 13000 },
      { quantity: 1, productName: 'POLLO EXTRA', totalCents: 4200 },
    ],
    subtotalCents: 31034,
    taxCents: 4966,
    totalCents: 36000,
    cashTender: {
      receivedCents: 36000,
      changeCents: 0,
    },
  };

  const formattedTicket = formatTicketText(ticketData, 42);
  assert.ok(formattedTicket.includes('KIWI COMIDA NATURAL'), 'Debe incluir el nombre comercial Kiwi');
  assert.ok(formattedTicket.includes('ELISA AMAYRANI INZUNZA DOMINGUEZ'), 'Debe incluir la razón social');
  assert.ok(formattedTicket.includes('RFC:IUDE931111KM2'), 'Debe incluir el RFC oficial');
  assert.ok(formattedTicket.includes('FOLIO:102778'), 'Debe incluir el folio');
  assert.ok(formattedTicket.includes('ORDEN:68'), 'Debe incluir el número de orden diaria');
  assert.ok(formattedTicket.includes('CLIENTE:VERONICA COTA'), 'Debe incluir nombre del cliente');
  assert.ok(formattedTicket.includes('TEL.:6673030384'), 'Debe incluir teléfono del cliente');
  assert.ok(formattedTicket.includes('AGUA MINERAL') && formattedTicket.includes('$30.00'), 'Debe listar productos con precio');
  assert.ok(formattedTicket.includes('ENSALADA DE ARANDAN') && formattedTicket.includes('$130.00'));
  assert.ok(formattedTicket.includes('POLLO EXTRA') && formattedTicket.includes('$42.00'));
  assert.ok(formattedTicket.includes('SUBTOTAL:') && formattedTicket.includes('$310.34'), 'Debe incluir subtotal exacto');
  assert.ok(formattedTicket.includes('IVA:') && formattedTicket.includes('$49.66'), 'Debe incluir desglose de IVA');
  assert.ok(formattedTicket.includes('TOTAL:') && formattedTicket.includes('$360.00'), 'Debe incluir total exacto');
  assert.ok(formattedTicket.includes('SON: TRESCIENTOS SESENTA PESOS 00/100 M.N.'), 'Debe incluir importe en letras oficial');
  assert.ok(formattedTicket.includes('CANTIDAD A RECIBIR:') && formattedTicket.includes('$360.00'), 'Debe incluir importe recibido');
  assert.ok(formattedTicket.includes('CAMBIO REPARTIDOR:') && formattedTicket.includes('$0.00'), 'Debe incluir cambio');
  assert.ok(formattedTicket.includes('GRACIAS POR SU PREFERENCIA'), 'Debe incluir agradecimiento');
  assert.ok(formattedTicket.includes('ESTE NO ES UN COMPROBANTE FISCAL'), 'Debe incluir leyenda fiscal');

  console.log('3. Probando formateo de Comanda de Cocina...');
  const kitchenData = {
    folio: '102778',
    orderNumber: 68,
    createdAt: '06/11/2026 02:06:04 PM',
    serviceTypeLabel: 'PASA POR EL',
    customerName: 'VERONICA COTA',
    lines: [
      {
        quantity: 1,
        productName: 'ENSALADA DE ARANDAN',
        modifiers: ['POLLO EXTRA'],
        lineNotes: 'Aderezo aparte',
        totalCents: 17200,
      },
      { quantity: 1, productName: 'AGUA MINERAL', totalCents: 3000 },
    ],
  };

  const formattedKitchen = formatKitchenText(kitchenData, 42);
  assert.ok(formattedKitchen.includes('*** COMANDA DE COCINA ***'));
  assert.ok(formattedKitchen.includes('ORDEN:#68'));
  assert.ok(formattedKitchen.includes('FOLIO:102778'));
  assert.ok(formattedKitchen.includes('[ 1 ] ENSALADA DE ARANDAN'));
  assert.ok(formattedKitchen.includes('>> POLLO EXTRA'));
  assert.ok(formattedKitchen.includes('* NOTA: ADEREZO APARTE'));
  assert.ok(!formattedKitchen.includes('$'), 'La comanda de cocina no debe incluir signos de precio');

  const crmTicketData = buildModule.buildTicketPrintData({
    folio: '103001',
    created_at: '2026-12-13T18:00:00Z',
    customer_name: 'Ana Cumpleañera',
    customer_phone: '6671234567',
    order_type: 'delivery',
    driver_name: 'Carlos',
    delivery_address: 'Av. Obregón 120',
    colonia: 'Centro',
    estimated_pickup_time: '14:30',
    subtotal_cents: 20000,
    birthday_discount_cents: 3000,
    tax_cents: 0,
    total_cents: 17000,
    delivery_cash_tender_cents: 50000,
    delivery_change_cents: 33000,
    lines: [{ quantity: 1, product_name: 'ENSALADA VERDE', line_total_cents: 20000 }],
  });
  const crmTicketText = fmtModule.formatTicketText(crmTicketData, 42);
  assert.ok(crmTicketText.includes('PASA APROX.: 14:30'));
  assert.ok(crmTicketText.includes('CORTESIA CUMPLEANOS:') && crmTicketText.includes('-$30.00'));
  assert.ok(crmTicketText.includes('CANTIDAD A RECIBIR:') && crmTicketText.includes('$500.00'));
  assert.ok(crmTicketText.includes('CAMBIO REPARTIDOR:') && crmTicketText.includes('$330.00'));
  for (const row of crmTicketText.split('\n')) {
    assert.ok(row.length <= 42, `Línea excede 42 columnas: "${row}" (${row.length})`);
  }
  const crmKitchenText = fmtModule.formatKitchenText(
    buildModule.buildKitchenPrintData({
      folio: '103001',
      created_at: '2026-12-13T18:00:00Z',
      order_type: 'takeout',
      customer_name: 'Ana',
      estimated_pickup_time: '14:30',
      lines: [{ quantity: 1, product_name: 'ENSALADA VERDE', line_total_cents: 20000 }],
    }),
    42,
  );
  assert.ok(crmKitchenText.includes('PASA APROX.: 14:30'));

  console.log('4. Probando comandos binarios ESC/POS...');
  const ticketEscPos = generateEscPosTicket(ticketData, true);
  assert.equal(ticketEscPos[0], ESCPOS.INIT[0]);
  assert.equal(ticketEscPos[1], ESCPOS.INIT[1]);
  // Debe contener la secuencia de apertura de cajón
  const escPosStr = Array.from(ticketEscPos).map((b) => b.toString(16).padStart(2, '0')).join('');
  assert.ok(escPosStr.includes('1b700019fa'), 'Debe incluir comando ESC p para abrir cajón de dinero');
  assert.ok(escPosStr.includes('1d5642'), 'Debe incluir comando GS V para corte de papel');

  console.log('5. Probando servicio de configuración de impresoras (IP:9100 y 80mm aislado)...');
  assert.equal(DEFAULT_PRINTER_CONFIG.autoPrintOnConfirm, true, 'Auto-impresión activa por defecto');
  assert.equal(DEFAULT_PRINTER_CONFIG.autoPrintCopies, 'both', 'Ticket + Comanda por defecto');
  assert.equal(DEFAULT_PRINTER_CONFIG.ticketPrinterPort, 9100, 'Puerto 9100 por defecto');

  const fakeStorageMap = new Map();
  const fakeStorage = {
    getItem: (k) => fakeStorageMap.get(k) ?? null,
    setItem: (k, v) => fakeStorageMap.set(k, v),
  };
  savePrinterConfig(
    {
      ...DEFAULT_PRINTER_CONFIG,
      ticketPrinterHost: ' 192.168.1.250 ',
      ticketPrinterPort: 9100,
      autoPrintCopies: 'both',
    },
    fakeStorage
  );
  const loadedCfg = loadPrinterConfig(fakeStorage);
  assert.equal(loadedCfg.ticketPrinterHost, '192.168.1.250');
  assert.equal(loadedCfg.ticketPrinterPort, 9100);

  const printHtml = buildThermalPrintHtml([formattedTicket, formattedKitchen], 80);
  assert.ok(printHtml.includes('size: 80mm auto;'), 'Debe configurar hoja térmica de 80mm');
  assert.ok(printHtml.includes('page-break-after: always;'), 'Debe separar Ticket y Comanda con corte de página');
  assert.ok(printHtml.includes('KIWI COMIDA NATURAL') && printHtml.includes('COMANDA DE COCINA'));

  const winBat = buildWindowsPrintBridgeBat(loadedCfg);
  assert.ok(winBat.includes('192.168.1.250'), 'El script .bat debe incluir la IP configurada');
  assert.ok(winBat.includes('Access-Control-Allow-Private-Network: true'), 'El puente debe soportar Private Network Access de Chrome');

  const pyScript = buildPythonPrintBridgeScript(loadedCfg);
  assert.ok(pyScript.includes('DEFAULT_PRINTER_HOST = "192.168.1.250"'));
  assert.ok(uint8ToBase64(new Uint8Array([0x1b, 0x40])).length > 0);

  console.log('6. Probando integración de auto-impresión en PointOfSale.tsx, CashierPaymentDialog.tsx, History.tsx y Settings.tsx...');
  const historyContent = readFileSync(join(root, 'apps/pos-web/src/features/history/History.tsx'), 'utf8');
  assert.ok(historyContent.includes('ThermalReceiptModal'), 'History.tsx debe importar ThermalReceiptModal');
  assert.ok(historyContent.includes('Imprimir comanda'), 'History.tsx debe ofrecer botón para imprimir comanda');
  assert.ok(historyContent.includes('buildTicketPrintData'), 'History.tsx debe construir datos de impresión');

  const dialogContent = readFileSync(join(root, 'apps/pos-web/src/features/pos/CashierPaymentDialog.tsx'), 'utf8');
  assert.ok(dialogContent.includes('ThermalReceiptModal'), 'CashierPaymentDialog.tsx debe importar ThermalReceiptModal');
  assert.ok(dialogContent.includes('dispatchPosPrintJob'), 'CashierPaymentDialog.tsx debe disparar auto-impresión al cobrar');
  assert.ok(dialogContent.includes('Imprimir Ticket / Comanda'), 'CashierPaymentDialog.tsx debe ofrecer impresión tras el pago');

  const posContent = readFileSync(join(root, 'apps/pos-web/src/features/pos/PointOfSale.tsx'), 'utf8');
  assert.ok(posContent.includes('dispatchPosPrintJob'), 'PointOfSale.tsx debe disparar impresión automática al confirmar pedido');
  assert.ok(posContent.includes('ThermalReceiptModal'), 'PointOfSale.tsx debe incluir modal de impresión térmica');

  const settingsContent = readFileSync(join(root, 'apps/pos-web/src/features/settings/Settings.tsx'), 'utf8');
  assert.ok(settingsContent.includes('PrinterSettingsPanel'), 'Settings.tsx debe renderizar PrinterSettingsPanel en la pestaña Impresoras');

  console.log('7. Probando los 4 bloques: Áreas de impresión, Impresoras del Panel de Control (PC), separación de comandas por área y formato 42 columnas sin desfase...');
  const {
    DEFAULT_PRINT_AREAS,
    extractShortOrderNumber,
    resolveProductPrintArea,
    splitKitchenDataByArea,
  } = fmtModule;
  const { buildKitchenPrintJobsByArea } = buildModule;
  const { resolveKitchenJobsForOrder } = printerServiceModule;

  // Bloque 4: extracción de número de orden corto y formato 42 columnas sin salto a col 34
  assert.equal(extractShortOrderNumber('SUC04-000001'), '1');
  assert.equal(extractShortOrderNumber('SUC04-000003'), '3');
  assert.equal(extractShortOrderNumber('102778', 68), '68');
  assert.ok(printHtml.includes('white-space: pre;'), 'El HTML térmico debe usar white-space: pre para evitar que 42 columnas se partan en la columna 34');
  assert.ok(printHtml.includes('font-size: 7.8pt;'), 'El HTML térmico de 80mm debe usar font-size 7.8pt calibrado para 42 columnas');

  // Bloque 1 y 2: Áreas de impresión e impresoras de la PC (caja, ensaladas, barra, bebidas)
  assert.equal(DEFAULT_PRINTER_CONFIG.ticketPrinterName, 'caja', 'La impresora de caja por defecto debe llamarse "caja"');
  assert.equal(DEFAULT_PRINTER_CONFIG.areaPrinters.salads.printerName, 'ensaladas', 'El área de ensaladas debe apuntar a la impresora "ensaladas"');
  assert.equal(DEFAULT_PRINTER_CONFIG.areaPrinters.baguettes.printerName, 'barra', 'El área de baguettes/caliente debe apuntar a la impresora "barra"');
  assert.ok(DEFAULT_PRINT_AREAS.some((a) => a.code === 'salads' && a.name === 'ENSALADAS'));
  assert.ok(DEFAULT_PRINT_AREAS.some((a) => a.code === 'baguettes' && a.name === 'BAGUETTES(RAPIDO)'));
  assert.ok(winBat.includes('RawPrinterHelper'), 'El puente Windows debe incluir RawPrinterHelper (winspool.Drv) para imprimir por nombre de impresora de Windows');
  assert.ok(winBat.includes('Get-Printer'), 'El puente Windows debe exponer GET /printers usando Get-Printer');
  assert.ok(pyScript.includes('list_os_printers'), 'El puente Python debe exponer GET /printers para listar impresoras del sistema');

  // Bloque 3: Separación automática de un pedido en múltiples comandas por área de impresión
  const multiAreaOrder = {
    folio: 'SUC04-000003',
    created_at: '2026-11-14T15:23:24Z',
    customer_name: 'MIGUEL GONZALEZ',
    service_type: 'dine-in',
    total_cents: 38500,
    lines: [
      {
        product_id: 'prod-1',
        product_name: 'ENSALADA DE ARANDANO',
        category_name: 'ENSALADAS',
        station: 'kitchen',
        quantity: 1,
        unit_price_cents: 13000,
        line_total_cents: 13000,
        selected_modifiers: [{ text: 'ADEREZO RANCH' }],
      },
      {
        product_id: 'prod-2',
        product_name: 'SANDWICH INTEGRAL POLLO BBQ',
        category_name: 'BAGUETTES',
        station: 'kitchen',
        quantity: 1,
        unit_price_cents: 11500,
        line_total_cents: 11500,
        selected_modifiers: [{ text: 'ADEREZO DE CHIPOTLE CHI' }, { text: 'MANCHEGUITO' }],
      },
      {
        product_id: 'prod-3',
        product_name: 'CUERNITO BBQ',
        category_name: 'BAGUETTES',
        station: 'kitchen',
        quantity: 1,
        unit_price_cents: 10500,
        line_total_cents: 10500,
      },
      {
        product_id: 'prod-4',
        product_name: 'AGUA DE FRESA LIMON CHICA',
        category_name: 'AGUAS',
        station: 'drinks',
        quantity: 1,
        unit_price_cents: 3500,
        line_total_cents: 3500,
      },
    ],
  };

  assert.equal(resolveProductPrintArea({ productName: 'ENSALADA DE ARANDANO', categoryName: 'ENSALADAS' }), 'salads');
  assert.equal(resolveProductPrintArea({ productName: 'SANDWICH INTEGRAL POLLO BBQ', categoryName: 'BAGUETTES' }), 'baguettes');
  assert.equal(resolveProductPrintArea({ productName: 'AGUA DE FRESA LIMON CHICA', categoryName: 'AGUAS' }), 'drinks');

  const splitJobs = buildKitchenPrintJobsByArea(multiAreaOrder);
  assert.deepEqual(
    splitJobs.map((j) => j.areaCode),
    ['salads', 'baguettes', 'drinks'],
    'El pedido debe separarse automáticamente en 3 comandas independientes (ensaladas, baguettes y bebidas)'
  );
  const saladsComandaText = formatKitchenText(splitJobs[0], 42);
  const baguettesComandaText = formatKitchenText(splitJobs[1], 42);
  assert.ok(saladsComandaText.includes('ENSALADAS ORDEN: 3'), 'La comanda de ensaladas debe mostrar ENSALADAS ORDEN: 3');
  assert.ok(saladsComandaText.includes('ENSALADA DE ARANDANO'));
  assert.ok(!saladsComandaText.includes('SANDWICH INTEGRAL POLLO BBQ'), 'La comanda de ensaladas NO debe incluir los baguettes/sandwiches');
  assert.ok(baguettesComandaText.includes('BAGUETTES(RAPIDO) ORDEN: 3'), 'La comanda de barra debe mostrar BAGUETTES(RAPIDO) ORDEN: 3');
  assert.ok(baguettesComandaText.includes('SANDWICH INTEGRAL POLLO BBQ') && baguettesComandaText.includes('CUERNITO BBQ'));
  assert.ok(!baguettesComandaText.includes('ENSALADA DE ARANDANO'), 'La comanda de barra NO debe incluir las ensaladas');

  const resolvedJobs = resolveKitchenJobsForOrder(buildTicketPrintData(multiAreaOrder), null, DEFAULT_PRINTER_CONFIG);
  assert.equal(resolvedJobs.length, 3);

  const adminPrintAreasContent = readFileSync(join(root, 'apps/admin-web/src/features/printing/PrintAreasManager.tsx'), 'utf8');
  assert.ok(adminPrintAreasContent.includes('/print-routing'), 'PrintAreasManager.tsx debe sincronizar con /api/v1/print-routing');

  console.log('6. Probando sub-modificadores anidados (component_modifiers) en comanda y ticket...');
  const nestedComboOrder = {
    folio: 'SUC06-000130',
    order_number: 30,
    service_type: 'takeout',
    total_cents: 30500,
    created_at: '2026-12-07T16:35:00Z',
    lines: [
      {
        product_id: 'combo-kyoto',
        product_name: 'COMBO KYOTO',
        category_name: 'COMBOS',
        station: 'kitchen',
        quantity: 1,
        unit_price_cents: 12000,
        line_total_cents: 12000,
        selected_modifiers: [
          {
            option_name: 'KYOTO SANDO',
            kitchen_text: 'KYOTO SANDO',
            component_modifiers: [
              { option_name: 'CHIPOTLE', kitchen_text: 'CHIPOTLE' },
              { option_name: 'MANCHEGUITO', kitchen_text: 'MANCHEGUITO' },
            ],
          },
          { option_name: 'JUGO NARANJA MINI', kitchen_text: 'JUGO NARANJA MINI' },
        ],
      },
      {
        product_id: 'combo-premium',
        product_name: 'COMBO PREMIUM',
        category_name: 'COMBOS',
        station: 'kitchen',
        quantity: 1,
        unit_price_cents: 18500,
        line_total_cents: 18500,
        selected_modifiers: [
          {
            option_name: 'MEDIO BAGUETTE CHAMPIÑON',
            kitchen_text: 'MEDIO BAGUETTE CHAMPIÑON',
            component_modifiers: [{ option_name: 'INTEGRAL', kitchen_text: 'INTEGRAL' }],
          },
        ],
      },
    ],
  };

  const nestedKitchen = buildKitchenPrintData(nestedComboOrder);
  const nestedKitchenText = formatKitchenText(nestedKitchen, 42);
  assert.ok(nestedKitchenText.includes('KYOTO SANDO'), 'La comanda debe incluir el componente KYOTO SANDO');
  assert.ok(nestedKitchenText.includes('CHIPOTLE'), 'La comanda debe incluir el sub-modificador anidado CHIPOTLE');
  assert.ok(nestedKitchenText.includes('MANCHEGUITO'), 'La comanda debe incluir el sub-modificador anidado MANCHEGUITO');
  assert.ok(nestedKitchenText.includes('INTEGRAL'), 'La comanda debe incluir el sub-modificador anidado INTEGRAL');

  const nestedTicketText = formatTicketText(buildTicketPrintData(nestedComboOrder), 42);
  assert.ok(nestedTicketText.includes('MANCHEGUITO'), 'El ticket debe incluir el sub-modificador anidado MANCHEGUITO');
  assert.ok(nestedTicketText.includes('INTEGRAL'), 'El ticket debe incluir el sub-modificador anidado INTEGRAL');

  // TDD-TC-516: reporte térmico de cierre de caja (CASH-HUB-CUT-PRINT-001)
  const { formatCashCutTicket, buildCashCutEscPos } = fmtModule;
  const cutSummary = {
    cash_cut_id: 'abcdef12-0000-4000-8000-000000000001',
    branch_id: 'branch-1',
    register_code: 'CAJA-01',
    cashier_user_id: 'user-1',
    finalized_by_user_id: 'user-2',
    timezone: 'America/Mazatlan',
    period_start: '2026-12-10T15:00:00Z',
    period_end: '2026-12-10T23:00:00Z',
    finalized_at: '2026-12-10T23:10:00Z',
    payments_by_method: { cash: 20000, debit: 15000, credit: 5000, transfer: 10000, platform: 0, other: 0 },
    payments_total_cents: 50000,
    cash_movements: {
      opening_cash_cents: 10000,
      cash_sales_cents: 20000,
      deposits_cents: 2000,
      reversals_cents: 1000,
      manual_withdrawals_cents: 1000,
      cash_expenses_cents: 500,
      cash_purchases_cents: 1500,
    },
    non_cash_purchases: { count: 3, total_cents: 75000, by_method: { transfer: 40000, card: 10000, other: 25000 } },
    reconciliation: {
      expected_cash_cents: 29000,
      counted_cash_cents: 28900,
      difference_cents: -100,
      retained_fund_cents: 10000,
      withdrawn_cash_cents: 18900,
    },
  };
  const cutText = formatCashCutTicket(cutSummary, 42, { branchName: 'La Primavera', cashierName: 'Nereyda' });
  for (const line of cutText.split('\n')) {
    assert.ok(line.length <= 42, `Línea del corte excede 42 columnas: "${line}"`);
  }
  for (const expected of [
    'REPORTE DE CIERRE DE CAJA', 'LA PRIMAVERA', 'CAJA-01', 'NEREYDA',
    'TARJETA DEBITO', 'TRANSFERENCIA', 'GASTOS EN EFECTIVO', 'COMPRAS EN EFECTIVO',
    'COMPRAS SIN PAGO DE CAJA (INFORMATIVO)', 'NO AFECTAN EL EFECTIVO EN CAJA', 'CANCELACIONES/COMPENS.',
    'CREDITO/OTRO',
    'FONDO QUE SE DEJA EN CAJA', 'EFECTIVO RETIRADO', 'CORTE ABCDEF12',
  ]) {
    assert.ok(cutText.includes(expected), `El corte debe incluir "${expected}"`);
  }
  assert.ok(/EFECTIVO\s+\$200\.00/.test(cutText), 'Ventas en efectivo con dos decimales');
  assert.ok(/DIFERENCIA\s+-\$1\.00/.test(cutText), 'Diferencia negativa con signo');
  assert.ok(/FONDO QUE SE DEJA EN CAJA\s+\$100\.00/.test(cutText), 'Fondo retenido');
  assert.ok(/EFECTIVO RETIRADO\s+\$189\.00/.test(cutText), 'Efectivo retirado');
  assert.ok(!cutText.includes('PLATAFORMAS'), 'Plataformas en cero se omiten');
  const noRetained = formatCashCutTicket({
    ...cutSummary,
    reconciliation: { ...cutSummary.reconciliation, retained_fund_cents: null, withdrawn_cash_cents: null },
  });
  assert.ok(/FONDO QUE SE DEJA EN CAJA\s+SIN REGISTRO/.test(noRetained), 'Fondo sin captura se marca SIN REGISTRO');
  const cutBytes = buildCashCutEscPos(cutSummary);
  assert.deepEqual([...cutBytes.slice(0, 2)], [0x1b, 0x40], 'ESC/POS inicia con ESC @');
  assert.deepEqual([...cutBytes.slice(-4)], [0x1d, 0x56, 0x42, 0x01], 'ESC/POS termina con corte parcial');

  console.log('10. Probando CRLF, FEED configurable, modos de corte ESC/POS y espaciador térmico Chrome...');
  const legacyPartialTicket = generateEscPosTicket(ticketData, false, { feedLines: 8, cutMode: 'legacy_partial' });
  const legacyPartialHex = Array.from(legacyPartialTicket).map((b) => b.toString(16).padStart(2, '0')).join('');
  assert.ok(legacyPartialHex.includes('0d0a1b64081d5601'), 'Debe terminar en CRLF + ESC d 8 + GS V 1');

  const legacyFullKitchen = generateEscPosKitchen(kitchenData, { feedLines: 4, cutMode: 'legacy_full' });
  const legacyFullHex = Array.from(legacyFullKitchen).map((b) => b.toString(16).padStart(2, '0')).join('');
  assert.ok(legacyFullHex.includes('0d0a1b64041d5600'), 'Comanda debe terminar en CRLF + ESC d 4 + GS V 0');

  const noCutKitchen = generateEscPosKitchen(kitchenData, { feedLines: 7, cutMode: 'none' });
  assert.deepEqual([...noCutKitchen.slice(-3)], [0x1b, 0x64, 0x07], 'Modo none sólo envía FEED sin GS V');

  const customStorageMap = new Map();
  const customStorage = {
    getItem: (k) => customStorageMap.get(k) ?? null,
    setItem: (k, v) => customStorageMap.set(k, v),
  };
  savePrinterConfig(
    {
      ...DEFAULT_PRINTER_CONFIG,
      feedLinesAfterCut: 99,
      cutMode: 'legacy_full',
      separateBrowserPrintJobs: false,
    },
    customStorage
  );
  const clampedCfg = loadPrinterConfig(customStorage);
  assert.equal(clampedCfg.feedLinesAfterCut, 20, 'feedLinesAfterCut debe acotarse a 20');
  assert.equal(clampedCfg.cutMode, 'legacy_full');
  assert.equal(clampedCfg.separateBrowserPrintJobs, false);

  const htmlWithFeed = buildThermalPrintHtml([formattedTicket, formattedKitchen], 80, 6);
  assert.ok(htmlWithFeed.includes('thermal-feed-spacer'), 'HTML térmico debe incluir espaciador de FEED');
  assert.ok(htmlWithFeed.includes('height:21mm;'), '6 líneas de FEED equivalen a 21mm');

  console.log('Todas las pruebas de impresión térmica y comanda pasaron exitosamente!');
} finally {
  rmSync(temporaryDirectory, { recursive: true, force: true });
}

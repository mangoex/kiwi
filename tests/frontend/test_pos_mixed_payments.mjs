import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const tempDir = mkdtempSync(join(tmpdir(), 'restaurantos-mixed-payments-'));
const require = createRequire(import.meta.url);

try {
  execFileSync(
    process.execPath,
    [
      join(root, 'node_modules/typescript/bin/tsc'),
      '--target', 'ES2022',
      '--module', 'CommonJS',
      '--moduleResolution', 'node',
      '--esModuleInterop',
      '--outDir', tempDir,
      join(root, 'apps/pos-web/src/features/pos/cashierPayment.ts'),
      join(root, 'apps/pos-web/src/features/printing/numberToWordsMxn.ts'),
      join(root, 'apps/pos-web/src/features/printing/receiptFormatter.ts'),
      join(root, 'apps/pos-web/src/features/printing/buildReceiptData.ts'),
    ],
    { cwd: root, stdio: 'pipe' },
  );

  const paymentMod = await import(pathToFileURL(join(tempDir, 'pos/cashierPayment.js')).href);
  const buildReceipt = require(join(tempDir, 'printing/buildReceiptData.js'));
  const formatter = require(join(tempDir, 'printing/receiptFormatter.js'));

  // 1. Strict 2-decimal parsing without floats
  assert.equal(paymentMod.parseMxnToCents('200'), 20000);
  assert.equal(paymentMod.parseMxnToCents('200.5'), 20050);
  assert.equal(paymentMod.parseMxnToCents('200.50'), 20050);
  assert.equal(paymentMod.parseMxnToCents('200,50'), 20050);
  assert.equal(paymentMod.parseMxnToCents('0.01'), 1);
  for (const invalid of ['', '0', '0.00', '200.123', '-10', '1e2', 'abc', '200.00.1']) {
    assert.equal(paymentMod.parseMxnToCents(invalid), null, `Expected invalid amount: ${invalid}`);
  }

  // 2. Mixed PaymentAttempt schema v2 freezing and v1 compatibility
  const store = new Map();
  const storage = {
    getItem: (k) => store.get(k) ?? null,
    setItem: (k, v) => store.set(k, v),
    removeItem: (k) => store.delete(k),
  };

  const mixedAttempt = {
    schema: 2,
    authority: '["cashier","branch","CAJA-01"]',
    orderId: '11111111-1111-4111-8111-111111111111',
    key: '22222222-2222-4222-8222-222222222222',
    body: {
      register_id: 'CAJA-01',
      payments: [
        { method: 'cash', amount_cents: 20000 },
        { method: 'debit_card', amount_cents: 30000 },
      ],
      received_cash: '500.00',
    },
  };
  paymentMod.storePaymentAttempt(storage, mixedAttempt);
  mixedAttempt.body.payments[0].amount_cents = 10000;
  const restored = paymentMod.readPaymentAttempt(storage);
  assert.equal(restored.schema, 2);
  assert.equal(restored.body.payments[0].amount_cents, 20000);
  assert.equal(restored.body.received_cash, '500.00');
  assert.equal(paymentMod.hasCashLeg(restored.body), true);
  assert.equal(paymentMod.hasCashLeg({ register_id: 'CAJA-01', payments: [{ method: 'debit_card', amount_cents: 30000 }] }), false);
  paymentMod.clearPaymentAttempt(storage, restored.key);

  // Reject received_cash stored without a cash leg
  storage.setItem(
    paymentMod.CASHIER_PAYMENT_STORAGE_KEY,
    JSON.stringify({
      ...mixedAttempt,
      body: {
        register_id: 'CAJA-01',
        payments: [{ method: 'debit_card', amount_cents: 50000 }],
        received_cash: '100.00',
      },
    }),
  );
  assert.throws(() => paymentMod.readPaymentAttempt(storage), /inválido/);
  storage.removeItem(paymentMod.CASHIER_PAYMENT_STORAGE_KEY);

  // 3. Definite domain rejections include invalid_payment_split
  assert.equal(paymentMod.paymentWasDefinitelyRejected({ code: 'invalid_payment_split' }), true);
  assert.equal(paymentMod.paymentWasDefinitelyRejected({ code: 'payment_total_mismatch' }), true);
  assert.equal(paymentMod.paymentWasDefinitelyRejected({ code: 'payment_idempotency_conflict' }), false);

  // 4. Thermal ticket formatting includes mixed payment breakdown
  const ticketData = buildReceipt.buildTicketPrintData(
    {
      folio: '102999',
      created_at: '2026-12-03T18:00:00Z',
      total_cents: 50000,
      payments: [
        { method: 'cash', amount_cents: 20000, status: 'CONFIRMED' },
        { method: 'debit_card', amount_cents: 30000, status: 'CONFIRMED' },
      ],
      lines: [{ quantity: 2, product_name: 'BOWL', line_total_cents: 50000 }],
    },
    { cashTender: { receivedCents: 50000, changeCents: 30000 } },
  );
  const text = formatter.formatTicketText(ticketData, 42);
  assert.ok(text.includes('FORMAS DE PAGO:'), 'Expected mixed payment heading');
  assert.ok(text.includes('EFECTIVO') && text.includes('$200.00'), 'Expected cash leg amount');
  assert.ok(text.includes('TARJETA DEBITO') && text.includes('$300.00'), 'Expected debit leg amount');
  assert.ok(text.includes('CANTIDAD A RECIBIR:') && text.includes('$500.00'));
  assert.ok(text.includes('CAMBIO REPARTIDOR:') && text.includes('$300.00'));

  // 5. Frontend contract checks across POS & Invoicing components
  const splitEditor = readFileSync(join(root, 'apps/pos-web/src/features/pos/SplitPaymentEditor.tsx'), 'utf8');
  assert.match(splitEditor, /Dividir pago|Pago mixto/i);
  assert.match(splitEditor, /remainingCents|remaining_cents/);
  assert.match(splitEditor, /CashTenderFields/);

  const pos = readFileSync(join(root, 'apps/pos-web/src/features/pos/PointOfSale.tsx'), 'utf8');
  assert.match(pos, /SplitPaymentEditor/);
  assert.match(pos, /paymentLegs/);
  assert.match(pos, /hasCashLeg/);

  const dialog = readFileSync(join(root, 'apps/pos-web/src/features/pos/CashierPaymentDialog.tsx'), 'utf8');
  assert.match(dialog, /SplitPaymentEditor/);
  assert.match(dialog, /kickDrawer:\s*hasCashLeg\(/);

  const history = readFileSync(join(root, 'apps/pos-web/src/features/history/History.tsx'), 'utf8');
  assert.match(history, /payments\.filter\(/);

  const invoicing = readFileSync(join(root, 'apps/pos-web/src/features/invoicing/InvoicingView.tsx'), 'utf8');
  assert.match(invoicing, /value:\s*['"]auto['"]|code:\s*['"]auto['"]/);
  assert.match(invoicing, /useState\(['"]auto['"]\)/);
} finally {
  assert.equal(dirname(tempDir), tmpdir());
  rmSync(tempDir, { recursive: true, force: true });
}

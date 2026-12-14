import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const temporaryDirectory = mkdtempSync(join(tmpdir(), 'restaurantos-pos-order-crm-flow-'));

try {
  const source = join(root, 'apps/pos-web/src/features/pos/posOrderFlow.ts');
  execFileSync(
    process.execPath,
    [
      join(root, 'node_modules/typescript/bin/tsc'),
      '--target', 'ES2022',
      '--module', 'NodeNext',
      '--moduleResolution', 'NodeNext',
      '--strict',
      '--outDir', temporaryDirectory,
      source,
    ],
    { cwd: root, stdio: 'pipe' },
  );
  const flow = await import(pathToFileURL(join(temporaryDirectory, 'posOrderFlow.js')).href);

  // 1. Order flow stage & empty-cart closing action gating
  assert.equal(flow.getOrderFlowStage({ modeSelected: false, editingOrder: false, cartLength: 0 }), 'choose_mode');
  assert.equal(flow.getOrderFlowStage({ modeSelected: true, editingOrder: false, cartLength: 0 }), 'capture');
  assert.equal(flow.getOrderFlowStage({ modeSelected: false, editingOrder: true, cartLength: 0 }), 'capture');
  assert.equal(flow.getOrderFlowStage({ modeSelected: false, editingOrder: false, cartLength: 1 }), 'capture');

  assert.equal(flow.shouldShowClosingActions({ cartLength: 0, editingOrder: false }), false);
  assert.equal(flow.shouldShowClosingActions({ cartLength: 1, editingOrder: false }), true);
  assert.equal(flow.shouldShowClosingActions({ cartLength: 0, editingOrder: true }), true);

  // 2. 10-digit phone normalization
  assert.equal(flow.normalizeTenDigitPhone('6671234567'), '6671234567');
  assert.equal(flow.normalizeTenDigitPhone('+52 667-123-4567'), '6671234567');
  assert.equal(flow.normalizeTenDigitPhone('667123'), '');
  assert.equal(flow.normalizeTenDigitPhone(''), '');

  // 3. Pickup time validation
  assert.equal(flow.isValidPickupTime(''), true);
  assert.equal(flow.isValidPickupTime('09:30'), true);
  assert.equal(flow.isValidPickupTime('23:59'), true);
  assert.equal(flow.isValidPickupTime('24:00'), false);
  assert.equal(flow.isValidPickupTime('14:99'), false);
  assert.equal(flow.isValidPickupTime('2pm'), false);

  // 4. Strict integer-cents cash tender & driver change preview (no floats, max 2 decimals)
  assert.deepEqual(flow.formatDeliveryChangePreview('', 15000), {
    valid: true,
    tenderCents: null,
    changeCents: null,
    error: null,
  });
  assert.deepEqual(flow.formatDeliveryChangePreview('500.00', 18550), {
    valid: true,
    tenderCents: 50000,
    changeCents: 31450,
    error: null,
  });
  assert.equal(flow.formatDeliveryChangePreview('500.123', 10000).valid, false);
  assert.equal(flow.formatDeliveryChangePreview('50.00', 10000).valid, false);

  // 5. Mode switching preserves cart & customer while clearing incompatible mode fields
  assert.equal(flow.canSwitchOrderModePreservingCart(), true);
  assert.deepEqual(
    flow.resetFieldsOnOrderModeChange('takeout', {
      paymentMethod: 'cash',
      isScheduled: true,
      deliveryCashTender: '500.00',
      deliveryAddressOverride: { street: 'Av. 1', exterior_number: '10', neighborhood: 'Centro' },
      selectedDriverId: 'drv-1',
      estimatedPickupTime: '14:30',
    }),
    {
      orderType: 'takeout',
      paymentMethod: null,
      isScheduled: true,
      deliveryCashTender: '',
      deliveryAddressOverride: null,
      selectedDriverId: '',
      estimatedPickupTime: '14:30',
    },
  );
  assert.deepEqual(
    flow.resetFieldsOnOrderModeChange('dine-in', {
      paymentMethod: 'debit_card',
      isScheduled: true,
      deliveryCashTender: '500.00',
      deliveryAddressOverride: null,
      selectedDriverId: '',
      estimatedPickupTime: '14:30',
    }),
    {
      orderType: 'dine-in',
      paymentMethod: 'debit_card',
      isScheduled: false,
      deliveryCashTender: '',
      deliveryAddressOverride: null,
      selectedDriverId: '',
      estimatedPickupTime: '',
    },
  );

  // 6. Recent order repeat mapping respects active branch availability
  const catalog = new Map([
    ['prod-1', { id: 'prod-1', name: 'Torta Kiwi', price_cents: 12000 }],
  ]);
  const repeated = flow.mapRecentOrderToCart(
    {
      order_id: 'ord-1',
      folio: '001',
      created_at: '2026-12-01T12:00:00Z',
      order_type: 'takeout',
      status: 'COMPLETED',
      branch_id: 'b-1',
      branch_name: 'Centro',
      lines: [
        {
          product_id: 'prod-1',
          product_name: 'Torta Kiwi',
          quantity: 2,
          available_in_branch: true,
          current_unit_price_cents: 12000,
        },
        {
          product_id: 'prod-2',
          product_name: 'Agua del Día',
          quantity: 1,
          available_in_branch: false,
          current_unit_price_cents: null,
        },
      ],
    },
    catalog,
  );
  assert.equal(repeated.available.length, 1);
  assert.equal(repeated.unavailable.length, 1);
  assert.equal(repeated.unavailable[0].product_name, 'Agua del Día');

  // 7. Structural integration checks across POS & Admin components
  const posSource = readFileSync(join(root, 'apps/pos-web/src/features/pos/PointOfSale.tsx'), 'utf8');
  assert.match(posSource, /\/pos\/customers\/lookup/);
  assert.match(posSource, /OrderModeStartPanel/);
  assert.match(posSource, /CustomerInlineEditModal/);
  assert.match(posSource, /CustomerRecentOrdersModal/);
  assert.match(posSource, /shouldShowClosingActions/);
  assert.match(posSource, /delivery_address_override/);
  assert.match(posSource, /delivery_cash_tender/);
  assert.match(posSource, /estimated_pickup_time/);
  assert.match(posSource, /apply_birthday_courtesy/);
  assert.match(posSource, /birthday_courtesy_adjustment_conflict/);
  assert.doesNotMatch(posSource, /parseFloat/);
  assert.doesNotMatch(posSource, /En domicilio, el día y mes de cumpleaños son obligatorios/);

  const startPanel = readFileSync(join(root, 'apps/pos-web/src/features/pos/OrderModeStartPanel.tsx'), 'utf8');
  assert.match(startPanel, /A domicilio/);
  assert.match(startPanel, /Para recoger/);
  assert.match(startPanel, /En tienda/);
  assert.match(startPanel, /AgileAddressForm/);
  assert.match(startPanel, /aviso de privacidad/i);
  assert.doesNotMatch(startPanel, /día y mes obligatorios/);
  assert.doesNotMatch(startPanel, /placeholder="Día \*"/);
  assert.doesNotMatch(startPanel, /placeholder="Mes \*"/);

  const agileAddr = readFileSync(join(root, 'apps/pos-web/src/features/pos/AgileAddressForm.tsx'), 'utf8');
  assert.match(agileAddr, /Guardar en perfil/);
  assert.match(agileAddr, /Solo para este pedido/);

  const inlineEdit = readFileSync(join(root, 'apps/pos-web/src/features/pos/CustomerInlineEditModal.tsx'), 'utf8');
  assert.match(inlineEdit, /\/pos-profile/);
  assert.match(inlineEdit, /authorization_denied/);
  assert.match(inlineEdit, /customer_phone_required/);

  const recentModal = readFileSync(join(root, 'apps/pos-web/src/features/pos/CustomerRecentOrdersModal.tsx'), 'utf8');
  assert.match(recentModal, /\/recent-orders/);
  assert.match(recentModal, /Repetir pedido/);

  const adminList = readFileSync(join(root, 'apps/admin-web/src/features/customers/CustomersList.tsx'), 'utf8');
  assert.match(adminList, /BirthdayPolicyModal/);
  assert.match(adminList, /MonthlyBirthdaysPanel/);
  assert.match(adminList, /Configurar cortesía de cumpleaños/);
  assert.match(adminList, /Cumpleañeros del mes/);

  const birthdaysPanel = readFileSync(join(root, 'apps/admin-web/src/features/customers/MonthlyBirthdaysPanel.tsx'), 'utf8');
  assert.match(birthdaysPanel, /\/customers\/birthdays/);
  assert.match(birthdaysPanel, /downloadBirthdaysCsv/);
  assert.match(birthdaysPanel, /wa\.me/);

  const policyModal = readFileSync(join(root, 'apps/admin-web/src/features/customers/BirthdayPolicyModal.tsx'), 'utf8');
  assert.match(policyModal, /\/customers\/birthday-policy/);
} finally {
  assert.equal(dirname(temporaryDirectory), tmpdir());
  rmSync(temporaryDirectory, { recursive: true, force: true });
}

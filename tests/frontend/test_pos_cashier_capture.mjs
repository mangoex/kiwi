import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const temporaryDirectory = mkdtempSync(join(tmpdir(), 'restaurantos-cashier-capture-'));
try {
  execFileSync(process.execPath, [join(root, 'node_modules/typescript/bin/tsc'),
    '--target', 'ES2022', '--module', 'NodeNext', '--moduleResolution', 'NodeNext',
    '--outDir', temporaryDirectory, join(root, 'apps/pos-web/src/features/pos/cashierCapture.ts')],
  { cwd: root, stdio: 'pipe' });
  const flow = await import(pathToFileURL(join(temporaryDirectory, 'cashierCapture.js')).href);
  for (const value of ['', '0', '-1', '1.5', '1e2', 'Infinity', '9007199254740992']) {
    assert.equal(flow.parseCartQuantity(value), null);
  }
  assert.equal(flow.parseCartQuantity('5'), 5);
  assert.equal(flow.parseCartQuantity(' 02 '), 2);
  const groups = [{ id: 'extra', minimum_selections: 0 }, { id: 'required', minimum_selections: 1 },
    { id: 'second-required', minimum_selections: 2 }, { id: 'comment', minimum_selections: 0 }];
  assert.deepEqual(flow.requiredGroupsFirst(groups).map((group) => group.id),
    ['required', 'second-required', 'extra', 'comment']);
  assert.equal(groups[0].id, 'extra', 'ordering must not mutate the server catalog');

  // TDD-TC-507: Cobrar al entregar (takeout, no programado) no exige metodo de pago previsto
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'takeout', isScheduled: false, editingOrder: false, immediateSplitActive: false,
  }), false);
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'dine-in', isScheduled: false, editingOrder: false, immediateSplitActive: false,
  }), true);
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'delivery', isScheduled: false, editingOrder: false, immediateSplitActive: false,
  }), true);
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'delivery', isScheduled: true, editingOrder: false, immediateSplitActive: false,
  }), false);
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'dine-in', isScheduled: false, editingOrder: true, immediateSplitActive: false,
  }), false);
  assert.equal(flow.requiresCheckoutPaymentMethod({
    orderType: 'dine-in', isScheduled: false, editingOrder: false, immediateSplitActive: true,
  }), false);

  assert.equal(flow.nextCheckoutPaymentMethod(null, 'cash', 'takeout'), 'cash');
  assert.equal(flow.nextCheckoutPaymentMethod('cash', 'cash', 'takeout'), null);
  assert.equal(flow.nextCheckoutPaymentMethod('cash', 'transfer', 'takeout'), 'transfer');
  assert.equal(flow.nextCheckoutPaymentMethod('cash', 'cash', 'dine-in'), 'cash');
  assert.equal(flow.nextCheckoutPaymentMethod('cash', 'cash', 'delivery'), 'cash');

  assert.equal(flow.showsCheckoutPaymentMethods({
    orderType: 'delivery', isScheduled: false, editingOrder: false,
  }), true);
  assert.equal(flow.showsCheckoutPaymentMethods({
    orderType: 'dine-in', isScheduled: false, editingOrder: false,
  }), true);
  assert.equal(flow.showsCheckoutPaymentMethods({
    orderType: 'takeout', isScheduled: false, editingOrder: false,
  }), false);
  assert.equal(flow.showsCheckoutPaymentMethods({
    orderType: 'delivery', isScheduled: true, editingOrder: false,
  }), false);
  assert.equal(flow.showsCheckoutPaymentMethods({
    orderType: 'delivery', isScheduled: false, editingOrder: true,
  }), false);

  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: null, orderType: 'takeout', formattedTotal: '$95.00',
  }), 'Confirmar pedido · $95.00');
  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: 'transfer', orderType: 'takeout', formattedTotal: '$95.00',
  }), 'Confirmar pedido · $95.00');
  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: null, orderType: 'dine-in', formattedTotal: '$95.00',
  }), 'Selecciona un método de pago');
  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: 'cash', orderType: 'dine-in', formattedTotal: '$95.00',
  }), 'Confirmar cobro · $95.00');
  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: null, orderType: 'delivery', formattedTotal: '$95.00',
  }), 'Selecciona un método de pago');
  assert.equal(flow.checkoutConfirmButtonLabel({
    checkoutState: 'idle', editingOrder: false, isScheduled: false, immediateSplitActive: false,
    splitReady: false, paymentMethod: 'cash', orderType: 'delivery', formattedTotal: '$95.00',
  }), 'Confirmar pedido · $95.00');

  const posSource = readFileSync(join(root, 'apps/pos-web/src/features/pos/PointOfSale.tsx'), 'utf8');
  assert.match(posSource, /requiresCheckoutPaymentMethod/);
  assert.match(posSource, /showsCheckoutPaymentMethods/);
  assert.match(posSource, /nextCheckoutPaymentMethod/);
  assert.match(posSource, /checkoutConfirmButtonLabel/);
} finally {
  assert.equal(dirname(temporaryDirectory), tmpdir());
  rmSync(temporaryDirectory, { recursive: true, force: true });
}

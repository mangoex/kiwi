import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const read = (rel) => fs.readFileSync(path.join(root, rel), 'utf8');

const sessionTs = read('apps/pos-web/src/session.ts');
assert.match(sessionTs, /whatsapp:\s*boolean;/, 'PosModuleAvailability debe incluir whatsapp');

const uberOrdersView = read('apps/pos-web/src/features/uber_orders/UberOrdersView.tsx');
assert.match(
  uberOrdersView,
  /MarketplaceProvider\s*=\s*'UBER_EATS'\s*\|\s*'DIDI_FOOD'\s*\|\s*'RAPPI'\s*\|\s*'WHATSAPP'/,
  'MarketplaceProvider debe incluir WHATSAPP',
);
assert.match(uberOrdersView, /apiPath:\s*'whatsapp'/, 'PROVIDER_CONFIG debe mapear apiPath whatsapp');
assert.match(uberOrdersView, /export function WhatsAppOrdersView/, 'Debe exportar WhatsAppOrdersView');
assert.match(uberOrdersView, /<OperationalChannelOrders/, 'Debe conservar OperationalChannelOrders');

const posLayout = read('apps/pos-web/src/components/PosLayout.tsx');
assert.match(posLayout, /posModules\.whatsapp/, 'PosLayout debe consultar posModules.whatsapp');
assert.match(posLayout, /\/pos\/whatsapp\/orders/, 'PosLayout debe consultar /pos/whatsapp/orders');
assert.match(posLayout, /path:\s*'\/whatsapp-orders'/, 'PosLayout debe exponer la ruta /whatsapp-orders');

const appTsx = read('apps/pos-web/src/App.tsx');
assert.match(
  appTsx,
  /<Route\s+path="whatsapp-orders"\s+element=\{<PosModuleRoute\s+module="whatsapp"><WhatsAppOrdersView\s*\/><\/PosModuleRoute>\}\s*\/>/,
  'App.tsx debe registrar la ruta whatsapp-orders protegida por PosModuleRoute',
);

const historyTsx = read('apps/pos-web/src/features/history/History.tsx');
assert.match(historyTsx, /selected\.channel === 'WHATSAPP'/, 'History.tsx debe etiquetar pedidos WHATSAPP');

console.log('test_pos_whatsapp_channel.mjs: OK');

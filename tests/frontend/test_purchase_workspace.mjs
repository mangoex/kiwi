import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync('packages/ui/src/components/purchaseDraft.ts', 'utf8');
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const { branchLocalDate, initialPurchaseDraft, purchaseDraftFromDocument, purchaseDraftReducer, purchasePayload, purchasePreviewReady, formatPurchaseDecimal, purchaseCaptureError } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);
for (const [raw, display] of [['6.000000', '6.00'], ['19.520000', '19.52'], ['562.015000', '562.02'], ['0', '0.00'], ['9007199254740993.995', '9007199254740994.00'], ['-0.005', '-0.01']]) {
  assert.equal(formatPurchaseDecimal(raw), display);
}
assert.equal(formatPurchaseDecimal(undefined), '—');
assert.equal(purchaseCaptureError(undefined), '');
assert.equal(purchaseCaptureError('1,25'), '');
assert.ok(purchaseCaptureError('1.234'));
const exactDocument = { id: 'p', branch_id: 'b', supplier_id: 's', folio: 'f', document_type: 'note', document_date: '2026-10-28', payment_method: 'transfer', paid_from_cash: false, version: 1, lines: [{ id: 'l', presentation_id: 'pres', presentation_quantity: '6.123456', unit_price: '19.525678', discount: '0.000000', tax: '0.005000' }] };
const exactDraft = purchaseDraftFromDocument('scope', exactDocument, 'key');
const exactPayload = purchasePayload(exactDraft);
assert.equal(purchasePreviewReady(exactDraft), true, 'Untouched historical precision remains valid');
assert.equal(formatPurchaseDecimal(exactDraft.lines[0].unit_price), '19.53');
assert.deepEqual(purchasePayload(exactDraft), exactPayload, 'Formatting never replaces original command values');
const headerOnly = purchaseDraftReducer(exactDraft, { type: 'header', key: 'notes', value: 'Only notes changed' });
assert.deepEqual(purchasePayload(headerOnly).lines, exactPayload.lines);
let captured = purchaseDraftReducer(exactDraft, { type: 'capture', id: 'l', key: 'unit_price', value: '19.535' });
assert.equal(purchasePreviewReady(captured), false, 'Manual excess precision blocks authoritative preview');
assert.equal(captured.lines[0].unit_price, '19.535', 'Invalid capture is not silently rounded');
for (const invalid of ['', '-1', '1e2', '2.000']) {
  assert.equal(purchasePreviewReady(purchaseDraftReducer(exactDraft, { type: 'capture', id: 'l', key: 'quantity', value: invalid })), false);
}
captured = purchaseDraftReducer(captured, { type: 'capture', id: 'l', key: 'unit_price', value: '19,50' });
assert.equal(purchasePreviewReady(captured), true);
assert.equal(purchasePayload(captured).lines[0].unit_price, '19.50');
assert.equal(purchasePayload(captured).lines[0].quantity, '6.123456');
assert.deepEqual(Object.keys(purchasePayload(captured).lines[0]).sort(), ['discount', 'presentation_id', 'quantity', 'tax', 'unit_price']);
const uncertainCaptured = purchaseDraftReducer(purchaseDraftReducer(captured, { type: 'submit', fingerprint: 'review' }), { type: 'uncertain', message: 'Lost' });
assert.deepEqual(purchasePayload(purchaseDraftReducer(uncertainCaptured, { type: 'capture', id: 'l', key: 'unit_price', value: '99' })), purchasePayload(captured), 'Uncertain replay remains frozen');
assert.equal(branchLocalDate('America/Mazatlan', new Date('2026-10-16T05:30:00Z')), '2026-10-15');
assert.equal(branchLocalDate('America/Mazatlan', new Date('2026-10-16T07:30:00Z')), '2026-10-16');
assert.equal(branchLocalDate('Invalid/Zone', new Date('2026-10-16T07:30:00Z')), '');
let draft = initialPurchaseDraft('branch-1:user-1', 'branch-1', '2026-09-30', 'key-1', 'line-1');
assert.equal(purchasePreviewReady(draft), false, 'An untouched draft must not call the authoritative preview');
let previewDraft = purchaseDraftReducer(draft, { type: 'header', key: 'supplier_id', value: 'supplier-1' });
previewDraft = purchaseDraftReducer(previewDraft, { type: 'header', key: 'folio', value: 'NOTE-PREVIEW' });
previewDraft = purchaseDraftReducer(previewDraft, { type: 'line', id: 'line-1', key: 'presentation_id', value: 'presentation-1' });
previewDraft = purchaseDraftReducer(previewDraft, { type: 'line', id: 'line-1', key: 'unit_price', value: '0' });
assert.equal(purchasePreviewReady(previewDraft), true, 'A complete explicit draft may request a preview');
previewDraft = purchaseDraftReducer(previewDraft, { type: 'add', id: 'line-incomplete' });
assert.equal(purchasePreviewReady(previewDraft), false, 'Any incomplete line must suspend preview without surfacing a server rejection');
assert.equal(draft.payment_method, 'cash', 'New purchase defaults to cash');
assert.equal(draft.paid_from_cash, true);
for (const method of ['transfer', 'card', 'other', 'cash']) {
  const selected = purchaseDraftReducer(draft, { type: 'header', key: 'payment_method', value: method });
  assert.equal(selected.paid_from_cash, method === 'cash', 'Payment selector derives the cash flag');
}
draft = purchaseDraftReducer(draft, { type: 'header', key: 'supplier_id', value: 'supplier-1' });
draft = purchaseDraftReducer(draft, { type: 'header', key: 'folio', value: 'NOTE-1' });
draft = purchaseDraftReducer(draft, { type: 'header', key: 'delivered_by_name', value: '  Ana López  ' });
draft = purchaseDraftReducer(draft, { type: 'line', id: 'line-1', key: 'presentation_id', value: 'presentation-1' });
draft = purchaseDraftReducer(draft, { type: 'line', id: 'line-1', key: 'unit_price', value: '0' });
draft = purchaseDraftReducer(draft, { type: 'add', id: 'line-3' });
draft = purchaseDraftReducer(draft, { type: 'add', id: 'line-2', afterId: 'line-1' });
assert.equal(draft.lines.length, 3);
assert.deepEqual(draft.lines.map(line => line.id), ['line-1', 'line-2', 'line-3'], 'Plus inserts immediately after the selected row');
assert.equal(purchasePayload(draft).lines[0].unit_price, '0', 'Explicit zero must survive');
assert.equal(purchasePayload(draft).document_date, '2026-09-30', 'Calendar date must survive');
assert.equal(purchasePayload(draft).delivered_by_name, '  Ana López  ', 'Python owns canonical trimming');
assert.ok(!('id' in purchasePayload(draft).lines[0]), 'Local row IDs must not reach Python');
const persisted = purchaseDraftFromDocument('branch-1:user-1', {
  id: 'purchase-1', branch_id: 'branch-1', supplier_id: 'supplier-1', folio: 'DRAFT-1',
  document_type: 'note', document_date: '2026-10-09T00:00:00Z', payment_method: 'other',
  paid_from_cash: false, delivered_by_name: 'Ana', notes: 'Pendiente', evidence_url: '', version: 3,
  lines: [{ id: 'persisted-line', presentation_id: 'presentation-1', presentation_quantity: '2', unit_price: '10', discount: '1', tax: '2' }],
}, 'edit-key');
assert.equal(persisted.purchaseId, 'purchase-1');
assert.equal(persisted.expectedVersion, 3);
assert.equal(persisted.document_date, '2026-10-09');
assert.equal(persisted.lines[0].quantity, '2');
assert.equal(persisted.dirty, false);
draft = purchaseDraftReducer(draft, { type: 'header', key: 'supplier_id', value: 'supplier-2' });
assert.equal(draft.lines[0].presentation_id, 'presentation-1', 'Changing supplier must preserve capture for review');
draft = purchaseDraftReducer(draft, { type: 'supplierException', value: true });
draft = purchaseDraftReducer(draft, { type: 'header', key: 'supplier_catalog_exception_reason', value: 'Compra urgente por desabasto' });
assert.equal(purchasePayload(draft).supplier_catalog_exception, true);
assert.equal(purchasePayload(draft).supplier_catalog_exception_reason, 'Compra urgente por desabasto');
draft = purchaseDraftReducer(draft, { type: 'submit' });
const frozen = draft;
assert.deepEqual(purchaseDraftReducer(draft, { type: 'line', id: 'line-1', key: 'quantity', value: '99' }), frozen, 'Uncertain creation cannot change the retry payload');
draft = purchaseDraftReducer(draft, { type: 'uncertain', message: 'Lost response' });
assert.equal(draft.creationKey, 'key-1', 'Lost response must retain creation key');
assert.deepEqual(purchasePayload(draft), purchasePayload(frozen));
assert.deepEqual(purchaseDraftReducer(draft, { type: 'remove', id: 'line-1' }), draft);
draft = purchaseDraftReducer(draft, { type: 'resolved', message: 'Rejected without writes' });
draft = purchaseDraftReducer(draft, { type: 'remove', id: 'line-2' });
assert.deepEqual(draft.lines.map(line => line.id), ['line-1', 'line-3']);
assert.equal(draft.lines[0].unit_price, '0');
let aiDraft = initialPurchaseDraft('branch-1:user-1', 'branch-1', '2026-09-30', 'key-ai', 'line-init');
aiDraft = purchaseDraftReducer(aiDraft, {
  type: 'applyExtraction',
  extraction: {
    supplier_id: 'supplier-1',
    folio: 'FAC-8842',
    document_date: '2026-10-25',
    delivered_by_name: 'Carlos Ruiz',
    payment_method: 'transfer',
    notes: 'Importado desde factura',
    lines: [
      {
        id: 'ai-line-1',
        presentation_id: 'presentation-1',
        quantity: '2.00',
        unit_price: '250.00',
        discount: '10.00',
        tax: '78.40',
        ai_description: 'Caja Pan Brioche x 50',
        ai_match_status: 'matched',
      },
      {
        id: 'ai-line-2',
        presentation_id: '',
        quantity: '3.00',
        unit_price: '45.50',
        discount: '0.00',
        tax: '0.00',
        ai_description: 'Bolsa Hielo Gourmet 5kg',
        ai_match_status: 'unmatched',
      },
    ],
  },
});
assert.equal(aiDraft.dirty, true);
assert.equal(aiDraft.supplier_id, 'supplier-1');
assert.equal(aiDraft.folio, 'FAC-8842');
assert.equal(aiDraft.document_date, '2026-10-25');
assert.equal(aiDraft.delivered_by_name, 'Carlos Ruiz');
assert.equal(aiDraft.payment_method, 'transfer');
assert.equal(aiDraft.paid_from_cash, false);
assert.equal(aiDraft.lines.length, 2);
assert.equal(aiDraft.lines[1].ai_description, 'Bolsa Hielo Gourmet 5kg');
assert.equal(aiDraft.lines[1].ai_match_status, 'unmatched');
assert.deepEqual(
  Object.keys(purchasePayload(aiDraft).lines[0]).sort(),
  ['discount', 'presentation_id', 'quantity', 'tax', 'unit_price'],
  'AI metadata must never leak into purchasePayload'
);
const editor = readFileSync('packages/ui/src/components/PurchaseDocumentEditor.tsx', 'utf8');
assert.doesNotMatch(editor, /parseFloat|Math\.round|\.reduce\(/, 'Editor must not calculate domain totals');
assert.match(editor, /\/purchases\/ai-extract/);
assert.match(editor, /Autocompletar con IA/);
assert.match(editor, /\/purchases\/preview/);
assert.match(editor, /purchasePreviewReady\(draft\)\s*&&\s*compatible/,
  'The editor must not request a server preview for an incomplete capture');
assert.match(editor, /Idempotency-Key/);
assert.match(editor, /Compra excepcional con presentación de otro proveedor/);
assert.match(editor, /item_name/);
assert.match(editor, /item_sku/);
assert.match(editor, /supplier_name/);
assert.match(editor, /groupKey = item\.item_id/,
  'Los productos homónimos se agrupan por identidad canónica, no sólo por nombre');
assert.match(editor, /<optgroup key=\{itemId\} label=\{group\.label\}>/,
  'Las presentaciones muestran producto y SKU relacionados');
assert.match(editor, /aria-label=\{`Agregar renglón después del \$\{index \+ 1\}`\}/);
assert.match(editor, /aria-label=\{`Eliminar renglón \$\{index \+ 1\}`\}/);
assert.match(editor, /<Plus[^>]*aria-hidden="true"/);
assert.match(editor, /<Trash2[^>]*aria-hidden="true"/);
assert.doesNotMatch(editor, />Agregar renglón</);
assert.match(editor, /contentClassName="purchase-document-modal"/);
const editorCss = readFileSync('packages/ui/src/components/PurchaseDocumentEditor.css', 'utf8');
assert.match(editorCss, /\.purchase-line-actions/);
assert.match(editorCss, /position:\s*sticky/);
const modalCss = readFileSync('packages/ui/src/components/Modal.css', 'utf8');
assert.match(modalCss, /\.ui-modal-body\s*\{[\s\S]*min-height:\s*0/);
for (const path of ['apps/admin-web/src/features/purchasing/PurchasesList.tsx']) {
  assert.match(readFileSync(path, 'utf8'), /<PurchaseDocumentEditor/, `${path} must use the shared editor`);
}
const purchasesList = readFileSync('apps/admin-web/src/features/purchasing/PurchasesList.tsx', 'utf8');
for (const field of ['purchase.total', 'cost.quantity_on_hand', 'cost.average_unit_cost']) assert.ok(purchasesList.includes(`formatPurchaseDecimal(${field})`));
assert.doesNotMatch(purchasesList, /toFixed\(4\)/);
for (const action of ['Ver', 'Editar', 'Eliminar borrador']) assert.match(purchasesList, new RegExp(`>${action}<`));
assert.match(purchasesList, /setEditingPurchase\(purchase\)/);
assert.match(editor, /method:\s*editingPurchase\s*\?\s*'PUT'\s*:\s*'POST'/);
assert.match(editor, /expected_version/);
assert.match(editor, /discardWorkspaceSnapshot\(recoveryKey\)/);
assert.match(editor, /\['purchase_version_conflict', 'purchase_not_editable'\]/);
assert.match(purchasesList, /onStale=\{async message => \{/);
assert.match(purchasesList, /onStale=[\s\S]*try \{ await refresh\(\)/);
assert.match(purchasesList, /purchase_version_conflict[\s\S]*await refresh\(\)/);
assert.match(purchasesList, /purchase_state_conflict/);
assert.match(purchasesList, /purchase\.status === 'draft' \? 'discard' : 'cancel'/);
assert.match(purchasesList, /setOpen\(false\); setEditingPurchase\(null\)/);
assert.match(readFileSync('apps/pos-web/src/App.tsx', 'utf8'), /<AdminModuleRedirect module="purchases"/);
console.log('Purchase workspace capture, zero, date, lost response and retry contracts passed');

const recipe = readFileSync('apps/admin-web/src/features/catalog/RecipeManager.tsx', 'utf8');
assert.doesNotMatch(recipe, /netVal \/ factor|gross \* unitCost|liveTotalCost/);
assert.match(recipe, /\/recipes\/.*\/preview/);
const presentations = readFileSync('apps/admin-web/src/features/purchasing/PresentationsList.tsx', 'utf8');
assert.doesNotMatch(presentations, /parseFloat/);
assert.match(presentations, /usePythonPreview/);
const items = readFileSync('apps/admin-web/src/features/inventory/ItemsList.tsx', 'utf8');
assert.doesNotMatch(items, /lastCost \*|lastCost \/|parseFloat\(newPresentation/);
assert.match(items, /cost-preview/);

async function loadTs(path) {
  const code = ts.transpileModule(readFileSync(path, 'utf8'), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  return import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);
}
const confirmation = await loadTs('apps/admin-web/src/features/purchasing/purchaseConfirmation.ts');
assert.equal(confirmation.isDefinitivePurchaseRejection(409, 'purchase_cash_context_changed', true), true);
assert.equal(confirmation.isDefinitivePurchaseRejection(409, 'cash_shift_not_open', true), true);
for (const [status, code] of [[401, 'token_invalid'], [403, 'permission_denied'], [409, 'idempotency_key_conflict'], [503, 'database_unavailable']]) assert.equal(confirmation.isDefinitivePurchaseRejection(status, code, true), false, 'An unresolved intent must survive uncertain rejection');
const scope = { organization_id: 'org-a', actor_id: 'actor-a', branch_id: 'branch-a' };
const cash = { branch_id: 'branch-a', open_registers: [{ register_id: 'CAJA-01', cash_shift_id: 'shift-1', opened_at: '2026-10-09T12:00:00Z' }] };
const purchase = { id: 'purchase-1', organization_id: 'org-a', branch_id: 'branch-a', payment_method: 'cash', paid_from_cash: true, version: 1 };
assert.equal(confirmation.selectedPurchaseRegister(cash, 'branch-a', 'AJENA'), 'CAJA-01');
assert.equal(confirmation.selectedPurchaseRegister(cash, 'branch-b', 'CAJA-01'), '');
assert.equal(confirmation.selectedPurchaseRegister({ ...cash, open_registers: [...cash.open_registers, { ...cash.open_registers[0], register_id: 'CAJA-02' }] }, 'branch-a', null), '');
const attempt = confirmation.createPurchaseAttempt(scope, purchase, cash, 'CAJA-01', 'stable-command');
assert.deepEqual(attempt.body, { branch_id: 'branch-a', expected_version: 1, register_id: 'CAJA-01', expected_cash_shift_id: 'shift-1' });
for (const patch of [{ branch_id: 'branch-b' }, { organization_id: 'org-b' }, { payment_method: 'other' }]) assert.throws(() => confirmation.createPurchaseAttempt(scope, { ...purchase, ...patch }, cash, 'CAJA-01', 'stable-command'));
assert.throws(() => confirmation.createPurchaseAttempt(scope, purchase, undefined, 'CAJA-01', 'stable-command'));
const store = new Map();
const storage = { getItem(key) { return store.get(key) || null; } };
store.set(confirmation.purchaseAttemptKey(scope, purchase.id), JSON.stringify(attempt));
assert.deepEqual(confirmation.readPurchaseAttempt(storage, scope, purchase.id), attempt);
assert.equal(confirmation.readPurchaseAttempt(storage, { ...scope, actor_id: 'actor-b' }, purchase.id), null);
assert.equal(confirmation.readPurchaseAttempt(storage, { ...scope, organization_id: 'org-b' }, purchase.id), null);
cash.open_registers[0].cash_shift_id = 'reopened-shift';
assert.equal(confirmation.readPurchaseAttempt(storage, scope, purchase.id).body.expected_cash_shift_id, 'shift-1', 'Recovery must keep the exact reviewed shift');
assert.deepEqual(confirmation.createPurchaseAttempt(scope, { ...purchase, payment_method: 'transfer', paid_from_cash: false }, undefined, '', 'transfer-key').body, { branch_id: 'branch-a', expected_version: 1 });
store.set(confirmation.purchaseAttemptKey(scope, purchase.id), JSON.stringify({ ...attempt, body: { ...attempt.body, total: '300' } }));
assert.throws(() => confirmation.readPurchaseAttempt(storage, scope, purchase.id), 'Corrupt pending metadata must not silently permit a new intent');
console.log('Cash default, scoped context and frozen confirmation recovery passed');
const { isWorkspaceRejection } = await loadTs('packages/ui/src/components/workspaceRecovery.ts');
assert.equal(isWorkspaceRejection(undefined, '', true, 'purchase'), false);
assert.equal(isWorkspaceRejection(403, 'forbidden', true, 'purchase'), false, 'Revoked permission cannot prove absence of a receipt');
assert.equal(isWorkspaceRejection(409, 'purchase_creation_idempotency_conflict', true, 'purchase'), false);
assert.equal(isWorkspaceRejection(409, 'supplier_not_enabled_for_branch', true, 'purchase'), true);
assert.equal(isWorkspaceRejection(409, 'modifier_copy_source_version_conflict', true, 'copy'), true);
assert.equal(isWorkspaceRejection(409, 'product_not_found', true, 'copy'), false);
let blank = initialPurchaseDraft('scope', 'branch', '', 'key', 'row');
assert.equal(blank.dirty, false);
blank = purchaseDraftReducer(blank, {type:'defaultDate', value:'2026-10-15'});
assert.equal(blank.document_date, '2026-10-15');
assert.equal(blank.dirty, false, 'A branch-local default is not a user edit');
assert.equal(purchaseDraftReducer(blank, {type:'defaultDate', value:'2026-10-16'}).document_date, '2026-10-15', 'Reopening never replaces an existing date');
for (const action of [{type:'header', key:'notes', value:'Only notes'}, {type:'header', key:'document_date', value:'2026-09-30'}, {type:'line',id:'row',key:'tax',value:'3'}]) assert.equal(purchaseDraftReducer(blank, action).dirty, true);
const { registerWorkspaceNavigationGuard, confirmWorkspaceNavigation } = await loadTs('packages/ui/src/components/workspaceNavigation.ts');
const unregister = registerWorkspaceNavigationGuard(() => false);
assert.equal(confirmWorkspaceNavigation(), false);
unregister();
assert.equal(confirmWorkspaceNavigation(), true);
let popHandler, prevented = false, movement;
globalThis.window = {
  history: {state:{idx:2},go(delta){movement=delta;},replaceState(){}},
  location: {href:'http://qa/pos/'},
  addEventListener(name, handler){if(name==='popstate') popHandler=handler;},
  removeEventListener(){popHandler=undefined;},
};
const cancelBack = registerWorkspaceNavigationGuard(() => false);
window.history.state.idx=1;window.location.href='http://qa/pos/history';
popHandler({stopImmediatePropagation(){prevented=true;}});
assert.equal(prevented,true);
assert.equal(movement,1,'Blocked Back must restore the original history entry');
window.history.state.idx=2;window.location.href='http://qa/pos/';
popHandler({stopImmediatePropagation(){throw new Error('Restoration must pass');}});
cancelBack();delete globalThis.window;
console.log('Recovery rejection, complete dirty state and navigation guards passed');

let genDraft = initialPurchaseDraft('branch-1:user-1', 'branch-1', '2026-11-28', 'key-gen', 'line-1');
assert.equal(genDraft.general_discount_percent, '0', 'New purchase defaults general discount to 0');
genDraft = purchaseDraftReducer(genDraft, { type: 'header', key: 'supplier_id', value: 'supplier-1' });
genDraft = purchaseDraftReducer(genDraft, { type: 'header', key: 'folio', value: 'GEN-1' });
genDraft = purchaseDraftReducer(genDraft, { type: 'line', id: 'line-1', key: 'presentation_id', value: 'presentation-1' });
genDraft = purchaseDraftReducer(genDraft, { type: 'capture', id: 'line-1', key: 'unit_price', value: '100' });
genDraft = purchaseDraftReducer(genDraft, { type: 'capture', id: 'line-1', key: 'discount', value: '15' });
assert.equal(genDraft.lines[0].discount, '15');
genDraft = purchaseDraftReducer(genDraft, { type: 'generalDiscount', value: '10,50' });
assert.equal(genDraft.general_discount_percent, '10.50');
assert.equal(genDraft.lines[0].discount, '0', 'Setting general discount > 0 clears per-line discount');
assert.equal(purchasePreviewReady(genDraft), true);
assert.equal(purchasePayload(genDraft).general_discount_percent, '10.50');
const lockedLineDiscount = purchaseDraftReducer(genDraft, { type: 'capture', id: 'line-1', key: 'discount', value: '25' });
assert.equal(lockedLineDiscount.lines[0].discount, '0', 'Per-line discount is locked while general discount > 0');
for (const invalidPct of ['100.01', '10.123', '-5', '']) {
  const bad = purchaseDraftReducer(genDraft, { type: 'generalDiscount', value: invalidPct });
  assert.equal(purchasePreviewReady(bad), false, `Invalid general discount ${invalidPct} must block preview`);
}
const cleared = purchaseDraftReducer(genDraft, { type: 'generalDiscount', value: '0' });
const editableAgain = purchaseDraftReducer(cleared, { type: 'capture', id: 'line-1', key: 'discount', value: '5' });
assert.equal(editableAgain.lines[0].discount, '5', 'Clearing general discount to 0 unlocks per-line discount');
const hydratedGen = purchaseDraftFromDocument('branch-1:user-1', {
  id: 'purchase-gen', branch_id: 'branch-1', supplier_id: 'supplier-1', folio: 'GEN-2',
  document_type: 'invoice', document_date: '2026-11-28', payment_method: 'other',
  paid_from_cash: false, general_discount_percent: '12.500000', version: 2,
  lines: [{ id: 'l1', presentation_id: 'presentation-1', presentation_quantity: '2', unit_price: '50', discount: '0', tax: '0' }],
}, 'edit-gen-key');
assert.equal(hydratedGen.general_discount_percent, '12.500000');
assert.equal(purchasePayload(hydratedGen).general_discount_percent, '12.500000');
console.log('General percentage discount capture, mutual exclusion and hydration contracts passed');

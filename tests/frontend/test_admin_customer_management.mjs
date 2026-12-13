import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const output = mkdtempSync(join(tmpdir(), 'restaurantos-admin-customer-mgmt-'));

try {
  const source = join(root, 'apps/admin-web/src/features/customers/customerAdminState.ts');
  execFileSync(process.execPath, [
    join(root, 'node_modules/typescript/bin/tsc'),
    '--target', 'ES2022', '--module', 'NodeNext', '--moduleResolution', 'NodeNext',
    '--outDir', output, source,
  ], { cwd: root, stdio: 'pipe' });
  const state = await import(pathToFileURL(join(output, 'customerAdminState.js')).href);

  // 10-digit normalization & last-4 extraction
  assert.equal(state.formatTenDigitPhone('+526672013019'), '6672013019');
  assert.equal(state.formatTenDigitPhone('+52 667-201-3019'), '6672013019');
  assert.equal(state.formatTenDigitPhone('6672013019'), '6672013019');
  assert.equal(state.formatTenDigitPhone(''), '');
  assert.equal(state.phoneLast4('+526672013019'), '3019');
  assert.equal(state.phoneLast4('6672013019'), '3019');
  assert.equal(state.phoneLast4('123'), '');

  // Password reset submission guard (exact 6 free chars + matching last4)
  assert.equal(state.canSubmitPasswordReset('12345', '3019', '3019'), false);
  assert.equal(state.canSubmitPasswordReset('1234567', '3019', '3019'), false);
  assert.equal(state.canSubmitPasswordReset('531698', '0000', '3019'), false);
  assert.equal(state.canSubmitPasswordReset('531698', '3019', '3019'), true);
  assert.equal(state.canSubmitPasswordReset('a b!12', ' 3019 ', '3019'), true);
  assert.equal(state.canSubmitPasswordReset('531698', '3019', ''), false);

  // Delete eligibility guard
  assert.equal(state.canDeleteCustomerRow({
    has_operational_history: false,
    order_summary: { order_count: 0 },
  }), true);
  assert.equal(state.canDeleteCustomerRow({
    has_operational_history: true,
    order_summary: { order_count: 0 },
  }), false);
  assert.equal(state.canDeleteCustomerRow({
    has_operational_history: false,
    order_summary: { order_count: 2 },
  }), false);

  // Permissions fail closed by branch & organization scope
  const orgAdmin = {
    admin_capabilities: { 'customers.manage': true, 'customers.manage.organization': true },
    active_branch: { id: 'branch-a' },
    scope: { level: 'organization', allowed_branch_ids: ['branch-a', 'branch-b'] },
  };
  const branchManager = {
    admin_capabilities: { 'customers.manage': true, 'customers.manage.organization': false },
    active_branch: { id: 'branch-a' },
    scope: { level: 'branch', allowed_branch_ids: ['branch-a'] },
  };
  const cashier = {
    admin_capabilities: { 'customers.manage': false, 'customers.manage.organization': false },
    active_branch: { id: 'branch-a' },
    scope: { level: 'branch', allowed_branch_ids: ['branch-a'] },
  };
  assert.equal(state.canManageCustomers(orgAdmin), true);
  assert.equal(state.canManageCustomers(branchManager), true);
  assert.equal(state.canManageCustomers(cashier), false);
  assert.equal(state.canManageCustomers(null), false);

  assert.equal(state.canManageSpecificCustomer(orgAdmin, 'branch-a'), true);
  assert.equal(state.canManageSpecificCustomer(orgAdmin, 'branch-b'), true);
  assert.equal(state.canManageSpecificCustomer(orgAdmin, null), true);

  assert.equal(state.canManageSpecificCustomer(branchManager, 'branch-a'), true);
  assert.equal(state.canManageSpecificCustomer(branchManager, 'branch-b'), false);
  assert.equal(state.canManageSpecificCustomer(branchManager, null), false);

  assert.equal(state.canManageSpecificCustomer(cashier, 'branch-a'), false);
  assert.equal(state.canManageSpecificCustomer(cashier, null), false);

  // Edit permission scope (canEditSpecificCustomer)
  const cashierWithPerms = {
    ...cashier,
    permissions: ['orders.read', 'orders.create'],
  };
  const viewerOnly = {
    ...cashier,
    permissions: ['orders.read'],
  };
  const orgAdminWithPerms = {
    ...orgAdmin,
    permissions: ['orders.read', 'orders.create', 'admin.manage'],
  };
  assert.equal(state.canEditSpecificCustomer(orgAdminWithPerms, null), true);
  assert.equal(state.canEditSpecificCustomer(orgAdminWithPerms, 'branch-b'), true);
  assert.equal(state.canEditSpecificCustomer(branchManager, 'branch-a'), true);
  assert.equal(state.canEditSpecificCustomer(branchManager, 'branch-b'), false);
  assert.equal(state.canEditSpecificCustomer(branchManager, null), false);
  assert.equal(state.canEditSpecificCustomer(cashierWithPerms, 'branch-a'), true);
  assert.equal(state.canEditSpecificCustomer(cashierWithPerms, 'branch-b'), false);
  assert.equal(state.canEditSpecificCustomer(cashierWithPerms, null), false);
  assert.equal(state.canEditSpecificCustomer(viewerOnly, 'branch-a'), false);

  // Update customer payload normalizes phone to 10 digits, skips untouched/disallowed phone, and omits global branch fallback
  const updatedWithPhone = state.buildUpdateCustomerPayload({
    name: ' Miguel Gonzalez ',
    phone: '+52 667-201-3019',
    email: ' MANGO@EXAMPLE.COM ',
    birthday_day: '21',
    birthday_month: '5',
    birthday_year: '',
    branch_id: 'branch-a',
  }, 'fallback-branch');
  assert.equal(updatedWithPhone.phone, '6672013019');
  assert.equal(updatedWithPhone.name, 'Miguel Gonzalez');
  assert.equal(updatedWithPhone.email, 'MANGO@EXAMPLE.COM');
  assert.equal(updatedWithPhone.birthday_day, 21);
  assert.equal(updatedWithPhone.birthday_month, 5);
  assert.equal(updatedWithPhone.birthday_year, null);
  assert.equal(updatedWithPhone.branch_id, 'branch-a');

  const updatedNoPhone = state.buildUpdateCustomerPayload({
    name: 'Ana',
    phone: '   ',
    email: '',
    birthday_day: '',
    birthday_month: '',
    birthday_year: '',
    branch_id: '',
  }, 'fallback-branch');
  assert.equal(Object.hasOwn(updatedNoPhone, 'phone'), false);
  assert.equal(updatedNoPhone.email, null);
  assert.equal(updatedNoPhone.branch_id, 'fallback-branch');

  const untouchedPostMergePhone = state.buildUpdateCustomerPayload({
    name: 'Miguel Gonzalez',
    phone: '6672013019',
    email: 'mango@example.com',
    birthday_day: '',
    birthday_month: '',
    birthday_year: '',
    branch_id: '',
  }, 'fallback-branch', {
    initialPhone: '6672013019',
    canEditPhone: true,
    isGlobalCustomer: true,
  });
  assert.equal(Object.hasOwn(untouchedPostMergePhone, 'phone'), false);
  assert.equal(untouchedPostMergePhone.branch_id, undefined);

  const cashierDisallowedPhone = state.buildUpdateCustomerPayload({
    name: 'Miguel Gonzalez',
    phone: '6679990000',
    email: '',
    birthday_day: '',
    birthday_month: '',
    birthday_year: '',
    branch_id: 'branch-a',
  }, 'fallback-branch', {
    initialPhone: '6672013019',
    canEditPhone: false,
    isGlobalCustomer: false,
  });
  assert.equal(Object.hasOwn(cashierDisallowedPhone, 'phone'), false);
  assert.equal(cashierDisallowedPhone.branch_id, 'branch-a');

  const changedManagerPhone = state.buildUpdateCustomerPayload({
    name: 'Miguel Gonzalez',
    phone: '+52 667-999-0000',
    email: '',
    birthday_day: '',
    birthday_month: '',
    birthday_year: '',
    branch_id: 'branch-a',
  }, 'fallback-branch', {
    initialPhone: '6672013019',
    canEditPhone: true,
    isGlobalCustomer: false,
  });
  assert.equal(changedManagerPhone.phone, '6679990000');

  const multiRoleBranchScoped = {
    admin_capabilities: {
      'customers.edit': true,
      'customers.edit.organization': false,
      'customers.manage': false,
      'customers.manage.organization': false,
    },
    active_branch: { id: 'branch-a' },
    scope: { level: 'organization', allowed_branch_ids: ['branch-a', 'branch-b'] },
  };
  assert.equal(state.canEditSpecificCustomer(multiRoleBranchScoped, 'branch-a'), true);
  assert.equal(state.canEditSpecificCustomer(multiRoleBranchScoped, 'branch-b'), false);
  assert.equal(state.canEditSpecificCustomer(multiRoleBranchScoped, null), false);
  assert.equal(
    state.canEditSpecificCustomer(
      {
        admin_capabilities: { 'customers.edit': false, 'customers.manage': false },
        active_branch: { id: 'branch-a' },
        scope: { level: 'branch', allowed_branch_ids: ['branch-a'] },
      },
      'branch-a',
    ),
    false,
  );

  // Error mapping
  assert.match(state.mapCustomerAdminError({ code: 'customer_has_history' }), /pedidos|historial/i);
  assert.match(state.mapCustomerAdminError({ code: 'confirmation_mismatch' }), /4 dígitos/i);
  assert.match(state.mapCustomerAdminError({ code: 'mobile_identity_belongs_to_other_customer' }), /otro cliente/i);
  assert.match(state.mapCustomerAdminError({ code: 'invalid_customer_status' }), /Estado de cliente/i);
  assert.match(state.mapCustomerAdminError({ code: 'customer_phone_already_exists' }), /celular/i);
  assert.match(state.mapCustomerAdminError({ code: 'customer_birthday_requires_phone' }), /cumpleaños/i);

  const optedInUpdate = state.buildUpdateCustomerPayload({
    name: 'Clara',
    phone: '6672013019',
    email: '',
    birthday_day: '10',
    birthday_month: '4',
    birthday_year: '',
    branch_id: 'branch-a',
    marketing_opt_in: true,
    privacy_notice_accepted: true,
  }, 'branch-a', { initialPhone: '6672013019', canEditPhone: true });
  assert.equal(optedInUpdate.marketing_opt_in, true);
  assert.equal(optedInUpdate.privacy_notice_accepted, true);

  // Structural verification of CustomersList.tsx
  const listSource = readFileSync(join(root, 'apps/admin-web/src/features/customers/CustomersList.tsx'), 'utf8');
  assert.match(listSource, /useAdminSession/);
  assert.match(listSource, /\/mobile-password/);
  assert.match(listSource, /\/merge/);
  assert.match(listSource, /method:\s*'DELETE'/);
  assert.match(listSource, /dry_run:\s*true/);
  assert.match(listSource, /confirm_phone_last4/);
  assert.match(listSource, /canManageSpecificCustomer/);
  assert.match(listSource, /canEditSpecificCustomer/);
  assert.match(listSource, /activeCustomerPhones/);
  assert.match(listSource, /activeCustomerPhones\(mergingTarget\.phones\)/);
  assert.match(listSource, /activeCustomerPhones\(candidate\.phones\)/);
  assert.doesNotMatch(listSource, /mergingTarget\.phones\?\.\[0\]/);
  assert.doesNotMatch(listSource, /candidate\.phones\?\.\[0\]/);
  assert.match(listSource, /session\.admin_capabilities\?\.\['admin\.manage'\] === true/);
  assert.match(listSource, /status\s*!==\s*'inactive'/);
  assert.match(listSource, /initialEditPhone/);
  assert.match(listSource, /canDeleteCustomerRow/);
  assert.match(listSource, /formatTenDigitPhone/);
  assert.match(listSource, /Restablecer contraseña/);
  assert.match(listSource, /Ver vista previa/);
  assert.match(listSource, /Confirmar fusión/);
} finally {
  rmSync(output, { recursive: true, force: true });
}

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';
const code = ts.transpileModule(readFileSync('packages/api-client/src/adminAccess.ts', 'utf8'), {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText;
const { canAccessAdminRoute, hasAdminCapability, canOpenPosAdministration, adminDestination, posReturnDestination } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);
const session = (...codes) => ({user:{id:'actor'},admin_capabilities:Object.fromEntries(codes.map(code => [code,true])),permissions:codes,active_branch:{id:'branch-B'},scope:{level:'branch',allowed_branch_ids:['branch-B']}});
assert.equal(canOpenPosAdministration(session('pos.operate')),false);
assert.equal(canAccessAdminRoute(session('purchases.read'),'/purchases'),true);
assert.equal(hasAdminCapability(session('purchases.read'),'purchases.manage'),false);
assert.equal(canAccessAdminRoute(session('branch.admin.access'),'/inventory/items'),false);
assert.equal(canAccessAdminRoute(session('inventory.waste'),'/inventory/waste'),false);
assert.equal(canAccessAdminRoute({...session(), inventory_query_capabilities:{organization_read:false,branches:[{id:'other-authorized-branch'}]}},'/inventory/stock'),true,'Inventory query permission is independent from the active POS branch capability');
assert.equal(canAccessAdminRoute({...session(), inventory_query_capabilities:{organization_read:false,branches:[]}},'/inventory/stock'),false);
assert.equal(canAccessAdminRoute(session('inventory.read'),'/inventory/waste'),true);
assert.equal(canAccessAdminRoute(session('inventory.transfer.receive','inventory.read'),'/inventory/transfers'),true);
assert.equal(hasAdminCapability(session('inventory.transfer.send'),'inventory.transfer.receive'),false);
assert.equal(canAccessAdminRoute(session('catalog.branch.manage'),'/variations'),false);
assert.equal(canAccessAdminRoute(session('catalog.branch.manage','branch.admin.access'),'/variations'),true);
assert.equal(canAccessAdminRoute(session('branch.admin.access'),'/users'),false);
assert.equal(canAccessAdminRoute({...session(),permissions:['admin.manage'],roles:['Administrador'],is_superadmin:true},'/users'),false);
assert.equal(canAccessAdminRoute(session('recipes.manage'),'/products'),true);
assert.equal(canAccessAdminRoute(session('catalog.manage'),'/modifiers'),false);
assert.equal(canAccessAdminRoute({...session('catalog.manage'),scope:{level:'organization',allowed_branch_ids:['branch-B']}},'/modifiers'),true);
assert.equal(canAccessAdminRoute(session('inventory.count.approve'),'/inventory/counts'),false);
assert.equal(canAccessAdminRoute(session('inventory.count.review'),'/inventory/counts'),true);
assert.equal(canAccessAdminRoute(session('reports.ingredient_sales.read'),'/historical-reports'),true);
assert.equal(canAccessAdminRoute(session('reports.expenses.read'),'/historical-reports'),true);
assert.equal(canAccessAdminRoute(session('dashboard.read'),'/historical-reports'),true);
assert.equal(canAccessAdminRoute(session('admin.manage'),'/historical-reports'),false);
assert.equal(adminDestination(session('purchases.read'),'purchases'),'/admin/purchases?branch_id=branch-B&from=pos');
assert.equal(adminDestination(session(),'purchases'),null);
assert.equal(adminDestination(session('admin.manage'),'https://example.com'),null);
assert.equal(adminDestination({...session('purchases.read'),active_branch:{id:'foreign'}},'purchases'),null);
assert.equal(posReturnDestination(session('pos.operate')),'/pos/?branch_id=branch-B');
assert.equal(posReturnDestination(session()),null);
assert.equal(posReturnDestination({...session(),scope:{level:'organization',allowed_branch_ids:['branch-A','branch-B']}},{userId:'actor',branchId:'branch-A'}),'/pos/?branch_id=branch-A');
assert.equal(posReturnDestination(session(),{userId:'another-actor',branchId:'branch-B'}),null);
assert.equal(posReturnDestination(session(),{userId:'actor',branchId:'foreign'}),null);
console.log('Shared admin access policy: partial capabilities, routes, scope and fixed navigation passed');
const providerSource=ts.createSourceFile('adminSession.tsx',readFileSync('apps/admin-web/src/lib/adminSession.tsx','utf8'),ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
const comparator=providerSource.statements.find(node=>ts.isFunctionDeclaration(node)&&node.name?.text==='sameAdministrativeAuthority');
const comparatorCode=ts.transpileModule(ts.createPrinter().printNode(ts.EmitHint.Unspecified,comparator,providerSource),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText;
const {sameAdministrativeAuthority}=await import(`data:text/javascript;base64,${Buffer.from(comparatorCode).toString('base64')}`);
assert.equal(sameAdministrativeAuthority(session('purchases.read'),session('purchases.read')),true);
assert.equal(sameAdministrativeAuthority(session('purchases.read'),session()),false);
assert.equal(sameAdministrativeAuthority(session('purchases.read'),{...session('purchases.read'),user:{id:'other'}}),false);
assert.equal(sameAdministrativeAuthority(session('purchases.read'),{...session('purchases.read'),active_branch:{id:'other'}}),false);
assert.equal(sameAdministrativeAuthority({...session('purchases.read'),organization_id:'org-a'},{...session('purchases.read'),organization_id:'org-b'}),false,'Organization changes must invalidate cached administrative authority');
assert.equal(sameAdministrativeAuthority({...session(),inventory_query_capabilities:{organization_read:true,branches:[{id:'a'}]}},{...session(),inventory_query_capabilities:{organization_read:false,branches:[]}}),false,'Revoked inventory query scope must invalidate cached administrative authority');

assert.equal(sameAdministrativeAuthority(
  {...session('purchases.read'),financial_access:{schema_version:2,authorization_version:1,branches:[{branch_id:'a',policy_version:1,state:'active',capabilities:{},datasets:['expenses']}]}},
  {...session('purchases.read'),financial_access:{schema_version:2,authorization_version:1,branches:[{branch_id:'a',policy_version:2,state:'suspended',capabilities:{},datasets:[]}]}}
),false,'Financial policy changes must discard mounted administrative data');

const corporateNoBranch = {
  ...session('dashboard.read', 'catalog.manage', 'admin.manage', 'pos.operate'),
  active_branch: null,
  scope: { level: 'organization', allowed_branch_ids: ['branch-A', 'branch-B'] },
};
assert.equal(canAccessAdminRoute(corporateNoBranch, '/'), true, 'Corporate admin without active_branch can access dashboard');
assert.equal(canAccessAdminRoute(corporateNoBranch, '/catalog'), true, 'Corporate admin without active_branch can access catalog');
assert.equal(canAccessAdminRoute(corporateNoBranch, '/users'), true, 'Corporate admin without active_branch can access users');
assert.equal(canAccessAdminRoute({ ...session('dashboard.read'), active_branch: null }, '/'), false, 'Branch-scoped session without active_branch stays denied');
assert.equal(adminDestination(corporateNoBranch, 'purchases'), null, 'POS-to-admin deep link still requires an active branch');
assert.equal(posReturnDestination(corporateNoBranch), '/pos/', 'Corporate admin with pos.operate and no active_branch can open POS to pick a branch');
assert.equal(sameAdministrativeAuthority(corporateNoBranch, { ...corporateNoBranch }), true, 'sameAdministrativeAuthority handles null active_branch');
assert.equal(sameAdministrativeAuthority(corporateNoBranch, { ...corporateNoBranch, active_branch: { id: 'branch-A' } }), false, 'Selecting active_branch changes administrative authority');

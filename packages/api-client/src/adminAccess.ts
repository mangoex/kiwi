/** Server-projected capabilities; absent projection fails closed, including old offline bundles. */
export interface AdministrativeSession {
  organization_id?: string;
  user?: {id:string};
  admin_capabilities?: Record<string, boolean>;
  active_branch: { id: string } | null;
  scope: { allowed_branch_ids: string[]; level: string };
  inventory_query_capabilities?: { organization_read: boolean; branches: { id: string }[] };
}
export const hasAdminCapability = (session: AdministrativeSession | null, code: string): boolean =>
  session?.admin_capabilities?.[code] === true;
const routeRules: Record<string, string[][]> = {
  '/': [['dashboard.read']],
  '/products': [['catalog.manage'], ['recipes.manage'], ['branch.admin.access']],
  '/availability': [['branch.admin.access']],
  '/variations': [['catalog.manage'], ['branch.admin.access', 'catalog.branch.manage']],
  '/modifiers': [['catalog.manage']],
  '/ingredient-extras': [['catalog.manage'], ['branch.admin.access', 'catalog.branch.manage']],
  '/recipes': [['recipes.manage']], '/recipes/bulk': [['recipes.manage']],
  '/categories': [['catalog.manage']], '/category-options': [['catalog.manage']],
  '/category-priorities': [['catalog.manage']], '/warehouses': [['catalog.manage']],
  '/delivery-services': [['catalog.manage']],
  '/print-areas': [['catalog.manage'], ['admin.manage'], ['branch.admin.access']],
  '/inventory/items': [['inventory.read']], '/inventory/units': [['inventory.read']],
  '/inventory/stock': [['inventory.read']],
  '/inventory/thresholds': [['catalog.manage']], '/production': [['production.manage']],
  '/inventory/waste': [['inventory.read']], '/inventory/transfers': [['inventory.read']],
  '/inventory/counts': [['inventory.count.capture'], ['inventory.count.review']],
  '/purchases': [['purchases.read'], ['purchases.corporate.read']], '/suppliers': [['purchases.read']],
  '/expenses': [['expenses.read']], '/expense-concepts': [['expense.concept.read']],
  '/purchase-presentations': [['purchases.read']],
  '/branches': [['admin.manage']], '/drivers': [['admin.manage']], '/integrations': [['admin.manage'], ['invoicing.read'], ['invoicing.config.manage']],
  '/cash-concepts': [['cash.concept.manage']], '/reports': [['admin.manage']],
  '/historical-reports': [['dashboard.read'], ['reports.ingredient_sales.read'], ['reports.expenses.read']],
  '/analytics': [['dashboard.read']], '/users': [['admin.manage']], '/roles': [['admin.manage']],
  '/customers': [['orders.read']], '/imports': [['admin.manage']],
};
const hubRoutes: Record<string, string[]> = {
  '/catalog': ['/products','/availability','/recipes','/categories','/variations','/modifiers','/ingredient-extras','/category-priorities','/delivery-services','/print-areas'],
  '/inventory': ['/inventory/stock','/inventory/items','/production','/inventory/waste','/inventory/transfers','/inventory/counts','/inventory/units','/warehouses','/inventory/thresholds'],
  '/purchasing': ['/purchases','/suppliers','/purchase-presentations','/expenses','/expense-concepts'],
  '/branches-hub': ['/branches','/drivers','/integrations','/cash-concepts','/print-areas'],
  '/reports-hub': ['/reports','/historical-reports','/analytics'], '/admin-access-hub': ['/users','/roles','/customers','/imports'],
};
export function canAccessAdminRoute(session: AdministrativeSession | null, path: string): boolean {
  if (!session) return false;
  const hasValidBranch = Boolean(
    session.active_branch && session.scope.allowed_branch_ids.includes(session.active_branch.id),
  );
  const corporateWithoutActiveBranch = !session.active_branch
    && session.scope.level === 'organization'
    && session.scope.allowed_branch_ids.length > 0;
  if (!hasValidBranch && !corporateWithoutActiveBranch) return false;
  if (path === '/inventory/stock' && session.inventory_query_capabilities?.branches.length) return true;
  if (path === '/modifiers' && session.scope.level !== 'organization') return false;
  if (hubRoutes[path]) return hubRoutes[path].some(route => canAccessAdminRoute(session, route));
  return (routeRules[path] || []).some(codes => codes.every(code => hasAdminCapability(session, code)));
}
export const adminModules: Record<string, string> = {
  products:'/availability', variations:'/variations', modifiers:'/modifiers', 'ingredient-extras':'/ingredient-extras',
  inventory:'/inventory', suppliers:'/suppliers', purchases:'/purchases', production:'/production',
  expenses:'/expenses', 'expense-concepts':'/expense-concepts',
  waste:'/inventory/waste', transfers:'/inventory/transfers', counts:'/inventory/counts',
};
export function canOpenPosAdministration(session: AdministrativeSession | null): boolean {
  return Object.values(adminModules).some(path => canAccessAdminRoute(session, path))
    || ['branch.staff.read','reports.sales.read','reports.ingredient_sales.read','reports.expenses.read']
      .some(code => hasAdminCapability(session, code));
}
export function adminDestination(session: AdministrativeSession | null, module: string): string | null {
  const path = adminModules[module];
  return path && session?.active_branch?.id && canAccessAdminRoute(session, path)
    ? `/admin${path}?branch_id=${encodeURIComponent(session.active_branch.id)}&from=pos` : null;
}
export const POS_ADMIN_RETURN_CONTEXT = 'pos_admin_return_context_v1';
export interface PosAdminReturnContext {userId:string;branchId:string}
export function posReturnDestination(session: AdministrativeSession | null, entry?:PosAdminReturnContext | null): string | null {
  if (!session) return null;
  // This is a requested navigation context. POS revalidates the branch and pos.operate itself.
  const original = entry?.userId === session.user?.id && session.scope.allowed_branch_ids.includes(entry!.branchId)
    ? entry!.branchId : null;
  const branch = original || (hasAdminCapability(session,'pos.operate') ? session.active_branch?.id : null);
  if (branch && session.scope.allowed_branch_ids.includes(branch)) {
    return `/pos/?branch_id=${encodeURIComponent(branch)}`;
  }
  if (!session.active_branch && hasAdminCapability(session, 'pos.operate')
    && session.scope.level === 'organization' && session.scope.allowed_branch_ids.length > 0) {
    return '/pos/';
  }
  return null;
}

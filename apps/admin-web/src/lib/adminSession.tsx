import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { useLocation, Navigate } from 'react-router-dom';
import { ApiError, fetchApi, setApiReadAuthority, hasAdminCapability, canAccessAdminRoute, type AdministrativeSession } from '@restaurantos/api-client';
import { beginBranchWorkspaceRequest, ensureBranchWorkspace, clearBranchWorkspace, installBranchWorkspace, isCurrentBranchWorkspaceRequest, type BranchWorkspaceProfile } from '@restaurantos/api-client';
import { confirmWorkspaceNavigation, quarantineWorkspaceSnapshots } from '@restaurantos/ui';
import { useResetSessionQueries } from '../components/AdminQueryProvider';
import { publishAdminSession, setCanonicalBranchId } from './branchContext';
import { initialInventoryScope, inventoryScopeAllowed, type InventoryCapabilities, type InventoryQueryScope } from '../features/inventory/inventoryQueryState';

export interface AdminSession extends AdministrativeSession, Omit<BranchWorkspaceProfile,'scope'|'active_branch'|'user'> {
  organization_id?: string;
  user: { id: string; email: string; display_name: string; status: string };
  roles: { id: string; name: string; scope: string; branch_id: string | null }[];
  permissions: string[];
  scope: { level: 'branch' | 'organization'; allowed_branch_ids: string[]; assigned_branch_id: string | null; authorization_version?:number; can_select_branch?: boolean; branch_selection_block_reason?: string | null };
  active_branch: { id: string; name: string; code: string; timezone: string } | null;
  admin_capabilities: Record<string, boolean>;
  allowed_branches: {id:string;name:string;code:string;status:string;timezone:string}[];
  inventory_query_capabilities?: InventoryCapabilities;
}
export type ConfigurationScope =
  | {kind:'organization'; branch_id:null}
  | {kind:'branch'; branch_id:string};

interface AdminSessionContext {
  session: AdminSession;
  assertCurrentAuthority: () => void;
  configurationScope: ConfigurationScope;
  selectConfigurationScope: (scope: ConfigurationScope) => void;
  dashboardBranchId: string | null;
  selectDashboardBranch: (branchId: string | null) => void;
  selectActiveBranch: (branchId: string) => Promise<boolean>;
  inventoryQueryScope: InventoryQueryScope | null;
  selectInventoryQueryScope: (scope: InventoryQueryScope) => void;
}

const Context = createContext<AdminSessionContext | null>(null);
export function useAdminSession() {
  const value = useContext(Context);
  if (!value) throw new Error('Admin requires a validated canonical session');
  return value;
}
export function useAdminPermission(code: string) {
  return hasAdminCapability(useAdminSession().session, code);
}
const token = () => localStorage.getItem('auth_token') || sessionStorage.getItem('auth_token');
export function sameAdministrativeAuthority(previous:AdminSession, next:AdminSession): boolean {
  return previous.user.id === next.user.id
    && previous.organization_id === next.organization_id
    && previous.active_branch?.id === next.active_branch?.id
    && previous.branch_workspace_context_id === next.branch_workspace_context_id
    && JSON.stringify(previous.inventory_query_capabilities) === JSON.stringify(next.inventory_query_capabilities)
    && JSON.stringify(previous.financial_access) === JSON.stringify(next.financial_access)
    && JSON.stringify(previous.scope) === JSON.stringify(next.scope)
    && JSON.stringify(Object.entries(previous.admin_capabilities).sort())
      === JSON.stringify(Object.entries(next.admin_capabilities).sort());
}

export function AdminSessionProvider({children}:{children:ReactNode}) {
  const location = useLocation();
  const resetQueries = useResetSessionQueries();
  const [state, setState] = useState<{session?:AdminSession; error?:string; routeKey?:string; validating?:boolean}>({});
  const [configurationScope, setConfigurationScope] = useState<ConfigurationScope>({
    kind: 'organization', branch_id: null,
  });
  const [dashboardBranchId, setDashboardBranchId] = useState<string | null>(null);
  const [inventoryQueryScope, setInventoryQueryScope] = useState<InventoryQueryScope | null>(null);
  const route = useRef(location.key); route.current = location.key;
  const request = useRef<AbortController | null>(null);
  const confirmed = useRef<AdminSession | null>(null);
  const confirmedCredential = useRef<string | null>(null);
  const confirmedRoute = useRef('');
  const revision = useRef(0);
  const load = useCallback(async (keepWorkspace=false) => {
    request.current?.abort();
    const controller = new AbortController(); request.current = controller;
    const credential = token();
    const workspaceRequest = beginBranchWorkspaceRequest(credential || '');
    const routeKey = route.current;
    const requested = new URLSearchParams(window.location.search).get('branch_id')?.trim() || undefined;
    const previous = confirmed.current;
    const preserve = keepWorkspace && previous && credential === confirmedCredential.current
      && routeKey === confirmedRoute.current
      && (!requested || requested === previous.active_branch?.id);
    const discardContext = () => {
      publishAdminSession(null); setApiReadAuthority(null); quarantineWorkspaceSnapshots(); resetQueries(); revision.current++;
    };
    if (preserve) setState(current=>({...current,validating:true}));
    else {discardContext();setState({});}
    try {
      if (!navigator.onLine) throw new Error('La administración requiere conexión. Puedes volver al POS para continuar la operación local.');
      if (!credential) throw new ApiError(401, 'actor_required', 'Inicia sesión para continuar.');
      let session = await fetchApi<AdminSession>('/auth/session', {signal:controller.signal});
      if (controller.signal.aborted || credential !== token() || routeKey !== route.current) return;
      const validActiveBranch = Boolean(
        session.active_branch
        && typeof session.active_branch.timezone === 'string'
        && session.active_branch.timezone.trim()
        && session.scope.allowed_branch_ids.includes(session.active_branch.id)
        && (!requested || session.active_branch.id === requested),
      );
      const validCorporateWithoutBranch = !session.active_branch
        && session.scope.level === 'organization'
        && session.scope.allowed_branch_ids.length > 0
        && !requested;
      if (!session.admin_capabilities || !Array.isArray(session.allowed_branches)
        || (!validActiveBranch && !validCorporateWithoutBranch)) {
        throw new Error('El servidor no confirmó la sucursal y las capacidades de esta sesión.');
      }
      const documentWorkspace = ['/purchases', '/expenses'].includes(location.pathname.replace(/\/+$/, '').toLowerCase())
        && ['purchases.manage', 'expenses.manage', 'expenses.cancel'].some(code => session.admin_capabilities[code]);
      if (session.active_branch && (documentWorkspace || ['pos.operate', 'invoicing.read', 'invoicing.issue', 'invoicing.cancel', 'invoicing.receipt.create']
        .some(code => session.admin_capabilities[code]))) session = await ensureBranchWorkspace(session,workspaceRequest,token,
        body => fetchApi<AdminSession>('/auth/branch-context-reissues', {
          method:'POST',signal:controller.signal,headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify(body),
        }));
      else clearBranchWorkspace();
      if (controller.signal.aborted || credential !== token() || routeKey !== route.current) return;
      if (preserve && !sameAdministrativeAuthority(previous,session)) discardContext();
      confirmed.current = session;
      confirmedCredential.current = credential; confirmedRoute.current = routeKey;
      setCanonicalBranchId(session.active_branch?.id || ''); publishAdminSession(session); setApiReadAuthority(session);
      setInventoryQueryScope(current => previous?.user.id === session.user.id
        && previous.organization_id === session.organization_id && current
        && inventoryScopeAllowed(session.inventory_query_capabilities, current)
        ? current : initialInventoryScope(session.inventory_query_capabilities));
      if (session.scope.level !== 'organization' && session.active_branch) {
        setConfigurationScope({kind:'branch',branch_id:session.active_branch.id});
        setDashboardBranchId(session.active_branch.id);
      } else if (!previous || previous.user.id !== session.user.id || previous.organization_id !== session.organization_id) {
        setConfigurationScope({kind:'organization',branch_id:null});
        setDashboardBranchId(null);
      } else {
        setConfigurationScope((current) => current.kind === 'branch'
          && !session.scope.allowed_branch_ids.includes(current.branch_id)
          ? {kind:'organization',branch_id:null}
          : current);
        setDashboardBranchId((current) => current
          && !session.scope.allowed_branch_ids.includes(current)
          ? null
          : current);
      }
      setState({session,routeKey});
    } catch (error) {
      if (controller.signal.aborted || credential !== token()) return;
      if (preserve) discardContext();
      confirmed.current = null;
      confirmedCredential.current = null;
      setState({error:error instanceof Error ? error.message : 'No se pudo validar la sesión.'});
    }
  }, [resetQueries, location.pathname]);
  useEffect(() => {
    void load();
    return () => { request.current?.abort(); clearBranchWorkspace(); publishAdminSession(null); setApiReadAuthority(null); };
  }, [load, location.key]);
  useEffect(() => {
    const revalidate = () => { void load(true); };
    const storage = (event:StorageEvent) => { if (event.key === 'auth_token') revalidate(); };
    window.addEventListener('focus', revalidate); window.addEventListener('online', revalidate);
    window.addEventListener('storage', storage);
    return () => { window.removeEventListener('focus', revalidate); window.removeEventListener('online', revalidate); window.removeEventListener('storage', storage); };
  }, [load]);
  if (!token()) return <Navigate to="/login" replace />;
  if (!state.session || state.routeKey !== location.key) return <main style={{padding:32}}><h1>Administración</h1>
    <p role={state.error ? 'alert' : 'status'}>{state.error || 'Validando sesión y sucursal…'}</p>
    {state.error && <><button onClick={() => { void load(); }}>Reintentar</button> <a href="/pos/">Volver al POS</a></>}
  </main>;
  const session = state.session;
  const assertCurrentAuthority = () => {
    if (!confirmedCredential.current || token() !== confirmedCredential.current
      || !confirmed.current || !sameAdministrativeAuthority(session, confirmed.current)) {
      throw new Error('La sesión cambió. Recupera la operación desde la cuenta original.');
    }
  };
  const selectConfigurationScope = (scope:ConfigurationScope) => {
    if (scope.kind === 'organization') {
      setConfigurationScope({kind:'organization',branch_id:null});
      return;
    }
    if (session.scope.level !== 'organization' || !session.scope.allowed_branch_ids.includes(scope.branch_id)) {
      throw new ApiError(403, 'permission_denied', 'La sucursal no está autorizada para configurar.');
    }
    setConfigurationScope(scope);
  };
  const selectDashboardBranch = (branchId:string | null) => {
    if (branchId === null) {
      if (session.scope.level !== 'organization') {
        throw new ApiError(403, 'permission_denied', 'Tu cuenta sólo puede consultar su sucursal asignada.');
      }
      setDashboardBranchId(null);
      return;
    }
    if (session.scope.level !== 'organization' || !session.scope.allowed_branch_ids.includes(branchId)) {
      throw new ApiError(403, 'permission_denied', 'La sucursal no está autorizada para el panel.');
    }
    setDashboardBranchId(branchId);
  };
  const selectActiveBranch = async (branchId: string): Promise<boolean> => {
    if (branchId === session.active_branch?.id) return true;
    if (!confirmWorkspaceNavigation()) return false;
    assertCurrentAuthority();
    const credential = token();
    if (!credential || credential !== confirmedCredential.current) {
      throw new ApiError(403, 'session_changed', 'La sesión cambió. Vuelve a validar antes de cambiar de sucursal.');
    }
    const canV2Select = session.scope.can_select_branch === true;
    const canAdminSelect = session.admin_capabilities?.['admin.branch.select'] === true;
    if ((!canV2Select && !canAdminSelect) || !session.permissions.includes('pos.branch.select')) {
      throw new ApiError(403, 'permission_denied', 'Tu sesión no tiene habilitado el cambio de sucursal.');
    }
    if (!session.scope.allowed_branch_ids.includes(branchId)) {
      throw new ApiError(403, 'permission_denied', 'La sucursal no está autorizada.');
    }
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    const ticket = beginBranchWorkspaceRequest(credential);
    setState(current => ({ ...current, validating: true }));
    try {
      const endpoint = canV2Select ? '/auth/branch-selections' : '/auth/admin-branch-selection';
      const nextSession = await fetchApi<AdminSession>(endpoint, {
        method: 'POST',
        signal: controller.signal,
        headers: { 'Idempotency-Key': crypto.randomUUID() },
        body: JSON.stringify({
          target_branch_id: branchId,
          expected_authorization_version: session.scope.authorization_version ?? 1,
        }),
      });
      if (controller.signal.aborted || !isCurrentBranchWorkspaceRequest(ticket, token())
        || nextSession.user.id !== session.user.id
        || nextSession.organization_id !== session.organization_id
        || nextSession.active_branch?.id !== branchId) {
        return false;
      }
      if (nextSession.branch_workspace_context) {
        installBranchWorkspace(nextSession, ticket, token());
      } else {
        clearBranchWorkspace();
      }
      publishAdminSession(null);
      setApiReadAuthority(null);
      quarantineWorkspaceSnapshots();
      resetQueries();
      revision.current++;
      confirmed.current = nextSession;
      confirmedCredential.current = credential;
      confirmedRoute.current = route.current;
      setCanonicalBranchId(nextSession.active_branch?.id || '');
      publishAdminSession(nextSession);
      setApiReadAuthority(nextSession);
      setInventoryQueryScope(initialInventoryScope(nextSession.inventory_query_capabilities));
      if (nextSession.scope.level !== 'organization' && nextSession.active_branch) {
        setConfigurationScope({ kind: 'branch', branch_id: nextSession.active_branch.id });
        setDashboardBranchId(nextSession.active_branch.id);
      }
      setState({ session: nextSession, routeKey: route.current });
      return true;
    } catch (error) {
      if (controller.signal.aborted || credential !== token()) return false;
      setState({ session, routeKey: route.current });
      const blockers: Record<string, string> = {
        branch_switch_open_shift: 'No puedes cambiar de sucursal mientras tu turno de caja está abierto.',
        branch_switch_uncertain_command: 'Resuelve las operaciones pendientes antes de cambiar de sucursal.',
        branch_switch_offline_grant: 'La autorización offline de esta sucursal sigue vigente.',
        branch_switch_pending_reconciliation: 'Sincroniza las operaciones locales pendientes antes de cambiar de sucursal.',
      };
      if (error instanceof ApiError && blockers[error.code]) {
        throw new ApiError(error.status, error.code, blockers[error.code]);
      }
      throw error;
    }
  };
  const selectInventoryQueryScope = (scope:InventoryQueryScope) => {
    assertCurrentAuthority();
    if (!inventoryScopeAllowed(session.inventory_query_capabilities, scope)) {
      throw new ApiError(403, 'permission_denied', 'La consulta de inventario no está autorizada.');
    }
    setInventoryQueryScope(scope);
  };
  return <Context.Provider value={{session,assertCurrentAuthority,configurationScope,selectConfigurationScope,dashboardBranchId,selectDashboardBranch,selectActiveBranch,inventoryQueryScope,selectInventoryQueryScope}}>
    {state.validating && <p role="status">Validando sesión y sucursal…</p>}
    <div key={`${session.user.id}:${session.active_branch?.id || 'corporate'}:${revision.current}`} inert={Boolean(state.validating)} aria-busy={Boolean(state.validating)}>{children}</div>
  </Context.Provider>;
}

export function AdminRouteGuard({children}:{children:ReactNode}) {
  const {session} = useAdminSession();
  const {pathname} = useLocation();
  if (!canAccessAdminRoute(session, pathname)) return <section role="alert" style={{padding:32}}>
    <h1>Acceso no autorizado</h1><p>Tu cuenta no tiene permiso para consultar esta función.</p>
  </section>;
  return <>{children}</>;
}

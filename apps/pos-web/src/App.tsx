import React, { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { fetchApi, hasAdminCapability, financialAccessForBranch } from '@restaurantos/api-client';
import PosLayout from './components/PosLayout';
import OperationalIntentRecovery from './components/OperationalIntentRecovery';
import PointOfSale from './features/pos/PointOfSale';
import PhysicalCountCapturePage from './features/inventory/PhysicalCountCapturePage';
import Customers from './features/customers/Customers';
import History from './features/history/History';
import { UberOrdersView, DidiOrdersView, RappiOrdersView, WhatsAppOrdersView } from './features/uber_orders/UberOrdersView';
import InvoicingView from './features/invoicing/InvoicingView';
import Settings from './features/settings/Settings';
import AdminHub from './features/admin/AdminHub';
import AttendanceReport from './features/attendance/AttendanceReport';
import CashMovements from './features/cash/CashMovements';
import Receiving from './features/purchases/Receiving';
import SalesMonitor from './features/reports/SalesMonitor';
import PCO007Reports from './features/reports/PCO007Reports';
import { AdministrationAccess, AdminModuleRedirect } from './features/admin/AdminNavigation';
import { PosSessionProvider, usePosSession, type PosModuleAvailability } from './session';

const adminLoginUrl = () => {
  const isDev = window.location.hostname === 'localhost'
    || window.location.hostname === '127.0.0.1'
    || (window.location.port !== '' && window.location.port !== '80' && window.location.port !== '443');
  return isDev ? 'http://localhost:3002/admin/login' : '/admin/login';
};

const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  const [state, setState] = useState<'checking' | 'ready' | 'error'>('checking');

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const handoffCode = fragment.get('handoff');
    const cleanSearch = new URLSearchParams(window.location.search);
    const hadLegacyCredentials = cleanSearch.has('token') || cleanSearch.has('user');
    cleanSearch.delete('token');
    cleanSearch.delete('user');
    const remainingSearch = cleanSearch.toString();
    const cleanUrl = `${window.location.pathname}${remainingSearch ? `?${remainingSearch}` : ''}`;

    if (handoffCode || hadLegacyCredentials || window.location.hash) {
      window.history.replaceState(window.history.state, document.title, cleanUrl);
    }

    if (handoffCode) {
      localStorage.removeItem('auth_token');
      sessionStorage.removeItem('auth_token');
      void fetchApi<{ token: string }>('/auth/pos-handoffs/exchange', {
        method: 'POST',
        body: JSON.stringify({ handoff_code: handoffCode }),
      }).then(({ token }) => {
        localStorage.setItem('auth_token', token);
        setState('ready');
      }).catch(() => {
        setState('error');
      });
      return;
    }

    const token = localStorage.getItem('auth_token') || sessionStorage.getItem('auth_token');
    if (token) {
      setState('ready');
      return;
    }
    window.location.href = adminLoginUrl();
  }, []);

  if (state === 'checking') return null;
  if (state === 'error') {
    return (
      <main style={{ display: 'grid', placeItems: 'center', minHeight: '100vh', padding: 24 }}>
        <div style={{ textAlign: 'center' }}>
          <p>No fue posible transferir la sesión al POS.</p>
          <button type="button" onClick={() => { window.location.href = adminLoginUrl(); }}>
            Volver a iniciar sesión
          </button>
        </div>
      </main>
    );
  }
  return <>{children}</>;
};

const SessionGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { state, selectBranch } = usePosSession();
  const [targetBranch, setTargetBranch] = useState('');
  const [selectionError, setSelectionError] = useState('');
  const actorId = state.status === 'ok' ? state.session.user.id : null;
  useEffect(() => {setTargetBranch('');setSelectionError('');},[actorId]);

  if (state.status === 'loading') {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh' }}>
        <p style={{ color: '#64748b' }}>Cargando sesión…</p>
      </div>
    );
  }

  if (state.status === 'error') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', height: '100vh', gap: '1rem' }}>
        <p style={{ color: '#dc2626', fontSize: 18 }}>{state.message}</p>
        <OperationalIntentRecovery sessionIdentity={null} />
        <button
          onClick={() => window.location.reload()}
          style={{
            padding: '0.5rem 1.5rem',
            borderRadius: '0.5rem',
            border: '1px solid #16a34a',
            background: '#16a34a',
            color: '#fff',
            cursor: 'pointer',
          }}
        >
          Reintentar
        </button>
      </div>
    );
  }

  if (state.status === 'ok') {
    if (!state.session.permissions.includes('pos.operate')) {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', height: '100vh', gap: '1rem' }}>
          <p style={{ color: '#dc2626', fontSize: 18 }}>Tu cuenta no tiene acceso al POS.</p>
          <OperationalIntentRecovery sessionIdentity={state.session} />
        </div>
      );
    }
    if (!state.session.active_branch) {
      return <main style={{maxWidth:520,margin:'64px auto',padding:24}}>
        <h1>Selecciona tu sucursal de trabajo</h1>
        <OperationalIntentRecovery sessionIdentity={state.session} />
        <p>Confirma dónde operarás antes de abrir caja o capturar pedidos.</p>
        <label style={{display:'grid',gap:8,marginTop:24}}>Sucursal de trabajo<select style={{width:'100%',minHeight:44,fontSize:16,padding:'8px 12px'}} aria-label="Sucursal de trabajo" value={targetBranch}
          onChange={event => {setTargetBranch(event.target.value);setSelectionError('');}}>
          <option value="">Selecciona una sucursal</option>
          {state.session.allowed_branches.filter(branch => branch.status === 'active').map(branch =>
            <option key={branch.id} value={branch.id}>{branch.name}</option>)}
        </select></label>
        <button style={{marginTop:16,minHeight:44,padding:'8px 20px',fontSize:16}} disabled={Boolean(state.validating) || !targetBranch || !state.session.scope.can_select_branch} onClick={() => {
          void selectBranch(targetBranch).catch(error => setSelectionError(error instanceof Error
            ? error.message : 'No se pudo confirmar la sucursal.'));
        }}>Confirmar sucursal</button>
        {!state.session.scope.can_select_branch && (
          <p role="alert" style={{color:'#b91c1c',marginTop:12}}>
            Tu cuenta no tiene habilitada la selección de sucursal en POS ({state.session.scope.branch_selection_block_reason || 'permission_denied'}).
          </p>
        )}
        {state.notice && <p role="alert" style={{color:'#b91c1c',marginTop:12}}>{state.notice}</p>}
        {selectionError && <p role="alert" style={{color:'#b91c1c',marginTop:12}}>{selectionError}</p>}
      </main>;
    }
    return <React.Fragment key={`${state.session.user.id}:${state.session.active_branch.id}:${state.session.scope.authorization_version}:${state.session.branch_workspace_context_id || 'legacy'}`}>
      {state.notice && <p role="alert">{state.notice}</p>}
      <OperationalIntentRecovery sessionIdentity={state.session} />
      <div style={{display:'contents'}} inert={Boolean(state.validating)} aria-busy={Boolean(state.validating)}>{children}</div>
    </React.Fragment>;
  }

  return <>{children}</>;
};

const PermissionRoute: React.FC<{
  permission: string;
  children: React.ReactNode;
}> = ({ permission, children }) => {
  const { hasPermission } = usePosSession();
  if (!hasPermission(permission)) {
    return <Navigate to="/pos" replace />;
  }
  return <>{children}</>;
};

const AdministrativeReportRoute = ({permissions,children}:{permissions:string[];children:React.ReactNode}) => {
  const {session} = usePosSession();
  return permissions.some(code => hasAdminCapability(session,code)) ? <>{children}</> : <Navigate to="/pos" replace />;
};

const SalesReportRoute = () => {
  const {session}=usePosSession();
  const access=session?.active_branch ? financialAccessForBranch(session,session.active_branch.id) : null;
  const allowed=access && access.state!=='legacy'
    ? access.state==='active' && access.capabilities['reports.operational.read']
    : hasAdminCapability(session,'reports.sales.read');
  return allowed ? <SalesMonitor/> : <Navigate to="/pos" replace/>;
};

const AnyPermissionRoute: React.FC<{
  permissions: string[];
  children: React.ReactNode;
}> = ({ permissions, children }) => {
  const { hasPermission } = usePosSession();
  if (!permissions.some(hasPermission)) return <Navigate to="/pos" replace />;
  return <>{children}</>;
};

const PosModuleRoute: React.FC<{
  module: keyof PosModuleAvailability;
  children: React.ReactNode;
}> = ({ module, children }) => {
  const { session } = usePosSession();
  if (!session?.pos_modules[module]) return <Navigate to="/pos" replace />;
  return <>{children}</>;
};

const App = () => {
  return (
    <BrowserRouter basename="/pos">
      <ProtectedRoute>
        <PosSessionProvider>
          <SessionGate>
            <Routes>
              <Route path="/" element={<PosLayout />}>
                <Route index element={<PointOfSale />} />
                <Route path="pos" element={<PointOfSale />} />
                <Route path="pos/orders/:editOrderId/edit" element={<PointOfSale />} />
                <Route path="orders/:editOrderId/edit" element={<PointOfSale />} />
                <Route path="dashboard" element={<Navigate to="/" replace />} />
                <Route path="inventory" element={<Navigate to="/administration/inventory" replace />} />
                <Route path="inventory-counts" element={
                  <AnyPermissionRoute permissions={['inventory.count.capture', 'inventory.count']}>
                    <PhysicalCountCapturePage />
                  </AnyPermissionRoute>
                } />
                <Route path="customers" element={<Customers />} />
                <Route path="receiving" element={<PermissionRoute permission="purchases.receive"><Receiving/></PermissionRoute>} />
                <Route path="history" element={<History />} />
                <Route path="uber-orders" element={<PosModuleRoute module="uber_eats"><UberOrdersView /></PosModuleRoute>} />
                <Route path="didi-orders" element={<PosModuleRoute module="didi_food"><DidiOrdersView /></PosModuleRoute>} />
                <Route path="rappi-orders" element={<PosModuleRoute module="rappi"><RappiOrdersView /></PosModuleRoute>} />
                <Route path="whatsapp-orders" element={<PosModuleRoute module="whatsapp"><WhatsAppOrdersView /></PosModuleRoute>} />
                <Route path="invoicing" element={<PosModuleRoute module="invoicing"><InvoicingView /></PosModuleRoute>} />
                <Route path="cash-movements" element={
                  <AnyPermissionRoute permissions={[
                    'cash.movement.read', 'cash.movement.withdraw', 'cash.movement.deposit',
                  ]}>
                    <CashMovements />
                  </AnyPermissionRoute>
                } />
                <Route path="settings" element={<Settings />} />
                <Route path="sales-monitor" element={<SalesReportRoute/>} />
                <Route path="historical-reports" element={
                  <AdministrativeReportRoute permissions={['reports.ingredient_sales.read', 'reports.expenses.read']}>
                    <PCO007Reports />
                  </AdministrativeReportRoute>
                } />
                <Route path="administration" element={<AdministrationAccess><AdminHub /></AdministrationAccess>} />
                <Route path="administration/attendance" element={<AdministrativeReportRoute permissions={['branch.staff.read']}><AttendanceReport /></AdministrativeReportRoute>} />
                <Route path="administration/products" element={<AdminModuleRedirect module="products" />} />
                <Route path="administration/inventory" element={<AdminModuleRedirect module="inventory" />} />
                <Route path="administration/variations" element={<AdminModuleRedirect module="variations" />} />
                <Route path="administration/ingredient-extras" element={<AdminModuleRedirect module="ingredient-extras" />} />
                <Route path="administration/suppliers" element={<AdminModuleRedirect module="suppliers" />} />
                <Route path="administration/purchases" element={<AdminModuleRedirect module="purchases" />} />
                <Route path="administration/production" element={<AdminModuleRedirect module="production" />} />
                <Route path="administration/waste" element={<AdminModuleRedirect module="waste" />} />
                <Route path="administration/transfers" element={<AdminModuleRedirect module="transfers" />} />
                <Route path="administration/counts" element={<AdminModuleRedirect module="counts" />} />
              </Route>
            </Routes>
          </SessionGate>
        </PosSessionProvider>
      </ProtectedRoute>
    </BrowserRouter>
  );
};

export default App;

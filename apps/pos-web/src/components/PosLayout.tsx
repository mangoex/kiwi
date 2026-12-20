import React, { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { useNavigate, useLocation, Outlet } from 'react-router-dom';
import { fetchApi, canOpenPosAdministration, financialAccessForBranch } from '@restaurantos/api-client';
import { confirmWorkspaceNavigation } from '@restaurantos/ui';
import {
  ShoppingCart,
  Users,
  Clock,
  Settings,
  LogOut,
  ShieldCheck,
  Timer,
  Wallet,
  BarChart3,
  Share2,
  Bike,
  ShoppingBag,
  FileText,
  ClipboardCheck,
  Utensils,
  Bell,
  MessageCircle,
} from 'lucide-react';
import { usePosSession, clearPosSession } from '../session';
import AttendanceClockModal from '../features/attendance/AttendanceClockModal';
import {
  LiquidGlassExpandableSidebar,
  type GlassNavGroup,
  type GlassNavItem,
} from './ui/liquid-glass-expandable-sidebar';

interface PendingOrderCountResponse {
  count: number;
  scheduled_count?: number;
  scheduled_due_count?: number;
}

const PENDING_ORDER_REFRESH_MS = 15_000;

const POS_SIDEBAR_GLASS = {
  blur: 14,
  opacity: 0.16,
  saturation: 1.5,
  edge: 0.9,
  distortion: 22,
};

const POS_SIDEBAR_STYLE = {
  '--gn-card': '#ffffff',
  '--gn-ink': '#0f172a',
  '--gn-muted': '#64748b',
  '--gn-accent': '#10b981',
  '--gn-line': 'rgba(148, 163, 184, 0.24)',
  '--gn-selection': 'rgba(16, 185, 129, 0.14)',
  '--gn-edge-light': '#ffffff',
  '--gn-shadow': '#0f172a',
  '--gn-scrim': '74%',
} as CSSProperties;

const PosLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [isAttendanceOpen, setIsAttendanceOpen] = useState(false);
  const { session, hasPermission } = usePosSession();
  const branchId = session?.active_branch?.id || '';
  const posModules = session?.pos_modules || {
    uber_eats: false,
    didi_food: false,
    rappi: false,
    whatsapp: false,
    invoicing: false,
  };
  const canReadOrders = hasPermission('orders.read');
  const [pendingOrderCount, setPendingOrderCount] = useState(0);
  const [scheduledDueCount, setScheduledDueCount] = useState(0);
  const [uberOrderCount, setUberOrderCount] = useState(0);
  const [didiOrderCount, setDidiOrderCount] = useState(0);
  const [rappiOrderCount, setRappiOrderCount] = useState(0);
  const [whatsappOrderCount, setWhatsappOrderCount] = useState(0);
  const pendingOrderRequestSequence = useRef(0);

  const refreshPendingOrderCount = useCallback(async () => {
    const sequence = ++pendingOrderRequestSequence.current;
    if (!branchId || !canReadOrders) {
      setPendingOrderCount(0);
      setScheduledDueCount(0);
      setUberOrderCount(0);
      setDidiOrderCount(0);
      setRappiOrderCount(0);
      setWhatsappOrderCount(0);
      return;
    }
    try {
      const data = await fetchApi<PendingOrderCountResponse>(
        `/orders/pending-count?branch_id=${encodeURIComponent(branchId)}`,
        { headers: { 'Cache-Control': 'no-cache' } },
      );
      if (sequence === pendingOrderRequestSequence.current) {
        if (Number.isSafeInteger(data.count) && data.count >= 0) {
          setPendingOrderCount(data.count);
        }
        if (
          typeof data.scheduled_due_count === 'number'
          && Number.isSafeInteger(data.scheduled_due_count)
          && data.scheduled_due_count >= 0
        ) {
          setScheduledDueCount(data.scheduled_due_count);
        } else {
          setScheduledDueCount(0);
        }
      }
    } catch {
      // Preserve last known count on transient error
    }

    if (posModules.uber_eats) try {
      const uberOrders = await fetchApi<Array<{ status: string }>>(
        `/pos/uber-eats/orders?branch_id=${encodeURIComponent(branchId)}`,
        { headers: { 'Cache-Control': 'no-cache' } }
      );
      if (Array.isArray(uberOrders)) {
        const activeCount = uberOrders.filter((o) => ['PENDING', 'ACCEPTED', 'PREPARING', 'READY'].includes(o.status)).length;
        setUberOrderCount(activeCount);
      }
    } catch {
      // Ignore transient errors
    }

    if (posModules.didi_food) try {
      const didiOrders = await fetchApi<Array<{ status: string }>>(
        `/pos/didi-food/orders?branch_id=${encodeURIComponent(branchId)}`,
        { headers: { 'Cache-Control': 'no-cache' } }
      );
      if (Array.isArray(didiOrders)) {
        const activeCount = didiOrders.filter((o) => ['PENDING', 'ACCEPTED', 'PREPARING', 'READY'].includes(o.status)).length;
        setDidiOrderCount(activeCount);
      }
    } catch {
      // Ignore transient errors
    }

    if (posModules.rappi) try {
      const rappiOrders = await fetchApi<Array<{ status: string }>>(
        `/pos/rappi/orders?branch_id=${encodeURIComponent(branchId)}`,
        { headers: { 'Cache-Control': 'no-cache' } }
      );
      if (Array.isArray(rappiOrders)) {
        const activeCount = rappiOrders.filter((o) => ['PENDING', 'ACCEPTED', 'PREPARING', 'READY'].includes(o.status)).length;
        setRappiOrderCount(activeCount);
      }
    } catch {
      // Ignore transient errors
    }

    if (posModules.whatsapp) try {
      const whatsappOrders = await fetchApi<Array<{ status: string }>>(
        `/pos/whatsapp/orders?branch_id=${encodeURIComponent(branchId)}`,
        { headers: { 'Cache-Control': 'no-cache' } }
      );
      if (Array.isArray(whatsappOrders)) {
        const activeCount = whatsappOrders.filter((o) => ['PENDING', 'ACCEPTED', 'PREPARING', 'READY'].includes(o.status)).length;
        setWhatsappOrderCount(activeCount);
      }
    } catch {
      // Ignore transient errors
    }
  }, [
    branchId,
    canReadOrders,
    posModules.uber_eats,
    posModules.didi_food,
    posModules.rappi,
    posModules.whatsapp,
  ]);

  useEffect(() => {
    setPendingOrderCount(0);
    setUberOrderCount(0);
    setDidiOrderCount(0);
    setRappiOrderCount(0);
    setWhatsappOrderCount(0);
    void refreshPendingOrderCount();
    const interval = window.setInterval(() => void refreshPendingOrderCount(), PENDING_ORDER_REFRESH_MS);
    const refreshOnFocus = () => void refreshPendingOrderCount();
    const refreshOnOrderChange = () => void refreshPendingOrderCount();
    const refreshOnVisibility = () => {
      if (document.visibilityState === 'visible') void refreshPendingOrderCount();
    };
    window.addEventListener('focus', refreshOnFocus);
    window.addEventListener('pos:pending-orders-changed', refreshOnOrderChange);
    document.addEventListener('visibilitychange', refreshOnVisibility);
    return () => {
      pendingOrderRequestSequence.current += 1;
      window.clearInterval(interval);
      window.removeEventListener('focus', refreshOnFocus);
      window.removeEventListener('pos:pending-orders-changed', refreshOnOrderChange);
      document.removeEventListener('visibilitychange', refreshOnVisibility);
    };
  }, [refreshPendingOrderCount]);

  const financialAccess=session?.active_branch ? financialAccessForBranch(session,session.active_branch.id) : null;
  const navItems = [
    { path: '/pos', label: 'Punto de Venta', icon: <ShoppingCart size={20} /> },
    { path: '/customers', label: 'Clientes', icon: <Users size={20} /> },
    { path: '/history', label: 'Pedidos', icon: <Clock size={20} /> },
    ...(financialAccess?.state==='active' && hasPermission('purchases.receive')
      ? [{path:'/receiving',label:'Recibir compras',icon:<ShoppingBag size={20}/>}]:[]),
    ...(financialAccess?.state==='active' && financialAccess.capabilities['reports.operational.read']
      ? [{path:'/sales-monitor',label:'Reporte operativo',icon:<BarChart3 size={20}/>}]:[]),
    ...(posModules.uber_eats ? [{ path: '/uber-orders', label: 'Uber Eats', icon: <Share2 size={20} style={{ color: '#10b981' }} /> }] : []),
    ...(posModules.didi_food ? [{ path: '/didi-orders', label: 'DiDi Food', icon: <Bike size={20} style={{ color: '#f97316' }} /> }] : []),
    ...(posModules.rappi ? [{ path: '/rappi-orders', label: 'Rappi', icon: <ShoppingBag size={20} style={{ color: '#ec4899' }} /> }] : []),
    ...(posModules.whatsapp ? [{ path: '/whatsapp-orders', label: 'WhatsApp', icon: <MessageCircle size={20} style={{ color: '#16a34a' }} /> }] : []),
    ...(posModules.invoicing ? [{ path: '/invoicing', label: 'Facturación', icon: <FileText size={20} /> }] : []),
    { path: '__attendance__', label: 'Checador', icon: <Timer size={20} /> },
    ...(hasPermission('inventory.count.capture') || hasPermission('inventory.count')
      ? [{ path: '/inventory-counts', label: 'Conteo físico', icon: <ClipboardCheck size={20} /> }]
      : []),
    ...(hasPermission('cash.movement.read') || hasPermission('cash.movement.withdraw') || hasPermission('cash.movement.deposit') ? [{ path: '/cash-movements', label: 'Movimientos de caja', icon: <Wallet size={20} /> }] : []),
    ...(canOpenPosAdministration(session)
      ? [{ path: '/administration', label: 'Administración', icon: <ShieldCheck size={20} /> }]
      : []),
  ];

  const activeId = navItems.find((item) => (
    item.path === '/pos'
      ? (location.pathname === '/' || location.pathname === '/pos' || location.pathname.startsWith('/pos/'))
      : (location.pathname === item.path || location.pathname.startsWith(`${item.path}/`))
  ))?.path;

  const sidebarGroups: GlassNavGroup[] = useMemo(() => ([{
    label: 'Operación',
    items: navItems.map<GlassNavItem>((item) => {
      const isOrdersItem = item.path === '/history';
      const isUberItem = item.path === '/uber-orders';
      const isDidiItem = item.path === '/didi-orders';
      const isRappiItem = item.path === '/rappi-orders';
      const isWhatsappItem = item.path === '/whatsapp-orders';
      const badgeCount = isOrdersItem
        ? pendingOrderCount
        : isUberItem
        ? uberOrderCount
        : isDidiItem
        ? didiOrderCount
        : isRappiItem
        ? rappiOrderCount
        : isWhatsappItem
        ? whatsappOrderCount
        : 0;
      const dueAlarmCount = isOrdersItem ? scheduledDueCount : 0;
      const accessibleLabel = [
        item.label,
        badgeCount > 0 ? `${badgeCount} pedidos pendientes` : '',
        dueAlarmCount > 0 ? `${dueAlarmCount} pedidos programados próximos` : '',
      ].filter(Boolean).join(', ');
      const collapsedBadgeContent = (badgeCount > 0 || dueAlarmCount > 0) ? (
        <span
          className="pos-nav-pending-badge is-collapsed"
          style={{ background: dueAlarmCount > 0 ? '#d97706' : isUberItem ? '#059669' : undefined }}
        >
          {dueAlarmCount > 0 && badgeCount === 0 ? `⏰${dueAlarmCount}` : badgeCount + dueAlarmCount}
        </span>
      ) : undefined;
      const badgeContent = (badgeCount > 0 || dueAlarmCount > 0) ? (
        <>
          {badgeCount > 0 ? (
            <span
              className="pos-nav-pending-badge"
              style={{ background: isUberItem ? '#059669' : undefined }}
            >
              {badgeCount}
            </span>
          ) : null}
          {dueAlarmCount > 0 ? (
            <span
              className="pos-nav-pending-badge"
              title="Pedidos programados próximos (≤30 min)"
              style={{ background: '#d97706', color: '#ffffff', display: 'inline-flex', alignItems: 'center', gap: '3px', marginLeft: badgeCount > 0 ? '4px' : 'auto' }}
            >
              <Bell size={11} />
              {dueAlarmCount}
            </span>
          ) : null}
        </>
      ) : undefined;

      return {
        id: item.path,
        label: item.label,
        href: item.path === '__attendance__' ? undefined : `/pos${item.path}`,
        icon: item.icon,
        iconWrapClassName: 'pos-nav-icon-wrap',
        accessibleLabel,
        title: accessibleLabel,
        badgeContent,
        collapsedBadgeContent,
        onSelect: item.path === '__attendance__' ? () => setIsAttendanceOpen(true) : undefined,
      };
    }),
  }]), [
    navItems,
    pendingOrderCount,
    scheduledDueCount,
    uberOrderCount,
    didiOrderCount,
    rappiOrderCount,
    whatsappOrderCount,
  ]);

  const userDisplayName = session?.user?.display_name || '';
  const userInitials = userDisplayName
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('') || 'OP';

  const account = session?.user ? {
    name: userDisplayName,
    detail: `${session.roles?.[0]?.name || 'Operador'} · ${session.active_branch?.name || 'Sucursal'}`,
    initials: userInitials,
  } : undefined;

  return (
    <div className="pos-layout" style={{ display: 'flex', height: '100vh', width: '100vw', overflow: 'hidden', background: '#f8fafc' }}>
      <LiquidGlassExpandableSidebar
        groups={sidebarGroups}
        activeId={activeId}
        brand="Mimenu"
        brandDetail={session?.active_branch?.name || 'Punto de Venta'}
        brandIcon={<Utensils size={20} />}
        account={account}
        theme="light"
        accent="#10b981"
        glass={POS_SIDEBAR_GLASS}
        style={POS_SIDEBAR_STYLE}
        defaultExpanded={false}
        searchable={false}
        showGroupLabels={false}
        autoExpandOnHover
        collapseOnSelect
        overlay
        height="full"
        onNavigate={(item, event) => {
          event.preventDefault();
          if (item.id === '__attendance__') {
            setIsAttendanceOpen(true);
            return;
          }
          if (confirmWorkspaceNavigation()) navigate(item.id);
        }}
        footer={({ expanded, collapse }) => (
          <>
            <button
              type="button"
              className="gn-sidebar-footer-btn"
              data-active={location.pathname === '/settings' ? 'true' : 'false'}
              aria-label="Configuración"
              aria-current={location.pathname === '/settings' ? 'page' : undefined}
              title={!expanded ? 'Configuración' : undefined}
              onClick={() => {
                collapse();
                navigate('/settings');
              }}
            >
              <Settings size={20} aria-hidden="true" />
              {expanded && <span>Configuración</span>}
            </button>
            <button
              type="button"
              className="gn-sidebar-footer-btn"
              data-danger="true"
              aria-label="Cerrar sesión"
              title={!expanded ? 'Cerrar sesión' : undefined}
              onClick={() => {
                collapse();
                clearPosSession();
                window.location.href = '/admin/login';
              }}
            >
              <LogOut size={20} aria-hidden="true" />
              {expanded && <span>Cerrar sesión</span>}
            </button>
          </>
        )}
      />

      <span className="pos-sr-only" aria-live="polite">
        {pendingOrderCount > 0 ? `${pendingOrderCount} pedidos por aceptar` : ''}
        {scheduledDueCount > 0 ? ` ${scheduledDueCount} pedidos programados próximos a su hora` : ''}
        {uberOrderCount > 0 ? `${uberOrderCount} pedidos de Uber Eats activos` : ''}
      </span>

      <main className="pos-main" style={{ flex: 1, minWidth: 0, overflow: 'auto' }}>
        <Outlet />
      </main>
      <AttendanceClockModal isOpen={isAttendanceOpen} onClose={() => setIsAttendanceOpen(false)} />
    </div>
  );
};

export default PosLayout;

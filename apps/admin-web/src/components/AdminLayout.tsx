import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useLocation, Outlet } from 'react-router-dom';
import {
  LayoutDashboard, Users, Settings, BarChart2, Bell, Search, UserRound,
  LogOut, Package, Store, Carrot, ChevronLeft, ChevronRight, Camera,
  ShoppingCart, Receipt, Share2, Utensils, Sparkles
} from 'lucide-react';
import { Modal, Input, Button } from '@restaurantos/ui';
import { fetchApi, clearCashierLocalCapture } from '@restaurantos/api-client';
import { confirmWorkspaceNavigation } from '@restaurantos/ui';
import { getSessionUser } from '../lib/branchContext';
import { useAdminSession, useAdminPermission, AdminRouteGuard } from '../lib/adminSession';
import { canAccessAdminRoute, posReturnDestination, POS_ADMIN_RETURN_CONTEXT, type PosAdminReturnContext } from '@restaurantos/api-client';
import AdminAssistantPanel from '../features/admin-ai/AdminAssistantPanel';
import AdminProposalReview from '../features/admin-ai/AdminProposalReview';
import { CategorySubNav } from './CategorySubNav';

const compressImage = (dataUrl: string, maxWidth = 128, maxHeight = 128): Promise<string> => {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.src = dataUrl;
    img.onload = () => {
      const canvas = document.createElement('canvas');
      let width = img.width;
      let height = img.height;

      if (width > height) {
        if (width > maxWidth) {
          height = Math.round((height * maxWidth) / width);
          width = maxWidth;
        }
      } else {
        if (height > maxHeight) {
          width = Math.round((width * maxHeight) / height);
          height = maxHeight;
        }
      }

      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        resolve(dataUrl);
        return;
      }
      ctx.drawImage(img, 0, 0, width, height);
      resolve(canvas.toDataURL('image/jpeg', 0.7));
    };
    img.onerror = (err) => reject(err);
  });
};

interface MainCategoryItem {
  path: string;
  label: string;
  icon: React.ReactNode;
  highlight?: boolean;
  badge?: string;
  matchingPrefixes: string[];
}

const AdminLayout = () => {
  const branchScopeV2Enabled = import.meta.env.VITE_BRANCH_SCOPE_V2_ENABLED === 'true';
  const adminAiAssistantEnabled = import.meta.env.VITE_ADMIN_AI_ASSISTANT_ENABLED !== 'false';
  const navigate = useNavigate();
  const location = useLocation();
  const [isCollapsed, setIsCollapsed] = useState(() => {
    try { return localStorage.getItem('admin_sidebar_collapsed') === 'true'; } catch { return false; }
  });
  useEffect(() => {
    try { localStorage.setItem('admin_sidebar_collapsed', String(isCollapsed)); } catch { /* Navigation remains usable without storage. */ }
  }, [isCollapsed]);
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const [profileData, setProfileData] = useState({ display_name: '', email: '', password: '' });
  const [profileAvatar, setProfileAvatar] = useState('');
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const profileRequest = useRef<AbortController | null>(null);
  useEffect(() => () => { profileRequest.current?.abort(); }, []);
  const {
    session,
    configurationScope,
    selectConfigurationScope,
    dashboardBranchId,
    selectDashboardBranch,
    selectActiveBranch,
  } = useAdminSession();
  const branches = session.allowed_branches;
  let entry: PosAdminReturnContext | null = null;
  try { entry = JSON.parse(sessionStorage.getItem(POS_ADMIN_RETURN_CONTEXT) || 'null'); } catch { /* Ignore malformed navigation preferences. */ }
  const returnDestination = posReturnDestination(session, entry);
  const branchId = session.active_branch?.id || '';
  const [scopeError, setScopeError] = useState('');
  const [switchingActiveBranch, setSwitchingActiveBranch] = useState(false);
  const [isAssistantOpen, setIsAssistantOpen] = useState(false);
  useEffect(() => {
    const handleOpen = () => setIsAssistantOpen(true);
    window.addEventListener('open-admin-ai-assistant', handleOpen);
    return () => window.removeEventListener('open-admin-ai-assistant', handleOpen);
  }, []);
  const proposalId = new URLSearchParams(location.search).get('admin_ai_proposal');

  const currentUser = { ...getSessionUser(), ...session.user };
  const hasCatalogManage = useAdminPermission('catalog.manage');
  const hasCashConceptManage = useAdminPermission('cash.concept.manage');
  const currentUserAvatar = localStorage.getItem(`user_avatar_${currentUser.id}`) || `https://i.pravatar.cc/150?u=${currentUser.id}`;
  const allowConfigurationScopeSelection = branchScopeV2Enabled && session.scope.level === 'organization';
  const isDashboard = location.pathname === '/';
  const allowDashboardScopeSelection = isDashboard && session.scope.level === 'organization';
  const configurationBranch = configurationScope.kind === 'branch'
    ? branches.find((branch) => branch.id === configurationScope.branch_id)
    : undefined;
  const dashboardBranch = branches.find((branch) => branch.id === dashboardBranchId);
  const configurationRoute = [
    '/products',
    '/recipes',
    '/inventory/items',
    '/suppliers',
    '/purchase-presentations',
  ].some((prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`));
  const globalOnlyRoute = [
    '/catalog', '/products', '/availability', '/recipes', '/categories', '/variations', '/modifiers',
    '/ingredient-extras', '/category-priorities', '/recipes/bulk', '/suppliers', '/inventory/items',
    '/purchase-presentations', '/purchases',
  ].some((prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`));
  const hideRedundantTopbarScope = location.pathname === '/inventory'
    || ['/inventory/stock', '/inventory/thresholds'].includes(location.pathname)
    || (!isDashboard && globalOnlyRoute && !(branchScopeV2Enabled && configurationRoute));
  const localConfigurationBlocked = branchScopeV2Enabled && configurationRoute && configurationScope.kind === 'branch';
  const changeConfigurationScope = (id:string):boolean => {
    setScopeError('');
    try {
      if (!id) {
        selectConfigurationScope({kind:'organization',branch_id:null});
        return true;
      }
      const target = branches.find((branch) => branch.id === id);
      if (!target) throw new Error('La sucursal seleccionada ya no está disponible.');
      const accepted = window.confirm(
        `Los cambios se aplicarán sólo a ${target.name}. ¿Deseas continuar?`,
      );
      if (!accepted) return false;
      selectConfigurationScope({kind:'branch',branch_id:id});
      return true;
    } catch (error) {
      setScopeError(error instanceof Error ? error.message : 'No se pudo cambiar el alcance.');
      return false;
    }
  };
  const changeTopbarScope = (id:string):boolean => {
    if (!isDashboard) return changeConfigurationScope(id);
    setScopeError('');
    try {
      selectDashboardBranch(id || null);
      return true;
    } catch (error) {
      setScopeError(error instanceof Error ? error.message : 'No se pudo cambiar la sucursal del panel.');
      return false;
    }
  };
  const topbarScopeValue = isDashboard ? dashboardBranchId || '' : configurationScope.branch_id || '';

  const openProfileModal = () => {
    setProfileData({
      display_name: currentUser.display_name || '',
      email: currentUser.email || '',
      password: ''
    });
    setProfileAvatar(localStorage.getItem(`user_avatar_${currentUser.id}`) || '');
    setIsProfileModalOpen(true);
  };

  const handleAvatarChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = async () => {
        try {
          const compressed = await compressImage(reader.result as string);
          setProfileAvatar(compressed);
        } catch (err) {
          console.error("Error compressing image:", err);
          setProfileAvatar(reader.result as string);
        }
      };
      reader.readAsDataURL(file);
    }
  };

  const saveProfile = async () => {
    if (!currentUser.id) return;
    profileRequest.current?.abort();
    const controller = new AbortController();
    profileRequest.current = controller;
    setIsSavingProfile(true);
    try {
      const payload: any = {
        display_name: profileData.display_name,
        email: profileData.email,
      };
      if (profileData.password.trim()) {
        payload.password = profileData.password;
      }

      const response = await fetchApi(`/users/${currentUser.id}`, {
        method: 'PUT',
        signal: controller.signal,
        body: JSON.stringify(payload)
      });

      if (response && !controller.signal.aborted) {
        const updatedUser = {
          ...currentUser,
          display_name: profileData.display_name,
          email: profileData.email
        };
        localStorage.setItem('user', JSON.stringify(updatedUser));

        if (profileAvatar) {
          localStorage.setItem(`user_avatar_${currentUser.id}`, profileAvatar);
        } else {
          localStorage.removeItem(`user_avatar_${currentUser.id}`);
        }

        setIsProfileModalOpen(false);
        window.location.reload();
      }
    } catch (err) {
      if (controller.signal.aborted) return;
      console.error(err);
      alert('Error al guardar el perfil');
    } finally {
      if (!controller.signal.aborted) setIsSavingProfile(false);
    }
  };

  const handleLogout = () => {
    if (!confirmWorkspaceNavigation()) return;
    clearCashierLocalCapture();
    sessionStorage.removeItem('pos_cashier_payment_v1');
    sessionStorage.removeItem('pos_pending_checkout_v1');
    sessionStorage.removeItem('pos_cashier_order_action_v1');
    localStorage.removeItem('auth_token');
    localStorage.removeItem('user');
    sessionStorage.removeItem('auth_token');
    navigate('/login');
  };

  // Main Categories in Sidebar (POS Style)
  const mainCategories: MainCategoryItem[] = [
    {
      path: '/catalog',
      label: 'Catálogo y Menú',
      icon: <Package size={20} />,
      matchingPrefixes: [
        '/catalog',
        '/products',
        '/availability',
        '/recipes',
        '/categories',
        '/variations',
        '/modifiers',
        '/ingredient-extras',
        '/category-options',
        '/print-areas',
      ],
    },
    {
      path: '/inventory',
      label: 'Inventario y Almacén',
      icon: <Carrot size={20} />,
      matchingPrefixes: [
        '/inventory',
        '/warehouses',
        '/production',
      ],
    },
    {
      path: '/purchasing',
      label: 'Compras y Gastos',
      icon: <Receipt size={20} />,
      matchingPrefixes: [
        '/purchasing',
        '/purchases',
        '/suppliers',
        '/purchase-presentations',
        '/expenses',
        '/expense-concepts',
      ],
    },
    {
      path: '/branches-hub',
      label: 'Sucursales y Canales',
      icon: <Store size={20} />,
      badge: 'Uber',
      matchingPrefixes: [
        '/branches-hub',
        '/branches',
        '/drivers',
        '/integrations',
        '/cash-concepts',
      ],
    },
    {
      path: '/reports-hub',
      label: 'Ventas y Reportes',
      icon: <BarChart2 size={20} />,
      matchingPrefixes: [
        '/reports-hub',
        '/reports',
        '/analytics',
        '/sales-monitor',
        '/historical-reports',
        '/orders',
      ],
    },
    {
      path: '/admin-access-hub',
      label: 'Administración',
      icon: <Users size={20} />,
      matchingPrefixes: [
        '/admin-access-hub',
        '/users',
        '/roles',
        '/customers',
        '/imports',
        '/messages',
      ],
    },
    {
      path: '/',
      label: 'Agentes',
      icon: <LayoutDashboard size={20} />,
      matchingPrefixes: ['/overview'],
    },
    {
      path: '/pos-app',
      label: 'Volver a caja',
      icon: <ShoppingCart size={20} style={{ color: '#10b981' }} />,
      highlight: true,
      matchingPrefixes: [],
    },
  ];

  return (
    <div className="admin-retro admin-layout">
      {/* Dark Admin Sidebar */}
      <div className={`admin-sidebar ${isCollapsed ? 'is-collapsed' : ''}`} style={{ width: isCollapsed ? '80px' : '260px', transition: 'width 0.3s', display: 'flex', flexDirection: 'column' }}>
        <div className="admin-sidebar-logo" style={{ display: 'flex', justifyContent: isCollapsed ? 'center' : 'space-between', alignItems: 'center', padding: isCollapsed ? '24px 0' : '24px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <div className="admin-sidebar-logo-icon" style={{ background: '#16a34a', width: 32, height: 32, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Utensils size={18} color="#ffffff" aria-hidden="true" />
            </div>
            {!isCollapsed && <span style={{ fontWeight: 800, fontSize: '1.15rem', color: '#0f172a', letterSpacing: '-0.02em' }}>Mimenu <span style={{ fontWeight: 500, color: '#64748b', fontSize: '0.9rem' }}>Admin</span></span>}
          </div>
          <button
            type="button"
            className="admin-sidebar-toggle"
            aria-label={isCollapsed ? 'Expandir menú lateral' : 'Contraer menú lateral'}
            aria-expanded={!isCollapsed}
            aria-controls="admin-sidebar-navigation"
            title={isCollapsed ? 'Expandir menú lateral' : 'Contraer menú lateral'}
            onClick={() => setIsCollapsed((collapsed) => !collapsed)}
          >
            {isCollapsed ? <ChevronRight size={20} /> : <ChevronLeft size={20} />}
          </button>
        </div>

        {/* Categories List (Clean POS Style) */}
        <div id="admin-sidebar-navigation" style={{ flex: 1, overflowY: 'auto', paddingTop: '8px', paddingBottom: '16px', display: 'flex', flexDirection: 'column', gap: '4px', paddingLeft: isCollapsed ? '8px' : '12px', paddingRight: isCollapsed ? '8px' : '12px' }}>
          {mainCategories.filter(item => item.path === '/pos-app' ? Boolean(returnDestination) : canAccessAdminRoute(session, item.path)).map((item) => {
            const isExact = location.pathname === item.path;
            const isChildActive = item.matchingPrefixes.some((prefix) =>
              location.pathname === prefix || location.pathname.startsWith(prefix + '/')
            );
            const isActive = isExact || isChildActive;

            return (
              <button
                type="button"
                key={item.path}
                className={`admin-nav-item ${isActive ? 'active' : ''} ${item.highlight ? 'highlight' : ''}`}
                aria-label={item.label}
                aria-current={isActive ? 'page' : undefined}
                onClick={() => {
                  if (!confirmWorkspaceNavigation()) return;
                  if (item.path === '/pos-app') {
                    const target = returnDestination;
                    if (target) window.location.assign(target);
                  } else {
                    navigate(item.path);
                  }
                }}
                style={{
                  justifyContent: isCollapsed ? 'center' : 'flex-start',
                  padding: isCollapsed ? '12px 0' : '12px 16px',
                  fontSize: '0.92rem',
                  borderRadius: '12px',
                  marginBottom: '2px',
                }}
                title={isCollapsed ? item.label : undefined}
              >
                <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minWidth: '24px' }}>
                  {item.icon}
                </span>
                {!isCollapsed && (
                  <span style={{ flex: 1, textAlign: 'left', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', fontWeight: isActive ? 600 : 500 }}>
                    {item.label}
                  </span>
                )}
                {!isCollapsed && item.badge && (
                  <span style={{ fontSize: '0.68rem', padding: '2px 7px', background: '#10b981', color: '#fff', borderRadius: '10px', fontWeight: 800 }}>
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Configuración & Logout at the bottom */}
        <div style={{ padding: '12px 12px', borderTop: '1px solid rgba(255,255,255,0.1)' }}>
           <button
             type="button"
             className={`admin-nav-item ${isProfileModalOpen ? 'active' : ''}`}
             onClick={openProfileModal}
             style={{ justifyContent: isCollapsed ? 'center' : 'flex-start', padding: isCollapsed ? '12px 0' : '10px 16px', borderRadius: '12px' }}
             aria-label="Configuración"
             title={isCollapsed ? 'Configuración' : undefined}
           >
             <Settings size={20} />
             {!isCollapsed && <span>Configuración</span>}
           </button>
           <button
             type="button"
             className="admin-nav-item"
             onClick={handleLogout}
             style={{ justifyContent: isCollapsed ? 'center' : 'flex-start', padding: isCollapsed ? '12px 0' : '10px 16px', color: '#ef4444', borderRadius: '12px', marginTop: '2px' }}
             aria-label="Cerrar sesión"
             title={isCollapsed ? 'Cerrar sesión' : undefined}
           >
             <LogOut size={20} style={{ color: '#ef4444' }} />
             {!isCollapsed && <span style={{ color: '#ef4444' }}>Cerrar sesión</span>}
           </button>
        </div>
      </div>

      <div className="admin-main">
        {/* Topbar */}
        <header className="admin-topbar">
          <div style={{ position: 'relative' }}>
            <Search size={18} style={{ position: 'absolute', left: 16, top: '50%', transform: 'translateY(-50%)', color: 'var(--admin-text-muted)' }} />
            <input
              type="text"
              placeholder="Busca productos, recetas, precios o pide a la IA..."
              className="admin-search-input"
              onClick={() => setIsAssistantOpen(true)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  setIsAssistantOpen(true);
                }
              }}
            />
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            {!hideRedundantTopbarScope && <div className="admin-configuration-scope-control">
              <Store size={17} />
              {allowDashboardScopeSelection || (!isDashboard && configurationRoute && allowConfigurationScopeSelection) ? (
                <select
                  aria-label={isDashboard ? 'Sucursal del panel' : 'Alcance de configuración'}
                  value={topbarScopeValue}
                  onChange={(event) => {
                    if (!changeTopbarScope(event.target.value)) {
                      event.currentTarget.value = topbarScopeValue;
                    }
                  }}
                  disabled={!isDashboard && !allowConfigurationScopeSelection}
                >
                  <option value="">Todas las sucursales</option>
                  {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
                </select>
              ) : session.scope.level === 'organization' ? (
                <span className="admin-corporate-context" title="El alcance de cada operación se indica dentro de su módulo">Administración corporativa</span>
              ) : <span className="admin-active-branch-label">{session.active_branch?.name || 'Sin sucursal'}</span>}
            </div>}
            {(session.scope.can_select_branch || session.admin_capabilities?.['admin.branch.select'] === true) && branches.length > 1 && (!isDashboard || !branchId) && (
              <div className="admin-configuration-scope-control" title="Sucursal activa para módulos operativos (Gastos, Compras locales, Integraciones y POS)">
                <Store size={17} />
                <select
                  aria-label="Sucursal activa"
                  value={branchId}
                  disabled={switchingActiveBranch}
                  onChange={async (event) => {
                    const targetId = event.target.value;
                    if (!targetId || targetId === branchId) return;
                    setScopeError('');
                    setSwitchingActiveBranch(true);
                    try {
                      await selectActiveBranch(targetId);
                    } catch (error) {
                      setScopeError(error instanceof Error ? error.message : 'No se pudo cambiar la sucursal activa.');
                    } finally {
                      setSwitchingActiveBranch(false);
                    }
                  }}
                >
                  {!branchId && <option value="">Seleccionar sucursal para caja…</option>}
                  {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
                </select>
              </div>
            )}
            <button style={{ background: '#fff', border: 'none', borderRadius: '50%', width: 40, height: 40, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', color: 'var(--admin-text-muted)', boxShadow: 'var(--admin-card-shadow)' }}><Bell size={18} /></button>
            {adminAiAssistantEnabled && (
              <button
                type="button"
                aria-label="Abrir asistente de Menú y Recetas"
                title="Asistente de Menú y Recetas (IA)"
                onClick={() => setIsAssistantOpen(true)}
                style={{
                  background: '#f0fdf4',
                  border: '1.5px solid #86efac',
                  borderRadius: '50%',
                  width: 40,
                  height: 40,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                  color: '#16a34a',
                  boxShadow: '0 2px 8px rgba(22, 163, 74, 0.15)',
                  transition: 'transform 0.2s'
                }}
              >
                <Sparkles size={19} />
              </button>
            )}
            <div
              onClick={openProfileModal}
              style={{ width: 40, height: 40, borderRadius: '50%', backgroundColor: 'var(--admin-accent)', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 600, overflow: 'hidden', cursor: 'pointer', border: '2px solid var(--admin-accent)' }}
              title="Editar mi perfil"
            >
              <img src={currentUserAvatar} alt="Admin" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
          </div>
        </header>

        {/* Main Content Area */}
        <div className="admin-content">
          <CategorySubNav />
          {(isDashboard || (branchScopeV2Enabled && configurationRoute)) && <div className={`configuration-scope-indicator ${isDashboard ? (dashboardBranchId ? 'branch' : 'organization') : configurationScope.kind}`} role="status">
            <Store size={18} aria-hidden="true" />
            <div>
              {isDashboard ? <>
                <strong>{dashboardBranchId ? `Panel de ${dashboardBranch?.name || 'esta sucursal'}` : 'Panel de todas las sucursales'}</strong>
                <span>Filtro de consulta; no cambia el alcance de configuración ni la sucursal del POS</span>
              </> : <>
                <strong>{configurationScope.kind === 'branch' ? `Sólo ${configurationBranch?.name || 'esta sucursal'}` : 'Todas las sucursales'}</strong>
                <span>{configurationScope.kind === 'branch' ? 'Alcance local confirmado' : 'Configuración global para sucursales actuales y futuras'}</span>
              </>}
            </div>
          </div>}
          {scopeError && <p role="alert" className="configuration-scope-error">{scopeError}</p>}
          {localConfigurationBlocked ? (
            <section className="configuration-scope-unsupported" role="alert">
              <h1>Configuración local todavía no disponible</h1>
              <p>
                Este módulo aún no tiene un contrato seguro de excepción por sucursal. No se guardó
                ningún cambio. Vuelve a Todas las sucursales para editar la configuración global.
              </p>
              <code>configuration_scope_unsupported</code>
              <Button onClick={() => selectConfigurationScope({kind:'organization',branch_id:null})}>
                Volver a Todas las sucursales
              </Button>
            </section>
          ) : <AdminRouteGuard><Outlet /></AdminRouteGuard>}
        </div>
      </div>

      <Modal isOpen={isProfileModalOpen} onClose={() => setIsProfileModalOpen(false)} title="Mi Cuenta">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Avatar Upload Preview */}
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <div style={{ position: 'relative', width: 100, height: 100, borderRadius: '50%', overflow: 'hidden', background: '#e2e8f0', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              {profileAvatar ? (
                <img src={profileAvatar} alt="Avatar" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
              ) : (
                <Users size={48} style={{ color: '#94a3b8' }} />
              )}
              <label style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: 32, background: 'rgba(0,0,0,0.6)', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', color: '#fff' }}>
                <Camera size={16} />
                <input type="file" accept="image/*" onChange={handleAvatarChange} style={{ display: 'none' }} />
              </label>
            </div>
            <span style={{ fontSize: '0.875rem', color: 'var(--admin-text-muted)' }}>Sube una foto de perfil</span>
          </div>

          <div>
            <label style={{ display: 'block', marginBottom: 4, fontWeight: 500, fontSize: '0.875rem' }}>Nombre a mostrar</label>
            <Input value={profileData.display_name} onChange={(e: any) => setProfileData({...profileData, display_name: e.target.value})} />
          </div>

          <div>
            <label style={{ display: 'block', marginBottom: 4, fontWeight: 500, fontSize: '0.875rem' }}>Correo electrónico</label>
            <Input value={profileData.email} onChange={(e: any) => setProfileData({...profileData, email: e.target.value})} />
          </div>

          <div>
            <label style={{ display: 'block', marginBottom: 4, fontWeight: 500, fontSize: '0.875rem' }}>Nueva contraseña (dejar en blanco para conservar la actual)</label>
            <Input type="password" value={profileData.password} onChange={(e: any) => setProfileData({...profileData, password: e.target.value})} />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 12, marginTop: 16 }}>
            <Button variant="secondary" onClick={() => setIsProfileModalOpen(false)}>Cancelar</Button>
            <Button variant="primary" onClick={saveProfile} disabled={isSavingProfile}>
              {isSavingProfile ? 'Guardando...' : 'Guardar Cambios'}
            </Button>
          </div>
        </div>
      </Modal>
      {adminAiAssistantEnabled && <AdminAssistantPanel
        open={isAssistantOpen}
        onClose={() => setIsAssistantOpen(false)}
        branchId={branchId}
        branchName={branches.find((branch) => branch.id === branchId)?.name || 'Sucursal'}
      />}
      {adminAiAssistantEnabled && proposalId && <AdminProposalReview proposalId={proposalId} onClose={() => navigate(`${location.pathname}${location.search.replace(/([?&])admin_ai_proposal=[^&]*&?/, '$1').replace(/[?&]$/, '')}`)} />}
    </div>
  );
};

export default AdminLayout;

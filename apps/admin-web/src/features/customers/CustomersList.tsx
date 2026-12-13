import React, { useState, useMemo } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Button, Modal, Input } from '@restaurantos/ui';
import { fetchApi } from '@restaurantos/api-client';
import {
  Users, Search, Plus, MapPin, ReceiptText, Phone, Mail,
  Store, ShoppingBag, MessageCircle, ChevronLeft, ChevronRight,
  KeyRound, Trash2, GitMerge, Eye, EyeOff, Cake
} from 'lucide-react';
import { useAdminSession } from '../../lib/adminSession';
import { BirthdayPolicyModal } from './BirthdayPolicyModal';
import { MonthlyBirthdaysPanel } from './MonthlyBirthdaysPanel';
import {
  buildUpdateCustomerPayload,
  canDeleteCustomerRow,
  canEditSpecificCustomer,
  canManageSpecificCustomer,
  canSubmitPasswordReset,
  formatTenDigitPhone,
  mapCustomerAdminError,
  phoneLast4,
} from './customerAdminState';

interface CustomerPhone {
  id?: string;
  captured_number: string;
  normalized_number?: string;
  is_primary: boolean;
  type?: string;
  status?: string;
}

const activeCustomerPhones = (phones: CustomerPhone[]): CustomerPhone[] =>
  phones.filter((p) => p.status !== 'inactive');

interface CustomerAddress {
  id: string;
  alias: string;
  street: string;
  exterior_number: string;
  interior_number?: string;
  neighborhood: string;
  postal_code: string;
  city: string;
  municipality: string;
  state: string;
  notes?: string;
  is_default: boolean;
  status: string;
}

interface TaxProfile {
  legal_name: string;
  tax_id: string;
  tax_regime: string;
  fiscal_postal_code: string;
  cfdi_use?: string;
  billing_email?: string;
}

interface CustomerMobileAccess {
  has_identity: boolean;
  has_password: boolean;
  linked_to_other: boolean;
  phone_last4: string | null;
}

interface MergePreviewResult {
  target_id: string;
  target_name: string;
  dry_run: boolean;
  moved: {
    orders: number;
    public_order_intents: number;
    delivery_assignments: number;
    customer_birthday_redemptions?: number;
    phones: number;
    addresses: number;
    tax_profiles: number;
    mobile_identities_transferred: number;
    mobile_identities_deactivated: number;
  };
  filled_fields: string[];
  sources: { id: string; name: string }[];
}

interface Customer {
  id: string;
  name: string;
  email?: string | null;
  status?: string;
  birthday_day?: number | null;
  birthday_month?: number | null;
  birthday_year?: number | null;
  marketing_opt_in?: boolean;
  privacy_notice_accepted_at?: string | null;
  origin_branch_id?: string | null;
  phones: CustomerPhone[];
  addresses: CustomerAddress[];
  tax_profile?: TaxProfile | null;
  has_operational_history?: boolean;
  mobile_access?: CustomerMobileAccess;
  order_summary: {
    order_count: number;
    average_ticket_cents: number;
    last_order_at?: string | null;
  };
  created_at: string;
}

interface CustomerPage {
  items: Customer[];
  total: number;
  limit: number;
  offset: number;
}

interface Branch {
  id: string;
  name: string;
  code: string;
  status: string;
}

const formatMoney = (cents: number): string => {
  return (cents / 100).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });
};

const emptyCustomerForm = {
  name: '',
  email: '',
  phone: '',
  birthday_day: '', birthday_month: '', birthday_year: '',
  branch_id: '',
  marketing_opt_in: false,
  privacy_notice_accepted: false,
};

const emptyAddressForm = {
  alias: 'Casa',
  street: '',
  exterior_number: '',
  interior_number: '',
  neighborhood: '',
  postal_code: '',
  city: 'Mazatlán',
  municipality: 'Mazatlán',
  state: 'Sinaloa',
  notes: '',
  is_default: false,
};

const emptyTaxForm = {
  legal_name: '',
  tax_id: '',
  tax_regime: '612',
  fiscal_postal_code: '',
  cfdi_use: 'G03',
  billing_email: '',
};

export const CustomersList: React.FC = () => {
  const { session } = useAdminSession();
  const queryClient = useQueryClient();
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  const [search, setSearch] = useState<string>('');
  const [filterTab, setFilterTab] = useState<'all' | 'vip' | 'churn_risk' | 'new' | 'with_orders' | 'with_addresses' | 'with_tax' | 'birthdays'>('all');
  const [isBirthdayPolicyModalOpen, setIsBirthdayPolicyModalOpen] = useState(false);
  const [offset, setOffset] = useState<number>(0);
  const pageSize = 50;

  const [isCustomerModalOpen, setIsCustomerModalOpen] = useState(false);
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null);
  const [customerForm, setCustomerForm] = useState(emptyCustomerForm);
  const [initialEditPhone, setInitialEditPhone] = useState<string>('');

  const [resetPasswordValue, setResetPasswordValue] = useState('');
  const [showResetPassword, setShowResetPassword] = useState(false);
  const [resetConfirmLast4, setResetConfirmLast4] = useState('');
  const [resetStatusMsg, setResetStatusMsg] = useState('');
  const [resetErrorMsg, setResetErrorMsg] = useState('');

  const [deletingCustomer, setDeletingCustomer] = useState<Customer | null>(null);
  const [deleteError, setDeleteError] = useState('');

  const [mergingTarget, setMergingTarget] = useState<Customer | null>(null);
  const [mergeSearch, setMergeSearch] = useState('');
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([]);
  const [mergePreview, setMergePreview] = useState<MergePreviewResult | null>(null);
  const [mergePreviewKey, setMergePreviewKey] = useState('');
  const [mergeError, setMergeError] = useState('');

  const [activeAddressCustomer, setActiveAddressCustomer] = useState<Customer | null>(null);
  const [addressForm, setAddressForm] = useState(emptyAddressForm);

  const [activeTaxCustomer, setActiveTaxCustomer] = useState<Customer | null>(null);
  const [taxForm, setTaxForm] = useState(emptyTaxForm);

  const [formError, setFormError] = useState<string>('');
  const [directoryNotice, setDirectoryNotice] = useState<string>('');

  const canFetchAllBranches = session.admin_capabilities?.['admin.manage'] === true;
  const { data: fetchedBranches } = useQuery<Branch[]>({
    queryKey: ['branches'],
    queryFn: () => fetchApi('/branches'),
    enabled: canFetchAllBranches,
  });
  const branches: Branch[] = fetchedBranches ?? session.allowed_branches ?? [];

  const { data: crmData } = useQuery<{
    vip_customers: any[];
    churn_risk_customers: any[];
    new_customers: any[];
    summary: { total_customers: number; vip_count: number; churn_risk_count: number; new_count: number };
  }>({
    queryKey: ['customer-crm-segments', selectedBranchId],
    queryFn: () =>
      fetchApi(`/admin-ai/customer-crm-segments${selectedBranchId ? `?branch_id=${selectedBranchId}` : ''}`),
  });

  const branchNameMap = useMemo(() => {
    const map = new Map<string, string>();
    branches.forEach((b) => map.set(b.id, b.name));
    return map;
  }, [branches]);

  const {
    data: customerPage,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<CustomerPage>({
    queryKey: ['admin_customers', selectedBranchId, search, offset, pageSize],
    queryFn: async () => {
      const params = new URLSearchParams({
        limit: String(pageSize),
        offset: String(offset),
      });
      if (selectedBranchId) params.set('branch_id', selectedBranchId);
      if (search.trim()) params.set('q', search.trim());
      return fetchApi<CustomerPage>(`/customers?${params.toString()}`);
    },
  });

  const { data: mergeCandidatesPage, isFetching: isSearchingMergeCandidates } = useQuery<CustomerPage>({
    queryKey: ['admin_customers_merge_candidates', mergingTarget?.id, mergeSearch],
    enabled: Boolean(mergingTarget),
    queryFn: async () => {
      const params = new URLSearchParams({
        limit: '25',
        offset: '0',
      });
      if (mergeSearch.trim()) params.set('q', mergeSearch.trim());
      return fetchApi<CustomerPage>(`/customers?${params.toString()}`);
    },
  });

  const rawCustomers = customerPage?.items || [];
  const totalCount = customerPage?.total || 0;
  const mergeCandidates = useMemo(
    () => (mergeCandidatesPage?.items || []).filter((c) => c.id !== mergingTarget?.id),
    [mergeCandidatesPage, mergingTarget],
  );
  const currentMergeKey = useMemo(() => selectedSourceIds.slice().sort().join(','), [selectedSourceIds]);

  const filteredCustomers = useMemo(() => {
    if (filterTab === 'vip') {
      const vipIds = new Set((crmData?.vip_customers || []).map((c) => c.customer_id));
      return rawCustomers.filter((c) => vipIds.has(c.id));
    }
    if (filterTab === 'churn_risk') {
      const churnIds = new Set((crmData?.churn_risk_customers || []).map((c) => c.customer_id));
      return rawCustomers.filter((c) => churnIds.has(c.id));
    }
    if (filterTab === 'new') {
      const newIds = new Set((crmData?.new_customers || []).map((c) => c.customer_id));
      return rawCustomers.filter((c) => newIds.has(c.id));
    }
    if (filterTab === 'with_orders') {
      return rawCustomers.filter((c) => (c.order_summary?.order_count || 0) > 0);
    }
    if (filterTab === 'with_addresses') {
      return rawCustomers.filter((c) => (c.addresses || []).length > 0);
    }
    if (filterTab === 'with_tax') {
      return rawCustomers.filter((c) => Boolean(c.tax_profile?.tax_id));
    }
    return rawCustomers;
  }, [rawCustomers, filterTab, crmData]);

  const stats = useMemo(() => {
    const totalWithOrders = rawCustomers.filter((c) => (c.order_summary?.order_count || 0) > 0).length;
    const totalWithAddresses = rawCustomers.filter((c) => (c.addresses || []).length > 0).length;
    const totalWithTax = rawCustomers.filter((c) => Boolean(c.tax_profile?.tax_id)).length;
    const totalTicketsCents = rawCustomers.reduce(
      (acc, c) => acc + (c.order_summary?.average_ticket_cents || 0),
      0
    );
    const avgTicketCents = totalWithOrders > 0 ? Math.round(totalTicketsCents / totalWithOrders) : 0;

    return {
      total: totalCount,
      withOrders: totalWithOrders,
      withAddresses: totalWithAddresses,
      withTax: totalWithTax,
      avgTicketCents,
    };
  }, [rawCustomers, totalCount]);

  const createOrUpdateCustomerMutation = useMutation({
    mutationFn: async () => {
      if (editingCustomer) {
        return fetchApi(`/customers/${editingCustomer.id}`, {
          method: 'PUT',
          body: JSON.stringify(
            buildUpdateCustomerPayload(customerForm, selectedBranchId || branches[0]?.id, {
              initialPhone: initialEditPhone,
              canEditPhone: canManageSpecificCustomer(session, editingCustomer.origin_branch_id),
              isGlobalCustomer: !editingCustomer.origin_branch_id,
            }),
          ),
        });
      } else {
        return fetchApi('/customers', {
          method: 'POST',
          body: JSON.stringify({
            name: customerForm.name.trim(),
            birthday_day: customerForm.birthday_day ? Number(customerForm.birthday_day) : null,
            birthday_month: customerForm.birthday_month ? Number(customerForm.birthday_month) : null,
            birthday_year: customerForm.birthday_year ? Number(customerForm.birthday_year) : null,
            email: customerForm.email.trim() || undefined,
            branch_id: customerForm.branch_id || selectedBranchId || branches[0]?.id || undefined,
            phones: customerForm.phone.trim()
              ? [{ number: formatTenDigitPhone(customerForm.phone), is_primary: true, whatsapp_enabled: true }]
              : [],
            marketing_opt_in: customerForm.marketing_opt_in,
            privacy_notice_accepted: customerForm.privacy_notice_accepted,
          }),
        });
      }
    },
    onSuccess: () => {
      setIsCustomerModalOpen(false);
      setCustomerForm(emptyCustomerForm);
      setInitialEditPhone('');
      setEditingCustomer(null);
      setFormError('');
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: unknown) => {
      setFormError(mapCustomerAdminError(err));
    },
  });

  const resetMobilePasswordMutation = useMutation({
    mutationFn: async () => {
      if (!editingCustomer) return;
      return fetchApi(`/customers/${editingCustomer.id}/mobile-password`, {
        method: 'POST',
        body: JSON.stringify({
          branch_id: editingCustomer.origin_branch_id || undefined,
          password: resetPasswordValue,
          confirm_phone_last4: resetConfirmLast4.trim(),
        }),
      });
    },
    onSuccess: () => {
      const updatedLast4 =
        editingCustomer?.mobile_access?.phone_last4 || phoneLast4(customerForm.phone);
      setResetPasswordValue('');
      setResetConfirmLast4('');
      setShowResetPassword(false);
      setResetErrorMsg('');
      setResetStatusMsg('Contraseña móvil restablecida. Las sesiones anteriores del cliente fueron cerradas.');
      if (editingCustomer) {
        setEditingCustomer({
          ...editingCustomer,
          mobile_access: {
            has_identity: true,
            has_password: true,
            linked_to_other: false,
            phone_last4: updatedLast4 || null,
          },
        });
      }
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: unknown) => {
      setResetStatusMsg('');
      setResetErrorMsg(mapCustomerAdminError(err));
    },
  });

  const deleteCustomerMutation = useMutation({
    mutationFn: async () => {
      if (!deletingCustomer) return;
      const query = deletingCustomer.origin_branch_id
        ? `?branch_id=${encodeURIComponent(deletingCustomer.origin_branch_id)}`
        : '';
      return fetchApi(`/customers/${deletingCustomer.id}${query}`, {
        method: 'DELETE',
      });
    },
    onSuccess: () => {
      const removedName = deletingCustomer?.name || 'Cliente';
      setDeletingCustomer(null);
      setDeleteError('');
      setDirectoryNotice(`Cliente eliminado: ${removedName}.`);
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: unknown) => {
      setDeleteError(mapCustomerAdminError(err));
    },
  });

  const previewMergeMutation = useMutation({
    mutationFn: async () => {
      if (!mergingTarget) return null;
      return fetchApi<MergePreviewResult>(`/customers/${mergingTarget.id}/merge`, {
        method: 'POST',
        body: JSON.stringify({
          branch_id: mergingTarget.origin_branch_id || undefined,
          source_customer_ids: selectedSourceIds,
          dry_run: true,
        }),
      });
    },
    onSuccess: (result) => {
      if (!result) return;
      setMergeError('');
      setMergePreview(result);
      setMergePreviewKey(currentMergeKey);
    },
    onError: (err: unknown) => {
      setMergePreview(null);
      setMergePreviewKey('');
      setMergeError(mapCustomerAdminError(err));
    },
  });

  const confirmMergeMutation = useMutation({
    mutationFn: async () => {
      if (!mergingTarget) return null;
      return fetchApi<MergePreviewResult>(`/customers/${mergingTarget.id}/merge`, {
        method: 'POST',
        body: JSON.stringify({
          branch_id: mergingTarget.origin_branch_id || undefined,
          source_customer_ids: selectedSourceIds,
          dry_run: false,
        }),
      });
    },
    onSuccess: (result) => {
      const targetName = mergingTarget?.name || 'cliente destino';
      const mergedCount = result?.sources?.length || selectedSourceIds.length;
      setMergingTarget(null);
      setSelectedSourceIds([]);
      setMergePreview(null);
      setMergePreviewKey('');
      setMergeError('');
      setDirectoryNotice(`Fusión completada: ${mergedCount} duplicado(s) consolidado(s) en ${targetName}.`);
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: unknown) => {
      setMergeError(mapCustomerAdminError(err));
    },
  });

  const saveAddressMutation = useMutation({
    mutationFn: async () => {
      if (!activeAddressCustomer) return;
      return fetchApi(`/customers/${activeAddressCustomer.id}/addresses`, {
        method: 'POST',
        body: JSON.stringify({
          branch_id: activeAddressCustomer.origin_branch_id || selectedBranchId || branches[0]?.id || undefined,
          ...addressForm,
        }),
      });
    },
    onSuccess: () => {
      setActiveAddressCustomer(null);
      setAddressForm(emptyAddressForm);
      setFormError('');
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: any) => {
      setFormError(err?.message || 'Error al guardar el domicilio');
    },
  });

  const saveTaxMutation = useMutation({
    mutationFn: async () => {
      if (!activeTaxCustomer) return;
      return fetchApi(`/customers/${activeTaxCustomer.id}/tax-profile`, {
        method: 'PUT',
        body: JSON.stringify({
          branch_id: activeTaxCustomer.origin_branch_id || selectedBranchId || branches[0]?.id || undefined,
          ...taxForm,
        }),
      });
    },
    onSuccess: () => {
      setActiveTaxCustomer(null);
      setTaxForm(emptyTaxForm);
      setFormError('');
      void queryClient.invalidateQueries({ queryKey: ['admin_customers'] });
    },
    onError: (err: any) => {
      setFormError(err?.message || 'Error al guardar los datos fiscales');
    },
  });

  const openNewCustomerModal = () => {
    setEditingCustomer(null);
    setInitialEditPhone('');
    setCustomerForm({
      ...emptyCustomerForm,
      branch_id: selectedBranchId || branches[0]?.id || '',
    });
    setResetPasswordValue('');
    setResetConfirmLast4('');
    setShowResetPassword(false);
    setResetStatusMsg('');
    setResetErrorMsg('');
    setFormError('');
    setIsCustomerModalOpen(true);
  };

  const openEditCustomerModal = (customer: Customer) => {
    setEditingCustomer(customer);
    const phones = activeCustomerPhones(customer.phones);
    const primaryPhone = phones.find((p) => p.is_primary)?.captured_number || phones[0]?.captured_number || '';
    const normalizedPhone = formatTenDigitPhone(primaryPhone);
    setInitialEditPhone(normalizedPhone);
    setCustomerForm({
      name: customer.name,
      email: customer.email || '',
      phone: normalizedPhone,
      birthday_day: String(customer.birthday_day || ''),
      birthday_month: String(customer.birthday_month || ''),
      birthday_year: String(customer.birthday_year || ''),
      branch_id: customer.origin_branch_id || '',
      marketing_opt_in: Boolean(customer.marketing_opt_in),
      privacy_notice_accepted: Boolean(customer.privacy_notice_accepted_at),
    });
    setResetPasswordValue('');
    setResetConfirmLast4('');
    setShowResetPassword(false);
    setResetStatusMsg('');
    setResetErrorMsg('');
    setFormError('');
    setIsCustomerModalOpen(true);
  };

  const openDeleteModal = (customer: Customer) => {
    setDeletingCustomer(customer);
    setDeleteError('');
  };

  const openMergeModal = (customer: Customer) => {
    const phones = activeCustomerPhones(customer.phones);
    const targetPhone = formatTenDigitPhone(
      phones.find((p) => p.is_primary)?.captured_number || phones[0]?.captured_number,
    );
    setMergingTarget(customer);
    setMergeSearch(targetPhone || '');
    setSelectedSourceIds([]);
    setMergePreview(null);
    setMergePreviewKey('');
    setMergeError('');
  };

  const toggleMergeSource = (sourceId: string, checked: boolean) => {
    setSelectedSourceIds((prev) =>
      checked ? (prev.includes(sourceId) ? prev : [...prev, sourceId]) : prev.filter((id) => id !== sourceId),
    );
    setMergePreview(null);
    setMergePreviewKey('');
    setMergeError('');
  };

  const openAddressModal = (customer: Customer) => {
    setActiveAddressCustomer(customer);
    setAddressForm(emptyAddressForm);
    setFormError('');
  };

  const openTaxModal = (customer: Customer) => {
    setActiveTaxCustomer(customer);
    setTaxForm(
      customer.tax_profile
        ? {
            legal_name: customer.tax_profile.legal_name || '',
            tax_id: customer.tax_profile.tax_id || '',
            tax_regime: customer.tax_profile.tax_regime || '612',
            fiscal_postal_code: customer.tax_profile.fiscal_postal_code || '',
            cfdi_use: customer.tax_profile.cfdi_use || 'G03',
            billing_email: customer.tax_profile.billing_email || '',
          }
        : emptyTaxForm
    );
    setFormError('');
  };

  const getInitials = (name: string) => {
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
  };

  return (
    <div style={{ padding: '24px 32px', maxWidth: '1440px', margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '24px', flexWrap: 'wrap', gap: '16px' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px' }}>
            <div style={{ background: '#fdf4ff', color: '#a855f7', padding: '8px', borderRadius: '12px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Users size={24} />
            </div>
            <h1 style={{ fontSize: '1.75rem', fontWeight: 800, color: '#0f172a', margin: 0 }}>
              Directorio Global de Clientes
            </h1>
          </div>
          <p style={{ color: '#64748b', fontSize: '0.95rem', margin: 0 }}>
            Catálogo consolidado de clientes a nivel corporativo, historial de consumo y direcciones de entrega.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'center' }}>
          {session.admin_capabilities?.['customers.manage.organization'] === true && (
            <Button
              variant="secondary"
              onClick={() => setIsBirthdayPolicyModalOpen(true)}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', padding: '10px 16px', borderRadius: '12px', fontWeight: 600 }}
            >
              <Cake size={17} />
              <span>Configurar cortesía de cumpleaños</span>
            </Button>
          )}
          <Button
            variant="primary"
            onClick={openNewCustomerModal}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', padding: '10px 20px', borderRadius: '12px', fontWeight: 700 }}
          >
            <Plus size={18} />
            <span>+ Nuevo Cliente</span>
          </Button>
        </div>
      </div>

      {directoryNotice && (
        <div role="status" style={{ background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#065f46', padding: '10px 16px', borderRadius: '12px', fontSize: '0.88rem', marginBottom: '16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span>{directoryNotice}</span>
          <button
            type="button"
            onClick={() => setDirectoryNotice('')}
            style={{ background: 'transparent', border: 'none', color: '#065f46', fontWeight: 700, cursor: 'pointer' }}
          >
            Cerrar
          </button>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px', marginBottom: '24px' }}>
        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '16px', padding: '16px 20px', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
          <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Total Clientes Registrados
          </span>
          <div style={{ fontSize: '1.8rem', fontWeight: 800, color: '#0f172a', marginTop: '6px' }}>
            {stats.total.toLocaleString('es-MX')}
          </div>
          <span style={{ fontSize: '0.8rem', color: '#10b981', fontWeight: 600 }}>
            Catálogo Corporativo Global
          </span>
        </div>

        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '16px', padding: '16px 20px', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
          <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Con Domicilio de Entrega
          </span>
          <div style={{ fontSize: '1.8rem', fontWeight: 800, color: '#0f172a', marginTop: '6px' }}>
            {stats.withAddresses.toLocaleString('es-MX')}
          </div>
          <span style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: 500 }}>
            Direcciones activas mapeadas
          </span>
        </div>

        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '16px', padding: '16px 20px', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
          <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Clientes con Pedidos
          </span>
          <div style={{ fontSize: '1.8rem', fontWeight: 800, color: '#10b981', marginTop: '6px' }}>
            {stats.withOrders.toLocaleString('es-MX')}
          </div>
          <span style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: 500 }}>
            Historial de compra activo
          </span>
        </div>

        <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '16px', padding: '16px 20px', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
          <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Ticket Promedio Global
          </span>
          <div style={{ fontSize: '1.8rem', fontWeight: 800, color: '#0f172a', marginTop: '6px' }}>
            {formatMoney(stats.avgTicketCents)}
          </div>
          <span style={{ fontSize: '0.8rem', color: '#64748b', fontWeight: 500 }}>
            Por orden completada
          </span>
        </div>
      </div>

      <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '16px', padding: '16px 20px', marginBottom: '24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '16px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flex: '1 1 500px', flexWrap: 'wrap' }}>
          <div style={{ position: 'relative', flex: '1 1 260px' }}>
            <Search size={18} style={{ position: 'absolute', left: 14, top: 12, color: '#94a3b8' }} />
            <Input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Buscar por nombre, teléfono o correo..."
              style={{ paddingLeft: '40px', width: '100%', height: '42px', borderRadius: '12px', fontSize: '0.9rem' }}
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: '220px' }}>
            <Store size={18} style={{ color: '#64748b' }} />
            <select
              value={selectedBranchId}
              onChange={(e) => {
                setSelectedBranchId(e.target.value);
                setOffset(0);
              }}
              style={{
                height: '42px',
                padding: '0 12px',
                borderRadius: '12px',
                border: '1px solid #cbd5e1',
                background: '#ffffff',
                color: '#0f172a',
                fontSize: '0.9rem',
                fontWeight: 600,
                outline: 'none',
                cursor: 'pointer',
                flex: 1,
              }}
            >
              <option value="">🏢 Todas las sucursales</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  📍 {b.name} ({b.code})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '6px', background: '#f1f5f9', padding: '4px', borderRadius: '12px' }}>
          {[
            { key: 'all', label: 'Todos' },
            { key: 'vip', label: `⭐ VIPs (${crmData?.summary?.vip_count ?? 0})` },
            { key: 'churn_risk', label: `⚠️ En Riesgo (${crmData?.summary?.churn_risk_count ?? 0})` },
            { key: 'new', label: `🌱 Nuevos (${crmData?.summary?.new_count ?? 0})` },
            { key: 'with_orders', label: 'Con Pedidos' },
            { key: 'with_addresses', label: 'Con Domicilio' },
            { key: 'with_tax', label: 'Fiscales' },
            { key: 'birthdays', label: '🎂 Cumpleañeros del mes' },
          ].map((tab) => {
            const isActive = filterTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => setFilterTab(tab.key as any)}
                style={{
                  padding: '6px 14px',
                  borderRadius: '8px',
                  border: 'none',
                  background: isActive ? '#ffffff' : 'transparent',
                  color: isActive ? '#0f172a' : '#64748b',
                  fontWeight: isActive ? 700 : 500,
                  fontSize: '0.85rem',
                  cursor: 'pointer',
                  boxShadow: isActive ? '0 1px 3px rgba(0,0,0,0.05)' : 'none',
                  transition: 'all 0.15s ease',
                }}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      <div style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '20px', overflow: 'hidden', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.02)' }}>
        {filterTab === 'birthdays' ? (
          <MonthlyBirthdaysPanel />
        ) : isLoading ? (
          <div style={{ padding: '60px', textAlign: 'center', color: '#64748b' }}>
            <div style={{ fontSize: '1.8rem', marginBottom: '12px' }}>⏳</div>
            <strong style={{ fontSize: '1.1rem', color: '#0f172a' }}>Cargando catálogo de clientes...</strong>
            <p style={{ margin: '6px 0 0', fontSize: '0.9rem' }}>Sincronizando registros corporativos.</p>
          </div>
        ) : isError ? (
          <div style={{ padding: '60px', textAlign: 'center', color: '#dc2626' }}>
            <div style={{ fontSize: '1.8rem', marginBottom: '12px' }}>⚠️</div>
            <strong style={{ fontSize: '1.1rem' }}>No fue posible cargar el directorio</strong>
            <p style={{ margin: '6px 0 16px', fontSize: '0.9rem' }}>{(error as any)?.message || 'Error de conexión'}</p>
            <Button variant="secondary" onClick={() => refetch()}>Reintentar</Button>
          </div>
        ) : filteredCustomers.length === 0 ? (
          <div style={{ padding: '60px', textAlign: 'center', color: '#64748b' }}>
            <div style={{ fontSize: '2.2rem', marginBottom: '12px' }}>👤</div>
            <strong style={{ fontSize: '1.15rem', color: '#0f172a' }}>No se encontraron clientes</strong>
            <p style={{ margin: '6px 0 16px', fontSize: '0.9rem', maxWidth: '400px', marginInline: 'auto' }}>
              {search || selectedBranchId || filterTab !== 'all'
                ? 'No hay registros que coincidan con los filtros seleccionados. Prueba modificando la búsqueda.'
                : 'Aún no hay clientes registrados en la organización.'}
            </p>
            <Button variant="primary" onClick={openNewCustomerModal}>+ Registrar Primer Cliente</Button>
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '820px' }}>
              <thead>
                <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', color: '#475569', fontSize: '0.85rem', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Cliente</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Contacto</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Sucursal Origen</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Domicilios</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Historial Pedidos</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700 }}>Fiscal (CFDI)</th>
                  <th style={{ padding: '14px 12px', fontWeight: 700, textAlign: 'right' }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filteredCustomers.map((customer) => {
                  const rowPhones = activeCustomerPhones(customer.phones);
                  const primaryPhone = rowPhones.find((p) => p.is_primary) || rowPhones[0];
                  const displayPhone = primaryPhone
                    ? formatTenDigitPhone(primaryPhone.captured_number || primaryPhone.normalized_number)
                    : '';
                  const cleanPhoneDigits = displayPhone.replace(/[^\d]/g, '');
                  const branchName = customer.origin_branch_id ? branchNameMap.get(customer.origin_branch_id) || 'Sucursal Registrada' : 'Corporativo / Todas';
                  const defaultAddress = customer.addresses.find((a) => a.is_default) || customer.addresses[0];
                  const canManageRow = canManageSpecificCustomer(session, customer.origin_branch_id);
                  const canEditRow = canEditSpecificCustomer(session, customer.origin_branch_id);
                  const canDeleteRow = canDeleteCustomerRow(customer);

                  return (
                    <tr
                      key={customer.id}
                      style={{ borderBottom: '1px solid #f1f5f9', transition: 'background 0.15s ease' }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
                      onMouseLeave={(e) => (e.currentTarget.style.background = '#ffffff')}
                    >
                      <td style={{ padding: '14px 12px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                          <div
                            style={{
                              width: '40px',
                              height: '40px',
                              borderRadius: '50%',
                              background: 'linear-gradient(135deg, #10b981, #059669)',
                              color: '#ffffff',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              fontWeight: 800,
                              fontSize: '0.95rem',
                              flexShrink: 0,
                            }}
                          >
                            {getInitials(customer.name)}
                          </div>
                          <div>
                            <div style={{ fontWeight: 700, color: '#0f172a', fontSize: '0.95rem' }}>
                              {customer.name}
                            </div>
                            <span style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
                              ID: {customer.id.slice(0, 8)}...
                              {customer.birthday_day && customer.birthday_month && <span style={{ display: 'block' }}>
                                Cumpleaños: {String(customer.birthday_day).padStart(2, '0')}/{String(customer.birthday_month).padStart(2, '0')}{customer.birthday_year ? `/${customer.birthday_year}` : ''}
                              </span>}
                            </span>
                          </div>
                        </div>
                      </td>

                      <td style={{ padding: '14px 12px' }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          {primaryPhone ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                              <Phone size={14} style={{ color: '#10b981' }} />
                              <span style={{ fontWeight: 600, color: '#334155', fontSize: '0.88rem' }}>
                                {displayPhone}
                              </span>
                              {cleanPhoneDigits.length >= 10 && (
                                <a
                                  href={`https://wa.me/52${cleanPhoneDigits.slice(-10)}`}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  title="Abrir WhatsApp"
                                  style={{ color: '#22c55e', display: 'inline-flex', alignItems: 'center', marginLeft: '4px' }}
                                >
                                  <MessageCircle size={15} />
                                </a>
                              )}
                            </div>
                          ) : (
                            <span style={{ color: '#94a3b8', fontSize: '0.85rem' }}>Sin teléfono</span>
                          )}

                          {customer.email ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#64748b', fontSize: '0.82rem' }}>
                              <Mail size={13} />
                              <span>{customer.email}</span>
                            </div>
                          ) : null}
                        </div>
                      </td>

                      <td style={{ padding: '14px 12px' }}>
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '5px',
                            background: customer.origin_branch_id ? '#eff6ff' : '#f8fafc',
                            color: customer.origin_branch_id ? '#1e40af' : '#64748b',
                            border: `1px solid ${customer.origin_branch_id ? '#bfdbfe' : '#e2e8f0'}`,
                            padding: '4px 10px',
                            borderRadius: '9999px',
                            fontSize: '0.8rem',
                            fontWeight: 600,
                          }}
                        >
                          <Store size={13} />
                          <span>{branchName}</span>
                        </span>
                      </td>

                      <td style={{ padding: '14px 12px' }}>
                        {customer.addresses.length > 0 ? (
                          <div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '2px' }}>
                              <MapPin size={14} style={{ color: '#ef4444' }} />
                              <strong style={{ fontSize: '0.85rem', color: '#0f172a' }}>
                                {defaultAddress?.alias || 'Principal'}
                              </strong>
                              <span style={{ fontSize: '0.75rem', background: '#fee2e2', color: '#991b1b', padding: '1px 6px', borderRadius: '4px', fontWeight: 600 }}>
                                {customer.addresses.length} dir.
                              </span>
                            </div>
                            <p style={{ fontSize: '0.8rem', color: '#64748b', margin: 0, maxWidth: '220px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                              {defaultAddress?.street} #{defaultAddress?.exterior_number}, {defaultAddress?.neighborhood}
                            </p>
                          </div>
                        ) : (
                          <span style={{ color: '#94a3b8', fontSize: '0.85rem' }}>Sin domicilios</span>
                        )}
                      </td>

                      <td style={{ padding: '14px 12px' }}>
                        {customer.order_summary?.order_count > 0 ? (
                          <div>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', background: '#ecfdf5', color: '#065f46', border: '1px solid #a7f3d0', padding: '3px 9px', borderRadius: '8px', fontSize: '0.82rem', fontWeight: 700 }}>
                              <ShoppingBag size={13} />
                              <span>{customer.order_summary.order_count} pedidos</span>
                            </div>
                            <div style={{ fontSize: '0.78rem', color: '#64748b', marginTop: '4px' }}>
                              Promedio: <strong>{formatMoney(customer.order_summary.average_ticket_cents)}</strong>
                            </div>
                          </div>
                        ) : (
                          <span style={{ color: '#94a3b8', fontSize: '0.85rem' }}>0 compras</span>
                        )}
                      </td>

                      <td style={{ padding: '14px 12px' }}>
                        {customer.tax_profile?.tax_id ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ background: '#fdf4ff', color: '#86198f', border: '1px solid #f5d0fe', padding: '3px 8px', borderRadius: '6px', fontSize: '0.8rem', fontWeight: 700 }}>
                              {customer.tax_profile.tax_id}
                            </span>
                          </div>
                        ) : (
                          <span style={{ color: '#94a3b8', fontSize: '0.85rem' }}>No registrado</span>
                        )}
                      </td>

                      <td style={{ padding: '14px 12px', textAlign: 'right' }}>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '6px', flexWrap: 'wrap' }}>
                          <button
                            onClick={() => openAddressModal(customer)}
                            title="Gestionar domicilios"
                            style={{
                              background: '#f1f5f9',
                              border: 'none',
                              color: '#334155',
                              padding: '5px 8px',
                              borderRadius: '8px',
                              fontSize: '0.8rem',
                              fontWeight: 600,
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '4px',
                            }}
                          >
                            <MapPin size={13} />
                            <span>Dirección</span>
                          </button>

                          <button
                            onClick={() => openTaxModal(customer)}
                            title="Gestionar datos fiscales"
                            style={{
                              background: '#f1f5f9',
                              border: 'none',
                              color: '#334155',
                              padding: '5px 8px',
                              borderRadius: '8px',
                              fontSize: '0.8rem',
                              fontWeight: 600,
                              cursor: 'pointer',
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '4px',
                            }}
                          >
                            <ReceiptText size={13} />
                            <span>Fiscal</span>
                          </button>

                          <button
                            onClick={() => openEditCustomerModal(customer)}
                            disabled={!canEditRow}
                            title={
                              canEditRow
                                ? 'Editar cliente'
                                : 'Sin permiso para editar clientes globales o de otra sucursal'
                            }
                            style={{
                              background: '#f8fafc',
                              border: '1px solid #cbd5e1',
                              color: canEditRow ? '#0f172a' : '#94a3b8',
                              padding: '5px 8px',
                              borderRadius: '8px',
                              fontSize: '0.8rem',
                              fontWeight: 700,
                              cursor: canEditRow ? 'pointer' : 'not-allowed',
                              opacity: canEditRow ? 1 : 0.6,
                            }}
                          >
                            Editar
                          </button>

                          {canManageRow && (
                            <>
                              <button
                                onClick={() => openMergeModal(customer)}
                                title="Fusionar duplicados hacia este cliente"
                                style={{
                                  background: '#eff6ff',
                                  border: '1px solid #bfdbfe',
                                  color: '#1d4ed8',
                                  padding: '5px 8px',
                                  borderRadius: '8px',
                                  fontSize: '0.8rem',
                                  fontWeight: 600,
                                  cursor: 'pointer',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                }}
                              >
                                <GitMerge size={13} />
                                <span>Fusionar</span>
                              </button>

                              <button
                                onClick={() => openDeleteModal(customer)}
                                disabled={!canDeleteRow}
                                title={
                                  canDeleteRow
                                    ? 'Eliminar cliente sin historial'
                                    : 'No se puede eliminar: tiene pedidos o historial operativo'
                                }
                                style={{
                                  background: canDeleteRow ? '#fef2f2' : '#f8fafc',
                                  border: `1px solid ${canDeleteRow ? '#fecaca' : '#e2e8f0'}`,
                                  color: canDeleteRow ? '#b91c1c' : '#94a3b8',
                                  padding: '5px 8px',
                                  borderRadius: '8px',
                                  fontSize: '0.8rem',
                                  fontWeight: 600,
                                  cursor: canDeleteRow ? 'pointer' : 'not-allowed',
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                  opacity: canDeleteRow ? 1 : 0.7,
                                }}
                              >
                                <Trash2 size={13} />
                                <span>Eliminar</span>
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {filterTab !== 'birthdays' && (
          <div style={{ padding: '14px 20px', background: '#f8fafc', borderTop: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
            <span style={{ color: '#64748b', fontSize: '0.85rem' }}>
              Mostrando {totalCount === 0 ? 0 : offset + 1}–{Math.min(offset + pageSize, totalCount)} de {totalCount.toLocaleString('es-MX')} clientes totales
            </span>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Button
                variant="secondary"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - pageSize))}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '6px 12px' }}
              >
                <ChevronLeft size={16} />
                <span>Anterior</span>
              </Button>
              <Button
                variant="secondary"
                disabled={offset + pageSize >= totalCount}
                onClick={() => setOffset(offset + pageSize)}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '6px 12px' }}
              >
                <span>Siguiente</span>
                <ChevronRight size={16} />
              </Button>
            </div>
          </div>
        )}
      </div>

      <Modal
        isOpen={isCustomerModalOpen}
        onClose={() => setIsCustomerModalOpen(false)}
        title={editingCustomer ? `Editar Cliente · ${editingCustomer.name}` : 'Registrar Nuevo Cliente'}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', paddingTop: '8px' }}>
          {formError && (
            <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '10px', fontSize: '0.85rem' }}>
              {formError}
            </div>
          )}

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#334155' }}>Nombre Completo *</span>
            <Input
              value={customerForm.name}
              onChange={(e) => setCustomerForm({ ...customerForm, name: e.target.value })}
              placeholder="Ej. Juan Pérez González"
            />
          </label>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#334155' }}>Teléfono Móvil (10 dígitos)</span>
            <Input
              value={customerForm.phone}
              disabled={Boolean(editingCustomer) && !canManageSpecificCustomer(session, editingCustomer?.origin_branch_id)}
              onChange={(e) => setCustomerForm({ ...customerForm, phone: e.target.value })}
              placeholder="Ej. 6691234567"
            />
            {editingCustomer && !canManageSpecificCustomer(session, editingCustomer.origin_branch_id) && (
              <span style={{ fontSize: '0.78rem', color: '#64748b' }}>
                Solo administrador o gerente puede modificar el teléfono.
              </span>
            )}
          </label>

          <fieldset style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: 12 }}>
            <legend>Cumpleaños (año opcional)</legend>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1.5fr', gap: 8 }}>
              {(['birthday_day', 'birthday_month', 'birthday_year'] as const).map((field, index) => <label key={field}>
                {['Día', 'Mes', 'Año opcional'][index]}
                <Input type="number" min={index === 2 ? 1900 : 1} max={index === 0 ? 31 : index === 1 ? 12 : new Date().getFullYear()}
                  value={customerForm[field]} onChange={e => setCustomerForm({ ...customerForm, [field]: e.target.value })} />
              </label>)}
            </div>
          </fieldset>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#334155' }}>Correo Electrónico</span>
            <Input
              value={customerForm.email}
              onChange={(e) => setCustomerForm({ ...customerForm, email: e.target.value })}
              placeholder="Ej. cliente@ejemplo.com"
            />
          </label>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#334155' }}>Sucursal de Origen / Asignación</span>
            <select
              value={customerForm.branch_id}
              disabled={Boolean(editingCustomer)}
              onChange={(e) => setCustomerForm({ ...customerForm, branch_id: e.target.value })}
              style={{
                height: '40px',
                padding: '0 12px',
                borderRadius: '8px',
                border: '1px solid #cbd5e1',
                fontSize: '0.9rem',
                outline: 'none',
                background: editingCustomer ? '#f8fafc' : '#ffffff',
                cursor: editingCustomer ? 'not-allowed' : 'pointer',
              }}
            >
              <option value="">🏢 General (Todas las sucursales)</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  📍 {b.name} ({b.code})
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.88rem', color: '#334155', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={Boolean(customerForm.marketing_opt_in)}
              onChange={(e) => setCustomerForm({ ...customerForm, marketing_opt_in: e.target.checked })}
            />
            <span>Acepta recibir promociones y felicitaciones de cumpleaños</span>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.88rem', color: '#334155', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={Boolean(customerForm.privacy_notice_accepted)}
              onChange={(e) => setCustomerForm({ ...customerForm, privacy_notice_accepted: e.target.checked })}
            />
            <span>Confirmó aviso de privacidad (LFPDPPP)</span>
          </label>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '8px' }}>
            <Button variant="secondary" onClick={() => setIsCustomerModalOpen(false)}>
              Cancelar
            </Button>
            <Button
              variant="primary"
              disabled={createOrUpdateCustomerMutation.isPending || !customerForm.name.trim()}
              onClick={() => createOrUpdateCustomerMutation.mutate()}
            >
              {createOrUpdateCustomerMutation.isPending ? 'Guardando...' : 'Guardar Cliente'}
            </Button>
          </div>

          {editingCustomer && canManageSpecificCustomer(session, editingCustomer.origin_branch_id) && (() => {
            const activePhones = activeCustomerPhones(editingCustomer.phones);
            const expectedLast4 =
              editingCustomer.mobile_access?.phone_last4 ||
              phoneLast4(customerForm.phone) ||
              phoneLast4(activePhones[0]?.captured_number || activePhones[0]?.normalized_number);
            const isInactive = editingCustomer.status && editingCustomer.status !== 'active';
            const canResetHere = !isInactive && !editingCustomer.mobile_access?.linked_to_other && expectedLast4.length === 4;

            return (
              <div style={{ marginTop: '8px', paddingTop: '14px', borderTop: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700, fontSize: '0.92rem', color: '#0f172a' }}>
                    <KeyRound size={15} />
                    <span>Contraseña de app móvil</span>
                  </div>
                  <span style={{ fontSize: '0.76rem', fontWeight: 600, padding: '2px 8px', borderRadius: '9999px', background: editingCustomer.mobile_access?.has_password ? '#ecfdf5' : '#f1f5f9', color: editingCustomer.mobile_access?.has_password ? '#065f46' : '#475569' }}>
                    {editingCustomer.mobile_access?.linked_to_other
                      ? 'Teléfono ligado a otro duplicado'
                      : editingCustomer.mobile_access?.has_password
                        ? 'Acceso móvil activo'
                        : 'Sin contraseña móvil'}
                  </span>
                </div>

                {editingCustomer.mobile_access?.has_identity &&
                  editingCustomer.mobile_access.phone_last4 &&
                  phoneLast4(customerForm.phone) !== editingCustomer.mobile_access.phone_last4 && (
                    <div style={{ background: '#eff6ff', border: '1px solid #bfdbfe', color: '#1e40af', padding: '8px 12px', borderRadius: '8px', fontSize: '0.8rem' }}>
                      Acceso móvil vinculado al teléfono terminado en ****{editingCustomer.mobile_access.phone_last4}.
                    </div>
                  )}

                {resetStatusMsg && (
                  <div role="status" style={{ background: '#ecfdf5', border: '1px solid #a7f3d0', color: '#065f46', padding: '8px 12px', borderRadius: '8px', fontSize: '0.84rem' }}>
                    {resetStatusMsg}
                  </div>
                )}

                {resetErrorMsg && (
                  <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '8px 12px', borderRadius: '8px', fontSize: '0.84rem' }}>
                    {resetErrorMsg}
                  </div>
                )}

                {!canResetHere ? (
                  <p style={{ margin: 0, fontSize: '0.82rem', color: '#64748b' }}>
                    {isInactive
                      ? 'Cliente inactivo: no se permite restablecer su contraseña.'
                      : editingCustomer.mobile_access?.linked_to_other
                        ? 'El teléfono principal pertenece a la cuenta móvil de otro registro duplicado. Fusiónalos primero.'
                        : 'Guarda un teléfono móvil de 10 dígitos para habilitar el restablecimiento.'}
                  </p>
                ) : (
                  <>
                    <label style={{ display: 'grid', gap: '4px' }}>
                      <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>
                        Nueva contraseña móvil (6 caracteres)
                      </span>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                        <Input
                          type={showResetPassword ? 'text' : 'password'}
                          minLength={6}
                          maxLength={6}
                          autoComplete="new-password"
                          value={resetPasswordValue}
                          onChange={(e) => setResetPasswordValue(e.target.value)}
                          placeholder="Exactamente 6 caracteres"
                          style={{ flex: 1 }}
                        />
                        <Button
                          variant="secondary"
                          type="button"
                          onClick={() => setShowResetPassword((prev) => !prev)}
                          aria-label={showResetPassword ? 'Ocultar contraseña móvil' : 'Mostrar contraseña móvil'}
                          style={{ padding: '8px 10px' }}
                        >
                          {showResetPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                        </Button>
                      </div>
                    </label>

                    <label style={{ display: 'grid', gap: '4px' }}>
                      <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>
                        Confirmar últimos 4 dígitos del teléfono ({expectedLast4})
                      </span>
                      <Input
                        maxLength={4}
                        value={resetConfirmLast4}
                        onChange={(e) => setResetConfirmLast4(e.target.value)}
                        placeholder={`Escribe ${expectedLast4}`}
                      />
                    </label>

                    <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                      <Button
                        variant="secondary"
                        type="button"
                        disabled={
                          resetMobilePasswordMutation.isPending ||
                          !canSubmitPasswordReset(resetPasswordValue, resetConfirmLast4, expectedLast4)
                        }
                        onClick={() => resetMobilePasswordMutation.mutate()}
                      >
                        {resetMobilePasswordMutation.isPending ? 'Aplicando...' : 'Restablecer contraseña'}
                      </Button>
                    </div>
                  </>
                )}
              </div>
            );
          })()}
        </div>
      </Modal>

      <Modal
        isOpen={Boolean(deletingCustomer)}
        onClose={() => setDeletingCustomer(null)}
        title={`Eliminar Cliente · ${deletingCustomer?.name || ''}`}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', paddingTop: '8px' }}>
          {deleteError && (
            <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '10px', fontSize: '0.85rem' }}>
              {deleteError}
            </div>
          )}
          <p style={{ margin: 0, color: '#334155', fontSize: '0.92rem', lineHeight: 1.5 }}>
            ¿Seguro que deseas eliminar permanentemente a <strong>{deletingCustomer?.name}</strong>?
            Se eliminarán sus teléfonos, domicilios, datos fiscales y cualquier cuenta móvil vinculada a este registro.
          </p>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '8px' }}>
            <Button variant="secondary" onClick={() => setDeletingCustomer(null)}>
              Cancelar
            </Button>
            <Button
              variant="danger"
              disabled={deleteCustomerMutation.isPending}
              onClick={() => deleteCustomerMutation.mutate()}
            >
              {deleteCustomerMutation.isPending ? 'Eliminando...' : 'Confirmar eliminación'}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        isOpen={Boolean(mergingTarget)}
        onClose={() => setMergingTarget(null)}
        size="lg"
        title={`Fusionar Duplicados · ${mergingTarget?.name || ''}`}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', paddingTop: '8px' }}>
          {mergeError && (
            <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '10px', fontSize: '0.85rem' }}>
              {mergeError}
            </div>
          )}

          {mergingTarget && (() => {
            const activeTargetPhone = activeCustomerPhones(mergingTarget.phones)[0];
            return (
              <div style={{ background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: '10px', padding: '12px 14px', fontSize: '0.88rem', color: '#065f46' }}>
                <strong>Destino que se conserva:</strong> {mergingTarget.name} · Tel:{' '}
                {formatTenDigitPhone(
                  activeTargetPhone?.captured_number || activeTargetPhone?.normalized_number,
                ) || 'Sin teléfono'}{' '}
                ({mergingTarget.order_summary?.order_count || 0} pedidos)
              </div>
            );
          })()}

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>
              Buscar clientes duplicados a absorber
            </span>
            <Input
              value={mergeSearch}
              onChange={(e) => setMergeSearch(e.target.value)}
              placeholder="Buscar por nombre, teléfono o correo..."
            />
          </label>

          <div style={{ border: '1px solid #e2e8f0', borderRadius: '10px', maxHeight: '220px', overflowY: 'auto', padding: '6px' }}>
            {isSearchingMergeCandidates ? (
              <p style={{ margin: '12px', fontSize: '0.85rem', color: '#64748b' }}>Buscando clientes...</p>
            ) : mergeCandidates.length === 0 ? (
              <p style={{ margin: '12px', fontSize: '0.85rem', color: '#64748b' }}>
                No se encontraron otros clientes con ese criterio.
              </p>
            ) : (
              mergeCandidates.map((candidate) => {
                const activeCandidatePhone = activeCustomerPhones(candidate.phones)[0];
                const candidatePhone = formatTenDigitPhone(
                  activeCandidatePhone?.captured_number || activeCandidatePhone?.normalized_number,
                );
                const candidateManageable = canManageSpecificCustomer(session, candidate.origin_branch_id);
                const checked = selectedSourceIds.includes(candidate.id);
                return (
                  <label
                    key={candidate.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: '10px',
                      padding: '8px 10px',
                      borderRadius: '8px',
                      cursor: candidateManageable ? 'pointer' : 'not-allowed',
                      opacity: candidateManageable ? 1 : 0.55,
                      background: checked ? '#eff6ff' : 'transparent',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <input
                        type="checkbox"
                        disabled={!candidateManageable}
                        checked={checked}
                        onChange={(e) => toggleMergeSource(candidate.id, e.target.checked)}
                      />
                      <div>
                        <div style={{ fontWeight: 600, fontSize: '0.88rem', color: '#0f172a' }}>
                          {candidate.name}
                        </div>
                        <div style={{ fontSize: '0.78rem', color: '#64748b' }}>
                          {candidatePhone || 'Sin tel.'} ·{' '}
                          {candidate.origin_branch_id
                            ? branchNameMap.get(candidate.origin_branch_id) || 'Sucursal'
                            : 'Corporativo'}{' '}
                          · {candidate.order_summary?.order_count || 0} pedidos
                          {!candidateManageable ? ' (Sin permiso en esta sucursal)' : ''}
                        </div>
                      </div>
                    </div>
                  </label>
                );
              })
            )}
          </div>

          {mergePreview && mergePreviewKey === currentMergeKey && (
            <div style={{ background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '10px', padding: '12px 14px', fontSize: '0.84rem', color: '#1e293b' }}>
              <div style={{ fontWeight: 700, marginBottom: '6px' }}>Vista previa de consolidación</div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '6px' }}>
                <span>Pedidos a reasignar: <strong>{mergePreview.moved.orders}</strong></span>
                <span>Entregas a reasignar: <strong>{mergePreview.moved.delivery_assignments}</strong></span>
                <span>Solicitudes públicas: <strong>{mergePreview.moved.public_order_intents}</strong></span>
                <span>Teléfonos nuevos: <strong>{mergePreview.moved.phones}</strong></span>
                <span>Domicilios a mover: <strong>{mergePreview.moved.addresses}</strong></span>
                <span>Perfil fiscal movido: <strong>{mergePreview.moved.tax_profiles}</strong></span>
                <span>Accesos móviles transferidos: <strong>{mergePreview.moved.mobile_identities_transferred}</strong></span>
                <span>Accesos móviles duplicados desactivados: <strong>{mergePreview.moved.mobile_identities_deactivated}</strong></span>
              </div>
              {mergePreview.filled_fields.length > 0 && (
                <div style={{ marginTop: '6px', color: '#475569' }}>
                  Campos vacíos completados en destino: <strong>{mergePreview.filled_fields.join(', ')}</strong>
                </div>
              )}
              <div style={{ marginTop: '6px', color: '#64748b', fontSize: '0.8rem' }}>
                Los pedidos históricos conservan intactos el nombre y domicilio originales de captura.
              </div>
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '8px', flexWrap: 'wrap' }}>
            <Button variant="secondary" onClick={() => setMergingTarget(null)}>
              Cancelar
            </Button>
            <Button
              variant="secondary"
              disabled={selectedSourceIds.length === 0 || previewMergeMutation.isPending}
              onClick={() => previewMergeMutation.mutate()}
            >
              {previewMergeMutation.isPending ? 'Calculando...' : 'Ver vista previa'}
            </Button>
            <Button
              variant="primary"
              disabled={
                !mergePreview ||
                mergePreviewKey !== currentMergeKey ||
                confirmMergeMutation.isPending
              }
              onClick={() => confirmMergeMutation.mutate()}
            >
              {confirmMergeMutation.isPending ? 'Fusionando...' : 'Confirmar fusión'}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        isOpen={Boolean(activeAddressCustomer)}
        onClose={() => setActiveAddressCustomer(null)}
        title={`Domicilio de Entrega · ${activeAddressCustomer?.name || ''}`}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', paddingTop: '8px' }}>
          {formError && (
            <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '10px', fontSize: '0.85rem' }}>
              {formError}
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Alias (Ej. Casa, Oficina)</span>
              <Input
                value={addressForm.alias}
                onChange={(e) => setAddressForm({ ...addressForm, alias: e.target.value })}
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Código Postal</span>
              <Input
                value={addressForm.postal_code}
                onChange={(e) => setAddressForm({ ...addressForm, postal_code: e.target.value })}
                placeholder="82000"
              />
            </label>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr', gap: '10px' }}>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Calle *</span>
              <Input
                value={addressForm.street}
                onChange={(e) => setAddressForm({ ...addressForm, street: e.target.value })}
                placeholder="Av. Principal"
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Núm. Exterior *</span>
              <Input
                value={addressForm.exterior_number}
                onChange={(e) => setAddressForm({ ...addressForm, exterior_number: e.target.value })}
                placeholder="123"
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Núm. Interior</span>
              <Input
                value={addressForm.interior_number}
                onChange={(e) => setAddressForm({ ...addressForm, interior_number: e.target.value })}
                placeholder="4B"
              />
            </label>
          </div>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Colonia / Fraccionamiento *</span>
            <Input
              value={addressForm.neighborhood}
              onChange={(e) => setAddressForm({ ...addressForm, neighborhood: e.target.value })}
              placeholder="Centro"
            />
          </label>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Ciudad / Municipio</span>
              <Input
                value={addressForm.city}
                onChange={(e) => setAddressForm({ ...addressForm, city: e.target.value, municipality: e.target.value })}
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Estado</span>
              <Input
                value={addressForm.state}
                onChange={(e) => setAddressForm({ ...addressForm, state: e.target.value })}
              />
            </label>
          </div>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Referencias de Entrega</span>
            <Input
              value={addressForm.notes}
              onChange={(e) => setAddressForm({ ...addressForm, notes: e.target.value })}
              placeholder="Portón blanco frente al parque..."
            />
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer', marginTop: '6px' }}>
            <input
              type="checkbox"
              checked={addressForm.is_default}
              onChange={(e) => setAddressForm({ ...addressForm, is_default: e.target.checked })}
              style={{ width: '16px', height: '16px' }}
            />
            <span style={{ fontSize: '0.9rem', color: '#334155', fontWeight: 600 }}>
              Marcar como domicilio predeterminado
            </span>
          </label>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '16px' }}>
            <Button variant="secondary" onClick={() => setActiveAddressCustomer(null)}>
              Cancelar
            </Button>
            <Button
              variant="primary"
              disabled={saveAddressMutation.isPending || !addressForm.street.trim() || !addressForm.exterior_number.trim()}
              onClick={() => saveAddressMutation.mutate()}
            >
              {saveAddressMutation.isPending ? 'Guardando...' : 'Guardar Domicilio'}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        isOpen={Boolean(activeTaxCustomer)}
        onClose={() => setActiveTaxCustomer(null)}
        title={`Datos Fiscales CFDI · ${activeTaxCustomer?.name || ''}`}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', paddingTop: '8px' }}>
          {formError && (
            <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '10px', fontSize: '0.85rem' }}>
              {formError}
            </div>
          )}

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Razón Social / Nombre Fiscal *</span>
            <Input
              value={taxForm.legal_name}
              onChange={(e) => setTaxForm({ ...taxForm, legal_name: e.target.value })}
              placeholder="Ej. JUAN PEREZ GONZALEZ"
            />
          </label>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>RFC *</span>
              <Input
                value={taxForm.tax_id}
                onChange={(e) => setTaxForm({ ...taxForm, tax_id: e.target.value.toUpperCase() })}
                placeholder="XAXX010101000"
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Código Postal Fiscal *</span>
              <Input
                value={taxForm.fiscal_postal_code}
                onChange={(e) => setTaxForm({ ...taxForm, fiscal_postal_code: e.target.value })}
                placeholder="82000"
              />
            </label>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Régimen Fiscal (Clave SAT)</span>
              <Input
                value={taxForm.tax_regime}
                onChange={(e) => setTaxForm({ ...taxForm, tax_regime: e.target.value })}
                placeholder="612 - Personas Físicas con Actividades Empresariales"
              />
            </label>
            <label style={{ display: 'grid', gap: '4px' }}>
              <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Uso de CFDI</span>
              <Input
                value={taxForm.cfdi_use}
                onChange={(e) => setTaxForm({ ...taxForm, cfdi_use: e.target.value })}
                placeholder="G03 - Gastos en general"
              />
            </label>
          </div>

          <label style={{ display: 'grid', gap: '4px' }}>
            <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#334155' }}>Correo para Envío de Facturas</span>
            <Input
              value={taxForm.billing_email}
              onChange={(e) => setTaxForm({ ...taxForm, billing_email: e.target.value })}
              placeholder="facturacion@empresa.com"
            />
          </label>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '16px' }}>
            <Button variant="secondary" onClick={() => setActiveTaxCustomer(null)}>
              Cancelar
            </Button>
            <Button
              variant="primary"
              disabled={saveTaxMutation.isPending || !taxForm.legal_name.trim() || !taxForm.tax_id.trim() || !taxForm.fiscal_postal_code.trim()}
              onClick={() => saveTaxMutation.mutate()}
            >
              {saveTaxMutation.isPending ? 'Guardando...' : 'Guardar Datos Fiscales'}
            </Button>
          </div>
        </div>
      </Modal>
      <BirthdayPolicyModal
        isOpen={isBirthdayPolicyModalOpen}
        onClose={() => setIsBirthdayPolicyModalOpen(false)}
        onSaved={() => {
          setDirectoryNotice('Política de cortesía de cumpleaños actualizada.');
          void queryClient.invalidateQueries({ queryKey: ['admin_customer_birthdays'] });
        }}
      />
    </div>
  );
};

export default CustomersList;

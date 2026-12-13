export interface AdminSessionLike {
  permissions?: string[];
  admin_capabilities?: Record<string, boolean>;
  active_branch?: { id: string } | null;
  scope?: { level?: string; allowed_branch_ids?: string[] };
}

export interface CustomerFormState {
  name: string;
  email: string;
  phone: string;
  birthday_day: string;
  birthday_month: string;
  birthday_year: string;
  branch_id: string;
  marketing_opt_in?: boolean;
  privacy_notice_accepted?: boolean;
}

export interface CustomerDeleteCandidate {
  has_operational_history?: boolean;
  order_summary?: { order_count?: number | null } | null;
}

export function formatTenDigitPhone(raw?: string | null): string {
  const digits = String(raw || '').replace(/\D/g, '');
  if (!digits) return '';
  if (digits.length === 12 && digits.startsWith('52')) return digits.slice(2);
  return digits;
}

export function phoneLast4(raw?: string | null): string {
  const digits = formatTenDigitPhone(raw);
  return digits.length >= 4 ? digits.slice(-4) : '';
}

export function canSubmitPasswordReset(
  password: string,
  confirmLast4: string,
  expectedLast4: string,
): boolean {
  const expected = expectedLast4.trim();
  return password.length === 6 && expected.length === 4 && confirmLast4.trim() === expected;
}

export function canDeleteCustomerRow(customer: CustomerDeleteCandidate): boolean {
  return !(
    customer.has_operational_history === true ||
    Number(customer.order_summary?.order_count || 0) > 0
  );
}

export function canManageCustomers(session: AdminSessionLike | null | undefined): boolean {
  return session?.admin_capabilities?.['customers.manage'] === true;
}

export function canManageSpecificCustomer(
  session: AdminSessionLike | null | undefined,
  originBranchId: string | null | undefined,
): boolean {
  if (!canManageCustomers(session)) return false;
  if (session?.admin_capabilities?.['customers.manage.organization'] === true) return true;
  if (!originBranchId) return false;
  if (session?.active_branch?.id) return session.active_branch.id === originBranchId;
  return Boolean(session?.scope?.allowed_branch_ids?.includes(originBranchId));
}

export function canEditSpecificCustomer(
  session: AdminSessionLike | null | undefined,
  originBranchId: string | null | undefined,
): boolean {
  if (!session) return false;
  const caps = session.admin_capabilities;
  if (caps && 'customers.edit' in caps) {
    const canEdit = caps['customers.edit'] === true || caps['customers.manage'] === true;
    if (!canEdit) return false;
    if (caps['customers.edit.organization'] === true || caps['customers.manage.organization'] === true) {
      return true;
    }
    if (!originBranchId) return false;
    if (session.active_branch?.id) return session.active_branch.id === originBranchId;
    return Boolean(session.scope?.allowed_branch_ids?.includes(originBranchId));
  }
  if (Array.isArray(session.permissions)) {
    const hasEditPerm =
      session.permissions.includes('orders.create') ||
      session.permissions.includes('customers.manage') ||
      session.permissions.includes('admin.manage') ||
      session.permissions.includes('catalog.manage');
    if (!hasEditPerm) return false;
  }
  if (
    session.scope?.level === 'organization' ||
    caps?.['customers.manage.organization'] === true
  ) {
    return true;
  }
  if (!originBranchId) return false;
  if (session.active_branch?.id) return session.active_branch.id === originBranchId;
  return Boolean(session.scope?.allowed_branch_ids?.includes(originBranchId));
}

export interface UpdateCustomerPayloadOptions {
  initialPhone?: string;
  canEditPhone?: boolean;
  isGlobalCustomer?: boolean;
}

export function buildUpdateCustomerPayload(
  form: CustomerFormState,
  fallbackBranchId?: string,
  options?: UpdateCustomerPayloadOptions,
): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    name: form.name.trim(),
    birthday_day: form.birthday_day ? Number(form.birthday_day) : null,
    birthday_month: form.birthday_month ? Number(form.birthday_month) : null,
    birthday_year: form.birthday_year ? Number(form.birthday_year) : null,
    email: form.email.trim() || null,
    branch_id: options?.isGlobalCustomer ? undefined : form.branch_id || fallbackBranchId || undefined,
  };
  if (form.marketing_opt_in !== undefined) {
    payload.marketing_opt_in = form.marketing_opt_in;
  }
  if (form.privacy_notice_accepted === true) {
    payload.privacy_notice_accepted = true;
  }
  const normalizedPhone = formatTenDigitPhone(form.phone);
  const phoneDirty =
    options?.initialPhone === undefined ||
    normalizedPhone !== formatTenDigitPhone(options.initialPhone);
  if (normalizedPhone && options?.canEditPhone !== false && phoneDirty) {
    payload.phone = normalizedPhone;
  }
  return payload;
}

export function mapCustomerAdminError(err: unknown): string {
  const code =
    err && typeof err === 'object' && 'code' in err ? String((err as { code?: unknown }).code || '') : '';
  const messages: Record<string, string> = {
    customer_has_history:
      'No se puede eliminar porque el cliente tiene pedidos, entregas o solicitudes registradas.',
    confirmation_mismatch: 'Los últimos 4 dígitos del teléfono no coinciden.',
    mobile_password_policy: 'La contraseña móvil debe tener exactamente 6 caracteres.',
    mobile_identity_belongs_to_other_customer:
      'Este teléfono ya está vinculado a la cuenta móvil de otro cliente duplicado. Fusiónalos primero o edita el otro registro.',
    customer_phone_required:
      'El cliente necesita un teléfono móvil activo de 10 dígitos para restablecer su acceso.',
    customer_phone_already_exists: 'Ya existe un cliente activo registrado con ese número de celular.',
    customer_birthday_requires_phone:
      'No se puede guardar fecha de cumpleaños sin un número de celular activo.',
    birthday_policy_invalid: 'La configuración de cortesía de cumpleaños tiene valores inválidos.',
    birthday_courtesy_already_redeemed: 'Este cliente ya utilizó su cortesía de cumpleaños este año.',
    customer_inactive: 'El cliente está inactivo y no admite esta operación.',
    invalid_customer_status: 'Estado de cliente inválido.',
    mobile_phone_in_use: 'Ese teléfono ya pertenece a otra cuenta móvil.',
    permission_denied: 'No tienes permisos de administrador o gerente para gestionar este cliente.',
  };
  if (code && messages[code]) return messages[code];
  if (err instanceof Error && err.message) return err.message;
  if (err && typeof err === 'object' && 'message' in err) {
    return String((err as { message?: unknown }).message || 'No se pudo completar la operación.');
  }
  return 'No se pudo completar la operación.';
}

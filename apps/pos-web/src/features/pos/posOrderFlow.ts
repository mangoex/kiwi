/**
 * Pure domain-free helpers for POS-ORDER-CRM-001 3-modality order capture,
 * 10-digit phone lookup normalization, delivery cash change preview,
 * pickup time validation, and recent order repetition.
 * Financial totals and discounts remain computed strictly by Python.
 */

export type PosOrderMode = 'delivery' | 'takeout' | 'dine-in';

export interface OneOffDeliveryAddress {
  alias?: string;
  street: string;
  exterior_number: string;
  interior_number?: string;
  neighborhood: string;
  cross_streets?: string;
  references?: string;
  delivery_instructions?: string;
  latitude?: number | null;
  longitude?: number | null;
}

export interface PosBirthdayPolicy {
  organization_id: string;
  enabled: boolean;
  window_mode: 'day' | 'week' | 'month';
  benefit_type: 'percent' | 'fixed' | 'courtesy' | 'product';
  benefit_value: string;
  benefit_product_id: string | null;
  benefit_description: string;
  requires_supervisor: boolean;
  updated_by_user_id?: string | null;
  updated_at?: string | null;
}

export interface PosBirthdayStatus {
  eligible: boolean;
  reason: 'eligible' | 'policy_disabled' | 'no_birthday' | 'outside_window' | 'already_redeemed';
  in_window: boolean;
  already_redeemed: boolean;
  redemption_year: number;
  redeemed_order_id: string | null;
  policy: PosBirthdayPolicy;
}

export interface PosRecentOrderLine {
  product_id: string;
  product_name: string;
  quantity: number;
  notes?: string | null;
  modifiers?: Array<{
    option_id: string;
    option_name: string;
    price_delta_cents: number;
    text?: string;
  }>;
  available_in_branch: boolean;
  current_unit_price_cents: number | null;
  unavailable_reason?: string | null;
}

export interface PosRecentOrder {
  order_id: string;
  folio: string;
  created_at: string;
  order_type: string;
  status: string;
  branch_id: string;
  branch_name: string;
  lines: PosRecentOrderLine[];
}

export function normalizeTenDigitPhone(raw: string): string {
  const digits = String(raw || '').replace(/\D/g, '');
  if (digits.length === 12 && digits.startsWith('52')) {
    return digits.slice(2);
  }
  if (digits.length === 10) {
    return digits;
  }
  return '';
}

export function shouldShowClosingActions({
  cartLength,
  editingOrder,
}: {
  cartLength: number;
  editingOrder: boolean;
}): boolean {
  return editingOrder || cartLength > 0;
}

export function getOrderFlowStage({
  modeSelected,
  editingOrder,
  cartLength,
}: {
  modeSelected: boolean;
  editingOrder: boolean;
  cartLength: number;
}): 'choose_mode' | 'capture' {
  if (editingOrder || modeSelected || cartLength > 0) {
    return 'capture';
  }
  return 'choose_mode';
}

export function isValidPickupTime(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return true;
  return /^([01]\d|2[0-3]):[0-5]\d$/.test(trimmed);
}

export function parseDeliveryCashTenderCents(raw: string): number | null {
  const normalized = raw.trim().replace(',', '.');
  if (!normalized || !/^\d{1,10}(?:\.\d{1,2})?$/.test(normalized)) {
    return null;
  }
  const [whole, frac = ''] = normalized.split('.');
  const centsStr = `${whole}${frac.padEnd(2, '0')}`;
  const value = Number(centsStr);
  if (!Number.isSafeInteger(value) || value <= 0) {
    return null;
  }
  return value;
}

export function formatDeliveryChangePreview(
  rawTender: string,
  totalCents: number,
): {
  valid: boolean;
  tenderCents: number | null;
  changeCents: number | null;
  error: string | null;
} {
  const trimmed = rawTender.trim();
  if (!trimmed) {
    return { valid: true, tenderCents: null, changeCents: null, error: null };
  }
  const tenderCents = parseDeliveryCashTenderCents(trimmed);
  if (tenderCents === null) {
    return {
      valid: false,
      tenderCents: null,
      changeCents: null,
      error: 'Captura un monto válido en efectivo (máximo 2 decimales).',
    };
  }
  if (tenderCents < totalCents) {
    return {
      valid: false,
      tenderCents,
      changeCents: null,
      error: 'El efectivo a recibir no puede ser menor al total del pedido.',
    };
  }
  return {
    valid: true,
    tenderCents,
    changeCents: tenderCents - totalCents,
    error: null,
  };
}

export function canSwitchOrderModePreservingCart(): boolean {
  return true;
}

export function resetFieldsOnOrderModeChange<TPaymentMethod extends string>(
  nextMode: PosOrderMode,
  current: {
    paymentMethod: TPaymentMethod | null;
    isScheduled: boolean;
    deliveryCashTender: string;
    deliveryAddressOverride: OneOffDeliveryAddress | null;
    selectedDriverId: string;
    estimatedPickupTime: string;
  },
): {
  orderType: PosOrderMode;
  paymentMethod: TPaymentMethod | null;
  isScheduled: boolean;
  deliveryCashTender: string;
  deliveryAddressOverride: OneOffDeliveryAddress | null;
  selectedDriverId: string;
  estimatedPickupTime: string;
} {
  return {
    orderType: nextMode,
    paymentMethod: nextMode === 'takeout' ? null : current.paymentMethod,
    isScheduled: nextMode === 'dine-in' ? false : current.isScheduled,
    deliveryCashTender: nextMode === 'delivery' ? current.deliveryCashTender : '',
    deliveryAddressOverride: nextMode === 'delivery' ? current.deliveryAddressOverride : null,
    selectedDriverId: nextMode === 'delivery' ? current.selectedDriverId : '',
    estimatedPickupTime: nextMode === 'takeout' ? current.estimatedPickupTime : '',
  };
}

export function mapRecentOrderToCart(
  recentOrder: PosRecentOrder,
  catalogById: Map<string, { id: string; name: string; price_cents: number }>,
): {
  available: PosRecentOrderLine[];
  unavailable: PosRecentOrderLine[];
} {
  const available: PosRecentOrderLine[] = [];
  const unavailable: PosRecentOrderLine[] = [];
  for (const line of recentOrder.lines) {
    if (line.available_in_branch && catalogById.has(line.product_id)) {
      available.push(line);
    } else {
      unavailable.push(line);
    }
  }
  return { available, unavailable };
}

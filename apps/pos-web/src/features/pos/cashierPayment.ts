/** Pending command receipt, not a draft sale. Freeze the body before any network write. */
export const CASHIER_PAYMENT_STORAGE_KEY = 'pos_cashier_payment_v1';
export const PAYMENT_METHOD_VALUES = ['cash', 'debit_card', 'credit_card', 'transfer'] as const;
export type PaymentMethod = (typeof PAYMENT_METHOD_VALUES)[number];
export const MAX_PAYMENT_LEGS = 10;

export interface PaymentLeg {
  method: PaymentMethod;
  amount_cents: number;
}

export interface PaymentAttemptBodyV1 {
  amount_cents: number;
  method: string;
  register_id: string;
  received_cash?: string;
}

export interface PaymentAttemptBodyV2 {
  payments: PaymentLeg[];
  register_id: string;
  received_cash?: string;
}

export type PaymentAttempt =
  | {
    schema: 1;
    authority: string;
    orderId: string;
    key: string;
    body: PaymentAttemptBodyV1;
  }
  | {
    schema: 2;
    authority: string;
    orderId: string;
    key: string;
    body: PaymentAttemptBodyV2;
  };

type StorageAccess = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const METHOD_LABELS: Record<PaymentMethod, string> = {
  cash: 'Efectivo',
  debit_card: 'Débito',
  credit_card: 'Crédito',
  transfer: 'Transferencia',
};

function isSupportedPaymentMethod(value: unknown): value is PaymentMethod {
  return typeof value === 'string' && (PAYMENT_METHOD_VALUES as readonly string[]).includes(value);
}

export function parseMxnToCents(raw: string): number | null {
  const trimmed = raw.trim();
  const match = /^([0-9]{1,12})(?:[.,]([0-9]{1,2}))?$/.exec(trimmed);
  if (!match) return null;
  const pesos = Number(match[1]);
  const cents = Number((match[2] ?? '').padEnd(2, '0'));
  const total = pesos * 100 + cents;
  if (!Number.isSafeInteger(total) || total <= 0) return null;
  return total;
}

export function hasCashLeg(
  body: { method?: string | null; payments?: ReadonlyArray<{ method: string }> },
): boolean {
  if (Array.isArray(body.payments)) {
    return body.payments.some((leg) => leg.method === 'cash');
  }
  return body.method === 'cash';
}

function formatCentsSimple(cents: number): string {
  const whole = Math.trunc(cents / 100);
  const frac = String(cents % 100).padStart(2, '0');
  return `$${whole}.${frac}`;
}

export function paymentSummaryLabel(body: PaymentAttemptBodyV1 | PaymentAttemptBodyV2): string {
  if ('payments' in body) {
    return body.payments
      .map((leg) => `${METHOD_LABELS[leg.method] || leg.method} ${formatCentsSimple(leg.amount_cents)}`)
      .join(' + ');
  }
  return METHOD_LABELS[body.method as PaymentMethod] || body.method;
}

export function readPaymentAttempt(storage: StorageAccess): PaymentAttempt | null {
  const raw = storage.getItem(CASHIER_PAYMENT_STORAGE_KEY);
  if (raw === null) return null;
  if (raw.length > 5000) throw new Error('El intento de cobro guardado es inválido.');
  const value = JSON.parse(raw) as Partial<PaymentAttempt>;
  if (!value || typeof value !== 'object' || typeof value.authority !== 'string' || !value.authority
    || typeof value.orderId !== 'string' || !uuid.test(value.orderId)
    || typeof value.key !== 'string' || !uuid.test(value.key)
    || !value.body || typeof value.body !== 'object') {
    throw new Error('El intento de cobro guardado es inválido.');
  }
  if (value.schema === 1) {
    const body = value.body as Partial<PaymentAttemptBodyV1>;
    if (!Number.isSafeInteger(body.amount_cents) || (body.amount_cents ?? 0) <= 0
      || !isSupportedPaymentMethod(body.method)
      || typeof body.register_id !== 'string' || !body.register_id.trim()
      || (body.received_cash !== undefined && (typeof body.received_cash !== 'string' || !hasCashLeg(body)))) {
      throw new Error('El intento de cobro guardado es inválido.');
    }
    return value as PaymentAttempt;
  }
  if (value.schema === 2) {
    const body = value.body as Partial<PaymentAttemptBodyV2>;
    if (!Array.isArray(body.payments)
      || body.payments.length < 1 || body.payments.length > MAX_PAYMENT_LEGS
      || body.payments.some((leg) => !leg || typeof leg !== 'object'
        || !isSupportedPaymentMethod(leg.method)
        || !Number.isSafeInteger(leg.amount_cents) || leg.amount_cents <= 0)
      || typeof body.register_id !== 'string' || !body.register_id.trim()
      || (body.received_cash !== undefined && (typeof body.received_cash !== 'string' || !hasCashLeg(body)))) {
      throw new Error('El intento de cobro guardado es inválido.');
    }
    return value as PaymentAttempt;
  }
  throw new Error('El intento de cobro guardado es inválido.');
}

export function storePaymentAttempt(storage: StorageAccess, attempt: PaymentAttempt): void {
  if (readPaymentAttempt(storage)) throw new Error('Resuelve el cobro pendiente antes de iniciar otro.');
  storage.setItem(CASHIER_PAYMENT_STORAGE_KEY, JSON.stringify(attempt));
}

export function clearPaymentAttempt(storage: StorageAccess, expectedKey?: string): void {
  if (expectedKey && readPaymentAttempt(storage)?.key !== expectedKey) return;
  storage.removeItem(CASHIER_PAYMENT_STORAGE_KEY);
}

/** Only definite domain rejections allow a corrected intention. Conflicts stay recoverable. */
export function paymentWasDefinitelyRejected(error: unknown): boolean {
  if (!error || typeof error !== 'object' || !('code' in error)) return false;
  if ('operationalIntentPending' in error && error.operationalIntentPending === true) return false;
  return ['cash_received_invalid', 'cash_received_insufficient', 'payment_total_mismatch',
    'invalid_payment_method', 'invalid_payment_amount', 'invalid_payment_split',
    'register_id_required', 'cash_shift_not_open', 'order_already_closed', 'order_cancelled',
    'operational_command_terminal',
  ].includes(String(error.code));
}

export interface CashierPaymentResult {
  order_status: string;
  method?: string;
  amount_cents?: number;
  settlement_group_id?: string;
  is_mixed?: boolean;
  payments?: Array<{ id: string; method: string; amount_cents: number; status: string }>;
  cash_tender?: { received_cents: number; change_cents: number; shortfall_cents: number; can_confirm: boolean };
  already_confirmed?: true;
}

/** A competing confirmation requires authoritative reconciliation before releasing the receipt. */
export async function submitCashierPayment(
  request: <T>(endpoint: string, options?: RequestInit) => Promise<T>,
  orderId: string, options: RequestInit,
): Promise<CashierPaymentResult> {
  try {
    return await request<CashierPaymentResult>(`/orders/${orderId}/payments`, options);
  } catch (error) {
    if (!error || typeof error !== 'object' || !('code' in error)
      || error.code !== 'payment_already_confirmed') throw error;
    const detail = await request<{ id: string; payment_status: string; status: string }>(`/orders/${orderId}`);
    if (detail.id !== orderId || detail.payment_status !== 'CONFIRMED') throw error;
    return { order_status: detail.status, already_confirmed: true };
  }
}

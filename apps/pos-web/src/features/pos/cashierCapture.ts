/** Presentation/capture helpers. Prices, stock and payment calculations remain in Python. */
export function parseCartQuantity(text: string): number | null {
  if (!/^[0-9]+$/.test(text.trim())) return null;
  const value = Number(text.trim());
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

export function requiredGroupsFirst<T extends { minimum_selections: number }>(groups: readonly T[]): T[] {
  return [...groups].sort((left, right) => Number(right.minimum_selections > 0) - Number(left.minimum_selections > 0));
}

export function showsCheckoutPaymentMethods({
  orderType,
  isScheduled,
  editingOrder,
}: {
  orderType: string;
  isScheduled: boolean;
  editingOrder: boolean;
}): boolean {
  if (isScheduled || editingOrder) return false;
  return orderType === 'delivery' || orderType === 'dine-in';
}

export function requiresCheckoutPaymentMethod({
  orderType,
  isScheduled,
  editingOrder,
  immediateSplitActive,
}: {
  orderType: string;
  isScheduled: boolean;
  editingOrder: boolean;
  immediateSplitActive: boolean;
}): boolean {
  if (isScheduled || editingOrder || immediateSplitActive) return false;
  if (orderType === 'takeout') return false;
  return true;
}

export function nextCheckoutPaymentMethod<T extends string>(
  current: T | null,
  clicked: T,
  orderType: string,
): T | null {
  if (orderType === 'takeout' && current === clicked) return null;
  return clicked;
}

export function checkoutConfirmButtonLabel({
  checkoutState,
  editingOrder,
  isScheduled,
  immediateSplitActive,
  splitReady,
  paymentMethod,
  orderType,
  formattedTotal,
}: {
  checkoutState: string;
  editingOrder: boolean;
  isScheduled: boolean;
  immediateSplitActive: boolean;
  splitReady: boolean;
  paymentMethod: string | null;
  orderType: string;
  formattedTotal: string;
}): string {
  if (checkoutState === 'submitting') return 'Procesando…';
  if (editingOrder) return 'Guardar cambios sin confirmar pago';
  if (isScheduled) return `Guardar pedido programado · ${formattedTotal}`;
  if (immediateSplitActive) {
    return splitReady ? `Confirmar cobro mixto · ${formattedTotal}` : 'Completa el desglose de pago';
  }
  if (orderType === 'dine-in') {
    return paymentMethod ? `Confirmar cobro · ${formattedTotal}` : 'Selecciona un método de pago';
  }
  if (orderType === 'takeout') {
    return `Confirmar pedido · ${formattedTotal}`;
  }
  return paymentMethod ? `Confirmar pedido · ${formattedTotal}` : 'Selecciona un método de pago';
}

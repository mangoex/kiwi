import {
  extractShortOrderNumber,
  splitKitchenDataByArea,
  type TicketPrintData,
  type KitchenPrintData,
  type ReceiptLine,
  type PrintRoutingLookup,
} from './receiptFormatter';

export interface OrderLike {
  id?: string;
  folio: string;
  order_number?: string | number;
  created_at: string;
  total_cents: number;
  subtotal_cents?: number;
  tax_cents?: number;
  customer_label?: string | null;
  customer_name?: string | null;
  owner_name?: string | null;
  customer_phone?: string | null;
  delivery_address?: string | null;
  colonia?: string | null;
  delivery_notes?: string | null;
  service_type?: string | null;
  order_type?: string | null;
  driver_name?: string | null;
  estimated_pickup_time?: string | null;
  delivery_cash_tender_cents?: number | null;
  delivery_change_cents?: number | null;
  birthday_courtesy_applied?: boolean;
  birthday_discount_cents?: number | null;
  payments?: Array<{
    method: string;
    amount_cents: number;
    status?: string;
  }>;
  lines?: Array<{
    product_id?: string | null;
    productId?: string | null;
    sku?: string | null;
    category_id?: string | null;
    categoryId?: string | null;
    category_name?: string | null;
    categoryName?: string | null;
    quantity: number;
    product_name?: string;
    productName?: string;
    unit_price_cents?: number;
    line_total_cents?: number;
    total_cents?: number;
    line_notes?: string | null;
    station?: string | null;
    print_area?: string | null;
    printArea?: string | null;
    selected_modifiers?: Array<Record<string, unknown> | string>;
  }>;
}

export interface SessionLike {
  organization_id?: string;
  active_branch?: {
    id: string;
    name: string;
    timezone?: string;
    address?: string;
  } | null;
}

export function formatDateTimeMx(isoOrDate: string, timezone: string = 'America/Mazatlan'): string {
  try {
    const d = new Date(isoOrDate);
    if (isNaN(d.getTime())) return isoOrDate;
    return d.toLocaleString('es-MX', {
      timeZone: timezone,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: true,
    });
  } catch {
    return isoOrDate;
  }
}

export function getServiceTypeLabel(type: string | null | undefined): string {
  if (!type) return 'MOSTRADOR';
  switch (type.toLowerCase()) {
    case 'delivery':
    case 'a domicilio':
      return 'A DOMICILIO';
    case 'takeout':
    case 'para llevar':
    case 'pasa por el':
    case 'pasan por el':
      return 'PASA POR EL';
    case 'dine-in':
    case 'en sucursal':
    case 'comedor':
      return 'EN SUCURSAL';
    default:
      return type.toUpperCase();
  }
}

export function buildTicketPrintData(
  order: OrderLike,
  options?: {
    session?: SessionLike | null;
    cashTender?: { receivedCents: number; changeCents: number } | null;
    footerNotes?: string[];
  }
): TicketPrintData {
  const branchTimezone = options?.session?.active_branch?.timezone || 'America/Mazatlan';
  const formattedDate = formatDateTimeMx(order.created_at || new Date().toISOString(), branchTimezone);

  const lines: ReceiptLine[] = (order.lines || []).map((l) => {
    const name = l.product_name || l.productName || 'PRODUCTO';
    const total = l.line_total_cents ?? l.total_cents ?? 0;
    const modifiers: string[] = [];
    const appendModifier = (mod: Record<string, unknown> | string, depth = 0): void => {
      if (typeof mod === 'string') {
        if (mod) modifiers.push(depth > 0 ? `- ${mod}` : mod);
        return;
      }
      if (!mod || typeof mod !== 'object') return;
      const text = (mod.kitchen_text || mod.text || mod.name || mod.option_name || '') as string;
      if (text) modifiers.push(depth > 0 ? `- ${text}` : text);
      if (Array.isArray(mod.component_modifiers)) {
        for (const child of mod.component_modifiers as Array<Record<string, unknown> | string>) {
          appendModifier(child, depth + 1);
        }
      }
    };
    if (Array.isArray(l.selected_modifiers)) {
      for (const mod of l.selected_modifiers) {
        appendModifier(mod, 0);
      }
    }
    return {
      productId: l.product_id ?? l.productId ?? null,
      sku: l.sku ?? null,
      categoryId: l.category_id ?? l.categoryId ?? null,
      categoryName: l.category_name ?? l.categoryName ?? null,
      quantity: l.quantity,
      productName: name,
      unitPriceCents: l.unit_price_cents,
      totalCents: total,
      modifiers: modifiers.length > 0 ? modifiers : undefined,
      lineNotes: l.line_notes,
      station: l.station,
      printArea: l.print_area ?? l.printArea ?? null,
    };
  });

  const serviceLabel = getServiceTypeLabel(order.service_type || order.order_type);
  const shortOrder = extractShortOrderNumber(order.folio, order.order_number);
  const confirmedPayments = (order.payments || [])
    .filter((payment) => !payment.status || payment.status === 'CONFIRMED')
    .map((payment) => ({
      method: payment.method,
      amountCents: payment.amount_cents,
    }));
  const derivedCashTender =
    options?.cashTender ??
    (typeof order.delivery_cash_tender_cents === 'number' && order.delivery_cash_tender_cents > 0
      ? {
          receivedCents: order.delivery_cash_tender_cents,
          changeCents:
            typeof order.delivery_change_cents === 'number'
              ? order.delivery_change_cents
              : Math.max(0, order.delivery_cash_tender_cents - order.total_cents),
        }
      : null);

  return {
    folio: order.folio,
    orderNumber: shortOrder,
    createdAt: formattedDate,
    customerName: order.customer_label || order.customer_name || order.owner_name || 'PUBLICO GENERAL',
    customerPhone: order.customer_phone,
    driverName: order.driver_name,
    estimatedPickupTime: order.estimated_pickup_time || null,
    colonia: order.colonia || (order.delivery_address ? order.delivery_address.substring(0, 20) : null),
    zone: serviceLabel,
    serviceTypeLabel: serviceLabel,
    lines,
    subtotalCents: order.subtotal_cents,
    taxCents: order.tax_cents,
    birthdayDiscountCents:
      typeof order.birthday_discount_cents === 'number' && order.birthday_discount_cents > 0
        ? order.birthday_discount_cents
        : undefined,
    totalCents: order.total_cents,
    payments: confirmedPayments.length > 0 ? confirmedPayments : undefined,
    cashTender: derivedCashTender,
    footerNotes: options?.footerNotes,
  };
}

export function buildKitchenPrintData(
  order: OrderLike,
  options?: {
    session?: SessionLike | null;
    station?: string | null;
  }
): KitchenPrintData {
  const ticket = buildTicketPrintData(order, { session: options?.session });
  return {
    folio: ticket.folio,
    orderNumber: ticket.orderNumber,
    createdAt: ticket.createdAt,
    serviceTypeLabel: ticket.serviceTypeLabel,
    customerName: ticket.customerName,
    customerPhone: ticket.customerPhone,
    driverName: ticket.driverName,
    estimatedPickupTime: ticket.estimatedPickupTime || null,
    orderNotes: order.delivery_notes,
    station: options?.station,
    lines: ticket.lines,
  };
}

export function buildKitchenPrintJobsByArea(
  order: OrderLike,
  options?: {
    session?: SessionLike | null;
    routing?: PrintRoutingLookup | null;
    includeNonPrinting?: boolean;
  }
): KitchenPrintData[] {
  const baseKitchen = buildKitchenPrintData(order, { session: options?.session });
  return splitKitchenDataByArea(
    baseKitchen,
    options?.routing,
    Boolean(options?.includeNonPrinting)
  );
}

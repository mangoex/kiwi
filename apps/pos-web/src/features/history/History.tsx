import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Card, Modal } from '@restaurantos/ui';
import { ApiError, fetchApi, financialAccessForBranch } from '@restaurantos/api-client';
import OperationalHistory from './OperationalHistory';
import { Bell, Bike, Calendar, CalendarClock, ChefHat, ChevronRight, Clock, CreditCard, Pencil, Printer, ReceiptText, RefreshCcw, Search, X } from 'lucide-react';
import { usePosSession } from '../../session';
import { localDayUtcBounds } from '../reports/salesMonitorState';
import { localTodayIso, resolveSyncedHistoryDay, shouldApplyHistoryDayFilter } from './historyFilters';
import { CashierPaymentDialog } from '../pos/CashierPaymentDialog';
import { readPaymentAttempt } from '../pos/cashierPayment';
import { useCashierOrderRequest } from '../pos/useCashierOrderRequest';
import { cashierOrderActions } from '../pos/cashierOrderActions';
import { CashierOrderActionDialog, readPendingOrderAction } from '../pos/CashierOrderActionDialog';
import { ThermalReceiptModal, buildTicketPrintData, buildKitchenPrintData } from '../printing';

type PaymentMethod = 'cash' | 'debit_card' | 'credit_card' | 'transfer';
type RequestStatus = 'REQUESTED' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | 'APPLIED';

interface OrderAccount {
  id: string;
  branch_id: string;
  folio: string;
  status: string;
  payment_status?: 'PENDING' | 'CONFIRMED';
  total_cents: number;
  created_at: string;
  customer_label: string | null;
  service_type: string | null;
  register_code: string | null;
  cash_shift_id: string | null;
  reopen_eligible: boolean;
  active_reopen_request_status: RequestStatus | null;
  payment_method_intent?: PaymentMethod | null;
  driver_id?: string | null;
  driver_name?: string | null;
  settlement_eligible?: boolean;
  scheduled_for?: string | null;
}

interface OrderDetail extends OrderAccount {
  version: number;
  editable: boolean;
  edit_block_reason?: string | null;
  payment_method_intent?: PaymentMethod | null;
  estimated_pickup_time?: string | null;
  delivery_cash_tender_cents?: number | null;
  delivery_change_cents?: number | null;
  birthday_courtesy_applied?: boolean;
  birthday_discount_cents?: number | null;
  customer_phone?: string | null;
  delivery_address?: string | null;
  delivery_notes?: string | null;
  channel?: string | null;
  is_public_intent?: boolean;
  delivery_assignment?: {
    id: string;
    driver_id: string;
    driver_name_snapshot: string;
    status: string;
  } | null;
  lines: Array<{ id: string; product_id: string; product_name: string; quantity: number; unit_price_cents: number; line_total_cents: number; line_notes?: string | null; selected_modifiers?: Array<Record<string, unknown>> }>;
  production_tasks: Array<{ id: string; order_line_id: string; status: 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED'; quantity: number; product_name: string }>;
  payments: Array<{ id: string; method: string; status: string; amount_cents: number }>;
  sales_operation_snapshots?: Array<{ id: string; quality_status?: string; captured_at?: string }>;
  corrections: Array<{ id: string; request_id: string; folio: string; corrected_total_cents: number; settlement_delta_cents: number; currency: string; applied_at: string }>;
}

interface DeliveryDriver {
  id: string;
  name: string;
  phone: string;
  motorcycle_plate: string;
}

interface OrderAccountsResponse { items: OrderAccount[]; next_cursor: string | null }
interface DriverSettlementCandidate {
  id: string;
  name: string;
  status: string;
  eligible_order_count: number;
  eligible_total_cents: number;
}
interface DriverSettlementResult {
  id: string;
  driver_id: string;
  status: 'CONFIRMED';
  order_count: number;
  total_cents: number;
}
interface ReopenRequest {
  id: string;
  branch_id: string;
  order_id: string;
  status: RequestStatus;
  reason: string;
  evidence_refs: string[];
  decision_reason: string | null;
  requested_at: string;
  order_version_snapshot: number;
}
interface ReopenRequestsResponse { items: ReopenRequest[]; next_cursor: string | null }
interface CorrectionProduct { id: string; name: string; price_cents: number; status: string; is_available?: boolean }
interface CorrectionDraftLine {
  key: string;
  sourceLineId?: string;
  productId?: string;
  productName: string;
  quantity: number;
  originalQuantity?: number;
}
interface ProductionDisposition {
  source_line_id: string;
  source_task_id: string;
  quantity: number;
  disposition: 'waste' | 'recovery';
}

const PAYMENT_METHODS: Array<{ value: PaymentMethod; label: string; hint: string }> = [
  { value: 'cash', label: 'Efectivo', hint: 'Pago en caja' },
  { value: 'debit_card', label: 'Débito', hint: 'Tarjeta de débito' },
  { value: 'credit_card', label: 'Crédito', hint: 'Tarjeta de crédito' },
  { value: 'transfer', label: 'Transferencia', hint: 'Transferencia bancaria' },
];

const newIdempotencyKey = () => globalThis.crypto?.randomUUID?.() ?? `pco005-${Date.now()}-${Math.random().toString(36).slice(2)}`;
const requestSignature = (orderId: string, reason: string, evidence: string[]) => JSON.stringify({ orderId, reason: reason.trim(), evidence });
const decisionSignature = (requestId: string, decision: string, decisionReason: string) => JSON.stringify({ requestId, decision, decisionReason: decisionReason.trim() });
const correctionSignature = (requestId: string, version: number, lines: CorrectionDraftLine[], dispositions: ProductionDisposition[], method: PaymentMethod, evidence: string[], registerId: string | null) => JSON.stringify({ requestId, version, lines, dispositions, method, evidence, registerId });
const settlementSignature = (branchId: string, driverId: string, registerId: string, orderIds: string[]) => JSON.stringify({ branchId, driverId, registerId, orderIds: [...orderIds].sort() });

const getStatusConfig = (status: string) => {
  switch (status) {
    case 'PENDING': return { label: 'Por aceptar', bg: '#fef3c7', color: '#b45309', border: '#fde68a' };
    case 'PENDING_PAYMENT': return { label: 'Pendiente de pago', bg: '#fff7ed', color: '#c2410c', border: '#fed7aa' };
    case 'COMPLETED': case 'CLOSED': case 'CERRADO': return { label: 'Completado', bg: '#ecfdf5', color: '#059669', border: '#a7f3d0' };
    case 'ACCEPTED': return { label: 'Cocina pendiente', bg: '#f1f5f9', color: '#475569', border: '#e2e8f0' };
    case 'IN_PRODUCTION': case 'PREPARING': return { label: 'Preparando', bg: '#eff6ff', color: '#2563eb', border: '#bfdbfe' };
    case 'IN_DELIVERY': return { label: 'En reparto', bg: '#eff6ff', color: '#2563eb', border: '#bfdbfe' };
    case 'DELIVERED': return { label: 'Entregado', bg: '#ecfdf5', color: '#059669', border: '#a7f3d0' };
    case 'READY': return { label: 'Listo', bg: '#fef3c7', color: '#d97706', border: '#fde68a' };
    case 'CANCELLED': return { label: 'Cancelado', bg: '#fef2f2', color: '#dc2626', border: '#fecaca' };
    case 'SCHEDULED': return { label: 'Programado', bg: '#eff6ff', color: '#1d4ed8', border: '#bfdbfe' };
    default: return { label: status, bg: '#f1f5f9', color: '#475569', border: '#e2e8f0' };
  }
};
const getRequestStatusConfig = (status: RequestStatus | string) => {
  switch (status) {
    case 'REQUESTED': return { label: 'Pendiente de autorización', bg: '#fef3c7', color: '#b45309', border: '#fde68a' };
    case 'APPROVED': return { label: 'Aprobada (Lista para corrección)', bg: '#ecfdf5', color: '#059669', border: '#a7f3d0' };
    case 'REJECTED': return { label: 'Rechazada', bg: '#fef2f2', color: '#dc2626', border: '#fecaca' };
    case 'APPLIED': return { label: 'Aplicada', bg: '#eff6ff', color: '#2563eb', border: '#bfdbfe' };
    case 'EXPIRED': return { label: 'Expirada', bg: '#f1f5f9', color: '#64748b', border: '#e2e8f0' };
    default: return { label: status, bg: '#f1f5f9', color: '#475569', border: '#e2e8f0' };
  }
};
const getTypeLabel = (type?: string | null) => ({ 'dine-in': 'En sucursal', takeout: 'Para llevar', delivery: 'A domicilio' }[type || ''] || type || 'General');
const getCorrectionDeltaLabel = (deltaCents: number) => deltaCents > 0 ? 'Cargo adicional' : deltaCents < 0 ? 'Reembolso' : 'Conciliación sin diferencia';
const getScheduledUrgency = (scheduledFor?: string | null): 'overdue' | 'due_soon' | null => {
  if (!scheduledFor) return null;
  const diffMs = new Date(scheduledFor).getTime() - Date.now();
  if (diffMs < 0) return 'overdue';
  if (diffMs <= 30 * 60 * 1000) return 'due_soon';
  return null;
};

const History = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const linkedOrderId = searchParams.get('order_id');
  const linkedBranchId = searchParams.get('branch_id');
  const { hasPermission, session } = usePosSession();
  const canRequestReopen = hasPermission('orders.reopen.request');
  const canAuthorizeReopen = hasPermission('orders.reopen.authorize');
  const branchId = session?.active_branch?.id || '';
  const branchTimezone = session?.active_branch?.timezone || 'UTC';
  const configuredRegisterId = (localStorage.getItem('pos_register_id') || '').trim();
  const { request: requestOrder, authority: paymentAuthority, local: localOrders } =
    useCashierOrderRequest(branchId, session?.user.id || '', configuredRegisterId);
  const [orders, setOrders] = useState<OrderAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [day, setDay] = useState(() => localTodayIso(branchTimezone));
  const dayCustomizedRef = useRef(false);
  const previousTimezoneRef = useRef(branchTimezone);
  useEffect(() => {
    const previousTimezone = previousTimezoneRef.current;
    previousTimezoneRef.current = branchTimezone;
    setDay((currentDay) =>
      resolveSyncedHistoryDay({
        currentDay,
        previousTimezone,
        nextTimezone: branchTimezone,
        customized: dayCustomizedRef.current,
      }),
    );
  }, [branchTimezone]);
  const [cashShiftId, setCashShiftId] = useState('');
  const [registerCode, setRegisterCode] = useState('');
  const [serviceType, setServiceType] = useState('');
  const [driverId, setDriverId] = useState('');
  const [driverCandidates, setDriverCandidates] = useState<DriverSettlementCandidate[]>([]);
  const [driversLoading, setDriversLoading] = useState(false);
  const [driversError, setDriversError] = useState('');
  const [selectedSettlementOrderIds, setSelectedSettlementOrderIds] = useState<Set<string>>(new Set());
  const [settlementOpen, setSettlementOpen] = useState(false);
  const [settlementBusy, setSettlementBusy] = useState(false);
  const [settlementError, setSettlementError] = useState('');
  const [settlementResult, setSettlementResult] = useState<DriverSettlementResult | null>(null);
  const settlementKeyRef = useRef<{ signature: string; key: string } | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [selected, setSelected] = useState<OrderDetail | null>(null);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('cash');
  const [paymentOrder, setPaymentOrder] = useState<{ id: string; folio: string; method: string } | null>(null);
  const [listError, setListError] = useState('');
  const [detailError, setDetailError] = useState('');
  const [assignmentDrivers, setAssignmentDrivers] = useState<DeliveryDriver[]>([]);
  const [assignmentPickerOpen, setAssignmentPickerOpen] = useState(false);
  const [assignmentDriversLoading, setAssignmentDriversLoading] = useState(false);
  const [assignmentError, setAssignmentError] = useState('');
  const [selectedAssignmentDriverId, setSelectedAssignmentDriverId] = useState('');
  const [assignmentBusy, setAssignmentBusy] = useState(false);
  const [reopenReason, setReopenReason] = useState('');
  const [evidenceText, setEvidenceText] = useState('');
  const [reopenPending, setReopenPending] = useState(false);
  const [reopenError, setReopenError] = useState('');
  const [reprintMessage, setReprintMessage] = useState('');
  const [orderAction, setOrderAction] = useState<{ id: string; folio: string; command: string; label: string; paid: boolean } | null>(null);
  const printKeys = useRef(new Map<string, string>());
  const [printBusy, setPrintBusy] = useState(false);
  const [thermalOrder, setThermalOrder] = useState<OrderDetail | null>(null);
  const [accountTab, setAccountTab] = useState<'all' | 'scheduled'>('all');
  const [scheduledTotalCount, setScheduledTotalCount] = useState(0);
  const [scheduledDueCount, setScheduledDueCount] = useState(0);
  const [releasePending, setReleasePending] = useState(false);
  const [rescheduleOpen, setRescheduleOpen] = useState(false);
  const [rescheduleDate, setRescheduleDate] = useState('');
  const [rescheduleTime, setRescheduleTime] = useState('');
  const [rescheduleBusy, setRescheduleBusy] = useState(false);
  const [rescheduleError, setRescheduleError] = useState('');
  const [cancelScheduledBusy, setCancelScheduledBusy] = useState(false);

  const handleReprint = async (orderId: string) => {
    if (localOrders || !hasPermission('print.jobs.read') || !hasPermission('print.jobs.retry') || printBusy) return;
    setPrintBusy(true);
    try {
      const jobs = await fetchApi<Array<{ id: string; order_id: string; status: string }>>(`/print-jobs?branch_id=${encodeURIComponent(branchId)}`);
      const failed = jobs.filter((job) => job.order_id === orderId && job.status === 'FAILED');
      if (!failed.length) { setReprintMessage('No hay impresiones fallidas para reintentar. La cola no confirma impresión física.'); return; }
      if (!window.confirm(`Reintentar ${failed.length} impresión(es) fallida(s) de este pedido.`)) return;
      for (const job of failed) {
        const key = printKeys.current.get(job.id) || crypto.randomUUID();
        printKeys.current.set(job.id, key);
        await fetchApi(`/print-jobs/${job.id}/retry?branch_id=${encodeURIComponent(branchId)}`, { method: 'POST', headers: { 'Idempotency-Key': key } });
        printKeys.current.delete(job.id);
      }
      setReprintMessage('Reintento en cola. Todavía no se confirma impresión física.');
    } catch (reason) {
      setReprintMessage(reason instanceof Error ? reason.message : 'No se pudo confirmar el reintento.');
    } finally { setPrintBusy(false); }
  };
  const [showReopenHistory, setShowReopenHistory] = useState(false);
  const requestKeyRef = useRef<{ signature: string; key: string } | null>(null);
  const decisionKeysRef = useRef(new Map<string, { signature: string; key: string }>());
  const [requests, setRequests] = useState<ReopenRequest[]>([]);
  const [requestsCursor, setRequestsCursor] = useState<string | null>(null);
  const [requestsLoading, setRequestsLoading] = useState(false);
  const [requestsError, setRequestsError] = useState('');
  const [decisionReasonById, setDecisionReasonById] = useState<Record<string, string>>({});
  const [decisionPendingId, setDecisionPendingId] = useState<string | null>(null);
  const [correctionRequest, setCorrectionRequest] = useState<ReopenRequest | null>(null);
  const [correctionLines, setCorrectionLines] = useState<CorrectionDraftLine[]>([]);
  const [correctionProducts, setCorrectionProducts] = useState<CorrectionProduct[]>([]);
  const [correctionProductsLoading, setCorrectionProductsLoading] = useState(false);
  const [correctionProductId, setCorrectionProductId] = useState('');
  const [correctionSettlementMethod, setCorrectionSettlementMethod] = useState<PaymentMethod>('cash');
  const [correctionEvidenceText, setCorrectionEvidenceText] = useState('');
  const [correctionDispositions, setCorrectionDispositions] = useState<Record<string, 'waste' | 'recovery'>>({});
  const [correctionState, setCorrectionState] = useState<'editing' | 'submitting' | 'applied' | 'conflict' | 'error'>('editing');
  const [correctionError, setCorrectionError] = useState('');
  const [correctionRefreshWarning, setCorrectionRefreshWarning] = useState('');
  const correctionKeyRef = useRef<{ signature: string; key: string } | null>(null);
  const accountRequestSequence = useRef(0);

  const loadAccounts = useCallback(async (cursor: string | null = null, append = false) => {
    const sequence = ++accountRequestSequence.current;
    setLoading(true); setListError('');
    try {
      const params = new URLSearchParams({ limit: '25' });
      if (branchId) params.set('branch_id', branchId);
      if (accountTab === 'scheduled') params.set('status', 'SCHEDULED');
      if (shouldApplyHistoryDayFilter(accountTab, day)) {
        const bounds = localDayUtcBounds(day, branchTimezone);
        params.set('from_utc', bounds.fromUtc); params.set('to_utc', bounds.toUtc);
      }
      if (cashShiftId) params.set('cash_shift_id', cashShiftId);
      if (registerCode) params.set('register_code', registerCode);
      if (serviceType) params.set('service_type', serviceType);
      if (serviceType === 'delivery' && driverId) params.set('driver_id', driverId);
      const search = searchQuery.trim();
      if (search.length >= 2) params.set('q', search);
      if (cursor) params.set('cursor', cursor);
      const [data, pendingCounts] = await Promise.all([
        requestOrder<OrderAccountsResponse>(`/orders/accounts?${params.toString()}`, { headers: { 'Cache-Control': 'no-cache' } }),
        branchId
          ? fetchApi<{ scheduled_count?: number; scheduled_due_count?: number }>(
              `/orders/pending-count?branch_id=${encodeURIComponent(branchId)}`,
              { headers: { 'Cache-Control': 'no-cache' } },
            ).catch(() => null)
          : Promise.resolve(null),
      ]);
      if (sequence !== accountRequestSequence.current) return;
      if (pendingCounts) {
        if (typeof pendingCounts.scheduled_count === 'number') setScheduledTotalCount(pendingCounts.scheduled_count);
        if (typeof pendingCounts.scheduled_due_count === 'number') setScheduledDueCount(pendingCounts.scheduled_due_count);
      }
      setOrders((previous) => append ? [...previous, ...data.items] : data.items);
      if (!append) {
        const eligible = new Set(data.items.filter((item) => item.settlement_eligible).map((item) => item.id));
        setSelectedSettlementOrderIds((current) => new Set([...current].filter((id) => eligible.has(id))));
      }
      setNextCursor(data.next_cursor);
    } catch (reason) {
      if (sequence !== accountRequestSequence.current) return;
      setListError(reason instanceof ApiError ? reason.message : 'No fue posible cargar las cuentas.');
      if (!append) setOrders([]);
    } finally {
      if (sequence === accountRequestSequence.current) setLoading(false);
    }
  }, [accountTab, branchId, branchTimezone, cashShiftId, day, driverId, registerCode, searchQuery, serviceType, requestOrder]);

  useEffect(() => {
    if (serviceType !== 'delivery' || localOrders || !branchId) {
      setDriverCandidates([]); setDriversError(''); setDriversLoading(false); return;
    }
    let active = true;
    setDriversLoading(true); setDriversError('');
    requestOrder<DriverSettlementCandidate[]>(`/driver-cash-settlements/drivers?branch_id=${encodeURIComponent(branchId)}`)
      .then((rows) => { if (active) setDriverCandidates(rows); })
      .catch((reason) => { if (active) { setDriverCandidates([]); setDriversError(reason instanceof Error ? reason.message : 'No fue posible cargar repartidores.'); } })
      .finally(() => { if (active) setDriversLoading(false); });
    return () => { active = false; };
  }, [branchId, localOrders, requestOrder, serviceType]);

  const loadRequests = useCallback(async (cursor: string | null = null, append = false) => {
    if (!canAuthorizeReopen || localOrders) return;
    setRequestsLoading(true); setRequestsError('');
    const params = new URLSearchParams({ limit: '20' });
    if (branchId) params.set('branch_id', branchId);
    if (cursor) params.set('cursor', cursor);
    try {
      const data = await fetchApi<ReopenRequestsResponse>(`/orders/reopen-requests?${params.toString()}`);
      setRequests((previous) => append ? [...previous, ...data.items] : data.items);
      setRequestsCursor(data.next_cursor);
    } catch (reason) {
      setRequestsError(reason instanceof ApiError ? reason.message : 'No fue posible cargar solicitudes.');
      if (!append) setRequests([]);
    } finally { setRequestsLoading(false); }
  }, [branchId, canAuthorizeReopen, localOrders]);

  useEffect(() => {
    const timeout = window.setTimeout(() => { void loadAccounts(); }, 250);
    return () => window.clearTimeout(timeout);
  }, [loadAccounts]);
  useEffect(() => { void loadRequests(); }, [loadRequests]);
  useEffect(() => {
    if (!session) return;
    try {
      const action = readPendingOrderAction();
      if (action && hasPermission('orders.fulfill')) {
        setOrderAction({ id: action.orderId, folio: 'acción pendiente', command: action.path.split('/').at(-1) || '',
          label: action.label, paid: false });
      }
      const pending = readPaymentAttempt(sessionStorage);
      if (pending && hasPermission('payments.confirm')) {
        const pendingMethod = 'payments' in pending.body
          ? (pending.body.payments[0]?.method ?? 'cash')
          : pending.body.method;
        setPaymentOrder({ id: pending.orderId, folio: 'cobro pendiente', method: pendingMethod });
      }
    } catch (reason) { setDetailError(reason instanceof Error ? reason.message : 'Cobro pendiente inválido.'); }
  }, [paymentAuthority, session, hasPermission]);

  const detailRequestSequence = useRef(0);
  const openOrder = useCallback(async (orderId: string) => {
    const sequence = ++detailRequestSequence.current;
    setActiveOrderId(orderId); setSelected(null); setDetailLoading(true); setDetailError('');
    setRescheduleOpen(false); setRescheduleError('');
    setAssignmentDrivers([]); setAssignmentPickerOpen(false); setAssignmentError(''); setSelectedAssignmentDriverId('');
    try {
      const detail = await requestOrder<OrderDetail>(`/orders/${encodeURIComponent(orderId)}`);
      if (sequence !== detailRequestSequence.current) return;
      if (detail.branch_id !== branchId) throw new Error('El pedido no corresponde a la sucursal de trabajo.');
      setSelected(detail); setPaymentMethod(detail.payment_method_intent || 'cash');
    }
    catch (reason) {
      if (sequence === detailRequestSequence.current) setDetailError(reason instanceof Error ? reason.message : 'No fue posible abrir el pedido.');
    }
    finally { if (sequence === detailRequestSequence.current) setDetailLoading(false); }
  }, [requestOrder, branchId]);
  useEffect(() => {
    if (linkedOrderId) {
      if (linkedBranchId !== branchId) {
        setSelected(null); setDetailLoading(false);
        setActiveOrderId(linkedOrderId);
        setDetailError('El pedido pertenece a otro contexto de sucursal. Vuelve a su sucursal de origen.');
      } else void openOrder(linkedOrderId);
    }
    return () => { detailRequestSequence.current += 1; };
  }, [linkedOrderId, linkedBranchId, branchId, openOrder]);
  const closeDetail = () => { detailRequestSequence.current += 1; setSelected(null); setActiveOrderId(null); setDetailError(''); setReopenError(''); setRescheduleOpen(false); setRescheduleError(''); };
  const refreshSelected = async () => { if (selected) await openOrder(selected.id); };
  const confirmPayment = () => {
    if (!selected) return;
    if (!configuredRegisterId) { setDetailError('Configura la caja en Configuración > Turno y Caja antes de confirmar el pago.'); return; }
    if (!hasPermission('payments.confirm')) return;
    try {
      if (sessionStorage.getItem('pos_pending_checkout_v1')) throw new Error('Recupera la confirmación pendiente desde POS antes de cobrar.');
      if (readPendingOrderAction()) throw new Error('Resuelve la acción pendiente antes de cobrar.');
      const pending = readPaymentAttempt(sessionStorage);
      setPaymentOrder(pending
        ? {
          id: pending.orderId,
          folio: 'cobro pendiente',
          method: 'payments' in pending.body
            ? (pending.body.payments[0]?.method ?? 'cash')
            : pending.body.method,
        }
        : { id: selected.id, folio: selected.folio, method: paymentMethod });
    }
    catch (reason) { setDetailError(reason instanceof Error ? reason.message : 'No fue posible abrir el cobro.'); }
  };
  const beginFulfillment = () => {
    if (!selected || !availableActions?.fulfillment) return;
    try {
      if (readPaymentAttempt(sessionStorage) || sessionStorage.getItem('pos_pending_checkout_v1')) throw new Error('Recupera primero la confirmación de cobro pendiente.');
      const pending = readPendingOrderAction();
      setOrderAction(pending ? { id: pending.orderId, folio: 'acción pendiente', command: pending.path.split('/').at(-1) || '', label: pending.label, paid: false }
        : { id: selected.id, folio: selected.folio, command: availableActions.fulfillment.command,
          label: availableActions.fulfillment.label, paid: selected.payment_status === 'CONFIRMED' });
    } catch (failure) { setDetailError(failure instanceof Error ? failure.message : 'No se puede iniciar la acción.'); }
  };
  const [acceptPending, setAcceptPending] = useState(false);
  const acceptOrder = async (orderId: string) => {
    setAcceptPending(true);
    setDetailError('');
    try {
      await fetchApi(`/orders/${encodeURIComponent(orderId)}/accept`, {
        method: 'POST',
        body: JSON.stringify(selectedAssignmentDriverId
          ? { driver_id: selectedAssignmentDriverId }
          : {}),
      });
      setSelectedAssignmentDriverId(''); setAssignmentPickerOpen(false); setAssignmentDrivers([]);
      window.dispatchEvent(new Event('pos:pending-orders-changed'));
      await Promise.all([loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setDetailError(reason instanceof ApiError ? reason.message : 'No fue posible aceptar el pedido.');
    } finally {
      setAcceptPending(false);
    }
  };
  const releaseScheduledOrder = async (orderId: string) => {
    if (releasePending) return;
    setReleasePending(true);
    setDetailError('');
    try {
      await fetchApi(`/orders/${encodeURIComponent(orderId)}/release-scheduled`, {
        method: 'POST',
        headers: { 'Idempotency-Key': newIdempotencyKey() },
        body: JSON.stringify(configuredRegisterId ? { register_id: configuredRegisterId } : {}),
      });
      window.dispatchEvent(new Event('pos:pending-orders-changed'));
      await Promise.all([loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setDetailError(reason instanceof ApiError ? reason.message : 'No fue posible mandar el pedido programado a cocina.');
    } finally {
      setReleasePending(false);
    }
  };
  const submitReschedule = async () => {
    if (!selected || rescheduleBusy) return;
    if (!rescheduleDate || !rescheduleTime) {
      setRescheduleError('Selecciona nueva fecha y hora.');
      return;
    }
    setRescheduleBusy(true);
    setRescheduleError('');
    try {
      await fetchApi(`/orders/${encodeURIComponent(selected.id)}/schedule`, {
        method: 'PATCH',
        body: JSON.stringify({
          scheduled_for: new Date(`${rescheduleDate}T${rescheduleTime}:00`).toISOString(),
        }),
      });
      setRescheduleOpen(false);
      window.dispatchEvent(new Event('pos:pending-orders-changed'));
      await Promise.all([loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setRescheduleError(reason instanceof ApiError ? reason.message : 'No fue posible reprogramar el pedido.');
    } finally {
      setRescheduleBusy(false);
    }
  };
  const cancelScheduledOrder = async (orderId: string) => {
    if (cancelScheduledBusy) return;
    if (!window.confirm('¿Cancelar este pedido programado?')) return;
    setCancelScheduledBusy(true);
    setDetailError('');
    try {
      await fetchApi(`/orders/${encodeURIComponent(orderId)}/cancel`, {
        method: 'POST',
        headers: { 'Idempotency-Key': newIdempotencyKey() },
        body: JSON.stringify({ reason: 'Cancelación de pedido programado en caja' }),
      });
      window.dispatchEvent(new Event('pos:pending-orders-changed'));
      await Promise.all([loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setDetailError(reason instanceof ApiError ? reason.message : 'No fue posible cancelar el pedido programado.');
    } finally {
      setCancelScheduledBusy(false);
    }
  };
  const loadAssignmentDrivers = async () => {
    if (!selected || selected.service_type !== 'delivery' || !branchId || localOrders) return;
    setAssignmentPickerOpen(true); setAssignmentDriversLoading(true); setAssignmentError('');
    try {
      const drivers = await fetchApi<DeliveryDriver[]>(
        `/delivery/drivers/available?branch_id=${encodeURIComponent(branchId)}`,
      );
      setAssignmentDrivers(Array.isArray(drivers) ? drivers : []);
    } catch (reason) {
      setAssignmentDrivers([]);
      setAssignmentError(reason instanceof ApiError ? reason.message : 'No fue posible cargar los repartidores.');
    } finally {
      setAssignmentDriversLoading(false);
    }
  };
  const assignSelectedDriver = async () => {
    if (!selected || !selectedAssignmentDriverId || assignmentBusy || selected.status === 'PENDING') return;
    setAssignmentBusy(true); setAssignmentError('');
    try {
      await fetchApi(`/orders/${encodeURIComponent(selected.id)}/delivery-assignment`, {
        method: 'PUT',
        body: JSON.stringify({ driver_id: selectedAssignmentDriverId }),
      });
      setSelectedAssignmentDriverId(''); setAssignmentPickerOpen(false); setAssignmentDrivers([]);
      await Promise.all([loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setAssignmentError(reason instanceof ApiError ? reason.message : 'No fue posible asignar el repartidor.');
    } finally {
      setAssignmentBusy(false);
    }
  };
  const submitReopenRequest = async () => {
    if (!selected || !canRequestReopen || !selected.reopen_eligible || selected.active_reopen_request_status) return;
    const evidenceRefs = evidenceText.split('\n').map((value) => value.trim()).filter(Boolean);
    const signature = requestSignature(selected.id, reopenReason, evidenceRefs);
    if (reopenReason.trim().length < 10 || reopenReason.trim().length > 500 || evidenceRefs.length < 1 || evidenceRefs.length > 10 || evidenceRefs.some((value) => value.length > 500)) { setReopenError('El motivo requiere 10 a 500 caracteres y la evidencia 1 a 10 referencias no vacías de hasta 500 caracteres.'); return; }
    if (!requestKeyRef.current || requestKeyRef.current.signature !== signature) requestKeyRef.current = { signature, key: newIdempotencyKey() };
    setReopenPending(true); setReopenError('');
    try {
      await fetchApi(`/orders/${selected.id}/reopen-requests`, { method: 'POST', headers: { 'Idempotency-Key': requestKeyRef.current.key }, body: JSON.stringify({ reason: reopenReason.trim(), evidence_refs: evidenceRefs }) });
      requestKeyRef.current = null; setReopenReason(''); setEvidenceText(''); await Promise.all([loadAccounts(), refreshSelected(), loadRequests()]);
    } catch (reason) { setReopenError(reason instanceof ApiError ? reason.message : 'No fue posible enviar la solicitud. Conserva la misma clave para reintentar de forma segura.'); }
    finally { setReopenPending(false); }
  };
  const decideRequest = async (request: ReopenRequest, decision: 'approve' | 'reject') => {
    if (!canAuthorizeReopen) return;
    const decisionReason = decisionReasonById[request.id] || '';
    if (decisionReason.trim().length < 10 || decisionReason.trim().length > 500) { setRequestsError('El motivo de la decisión requiere 10 a 500 caracteres.'); return; }
    const mapKey = `${request.id}:${decision}`;
    const signature = decisionSignature(request.id, decision, decisionReason);
    const current = decisionKeysRef.current.get(mapKey);
    if (!current || current.signature !== signature) decisionKeysRef.current.set(mapKey, { signature, key: newIdempotencyKey() });
    setDecisionPendingId(request.id); setRequestsError('');
    try {
      await fetchApi(`/orders/reopen-requests/${request.id}/${decision}`, { method: 'POST', headers: { 'Idempotency-Key': decisionKeysRef.current.get(mapKey)?.key || '' }, body: JSON.stringify({ decision_reason: decisionReason.trim() }) });
      decisionKeysRef.current.delete(mapKey); await Promise.all([loadRequests(), loadAccounts(), refreshSelected()]);
    } catch (reason) { setRequestsError(reason instanceof ApiError ? reason.message : 'No fue posible registrar la decisión.'); }
    finally { setDecisionPendingId(null); }
  };
  const closeCorrectionEditor = () => {
    if (correctionState === 'submitting') return;
    setCorrectionRequest(null); setCorrectionLines([]); setCorrectionProducts([]); setCorrectionProductId('');
    setCorrectionEvidenceText(''); setCorrectionDispositions({}); setCorrectionState('editing'); setCorrectionError(''); setCorrectionRefreshWarning('');
    correctionKeyRef.current = null;
  };
  const invalidateCorrectionRetry = () => {
    correctionKeyRef.current = null;
    if (correctionState !== 'submitting') setCorrectionState('editing');
    setCorrectionError('');
  };
  const openCorrectionEditor = async (request: ReopenRequest) => {
    if (!canAuthorizeReopen || request.status !== 'APPROVED') return;
    setRequestsError(''); setCorrectionError(''); setCorrectionRefreshWarning(''); setCorrectionState('editing'); setCorrectionRequest(request);
    setCorrectionProductsLoading(true);
    try {
      const [detail, catalog] = await Promise.all([
        fetchApi<OrderDetail>(`/orders/${request.order_id}`),
        fetchApi<CorrectionProduct[]>(`/catalog/products?branch_id=${encodeURIComponent(branchId)}`),
      ]);
      if (detail.version !== request.order_version_snapshot) {
        setCorrectionError('La versión del pedido cambió desde la autorización. Actualiza la solicitud antes de aplicar.');
        setCorrectionState('conflict');
        return;
      }
      setSelected(detail); setActiveOrderId(detail.id);
      setCorrectionLines(detail.lines.map((line) => ({ key: `source:${line.id}`, sourceLineId: line.id, productName: line.product_name, quantity: line.quantity, originalQuantity: line.quantity })));
      setCorrectionProducts(Array.isArray(catalog) ? catalog.filter((product) => product.status === 'active' && product.is_available !== false && Number.isSafeInteger(product.price_cents) && product.price_cents > 0) : []);
      const confirmedPayments = detail.payments.filter((payment) => payment.status === 'CONFIRMED');
      const primaryLeg = confirmedPayments.reduce<OrderDetail['payments'][number] | null>(
        (best, candidate) => (best === null || candidate.amount_cents > best.amount_cents ? candidate : best),
        null,
      );
      const originalMethod = primaryLeg?.method;
      setCorrectionSettlementMethod(PAYMENT_METHODS.some((method) => method.value === originalMethod) ? originalMethod as PaymentMethod : 'cash');
      setCorrectionEvidenceText(''); setCorrectionDispositions({}); correctionKeyRef.current = null;
    } catch (reason) {
      setCorrectionError(reason instanceof ApiError ? reason.message : 'No fue posible abrir el editor de corrección.');
      setCorrectionState('error');
    } finally { setCorrectionProductsLoading(false); }
  };
  const updateCorrectionQuantity = (key: string, quantity: number) => {
    invalidateCorrectionRetry();
    setCorrectionLines((current) => current.flatMap((line) => {
      if (line.key !== key) return [line];
      const bounded = Math.max(0, Math.min(line.originalQuantity || 99, Math.trunc(quantity)));
      return bounded > 0 ? [{ ...line, quantity: bounded }] : [];
    }));
  };
  const addCorrectionProduct = () => {
    const product = correctionProducts.find((candidate) => candidate.id === correctionProductId);
    if (!product) return;
    invalidateCorrectionRetry();
    setCorrectionLines((current) => {
      const existing = current.find((line) => line.productId === product.id && !line.sourceLineId);
      if (existing) return current.map((line) => line.key === existing.key ? { ...line, quantity: line.quantity + 1 } : line);
      return [...current, { key: `product:${product.id}`, productId: product.id, productName: product.name, quantity: 1 }];
    });
    setCorrectionProductId('');
  };
  const correctionCompletedReductions = useMemo(() => {
    if (!selected) return [] as Array<{ task: OrderDetail['production_tasks'][number]; reduction: number; lineName: string }>;
    const desired = new Map(correctionLines.filter((line) => line.sourceLineId).map((line) => [line.sourceLineId!, line.quantity]));
    return selected.production_tasks.flatMap((task) => {
      if (task.status !== 'COMPLETED') return [];
      const original = selected.lines.find((line) => line.id === task.order_line_id);
      const target = desired.get(task.order_line_id) || 0;
      const reduction = (original?.quantity || 0) - target;
      return reduction > 0 ? [{ task, reduction, lineName: original?.product_name || task.product_name }] : [];
    });
  }, [correctionLines, selected]);
  const correctionHasInProgressReduction = useMemo(() => {
    if (!selected) return false;
    const desired = new Map(correctionLines.filter((line) => line.sourceLineId).map((line) => [line.sourceLineId!, line.quantity]));
    return selected.production_tasks.some((task) => task.status === 'IN_PROGRESS' && (selected.lines.find((line) => line.id === task.order_line_id)?.quantity || 0) > (desired.get(task.order_line_id) || 0));
  }, [correctionLines, selected]);
  const submitCorrection = async () => {
    if (!canAuthorizeReopen || !correctionRequest || !selected || correctionState === 'submitting') return;
    if (correctionSettlementMethod === 'cash' && !configuredRegisterId) { setCorrectionError('Configura una caja antes de liquidar una corrección en efectivo.'); return; }
    if (correctionHasInProgressReduction) { setCorrectionError('No se puede reducir una línea con producción iniciada. Ajusta la imagen o espera la resolución operativa.'); return; }
    const evidence = correctionEvidenceText.split('\n').map((value) => value.trim()).filter(Boolean);
    if (evidence.some((value) => value.length > 500)) { setCorrectionError('Cada referencia de evidencia puede tener hasta 500 caracteres.'); return; }
    if (correctionCompletedReductions.some(({ task }) => !correctionDispositions[task.id])) { setCorrectionError('Selecciona merma o recuperación para cada reducción con producción completada.'); return; }
    const production_dispositions: ProductionDisposition[] = correctionCompletedReductions.map(({ task, reduction }) => ({ source_line_id: task.order_line_id, source_task_id: task.id, quantity: reduction, disposition: correctionDispositions[task.id]! }));
    const payload = {
      expected_order_version: selected.version,
      lines: correctionLines.map((line) => line.sourceLineId ? { source_line_id: line.sourceLineId, quantity: line.quantity } : { product_id: line.productId, quantity: line.quantity }),
      production_dispositions,
      settlement_method: correctionSettlementMethod,
      settlement_evidence_refs: evidence,
      ...(correctionSettlementMethod === 'cash' ? { register_id: configuredRegisterId } : {}),
    };
    const signature = correctionSignature(correctionRequest.id, selected.version, correctionLines, production_dispositions, correctionSettlementMethod, evidence, correctionSettlementMethod === 'cash' ? configuredRegisterId : null);
    if (!correctionKeyRef.current || correctionKeyRef.current.signature !== signature) correctionKeyRef.current = { signature, key: newIdempotencyKey() };
    if (!window.confirm('Aplicar la corrección compensatoria. El pedido, pago y corte originales permanecerán inmutables.')) return;
    setCorrectionState('submitting'); setCorrectionError('');
    try {
      await fetchApi(`/orders/reopen-requests/${correctionRequest.id}/apply`, { method: 'POST', headers: { 'Idempotency-Key': correctionKeyRef.current.key }, body: JSON.stringify(payload) });
    } catch (reason) {
      const apiError = reason instanceof ApiError ? reason : null;
      setCorrectionError(apiError?.message || 'No fue posible aplicar la corrección. Reintenta con la misma clave si el plan no cambia.');
      setCorrectionState(apiError?.code === 'order_version_conflict' || apiError?.code === 'order_reopen_transition_invalid' ? 'conflict' : 'error');
      return;
    }
    correctionKeyRef.current = null;
    setCorrectionState('applied');
    try {
      await Promise.all([loadRequests(), loadAccounts(), refreshSelected()]);
    } catch (reason) {
      setCorrectionRefreshWarning('La corrección fue aplicada, pero no se pudo actualizar esta vista. Cierra y actualiza la pantalla para consultar el resultado.');
    }
  };

  const formatCurrency = (cents: number) => new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(cents / 100 || 0);
  const settlementEligibleOrders = useMemo(
    () => orders.filter((order) => order.settlement_eligible),
    [orders],
  );
  const selectedSettlementOrders = useMemo(
    () => settlementEligibleOrders.filter((order) => selectedSettlementOrderIds.has(order.id)),
    [selectedSettlementOrderIds, settlementEligibleOrders],
  );
  const selectedSettlementTotal = useMemo(
    () => selectedSettlementOrders.reduce((total, order) => total + order.total_cents, 0),
    [selectedSettlementOrders],
  );
  const allSettlementOrdersSelected = settlementEligibleOrders.length > 0
    && settlementEligibleOrders.every((order) => selectedSettlementOrderIds.has(order.id));
  const selectedDriver = driverCandidates.find((driver) => driver.id === driverId) || null;
  const settlementEnabled = serviceType === 'delivery' && Boolean(driverId) && !localOrders
    && hasPermission('payments.confirm');
  const toggleSettlementOrder = (orderId: string) => {
    setSettlementResult(null); setSettlementError(''); settlementKeyRef.current = null;
    setSelectedSettlementOrderIds((current) => {
      const next = new Set(current);
      if (next.has(orderId)) next.delete(orderId); else next.add(orderId);
      return next;
    });
  };
  const toggleAllSettlementOrders = () => {
    setSettlementResult(null); setSettlementError(''); settlementKeyRef.current = null;
    setSelectedSettlementOrderIds(allSettlementOrdersSelected
      ? new Set()
      : new Set(settlementEligibleOrders.map((order) => order.id)));
  };
  const closeSettlement = () => {
    if (settlementBusy) return;
    setSettlementOpen(false); setSettlementError(''); setSettlementResult(null);
  };
  const confirmDriverSettlement = async () => {
    if (!settlementEnabled || settlementBusy || selectedSettlementOrders.length === 0) return;
    if (!configuredRegisterId) { setSettlementError('Configura la caja en Configuración > Turno y Caja.'); return; }
    const orderIds = selectedSettlementOrders.map((order) => order.id).sort();
    const signature = settlementSignature(branchId, driverId, configuredRegisterId, orderIds);
    if (!settlementKeyRef.current || settlementKeyRef.current.signature !== signature) {
      settlementKeyRef.current = { signature, key: newIdempotencyKey() };
    }
    setSettlementBusy(true); setSettlementError('');
    try {
      const result = await requestOrder<DriverSettlementResult>('/driver-cash-settlements', {
        method: 'POST',
        headers: { 'Idempotency-Key': settlementKeyRef.current.key },
        body: JSON.stringify({ branch_id: branchId, driver_id: driverId, register_id: configuredRegisterId, order_ids: orderIds }),
      });
      settlementKeyRef.current = null;
      setSettlementResult(result);
      setSelectedSettlementOrderIds(new Set());
      await loadAccounts();
      try {
        const rows = await requestOrder<DriverSettlementCandidate[]>(`/driver-cash-settlements/drivers?branch_id=${encodeURIComponent(branchId)}`);
        setDriverCandidates(rows);
      } catch {
        setSettlementError('Liquidación confirmada. Actualiza para refrescar el saldo del repartidor.');
      }
    } catch (reason) {
      setSettlementError(reason instanceof ApiError ? reason.message : 'No fue posible confirmar la liquidación. Reintenta con la misma selección.');
    } finally { setSettlementBusy(false); }
  };
  const selectedStatus = selected ? getStatusConfig(selected.status) : null;
  const availableActions = selected ? cashierOrderActions(selected, new Set(['orders.fulfill', 'orders.cancel'].filter(hasPermission))) : null;
  const selectedSnapshotQuality = selected?.sales_operation_snapshots?.map((snapshot) => snapshot.quality_status || 'sin dato').join(', ') || 'Sin snapshot operativo';
  const today = useMemo(() => localTodayIso(branchTimezone), [branchTimezone]);
  const selectedAssignmentDriver = assignmentDrivers.find((driver) => driver.id === selectedAssignmentDriverId) || null;
  const canCreateDeliveryAssignment = Boolean(
    selected
    && selected.service_type === 'delivery'
    && !selected.delivery_assignment
    && ['PENDING', 'ACCEPTED', 'SENT_TO_PRODUCTION', 'IN_PRODUCTION', 'READY'].includes(selected.status)
    && (selected.status !== 'PENDING' || selected.is_public_intent === true)
    && !localOrders
    && hasPermission('orders.create'),
  );
  const deliveryAssignmentPanel = selected?.service_type === 'delivery' ? (
    <section style={{ margin: '10px 0', padding: 12, border: '1px solid #a7f3d0', borderRadius: 10, background: '#f0fdf4' }} aria-label="Asignación de repartidor">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
        <div>
          <strong style={{ display: 'flex', alignItems: 'center', gap: 6 }}><Bike size={17} /> Repartidor</strong>
          {selected.delivery_assignment ? (
            <small style={{ color: '#047857' }}>{selected.delivery_assignment.driver_name_snapshot}</small>
          ) : (
            <small style={{ color: '#64748b' }}>Sin repartidor asignado</small>
          )}
        </div>
        {canCreateDeliveryAssignment ? (
          <Button variant="secondary" disabled={assignmentDriversLoading || assignmentBusy} onClick={() => void loadAssignmentDrivers()}>
            Asignar repartidor
          </Button>
        ) : null}
      </div>
      {canCreateDeliveryAssignment && assignmentPickerOpen ? (
        <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
          {assignmentDriversLoading ? <small role="status">Cargando repartidores…</small> : null}
          {!assignmentDriversLoading && assignmentDrivers.length === 0 && !assignmentError ? <small>No hay repartidores activos en esta sucursal.</small> : null}
          {assignmentDrivers.length > 0 ? (
            <label style={{ display: 'grid', gap: 4 }}>
              Selecciona repartidor
              <select value={selectedAssignmentDriverId} onChange={(event) => { setSelectedAssignmentDriverId(event.target.value); setAssignmentError(''); }}>
                <option value="">Seleccionar…</option>
                {assignmentDrivers.map((driver) => <option key={driver.id} value={driver.id}>{driver.name} · {driver.motorcycle_plate}</option>)}
              </select>
            </label>
          ) : null}
          {selected.status === 'PENDING' && selectedAssignmentDriver ? (
            <small style={{ color: '#047857' }}>Repartidor seleccionado para aceptar: {selectedAssignmentDriver.name}</small>
          ) : null}
          {selected.status !== 'PENDING' && selectedAssignmentDriverId ? (
            <Button disabled={assignmentBusy} onClick={() => void assignSelectedDriver()}>
              {assignmentBusy ? 'Asignando…' : 'Confirmar asignación'}
            </Button>
          ) : null}
          {assignmentError ? <small role="alert" style={{ color: '#b91c1c' }}>{assignmentError}</small> : null}
        </div>
      ) : null}
    </section>
  ) : null;

  return <div className="orders-history-page">
    <header className="orders-history-header"><div><h1>Pedidos — <span style={{ color: '#10b981' }}>{session?.user?.display_name || ''}</span></h1><p>Consulta, edita y confirma el pago de los pedidos de la sucursal <strong style={{ color: '#0f172a' }}>{session?.active_branch?.name || 'activa'}</strong>.</p></div>
      <div className="orders-history-toolbar"><label className="orders-history-search"><Search size={18} aria-hidden="true" /><input type="search" aria-label="Buscar pedido" placeholder="Buscar folio o cliente…" value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} /></label><Button className="orders-history-refresh" variant="secondary" onClick={() => void loadAccounts()}><RefreshCcw size={18} /> Actualizar</Button></div>
    </header>
    <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', flexWrap: 'wrap' }} role="tablist" aria-label="Vista de pedidos">
      <button
        type="button"
        role="tab"
        aria-selected={accountTab === 'all'}
        onClick={() => setAccountTab('all')}
        style={{
          padding: '8px 16px',
          borderRadius: '10px',
          border: accountTab === 'all' ? '1px solid #10b981' : '1px solid #e2e8f0',
          background: accountTab === 'all' ? '#ecfdf5' : '#ffffff',
          color: accountTab === 'all' ? '#047857' : '#475569',
          fontWeight: 600,
          cursor: 'pointer',
        }}
      >
        Todos
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={accountTab === 'scheduled'}
        onClick={() => setAccountTab('scheduled')}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '8px',
          padding: '8px 16px',
          borderRadius: '10px',
          border: accountTab === 'scheduled' ? '1px solid #3b82f6' : scheduledDueCount > 0 ? '1px solid #f59e0b' : '1px solid #e2e8f0',
          background: accountTab === 'scheduled' ? '#eff6ff' : scheduledDueCount > 0 ? '#fffbeb' : '#ffffff',
          color: accountTab === 'scheduled' ? '#1d4ed8' : scheduledDueCount > 0 ? '#b45309' : '#475569',
          fontWeight: 600,
          cursor: 'pointer',
        }}
      >
        <CalendarClock size={16} />
        Programados ({scheduledTotalCount})
        {scheduledDueCount > 0 && (
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
              background: '#d97706',
              color: '#ffffff',
              borderRadius: '999px',
              padding: '2px 8px',
              fontSize: '0.75rem',
              fontWeight: 700,
            }}
            title="Pedidos programados a menos de 30 minutos o con hora vencida"
          >
            <Bell size={12} /> {scheduledDueCount} ¡Próximo!
          </span>
        )}
      </button>
    </div>
    <section className="orders-history-filters" aria-label="Filtros de cuentas">
      <label>Día<input type="date" value={day} max={today} disabled={accountTab === 'scheduled'} title={accountTab === 'scheduled' ? 'La pestaña Programados muestra todos los programados pendientes sin filtrar por fecha de creación' : undefined} onChange={(event) => { dayCustomizedRef.current = true; setDay(event.target.value); }} /></label>
      <label>Turno<input value={cashShiftId} onChange={(event) => setCashShiftId(event.target.value)} placeholder="ID de turno" /></label>
      <label>Caja<input value={registerCode} onChange={(event) => setRegisterCode(event.target.value)} placeholder="Código de caja" /></label>
      <label>Servicio<select value={serviceType} onChange={(event) => { const value = event.target.value; setServiceType(value); if (value !== 'delivery') { setDriverId(''); setSelectedSettlementOrderIds(new Set()); settlementKeyRef.current = null; } }}><option value="">Todos</option><option value="dine-in">En sucursal</option><option value="takeout">Para llevar</option><option value="delivery">A domicilio</option></select></label>
      {serviceType === 'delivery' && !localOrders ? <label>Repartidor<select value={driverId} disabled={driversLoading} onChange={(event) => { setDriverId(event.target.value); setSelectedSettlementOrderIds(new Set()); setSettlementError(''); setSettlementResult(null); settlementKeyRef.current = null; }}><option value="">{driversLoading ? 'Cargando…' : 'Todos los repartidores'}</option>{driverCandidates.map((driver) => <option key={driver.id} value={driver.id}>{driver.name}{driver.status !== 'active' ? ' · Inactivo' : ''} · {driver.eligible_order_count} pendiente(s)</option>)}</select></label> : null}
      <Button variant="secondary" onClick={() => { dayCustomizedRef.current = true; setDay(''); setCashShiftId(''); setRegisterCode(''); setServiceType(''); setDriverId(''); setSelectedSettlementOrderIds(new Set()); setSearchQuery(''); settlementKeyRef.current = null; }}>Limpiar filtros</Button>
    </section>
    {driversError ? <p role="alert" className="orders-history-error">{driversError}</p> : null}
    {serviceType === 'delivery' && localOrders ? <p role="status" className="orders-history-offline-notice">La liquidación agrupada requiere conexión central; el gateway local conserva sus comandos operativos sin fallback.</p> : null}
    {listError ? <p role="alert" className="orders-history-error">{listError}</p> : null}
    <div className="orders-history-layout"><Card className="orders-history-list">{settlementEnabled ? <section className="orders-history-settlement" aria-live="polite"><div><strong>{selectedDriver?.name || 'Selecciona pedidos del repartidor'}</strong><span>{selectedSettlementOrders.length} pedido(s) · {formatCurrency(selectedSettlementTotal)}</span></div><Button disabled={selectedSettlementOrders.length === 0 || !configuredRegisterId} onClick={() => { setSettlementOpen(true); setSettlementResult(null); setSettlementError(''); }}>Recibir efectivo del repartidor</Button>{!configuredRegisterId ? <small role="alert">Configura Turno y Caja para liquidar.</small> : null}</section> : null}{loading ? <div className="orders-history-list-state"><RefreshCcw size={32} className="orders-history-spin" /><span>Cargando cuentas…</span></div> : <><div className="orders-history-table-scroll"><table><thead><tr>{settlementEnabled ? <th><input type="checkbox" aria-label="Seleccionar todos los pedidos elegibles cargados" checked={allSettlementOrdersSelected} disabled={settlementEligibleOrders.length === 0} onChange={toggleAllSettlementOrders} /></th> : null}<th>Folio</th><th>Cliente</th><th className="orders-history-type-cell">Tipo</th><th className="orders-history-date-cell">Fecha y hora</th><th>Estado</th><th>Total</th><th aria-label="Acciones" /></tr></thead><tbody>{orders.length === 0 ? <tr><td colSpan={settlementEnabled ? 8 : 7}><div className="orders-history-list-state"><Calendar size={42} /><span>No se encontraron cuentas.</span></div></td></tr> : orders.map((order) => { const status = getStatusConfig(order.status); const urgency = order.status === 'SCHEDULED' ? getScheduledUrgency(order.scheduled_for) : null; const isSelected = selected?.id === order.id || activeOrderId === order.id; return <tr key={order.id} role="button" tabIndex={0} aria-selected={isSelected} className={isSelected ? 'is-selected' : ''} onClick={() => void openOrder(order.id)} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); void openOrder(order.id); } }}>{settlementEnabled ? <td><input type="checkbox" aria-label={`Seleccionar pedido ${order.folio}`} checked={selectedSettlementOrderIds.has(order.id)} disabled={!order.settlement_eligible} title={order.settlement_eligible ? 'Cobro efectivo pendiente' : 'No elegible para liquidación en efectivo'} onClick={(event) => event.stopPropagation()} onChange={() => toggleSettlementOrder(order.id)} /></td> : null}<td className="orders-history-folio">{order.folio}</td><td><span>{order.customer_label || 'Cliente General'}</span><small className="orders-history-compact-meta">{order.driver_name ? `${order.driver_name} · ` : ''}{getTypeLabel(order.service_type)} · {new Date(order.scheduled_for || order.created_at).toLocaleString('es-MX', { timeZone: branchTimezone })}</small></td><td className="orders-history-type-cell">{getTypeLabel(order.service_type)}</td><td className="orders-history-date-cell"><Clock size={15} aria-hidden="true" />{order.scheduled_for ? <><strong>Prog: </strong>{new Date(order.scheduled_for).toLocaleString('es-MX', { timeZone: branchTimezone })}</> : new Date(order.created_at).toLocaleString('es-MX', { timeZone: branchTimezone })}</td><td><span className="orders-history-status" style={{ background: status.bg, color: status.color, borderColor: status.border }}>{status.label}</span>{urgency ? <small style={{ display: 'inline-flex', alignItems: 'center', gap: '3px', color: urgency === 'overdue' ? '#b91c1c' : '#b45309', fontWeight: 700 }}><Bell size={12} /> {urgency === 'overdue' ? '¡Hora vencida!' : '¡Preparar pronto!'}</small> : null}{order.payment_status && <small className={`pos-cashier-payment-status ${order.payment_status === "CONFIRMED" ? "paid" : "pending"}`}>{order.payment_status === "CONFIRMED" ? "Pagado" : "Pago pendiente"}</small>}{order.payment_method_intent && <small>{order.payment_method_intent === 'cash' ? 'Efectivo' : 'No efectivo'}</small>}</td><td className="orders-history-total">{formatCurrency(order.total_cents)}</td><td><ChevronRight size={20} aria-hidden="true" /></td></tr>; })}</tbody></table></div>{nextCursor ? <div className="orders-history-pagination"><Button variant="secondary" onClick={() => void loadAccounts(nextCursor, true)}>Cargar más cuentas</Button></div> : null}</>}</Card>
      <aside className="orders-history-detail" aria-label="Detalle del pedido">{detailLoading ? <div className="orders-history-detail-state" role="status"><RefreshCcw size={30} className="orders-history-spin" /><strong>Abriendo pedido…</strong><span>Estamos preparando el detalle.</span></div> : !selected ? <div className="orders-history-detail-state"><span className="orders-history-empty-icon"><ReceiptText size={30} /></span><strong>Selecciona un pedido para revisar su detalle</strong><span>Podrás consultar productos, editarlo o confirmar el pago cuando corresponda.</span>{detailError ? <p role="alert" className="orders-history-inline-error">{detailError}</p> : null}</div> : <><div className="orders-history-detail-header"><div><span>Cuenta actual</span><h2>Detalle del pedido</h2></div><button type="button" onClick={closeDetail} aria-label="Cerrar detalle del pedido"><X size={20} /></button></div><div className="orders-history-detail-scroll"><section className="orders-history-order-meta"><div><span>Pedido</span><strong>{selected.folio}</strong></div><span className="orders-history-status" style={{ background: selectedStatus?.bg, color: selectedStatus?.color, borderColor: selectedStatus?.border }}>{selectedStatus?.label}</span><small className={`pos-cashier-payment-status ${selected.payment_status === "CONFIRMED" ? "paid" : "pending"}`}>{selected.payment_status === "CONFIRMED" ? "Pagado" : "Pago pendiente"}</small></section><section className="orders-history-customer"><strong>{selected.customer_label || 'Cliente General'}</strong>{selected.customer_phone ? <a href={`https://wa.me/${selected.customer_phone.replace(/\D/g, '')}`} target="_blank" rel="noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', color: '#16a34a', textDecoration: 'none', fontWeight: 600, fontSize: '0.88rem', margin: '4px 0' }} title="Contactar por WhatsApp">💬 WhatsApp: {selected.customer_phone}</a> : null}{selected.delivery_address ? <div style={{ fontSize: '0.82rem', color: '#334155', margin: '4px 0', background: '#f8fafc', padding: '6px 8px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>📍 <strong>Dirección:</strong> {selected.delivery_address}{selected.delivery_notes ? <small style={{ display: 'block', color: '#64748b', marginTop: '2px' }}>Ref: {selected.delivery_notes}</small> : null}</div> : null}<span>{getTypeLabel(selected.service_type)} {selected.channel === 'online_menu' ? '· 📱 Pedido Web' : selected.channel === 'WHATSAPP' ? '· 💬 WhatsApp' : ''}</span>{selected.estimated_pickup_time ? <small style={{ display: 'block', color: '#0369a1', fontWeight: 600 }}>🕒 Pasa aprox.: {selected.estimated_pickup_time}</small> : null}{selected.delivery_cash_tender_cents ? <small style={{ display: 'block', color: '#047857', fontWeight: 600 }}>💵 Repartidor recibe {formatCurrency(selected.delivery_cash_tender_cents)} · Cambio: {formatCurrency(selected.delivery_change_cents || 0)}</small> : null}{selected.birthday_courtesy_applied ? <small style={{ display: 'block', color: '#b45309', fontWeight: 700 }}>🎂 Cortesía de cumpleaños (-{formatCurrency(selected.birthday_discount_cents || 0)})</small> : null}<small>{new Date(selected.created_at).toLocaleString('es-MX', { timeZone: branchTimezone })}</small></section>{selected.status === 'SCHEDULED' && selected.scheduled_for ? (() => { const detailUrgency = getScheduledUrgency(selected.scheduled_for); return <section style={{ margin: '10px 0', padding: '12px 14px', borderRadius: '12px', background: detailUrgency ? '#fffbeb' : '#eff6ff', border: detailUrgency ? '1px solid #fcd34d' : '1px solid #bfdbfe', color: detailUrgency ? '#92400e' : '#1e40af', fontSize: '0.86rem' }}><strong style={{ display: 'flex', alignItems: 'center', gap: '6px' }}><CalendarClock size={16} /> Programado para: {new Date(selected.scheduled_for).toLocaleString('es-MX', { timeZone: branchTimezone })}</strong><p style={{ margin: '4px 0 0' }}>{detailUrgency === 'overdue' ? '⏰ ¡Hora vencida! Libera este pedido a cocina.' : detailUrgency === 'due_soon' ? '🔔 Faltan 30 min o menos. Prepara el envío a cocina.' : 'Guardado en caja sin afectar el corte ni el inventario actual.'}</p>{rescheduleOpen ? <div style={{ marginTop: '10px', display: 'grid', gap: '8px', background: '#fff', padding: '10px', borderRadius: '8px', border: '1px solid #cbd5e1' }}><div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}><label style={{ display: 'grid', gap: '3px', fontSize: '0.8rem', fontWeight: 600 }}>Nuevo día<input type="date" value={rescheduleDate} min={today} onChange={(e) => { setRescheduleDate(e.target.value); setRescheduleError(''); }} /></label><label style={{ display: 'grid', gap: '3px', fontSize: '0.8rem', fontWeight: 600 }}>Nueva hora<input type="time" value={rescheduleTime} onChange={(e) => { setRescheduleTime(e.target.value); setRescheduleError(''); }} /></label></div>{rescheduleError ? <small role="alert" style={{ color: '#b91c1c' }}>{rescheduleError}</small> : null}<div style={{ display: 'flex', gap: '8px' }}><Button disabled={rescheduleBusy} onClick={() => void submitReschedule()}>{rescheduleBusy ? 'Guardando…' : 'Guardar horario'}</Button><Button variant="secondary" disabled={rescheduleBusy} onClick={() => setRescheduleOpen(false)}>Cancelar</Button></div></div> : null}</section>; })() : null}{deliveryAssignmentPanel}<section className="orders-history-snapshot"><details><summary>Información de auditoría</summary><strong>Calidad del snapshot operativo</strong><span>{selectedSnapshotQuality}</span></details></section><section className="orders-history-lines"><div className="orders-history-section-title"><span>Productos</span><small>{selected.lines.length} línea(s)</small></div>{selected.lines.map((line) => <div key={line.id} className="orders-history-line"><span className="orders-history-line-quantity">{line.quantity}</span><div><strong>{line.product_name}</strong><small>{line.quantity} × {formatCurrency(line.unit_price_cents)}</small>{line.line_notes && <small className="pos-cashier-line-note">Nota: {line.line_notes}</small>}{line.selected_modifiers?.flatMap((selection, index) => [<small key={index}>{String(selection.text || selection.kitchen_text || selection.name || "Complemento")}</small>, ...(Array.isArray(selection.component_modifiers) ? (selection.component_modifiers as Array<Record<string, unknown>>).map((child, childIndex) => <small key={`${index}-${childIndex}`} style={{ paddingLeft: '12px' }}>↳ {String(child.text || child.kitchen_text || child.name || child.option_name || "Complemento")}</small>) : [])])}</div><strong>{formatCurrency(line.line_total_cents)}</strong></div>)}</section><section className="orders-history-summary"><div><span>Subtotal</span><span>{formatCurrency(selected.total_cents)}</span></div><div className="orders-history-summary-total"><strong>Total</strong><strong>{formatCurrency(selected.total_cents)}</strong></div>{selected.payment_status === 'CONFIRMED' ? <div className="orders-history-paid-method"><CreditCard size={17} /><div><span>Pago confirmado{selected.payments.filter((payment) => payment.status === 'CONFIRMED').length > 1 ? ' (mixto)' : ''}</span>{selected.payments.filter((payment) => payment.status === 'CONFIRMED').map((payment) => <small key={payment.id} style={{ display: 'block', marginTop: 2 }}>{PAYMENT_METHODS.find((m) => m.value === payment.method)?.label || payment.method} · {formatCurrency(payment.amount_cents)}</small>)}</div></div> : null}</section>{selected.corrections.length > 0 ? <section className="orders-history-corrections" aria-label="Correcciones enlazadas"><div className="orders-history-section-title"><span>Correcciones enlazadas</span><small>La venta original permanece sin cambios.</small></div>{selected.corrections.map((correction) => <article key={correction.id}><div><strong>{correction.folio}</strong><small>{new Date(correction.applied_at).toLocaleString('es-MX', { timeZone: branchTimezone })}</small></div><div><span>{getCorrectionDeltaLabel(correction.settlement_delta_cents)}</span><strong>Total corregido: {formatCurrency(correction.corrected_total_cents)}</strong></div></article>)}</section> : null}{selected.status === 'PENDING' ? <section className="orders-history-pending-notice" style={{ background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: '12px', padding: '12px 14px', margin: '10px 0', color: '#065f46', fontSize: '0.85rem' }}><strong>{selected.channel === 'WHATSAPP' ? '🔔 Pedido de WhatsApp por aceptar' : '🔔 Pedido web por aceptar'}</strong><p style={{ marginTop: '3px', color: '#047857' }}>Revisa los productos. Al dar clic en <strong>Aceptar / Mandar a Cocina</strong> se iniciará la preparación para cobrarlo posteriormente.</p></section> : selected.payment_status === 'PENDING' && !['CANCELLED', 'CLOSED', 'SCHEDULED'].includes(selected.status) ? <p className="orders-history-block-reason">Cobrar confirma sólo el pago recibido. La preparación y entrega conservan su estado.</p> : null}{canRequestReopen && selected.reopen_eligible && !selected.active_reopen_request_status ? <section className="orders-history-reopen"><div className="orders-history-section-title"><span>Solicitar reapertura</span><small>Requiere autorización de Dueño</small></div><label>Motivo<textarea value={reopenReason} minLength={10} maxLength={500} onChange={(event) => setReopenReason(event.target.value)} /></label><label>Evidencia (una referencia por línea)<textarea value={evidenceText} maxLength={5000} onChange={(event) => setEvidenceText(event.target.value)} /></label><Button disabled={reopenPending} onClick={() => void submitReopenRequest()}>{reopenPending ? 'Enviando…' : 'Solicitar reapertura'}</Button>{reopenError ? <p role="alert" className="orders-history-inline-error">{reopenError}</p> : null}</section> : null}{selected.active_reopen_request_status ? <p className="orders-history-block-reason">Solicitud activa: {selected.active_reopen_request_status}.</p> : null}{detailError ? <p role="alert" className="orders-history-inline-error">{detailError}</p> : null}{!selected.editable && selected.edit_block_reason ? <p className="orders-history-block-reason">{selected.edit_block_reason}</p> : null}</div><div className="orders-history-detail-actions">
  {reprintMessage ? <p role="status" style={{ width: '100%', color: '#059669', fontSize: '0.85rem', fontWeight: 600, margin: '4px 0' }}>✓ {reprintMessage}</p> : null}
  {selected.status !== 'SCHEDULED' && (
    <Button variant="secondary" onClick={() => setThermalOrder(selected)} title="Ver o imprimir comanda y ticket térmico"><ReceiptText size={17} /> Imprimir comanda</Button>
  )}
  {selected.status !== 'SCHEDULED' && !localOrders && hasPermission('print.jobs.read') && hasPermission('print.jobs.retry') && <Button variant="secondary" disabled={printBusy} onClick={() => void handleReprint(selected.id)} title="Reintentar trabajos de impresión fallidos">
    <Printer size={17} /> Reintentar impresión
  </Button>}
  {availableActions?.fulfillment && <Button onClick={beginFulfillment}>{availableActions.fulfillment.label}</Button>}
  {selected.status === 'SCHEDULED' ? (
    <>
      <Button
        style={{ background: '#059669', color: '#ffffff', borderColor: '#059669', flex: 1 }}
        disabled={releasePending}
        onClick={() => void releaseScheduledOrder(selected.id)}
      >
        <ChefHat size={17} /> {releasePending ? 'Enviando…' : 'Mandar a cocina ahora'}
      </Button>
      <Button
        variant="secondary"
        onClick={() => {
          setRescheduleOpen((prev) => !prev);
          setRescheduleError('');
        }}
      >
        <CalendarClock size={17} /> Reprogramar
      </Button>
      {hasPermission('orders.cancel') ? (
        <Button
          variant="secondary"
          disabled={cancelScheduledBusy}
          style={{ color: '#dc2626', borderColor: '#fecaca' }}
          onClick={() => void cancelScheduledOrder(selected.id)}
        >
          {cancelScheduledBusy ? 'Cancelando…' : 'Cancelar'}
        </Button>
      ) : null}
    </>
  ) : selected.status === 'PENDING' ? (
    <>
      <Button
        className="orders-history-accept-action"
        style={{ background: '#059669', color: '#ffffff', borderColor: '#059669', flex: 1 }}
        disabled={acceptPending}
        onClick={() => void acceptOrder(selected.id)}
      >
        <ChefHat size={17} /> {acceptPending ? 'Aceptando…' : 'Aceptar / Mandar a Cocina'}
      </Button>
      {selected.editable ? (
        <Button className="orders-history-edit-action" variant="secondary" onClick={() => navigate(`/pos/orders/${encodeURIComponent(selected.id)}/edit`)}>
          <Pencil size={17} /> Editar
        </Button>
      ) : null}
    </>
  ) : (
    <>
      {selected.editable ? (
        <Button className="orders-history-edit-action" variant="secondary" onClick={() => navigate(`/pos/orders/${encodeURIComponent(selected.id)}/edit`)}>
          <Pencil size={17} /> Editar pedido
        </Button>
      ) : null}
      {selected.payment_status === 'PENDING' && !['CANCELLED', 'CLOSED'].includes(selected.status) && hasPermission('payments.confirm') ? (
        !configuredRegisterId ? (
          <p role="alert" className="orders-history-inline-error">
            Configura la caja en Configuración &gt; Turno y Caja para habilitar el cobro.
          </p>
        ) : (
          <Button
            className="orders-history-confirm-action"
            style={{ flex: 1 }}
            disabled={!configuredRegisterId}
            onClick={() => void confirmPayment()}
          >
            <CreditCard size={17} />
            Cobrar
          </Button>
        )
      ) : null}
    </>
  )}
</div></>}</aside></div>
    {canAuthorizeReopen ? (() => {
      const pendingRequests = requests.filter((r) => r.status === 'REQUESTED' || r.status === 'APPROVED');
      const resolvedRequests = requests.filter((r) => r.status !== 'REQUESTED' && r.status !== 'APPROVED');
      const displayedRequests = showReopenHistory ? requests : pendingRequests;

      if (requests.length === 0) return null;

      if (pendingRequests.length === 0 && !showReopenHistory) {
        return (
          <div style={{ marginTop: '16px', display: 'flex', justifyContent: 'flex-end' }}>
            <Button
              variant="secondary"
              style={{ fontSize: '0.82rem', padding: '6px 12px' }}
              onClick={() => setShowReopenHistory(true)}
            >
              📋 Ver historial de auditoría ({resolvedRequests.length} resuelta{resolvedRequests.length === 1 ? '' : 's'})
            </Button>
          </div>
        );
      }

      return (
        <Card className="orders-history-reopen-queue" style={{ marginTop: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
            <div>
              <h2 style={{ fontSize: '1.1rem', margin: 0 }}>Solicitudes de reapertura y corrección</h2>
              <p style={{ margin: '2px 0 0', fontSize: '0.85rem', color: '#94a3b8' }}>
                Solo Dueño/Administrador decide y aplica una corrección compensatoria; la venta original permanece intacta.
              </p>
            </div>
            {resolvedRequests.length > 0 && pendingRequests.length > 0 && (
              <Button
                variant="secondary"
                style={{ fontSize: '0.8rem', padding: '4px 10px' }}
                onClick={() => setShowReopenHistory(!showReopenHistory)}
              >
                {showReopenHistory ? 'Ocultar resueltas' : `Ver resueltas (${resolvedRequests.length})`}
              </Button>
            )}
            {pendingRequests.length === 0 && showReopenHistory && (
              <Button
                variant="secondary"
                style={{ fontSize: '0.8rem', padding: '4px 10px' }}
                onClick={() => setShowReopenHistory(false)}
              >
                Ocultar historial
              </Button>
            )}
          </div>
          {requestsError ? <p role="alert" className="orders-history-inline-error">{requestsError}</p> : null}
          {requestsLoading ? <p role="status">Cargando solicitudes…</p> : displayedRequests.length === 0 ? <p>No hay solicitudes pendientes en este momento.</p> : displayedRequests.map((request) => {
            const statusConfig = getRequestStatusConfig(request.status);
            return (
              <article key={request.id} className="orders-history-reopen-request">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong>Pedido {request.order_id}</strong>
                  <span style={{ background: statusConfig.bg, color: statusConfig.color, padding: '3px 8px', borderRadius: '6px', fontSize: '0.8rem', fontWeight: 700 }}>
                    {statusConfig.label}
                  </span>
                </div>
                <p><b>Motivo:</b> {request.reason}</p>
                <p><b>Evidencia:</b> {request.evidence_refs.join(', ')}</p>
                {request.decision_reason ? <p><b>Decisión:</b> {request.decision_reason}</p> : null}
                {request.status === 'REQUESTED' ? (
                  <>
                    <label>Motivo de decisión
                      <textarea
                        value={decisionReasonById[request.id] || ''}
                        minLength={10}
                        maxLength={500}
                        placeholder="Escribe el motivo de aprobación o rechazo..."
                        onChange={(event) => setDecisionReasonById((current) => ({ ...current, [request.id]: event.target.value }))}
                      />
                    </label>
                    <div style={{ display: 'flex', gap: '8px', marginTop: '6px' }}>
                      <Button disabled={decisionPendingId === request.id} onClick={() => void decideRequest(request, 'approve')}>
                        Aprobar
                      </Button>
                      <Button variant="secondary" disabled={decisionPendingId === request.id} onClick={() => void decideRequest(request, 'reject')}>
                        Rechazar
                      </Button>
                    </div>
                  </>
                ) : null}
                {request.status === 'APPROVED' ? (
                  <Button onClick={() => void openCorrectionEditor(request)}>
                    Editar y aplicar corrección
                  </Button>
                ) : null}
              </article>
            );
          })}
          {requestsCursor ? <Button variant="secondary" onClick={() => void loadRequests(requestsCursor, true)}>Cargar más solicitudes</Button> : null}
        </Card>
      );
    })() : null}
    {paymentOrder && <CashierPaymentDialog key={`${paymentOrder.id}:${paymentAuthority}`}
      orderId={paymentOrder.id} folio={paymentOrder.folio} initialMethod={paymentOrder.method}
      authority={paymentAuthority} registerId={configuredRegisterId} request={requestOrder}
      onClose={() => setPaymentOrder(null)} onPaid={async () => { await loadAccounts(); await refreshSelected(); }} />}
    {orderAction && <CashierOrderActionDialog key={`${orderAction.id}:${paymentAuthority}`} orderId={orderAction.id}
      folio={orderAction.folio} authority={paymentAuthority} request={requestOrder} command={orderAction.command}
      label={orderAction.label} paid={orderAction.paid}
      onClose={() => setOrderAction(null)} onApplied={async () => { await loadAccounts(); await refreshSelected(); }} />}
    <Modal isOpen={settlementOpen} onClose={closeSettlement} title="Recibir efectivo del repartidor" contentClassName="orders-history-settlement-modal">
      <div className="orders-history-settlement-dialog" aria-live="polite">
        {settlementResult ? <div className="orders-history-settlement-success" role="status"><strong>Liquidación confirmada</strong><span>{settlementResult.order_count} pedido(s) quedaron pagados por {formatCurrency(settlementResult.total_cents)}.</span><p>Cocina y entrega conservaron su estado. El efectivo quedó atribuido al turno abierto de esta caja.</p>{settlementError ? <p role="alert" className="orders-history-inline-error">{settlementError}</p> : null}<Button onClick={closeSettlement}>Cerrar</Button></div> : <><p>Confirma sólo después de recibir el efectivo exacto de <strong>{selectedDriver?.name || 'este repartidor'}</strong>.</p><dl><div><dt>Pedidos seleccionados</dt><dd>{selectedSettlementOrders.length}</dd></div><div><dt>Efectivo esperado</dt><dd>{formatCurrency(selectedSettlementTotal)}</dd></div><div><dt>Caja</dt><dd>{configuredRegisterId || 'Sin configurar'}</dd></div></dl><p>No se permiten diferencias en esta versión. Si un pedido cambió o ya fue pagado, no se confirmará ninguno.</p>{settlementError ? <p role="alert" className="orders-history-inline-error">{settlementError}</p> : null}<div className="orders-history-settlement-actions"><Button variant="secondary" disabled={settlementBusy} onClick={closeSettlement}>Cancelar</Button><Button disabled={settlementBusy || selectedSettlementOrders.length === 0 || !configuredRegisterId} onClick={() => void confirmDriverSettlement()}>{settlementBusy ? 'Confirmando…' : `Confirmar ${formatCurrency(selectedSettlementTotal)}`}</Button></div></>}
      </div>
    </Modal>
    <Modal isOpen={Boolean(correctionRequest)} onClose={closeCorrectionEditor} title="Corrección compensatoria">
      <div className="orders-history-correction" aria-live="polite">
        <p>La venta, el pago y el corte originales no se editarán. El servidor calcula el total y cualquier cargo o reembolso.</p>
        {correctionProductsLoading ? <p role="status">Cargando pedido y catálogo autorizado…</p> : null}
        {correctionState === 'applied' ? <div className="orders-history-correction-success" role="status"><strong>Corrección aplicada.</strong><span>La aplicación es definitiva; {correctionRefreshWarning || 'la vista y la cola se actualizaron desde el servidor.'}</span><Button onClick={closeCorrectionEditor}>Cerrar</Button></div> : <>
          {correctionError ? <p role="alert" className="orders-history-inline-error">{correctionError}</p> : null}
          {correctionState !== 'conflict' ? <>
            <section aria-label="Líneas corregidas"><div className="orders-history-section-title"><span>Imagen corregida</span><small>Modifica cantidades, elimina o agrega productos.</small></div><div className="orders-history-correction-lines">{correctionLines.length === 0 ? <p role="status">La imagen corregida está vacía: se solicitará al servidor una corrección total.</p> : correctionLines.map((line) => <div key={line.key} className="orders-history-correction-line"><div><strong>{line.productName}</strong><small>{line.sourceLineId ? 'Línea histórica: se conserva por snapshot' : 'Adición: precio y receta serán validados por el servidor'}</small></div><div className="orders-history-correction-quantity"><button type="button" aria-label={`Reducir ${line.productName}`} onClick={() => updateCorrectionQuantity(line.key, line.quantity - 1)} disabled={correctionState === 'submitting'}>−</button><output aria-label={`Cantidad de ${line.productName}`}>{line.quantity}</output><button type="button" aria-label={`Aumentar ${line.productName}`} onClick={() => updateCorrectionQuantity(line.key, line.quantity + 1)} disabled={correctionState === 'submitting' || Boolean(line.originalQuantity && line.quantity >= line.originalQuantity)}>+</button><button type="button" aria-label={`Eliminar ${line.productName}`} onClick={() => updateCorrectionQuantity(line.key, 0)} disabled={correctionState === 'submitting'}>Eliminar</button></div></div>)}</div></section>
            <section className="orders-history-correction-add" aria-label="Agregar producto"><label>Agregar producto<select value={correctionProductId} onChange={(event) => { invalidateCorrectionRetry(); setCorrectionProductId(event.target.value); }} disabled={correctionState === 'submitting'}><option value="">Selecciona un producto activo</option>{correctionProducts.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label><Button variant="secondary" disabled={!correctionProductId || correctionState === 'submitting'} onClick={addCorrectionProduct}>Agregar línea</Button></section>
            {correctionHasInProgressReduction ? <p role="alert" className="orders-history-inline-error">Una reducción afecta producción en curso y no puede aplicarse.</p> : null}
            {correctionCompletedReductions.length > 0 ? <section className="orders-history-correction-dispositions" aria-label="Disposiciones de producción completada"><div className="orders-history-section-title"><span>Producción completada</span><small>Selecciona la disposición requerida para cada reducción.</small></div>{correctionCompletedReductions.map(({ task, reduction, lineName }) => <label key={task.id}>{lineName} · reducción de {reduction}<select value={correctionDispositions[task.id] || ''} onChange={(event) => { invalidateCorrectionRetry(); setCorrectionDispositions((current) => ({ ...current, [task.id]: event.target.value as 'waste' | 'recovery' })); }} disabled={correctionState === 'submitting'}><option value="" disabled>Selecciona una disposición</option><option value="waste">Merma</option><option value="recovery">Recuperación autorizada</option></select></label>)}</section> : null}
            <section className="orders-history-correction-settlement" aria-label="Liquidación de corrección"><div className="orders-history-section-title"><span>Liquidación</span><small>No calcules ni captures diferencia; el backend la deriva.</small></div><label>Método<select value={correctionSettlementMethod} onChange={(event) => { invalidateCorrectionRetry(); setCorrectionSettlementMethod(event.target.value as PaymentMethod); }} disabled={correctionState === 'submitting'}>{PAYMENT_METHODS.map((method) => <option key={method.value} value={method.value}>{method.label}</option>)}</select></label>{correctionSettlementMethod === 'cash' ? <p>La caja configurada se envía para validar el turno; el servidor sólo crea un movimiento si existe una diferencia.</p> : <label>Evidencia de liquidación (una referencia por línea)<textarea value={correctionEvidenceText} maxLength={5000} onChange={(event) => { invalidateCorrectionRetry(); setCorrectionEvidenceText(event.target.value); }} disabled={correctionState === 'submitting'} /></label>}</section>
            <div className="orders-history-correction-actions"><Button variant="secondary" onClick={closeCorrectionEditor} disabled={correctionState === 'submitting'}>Cancelar</Button><Button disabled={correctionState === 'submitting' || correctionHasInProgressReduction || correctionProductsLoading} onClick={() => void submitCorrection()}>{correctionState === 'submitting' ? 'Aplicando…' : correctionState === 'error' ? 'Reintentar aplicación' : 'Confirmar y aplicar'}</Button></div>
          </> : <div className="orders-history-correction-actions"><Button onClick={closeCorrectionEditor}>Cerrar y actualizar</Button></div>}
        </>}
      </div>
    </Modal>
    {thermalOrder && (
      <ThermalReceiptModal
        isOpen={Boolean(thermalOrder)}
        onClose={() => setThermalOrder(null)}
        ticketData={buildTicketPrintData(thermalOrder, { session })}
        kitchenData={buildKitchenPrintData(thermalOrder, { session })}
      />
    )}
  </div>;
};

export default function ScopedHistory() {
  const {session}=usePosSession();
  const access=session?.active_branch ? financialAccessForBranch(session,session.active_branch.id):null;
  if(access && access.state!=='legacy' && (access.state!=='active' || !access.datasets.includes('sales'))) {
    return <OperationalHistory key={`${session?.user.id}:${access.branch_id}:${access.policy_version}`} access={access}/>;
  }
  return <History/>;
}

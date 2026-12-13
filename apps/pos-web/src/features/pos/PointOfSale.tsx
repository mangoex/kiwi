import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Button, Modal } from '@restaurantos/ui';
import {
  fetchApi,
  financialAccessForBranch,
  ApiError,
  loadOperationalOrderConfig,
  offlineOrderStatusLabel,
  operationalOrderRequest,
  getOperationalOrderCommandStatus,
  type OfflineOrderStatus,
  type CashierDraftScope,
  type DeliveryCharge,
  type DeliverySelection,
  deliverySelectionFromDraft,
} from '@restaurantos/api-client';
import { ShoppingBag, Search, Plus, Minus, Coffee, CupSoda, Sandwich, Salad, Wheat, Package, Utensils, Users, UserRound, X, Check, Banknote, CreditCard, Landmark, Trash2, Bike, Mic, Send, Sparkles, LayoutGrid, Star, Printer, CalendarClock } from 'lucide-react';
import {
  ThermalReceiptModal,
  buildTicketPrintData,
  buildKitchenPrintData,
  dispatchPosPrintJob,
  loadPrinterConfig,
  type OrderLike,
} from '../printing';
import { usePosSession } from '../../session';
import { formatMxnCents } from './cartMoney';
import { DeliveryFeeControl } from './DeliveryFeeControl';
import {
  resolveEditableLineProduct,
  type EditableCatalogProduct,
  type EditableLineSnapshot,
} from './editableOrderRestore';
import {
  catalogProjectionState,
  validateCatalogClassificationSnapshot,
  CATALOG_MENU_GROUPS,
  categoriesForCatalogMenuGroup,
  filterProductsForCategoryOption,
  productsForCatalogMenuGroup,
  resolveCategoryOptionState,
  transitionCatalogNavigation,
  type CatalogMenuGroupId,
  type CategorySelectionGroup,
} from './categoryOptionFlow';
import { productCardPresentation } from './productCardPresentation';
import { appendDictationText, ASSISTED_DICTATION_SILENCE_MS, shouldRestartDictation } from './assistedDictation';
import { componentDrilldownAfterToggle, modifierSelectionsMeetMinimums, progressiveCatalogStage } from './progressiveCatalogFlow';
import {
  checkoutConfirmButtonLabel,
  nextCheckoutPaymentMethod,
  parseCartQuantity,
  requiredGroupsFirst,
  requiresCheckoutPaymentMethod,
  showsCheckoutPaymentMethods,
} from './cashierCapture';
import {
  canSwitchOrderModePreservingCart,
  formatDeliveryChangePreview,
  getOrderFlowStage,
  isValidPickupTime,
  mapRecentOrderToCart,
  normalizeTenDigitPhone,
  resetFieldsOnOrderModeChange,
  shouldShowClosingActions,
  type OneOffDeliveryAddress,
  type PosBirthdayStatus,
  type PosOrderMode,
  type PosRecentOrder,
} from './posOrderFlow';
import { OrderModeStartPanel, type PanelPosCustomer } from './OrderModeStartPanel';
import { CustomerInlineEditModal } from './CustomerInlineEditModal';
import { CustomerRecentOrdersModal } from './CustomerRecentOrdersModal';
import { CashTenderFields } from './CashTenderFields';
import { useCashTenderPreview } from './useCashTenderPreview';
import {
  hasCashLeg,
  MAX_PAYMENT_LEGS,
  PAYMENT_METHOD_VALUES,
  paymentWasDefinitelyRejected,
  readPaymentAttempt,
  submitCashierPayment,
  type PaymentLeg,
} from './cashierPayment';
import {
  SplitPaymentEditor,
  createDefaultSplitDrafts,
  parseSplitDrafts,
  type SplitLegDraft,
} from './SplitPaymentEditor';
import { readPendingOrderAction } from './CashierOrderActionDialog';
import { useCashierDrafts } from './useCashierDrafts';
import {OrderExceptionDialog} from './OrderExceptionDialog';
import {parseAttendedOrder} from '../history/operationalOrders';
import {
  isAssistedDraftComplete,
  selectedForQuestion,
  toggleAssistedOption,
  type AssistedOrderDraft,
} from './assistedOrderDraft';
import {
  addDismissedUpsellProduct,
  getVisibleUpsellRecommendations,
  type UpsellRecommendation,
} from './upsellSuggestions';

const getProductIcon = (category: string, size: number = 40) => {
  const cat = (category || '').toLowerCase();
  if (cat.includes('café') || cat.includes('matcha')) return <Coffee size={size} strokeWidth={1.5} />;
  if (cat.includes('jugo') || cat.includes('agua') || cat.includes('bebida') || cat.includes('smoothie') || cat.includes('extracto') || cat.includes('drink')) return <CupSoda size={size} strokeWidth={1.5} />;
  if (cat.includes('ensalada')) return <Salad size={size} strokeWidth={1.5} />;
  if (cat.includes('panadería') || cat.includes('pan') || cat.includes('dessert')) return <Wheat size={size} strokeWidth={1.5} />;
  if (cat.includes('emparedado') || cat.includes('sando') || cat.includes('burger')) return <Sandwich size={size} strokeWidth={1.5} />;
  if (cat.includes('combo')) return <Package size={size} strokeWidth={1.5} />;
  return <Utensils size={size} strokeWidth={1.5} />;
};

const getCatalogGroupIcon = (groupId: CatalogMenuGroupId) => {
  if (groupId === 'all') return <LayoutGrid size={24} strokeWidth={1.7} />;
  if (groupId === 'food') return <Utensils size={24} strokeWidth={1.7} />;
  if (groupId === 'drinks') return <CupSoda size={24} strokeWidth={1.7} />;
  if (groupId === 'favorites') return <Star size={24} strokeWidth={1.7} />;
  return <Package size={24} strokeWidth={1.7} />;
};

type Product = EditableCatalogProduct & {
  classification_code?: string | null;
  catalog_classification_mode?: string;
  catalog_generation?: number;
  catalog_hash?: string;
  catalog_projection_hash?: string;
  category_id?: string;
  status?: string;
  is_available?: boolean;
  selection?: {
    group_id: string;
    group_code: string;
    group_name: string;
    value_id: string;
    value_code: string;
    value_name: string;
    value_display_order: number;
  } | null;
};

interface PosCategory {
  id: string;
  name: string;
  display_order: number;
  selection_group?: CategorySelectionGroup | null;
}

interface CartItem extends Product {
  lineId: string;
  sourceLineId?: string;
  quantity: number;
  modifiers: SelectedModifier[];
  commentPresets: SelectedOrderComment[];
  ingredientExtras: SelectedIngredientExtra[];
  notes: string;
}

interface OrderQuote {
  schema_version: 'order-quote.v1' | 'order-quote.v2';
  delivery_charge?: DeliveryCharge | null;
  delivery_quote_reference?: string | null;
  branch_id: string;
  currency: 'MXN';
  lines: Array<{
    product_id: string;
    quantity: number;
    unit_price_cents: number;
    modifier_total_cents: number;
    line_total_cents: number;
  }>;
  subtotal_cents: number;
  adjustment_cents: number;
  adjustment_reason: string | null;
  birthday_courtesy_applied?: boolean;
  birthday_discount_cents?: number;
  delivery_cash_tender_cents?: number | null;
  delivery_change_cents?: number | null;
  tax_cents: number | null;
  total_cents: number;
}

type QuoteState = 'idle' | 'loading' | 'ready' | 'error';
type CheckoutState = 'idle' | 'submitting' | 'error';

const buildOrderLines = (items: CartItem[]) => items.map((item) => ({
  product_id: item.id,
  quantity: item.quantity,
  notes: item.notes,
  ...(item.sourceLineId ? { source_line_id: item.sourceLineId } : {}),
  modifiers: item.modifiers.map((modifier) => ({
    option_id: modifier.option_id,
    text: modifier.text,
    component_modifiers: modifier.component_modifiers?.map((child) => ({
      option_id: child.option_id,
      text: child.text,
    })),
  })),
  comment_preset_ids: item.commentPresets.map((comment) => comment.id),
  ingredient_extras: item.ingredientExtras.map((extra) => ({
    extra_id: extra.extra_id,
    portions: extra.portions,
  })),
}));

interface IngredientExtra { extra_id: string; id?: string; name: string; portion_quantity: string; sale_price_cents: number; station: 'kitchen' | 'drinks' | 'packing'; unit_code?: string; }
interface SelectedIngredientExtra extends IngredientExtra { portions: number; }
interface SelectedOrderComment { id: string; text: string; }
interface ModifierOption { id: string; name: string; effect_type: string; price_delta_cents: number; kitchen_text: string; component_product_id?: string; component_product_name?: string; variation_kind?: 'ingredient_extra' | 'order_comment'; variation_id?: string; action?: 'add'; }
interface ModifierGroup { id: string; name: string; minimum_selections: number; maximum_selections: number; included_selections?: number; options: ModifierOption[]; }
interface SelectedModifier { option_id: string; option_name: string; price_delta_cents: number; text?: string; component_modifiers?: SelectedModifier[]; }
interface EditableOrderLine extends EditableLineSnapshot {
  id: string;
  quantity: number;
  selected_modifiers: Array<Record<string, any>>;
  line_notes?: string | null;
}
interface EditableOrder {
  delivery_charge?: Pick<DeliveryCharge,'selection'> | null;
  id: string;
  folio: string;
  version: number;
  owner_name?: string;
  order_type: string;
  payment_method_intent?: PaymentMethod | null;
  editable: boolean;
  edit_block_reason?: string | null;
  lines: EditableOrderLine[];
}

export function shouldAddProductWithoutModifiers(groups: ModifierGroup[]): boolean {
  return groups.length === 0;
}

export function toggleIngredientVariationSelection(selected: string[], options: ModifierOption[], optionId: string): string[] {
  if (selected.includes(optionId)) return selected.filter((id) => id !== optionId);
  const option = options.find((item) => item.id === optionId);
  if (!option?.variation_id) return [...selected, optionId];
  return [...selected.filter((id) => options.find((item) => item.id === id)?.variation_id !== option.variation_id), optionId];
}

interface PosCustomerAddress {
  id: string;
  alias: string;
  street: string;
  exterior_number: string;
  interior_number?: string | null;
  neighborhood: string;
  postal_code?: string;
  city?: string;
  municipality?: string;
  state?: string;
  is_default: boolean;
  status: string;
}

type PosCustomer = PanelPosCustomer;

interface PosCustomerLookupResponse {
  branch_id: string;
  exact_match?: PosCustomer | null;
  items: PosCustomer[];
}

interface DeliveryDriver {
  id: string;
  name: string;
  phone: string;
  motorcycle_plate: string;
}

type CustomerLookupStatus = 'idle' | 'searching' | 'found' | 'not-found' | 'error';
type BrowserSpeechRecognition = { lang: string; interimResults: boolean; continuous: boolean; onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null; onend: (() => void) | null; onerror: ((event: { error?: string }) => void) | null; start: () => void; stop: () => void; };
type BrowserSpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

const ORDER_TYPES: ReadonlyArray<{ value: PosOrderMode; label: string }> = [
  { value: 'delivery', label: 'A domicilio' },
  { value: 'takeout', label: 'Para recoger' },
  { value: 'dine-in', label: 'En tienda' },
];

const PAYMENT_METHODS = [
  { value: 'cash', label: 'Efectivo', description: 'Pago en caja', icon: Banknote },
  { value: 'debit_card', label: 'Débito', description: 'Tarjeta de débito', icon: CreditCard },
  { value: 'credit_card', label: 'Crédito', description: 'Tarjeta de crédito', icon: CreditCard },
  { value: 'transfer', label: 'Transferencia', description: 'Transferencia bancaria', icon: Landmark },
] as const;

type PaymentMethod = typeof PAYMENT_METHODS[number]['value'];

type RecoveredOrder = { id: string; folio: string; total_cents: number };
type PendingCheckout = {
  schemaVersion: 1 | 2;
  branchId: string;
  registerId: string;
  orderKey: string;
  paymentKey: string;
  paymentMethod: PaymentMethod;
  paymentLegs?: PaymentLeg[];
  requiresPayment: boolean;
  transportMode?: 'online' | 'local';
  gatewayUrl?: string;
  gatewayDeviceId?: string;
  userId?: string;
  receivedCash?: string;
  paymentTotalCents?: number;
};

const PENDING_CHECKOUT_STORAGE_KEY = 'pos_pending_checkout_v1';
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function readPendingCheckout(): PendingCheckout | null {
  try {
    const raw = sessionStorage.getItem(PENDING_CHECKOUT_STORAGE_KEY);
    if (!raw) return null;
    const candidate = JSON.parse(raw) as Partial<PendingCheckout>;
    const validPaymentMethod = PAYMENT_METHODS.some(
      (method) => method.value === candidate.paymentMethod,
    );
    const validLegs = candidate.paymentLegs === undefined || (
      Array.isArray(candidate.paymentLegs)
      && candidate.paymentLegs.length >= 1
      && candidate.paymentLegs.length <= MAX_PAYMENT_LEGS
      && candidate.paymentLegs.every((leg) => (
        Boolean(leg) && typeof leg === 'object'
        && (PAYMENT_METHOD_VALUES as readonly string[]).includes(String(leg.method))
        && Number.isSafeInteger(leg.amount_cents) && leg.amount_cents > 0
      ))
    );
    const cashPresent = candidate.paymentLegs
      ? hasCashLeg({ payments: candidate.paymentLegs })
      : candidate.paymentMethod === 'cash';
    if (
      (candidate.schemaVersion !== 1 && candidate.schemaVersion !== 2)
      || typeof candidate.branchId !== 'string' || !UUID_PATTERN.test(candidate.branchId)
      || typeof candidate.registerId !== 'string' || !candidate.registerId.trim()
      || typeof candidate.orderKey !== 'string' || !UUID_PATTERN.test(candidate.orderKey)
      || typeof candidate.paymentKey !== 'string' || !UUID_PATTERN.test(candidate.paymentKey)
      || typeof candidate.requiresPayment !== 'boolean'
      || !validPaymentMethod
      || !validLegs
      || (candidate.receivedCash !== undefined && (typeof candidate.receivedCash !== 'string' || !cashPresent))
      || (candidate.paymentTotalCents !== undefined && (!Number.isSafeInteger(candidate.paymentTotalCents) || candidate.paymentTotalCents <= 0))
      || (candidate.schemaVersion === 2 && !['online', 'local'].includes(String(candidate.transportMode)))
    ) {
      throw new Error('El intento de confirmación guardado es inválido. Revisa Pedidos antes de iniciar otra venta.');
    }
    return candidate as PendingCheckout;
  } catch {
    throw new Error('No fue posible leer el intento de confirmación guardado. No inicies otra venta hasta resolverlo.');
  }
}

function clearPendingCheckout(expectedKey: string) {
  try {
    if (readPendingCheckout()?.orderKey === expectedKey) sessionStorage.removeItem(PENDING_CHECKOUT_STORAGE_KEY);
  } catch {
    // A disabled storage backend must not crash logout or the POS render.
  }
}

function validMexicanPhone(value: string): string {
  const digits = value.replace(/\D/g, '');
  if (digits.length === 10) return digits;
  if (digits.length === 12 && digits.startsWith('52')) return digits;
  return '';
}

const orderErrorMessage = (code?: string, message?: string) => {
  if (code === 'cash_shift_required') {
    return 'La caja no está abierta. Ve a Configuración > Turno y Caja, configura esta terminal y abre un turno antes de cobrar.';
  }
  if (code === 'permission_denied') {
    return 'Tu usuario no tiene permiso para crear pedidos o cobrar en esta sucursal.';
  }
  if (code === 'actor_required') {
    return 'Tu sesión expiró. Inicia sesión otra vez para continuar en el POS.';
  }
  if (code === 'product_unavailable') {
    return 'Uno de los productos no está disponible en la sucursal actual.';
  }
  return message || 'Error al crear la orden.';
};

const PointOfSale = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { editOrderId: routeEditOrderId = '' } = useParams<{ editOrderId?: string }>();
  // Keep old bookmarked links working while the explicit route is the
  // authoritative way to carry the selected order into edit mode.
  const editOrderId = routeEditOrderId || searchParams.get('edit_order_id') || '';
  const { session, state: sessionState, hasPermission, selectBranch } = usePosSession();
  const branchId = session?.active_branch?.id || '';
  const protectedPolicy = session && branchId ? financialAccessForBranch(session, branchId) : null;
  const showCatalogVisuals = session?.active_branch?.pos_catalog_visuals_enabled !== false;
  const allowedBranches = session?.allowed_branches || [];
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  const [branchSwitching, setBranchSwitching] = useState(false);
  const [branchSwitchError, setBranchSwitchError] = useState('');

  const changeActiveBranch = async (targetBranchId:string):Promise<boolean> => {
    if (!session || targetBranchId === branchId) return true;
    const target = allowedBranches.find((branch) => branch.id === targetBranchId);
    if (!target) {
      setBranchSwitchError('La sucursal seleccionada ya no está autorizada.');
      return false;
    }
    if (!window.confirm(`Cambiarás la operación del POS a ${target.name}. ¿Deseas continuar?`)) return false;
    setBranchSwitchError('');
    setBranchSwitching(true);
    try {
      return await selectBranch(targetBranchId);
    } catch (error) {
      setBranchSwitchError(error instanceof Error ? error.message : 'No se pudo cambiar de sucursal.');
      return false;
    } finally {
      setBranchSwitching(false);
    }
  };

  const [activeMenuGroup, setActiveMenuGroup] = useState<CatalogMenuGroupId>('all');
  const [activeCategory, setActiveCategory] = useState('');
  const [favoriteProductIds, setFavoriteProductIds] = useState<string[]>([]);
  const [selectedOptionValueId, setSelectedOptionValueId] = useState('');
  const [isPaymentOpen, setPaymentOpen] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod | null>(null);
  const [receivedCash, setReceivedCash] = useState('');
  const [splitMode, setSplitMode] = useState(false);
  const [splitDrafts, setSplitDrafts] = useState<SplitLegDraft[]>(() => createDefaultSplitDrafts());
  const [cart, setCart] = useState<CartItem[]>([]);
  const [orderQuote, setOrderQuote] = useState<OrderQuote | null>(null);
  const [deliverySelection, setDeliverySelection] = useState<DeliverySelection>({ mode: 'AUTO' });
  const [editingOrder, setEditingOrder] = useState<EditableOrder | null>(null);
  const [exceptionCommand,setExceptionCommand]=useState<Record<string,unknown>|null>(null);
  const [quoteState, setQuoteState] = useState<QuoteState>('idle');
  const [deliveryQuoteRefresh, setDeliveryQuoteRefresh] = useState(0);
  const [checkoutState, setCheckoutState] = useState<CheckoutState>('idle');
  const [quoteError, setQuoteError] = useState('');
  const [modifierProduct, setModifierProduct] = useState<Product | null>(null);
  const [modifierGroups, setModifierGroups] = useState<ModifierGroup[]>([]);
  const [activeModifierGroupId, setActiveModifierGroupId] = useState('');
  const [modifierSelections, setModifierSelections] = useState<Record<string, string[]>>({});
  const [modifierText, setModifierText] = useState<Record<string, string>>({});
  const [componentGroups, setComponentGroups] = useState<Record<string, ModifierGroup[]>>({});
  const [componentSelections, setComponentSelections] = useState<Record<string, string[]>>({});
  const [componentText, setComponentText] = useState<Record<string, string>>({});
  const [componentLoading, setComponentLoading] = useState<Record<string, boolean>>({});
  const [activeComponentOptionId, setActiveComponentOptionId] = useState('');
  const [modifierError, setModifierError] = useState('');
  const [modifierLoadError, setModifierLoadError] = useState('');
  const [modifierQuantity, setModifierQuantity] = useState(1);
  const [extraModalOpen, setExtraModalOpen] = useState(false);
  const [availableExtras, setAvailableExtras] = useState<IngredientExtra[]>([]);
  const [extraTargetLineId, setExtraTargetLineId] = useState('');
  const [extraSelections, setExtraSelections] = useState<Record<string, number>>({});
  const [extraError, setExtraError] = useState('');
  const [extrasLoading, setExtrasLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [assistedCaptureOpen, setAssistedCaptureOpen] = useState(false);
  const [assistedText, setAssistedText] = useState('');
  const [assistedDraft, setAssistedDraft] = useState<AssistedOrderDraft | null>(null);
  const [assistedDictating, setAssistedDictating] = useState(false);
  const [assistedLoading, setAssistedLoading] = useState(false);
  const [assistedError, setAssistedError] = useState('');
  const assistedRecognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const assistedDictationStoppedRef = useRef(true);
  const assistedDictationLastResultRef = useRef(0);
  const assistedDictationRestartRef = useRef<number | null>(null);
  const assistedDictationDeadlineRef = useRef<number | null>(null);
  const assistedTextRef = useRef('');

  const [ownerName, setOwnerName] = useState('');
  const [confirmation, setConfirmation] = useState<{ id: string; folio: string; paid: boolean; change?: number; warning?: string; scheduledFor?: string | null } | null>(null);
  const [confirmedPrintOrder, setConfirmedPrintOrder] = useState<OrderLike | null>(null);
  const [confirmedCashTender, setConfirmedCashTender] = useState<{ receivedCents: number; changeCents: number } | null>(null);
  const [confirmedReceiptOpen, setConfirmedReceiptOpen] = useState(false);
  const [autoPrintStatus, setAutoPrintStatus] = useState('');
  const [orderType, setOrderType] = useState<PosOrderMode>('takeout');
  const [orderModeSelected, setOrderModeSelected] = useState(false);
  const [estimatedPickupTime, setEstimatedPickupTime] = useState('');
  const [deliveryCashTender, setDeliveryCashTender] = useState('');
  const [deliveryAddressOverride, setDeliveryAddressOverride] = useState<OneOffDeliveryAddress | null>(null);
  const [applyBirthdayCourtesy, setApplyBirthdayCourtesy] = useState(false);
  const [inlineEditCustomerOpen, setInlineEditCustomerOpen] = useState(false);
  const [recentOrdersOpen, setRecentOrdersOpen] = useState(false);
  const [recentRepeatNotice, setRecentRepeatNotice] = useState('');
  const [isScheduled, setIsScheduled] = useState(false);
  const [scheduledDate, setScheduledDate] = useState(() => new Date().toLocaleDateString('en-CA'));
  const [scheduledTime, setScheduledTime] = useState('');
  const [scheduledPhone, setScheduledPhone] = useState('');
  const [scheduleError, setScheduleError] = useState('');
  const [branchOperatingHours, setBranchOperatingHours] = useState<Array<{ day_of_week: number; is_open: boolean; open_time: string | null; close_time: string | null }>>([]);
  const [lineEditor, setLineEditor] = useState<{ lineId: string; quantity: string; notes: string } | null>(null);
  const [heldOpen, setHeldOpen] = useState(false);
  const [confirmDiscardDraftId, setConfirmDiscardDraftId] = useState<string | null>(null);
  const [draftActionError, setDraftActionError] = useState('');
  const [draftRestorationNotice, setDraftRestorationNotice] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [searchResults, setSearchResults] = useState<PosCustomer[]>([]);
  const [customerLookupStatus, setCustomerLookupStatus] = useState<CustomerLookupStatus>('idle');
  const [customerSearchError, setCustomerSearchError] = useState('');
  const [newCustomerName, setNewCustomerName] = useState('');
  const [newCustomerEmail, setNewCustomerEmail] = useState('');
  const [newCustomerBirthdayDay, setNewCustomerBirthdayDay] = useState('');
  const [newCustomerBirthdayMonth, setNewCustomerBirthdayMonth] = useState('');
  const [newCustomerBirthdayYear, setNewCustomerBirthdayYear] = useState('');
  const [newCustomerMarketingOptIn, setNewCustomerMarketingOptIn] = useState(false);
  const [newCustomerPrivacyAccepted, setNewCustomerPrivacyAccepted] = useState(false);
  const [takeoutWantsLoyalty, setTakeoutWantsLoyalty] = useState(false);
  const [dineInWantsLoyalty, setDineInWantsLoyalty] = useState(false);
  const [creatingCustomer, setCreatingCustomer] = useState(false);
  const [createCustomerError, setCreateCustomerError] = useState('');
  const [isCourtesyModalOpen, setIsCourtesyModalOpen] = useState(false);
  const [adjustmentAuthorizationId, setAdjustmentAuthorizationId] = useState<string | null>(null);
  const [courtesyReason, setCourtesyReason] = useState('');
  const [tempCourtesyType, setTempCourtesyType] = useState<'percent' | 'fixed' | 'courtesy'>('percent');
  const [tempCourtesyValue, setTempCourtesyValue] = useState('10');
  const [tempReason, setTempReason] = useState('Cortesía de la casa');
  const [supervisorPin, setSupervisorPin] = useState('');
  const [supervisorIdentity, setSupervisorIdentity] = useState('');
  const [pinError, setPinError] = useState('');
  const [selectedCustomer, setSelectedCustomer] = useState<PosCustomer | null>(null);
  const [upsellRecs, setUpsellRecs] = useState<UpsellRecommendation[]>([]);
  const [dismissedUpsellProductIds, setDismissedUpsellProductIds] = useState<Set<string>>(() => new Set());
  const [upsellPanelDismissed, setUpsellPanelDismissed] = useState(false);
  const [selectedAddressId, setSelectedAddressId] = useState('');
  const [showAddressForm, setShowAddressForm] = useState(false);
  const [availableDrivers, setAvailableDrivers] = useState<DeliveryDriver[]>([]);
  const [selectedDriverId, setSelectedDriverId] = useState('');
  const [driverPickerOpen, setDriverPickerOpen] = useState(false);
  const [driversLoading, setDriversLoading] = useState(false);
  const [driversError, setDriversError] = useState('');
  const searchControllerRef = useRef<AbortController | null>(null);
  const checkoutIntentRef = useRef<{ fingerprint: string; key: string; paymentKey: string } | null>(null);
  const checkoutRecoveryStartedRef = useRef(false);
  const [offlineOrderStatus, setOfflineOrderStatus] = useState<OfflineOrderStatus | null>(null);
  const [pendingOfflineCommandId, setPendingOfflineCommandId] = useState<string | null>(null);
  let operationalConfig: ReturnType<typeof loadOperationalOrderConfig> = null;
  let operationalConfigError: Error | null = null;
  try {
    operationalConfig = loadOperationalOrderConfig();
    if (operationalConfig && operationalConfig.branchId !== branchId) throw new Error('La operación local pertenece a otra sucursal.');
  } catch (error) {
    operationalConfigError = error instanceof Error ? error : new Error('operational_order_config_invalid');
  }
  const localOrderConfig = operationalConfig?.branchId === branchId ? operationalConfig : null;
  const showBranchSelector = allowedBranches.length > 1 && Boolean(
    session?.scope.level === 'organization' || hasPermission('pos.branch.select'),
  );
  const canSelectBranch = Boolean(session && session.scope.can_select_branch && online
    && !operationalConfig && !operationalConfigError);
  const branchSelectionNotice = operationalConfigError
    ? 'Revisa la configuración de operación local antes de cambiar de sucursal.'
    : operationalConfig ? 'Este POS está vinculado al gateway de esta sucursal. El cambio está bloqueado.'
    : !online ? 'Conéctate a internet para cambiar de sucursal.'
    : session?.scope.branch_selection_block_reason === 'rollout_disabled'
      ? 'El cambio de sucursal aún no está habilitado en el servidor.'
    : !canSelectBranch ? 'Tu sesión no tiene habilitado el cambio de sucursal.' : '';
  const requestOrder = async <T,>(endpoint: string, options: RequestInit = {}): Promise<T> => {
    if (operationalConfigError) throw operationalConfigError;
    if (operationalConfig && !localOrderConfig) throw new Error('La configuración operacional pertenece a otra sucursal.');
    return localOrderConfig
      ? operationalOrderRequest<T>(localOrderConfig, endpoint, options)
      : fetchApi<T>(endpoint, options);
  };
  const immediateSplitActive = !editingOrder && !isScheduled && orderType === 'dine-in' && splitMode;
  const parsedSplit = parseSplitDrafts(splitDrafts);
  const splitHasCash = splitDrafts.some((leg) => leg.method === 'cash');
  const splitCashLegsPresent = parsedSplit.previewLegs.some((leg) => leg.method === 'cash');
  const cashPreviewPayload: Record<string, unknown> | null = isPaymentOpen && cart.length && orderType === 'dine-in' && !editingOrder && !isScheduled
    ? (immediateSplitActive
      ? (!parsedSplit.hasSyntaxErrors && parsedSplit.previewLegs.length > 0
        ? {
          branch_id: branchId,
          lines: buildOrderLines(cart),
          payments: parsedSplit.previewLegs,
          ...(splitCashLegsPresent && receivedCash.trim() ? { received_cash: receivedCash } : {}),
          adjustment_authorization_id: adjustmentAuthorizationId || undefined,
          order_type: orderType,
          customer_id: selectedCustomer?.id || undefined,
          apply_birthday_courtesy: applyBirthdayCourtesy && !editingOrder && !localOrderConfig ? true : undefined,
        }
        : null)
      : (paymentMethod === 'cash' && receivedCash.trim()
        ? {
          branch_id: branchId,
          lines: buildOrderLines(cart),
          received_cash: receivedCash,
          adjustment_authorization_id: adjustmentAuthorizationId || undefined,
          customer_id: selectedCustomer?.id || undefined,
          apply_birthday_courtesy: applyBirthdayCourtesy && !editingOrder && !localOrderConfig ? true : undefined,
        }
        : null))
    : null;
  const cashPreview = useCashTenderPreview(requestOrder,
    JSON.stringify([session?.user.id, branchId, localStorage.getItem('pos_register_id'), localOrderConfig?.gatewayUrl, localOrderConfig?.deviceId]),
    '/orders/quote', cashPreviewPayload);
  const cashReady = Boolean(cashPreview?.data?.cash_tender?.can_confirm
    && cashPreview.data.total_cents === orderQuote?.total_cents);
  const splitRemainingCents = immediateSplitActive
    ? parsedSplit.previewLegs.length > 0
      ? (cashPreview?.data?.payment_split?.remaining_cents ?? null)
      : (!parsedSplit.hasSyntaxErrors && (orderQuote?.total_cents ?? 0) > 0 ? orderQuote!.total_cents : null)
    : null;
  const splitIsBalanced = Boolean(
    immediateSplitActive
    && parsedSplit.valid
    && cashPreview?.data?.payment_split?.is_balanced
    && cashPreview.data.total_cents === orderQuote?.total_cents,
  );
  const splitReady = Boolean(
    splitIsBalanced
    && (!splitHasCash || Boolean(cashPreview?.data?.cash_tender?.can_confirm)),
  );
  useEffect(() => {
    if (editingOrder || isScheduled || orderType !== 'dine-in') {
      setSplitMode(false);
    }
  }, [editingOrder, isScheduled, orderType]);
  const recordOfflineOrderStatus = (response: unknown) => {
    const offline = (response as { _offline?: { status?: OfflineOrderStatus; command_id?: string } } | null)?._offline;
    const status = offline?.status;
    if (status) setOfflineOrderStatus(status);
    if (status === 'PENDING_SYNC' && offline?.command_id) setPendingOfflineCommandId(offline.command_id);
    if (status === 'CONFIRMED' || status === 'CONFLICT') setPendingOfflineCommandId(null);
  };

  useEffect(() => {
    if (!localOrderConfig || !pendingOfflineCommandId) return undefined;
    let active = true;
    const refresh = async () => {
      try {
        const status = await getOperationalOrderCommandStatus(localOrderConfig, pendingOfflineCommandId);
        if (active) recordOfflineOrderStatus(status);
      } catch {
        // A temporary gateway failure preserves the visible pending state and command identity.
      }
    };
    const interval = window.setInterval(() => void refresh(), 5_000);
    void refresh();
    return () => { active = false; window.clearInterval(interval); };
  }, [localOrderConfig, pendingOfflineCommandId]);

  useEffect(() => {
    setDismissedUpsellProductIds(new Set());
    setUpsellPanelDismissed(false);
  }, [selectedCustomer?.id]);

  useEffect(() => {
    if (!selectedCustomer) {
      setUpsellRecs([]);
      return;
    }
    const currentProductIds = cart.map((c) => c.id).filter(Boolean);
    fetchApi('/admin-ai/customer-recommendations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customer_id: selectedCustomer.id,
        current_product_ids: currentProductIds,
      }),
    })
      .then((res: any) => {
        if (res?.recommendations) {
          setUpsellRecs(res.recommendations);
        }
      })
      .catch(() => setUpsellRecs([]));
  }, [selectedCustomer, cart.length]);



  useEffect(() => {
    if (!branchId || cart.length === 0) {
      setOrderQuote(null);
      setQuoteState('idle');
      setQuoteError('');
      return undefined;
    }
    const controller = new AbortController();
    setOrderQuote(null);
    setQuoteState('loading');
    setQuoteError('');
    const timeout = window.setTimeout(async () => {
      try {
        const quote = await requestOrder<OrderQuote>('/orders/quote', {
          method: 'POST',
          signal: controller.signal,
          body: JSON.stringify({
            branch_id: branchId,
            lines: editingOrder ? buildOrderLines(cart).map((line) => ({ ...line, source_line_id: line.source_line_id ?? null })) : buildOrderLines(cart),
            customer_id: selectedCustomer?.id || undefined,
            adjustment_authorization_id: adjustmentAuthorizationId || undefined,
            apply_birthday_courtesy: applyBirthdayCourtesy && !editingOrder && !localOrderConfig ? true : undefined,
            order_type: orderType,
            delivery_selection: orderType === 'delivery' ? deliverySelection : undefined,
            delivery_cash_tender: orderType === 'delivery' && !isScheduled && paymentMethod === 'cash' && deliveryCashTender.trim() ? deliveryCashTender.trim() : undefined,
            order_id: editingOrder?.id,
          }),
        });
        if (controller.signal.aborted) return;
        setOrderQuote(quote);
        setQuoteState('ready');
      } catch (error) {
        if (controller.signal.aborted) return;
        if (adjustmentAuthorizationId) {
          setAdjustmentAuthorizationId(null);
          setCourtesyReason('');
        }
        if (
          applyBirthdayCourtesy
          && error instanceof ApiError
          && (
            error.code === 'birthday_courtesy_adjustment_conflict'
            || error.code === 'birthday_courtesy_already_redeemed'
            || error.code === 'birthday_courtesy_not_eligible'
          )
        ) {
          setApplyBirthdayCourtesy(false);
        }
        setOrderQuote(null);
        setQuoteState('error');
        setQuoteError(
          error instanceof ApiError ? error.message : 'No fue posible calcular el total.',
        );
      }
    }, 180);
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [adjustmentAuthorizationId, applyBirthdayCourtesy, branchId, cart, orderType, isScheduled, paymentMethod, deliveryCashTender, deliverySelection, deliveryQuoteRefresh, editingOrder?.id, selectedCustomer?.id, session?.user.id, operationalConfig?.gatewayUrl, operationalConfig?.deviceId]);

  useEffect(() => {
    if (!orderQuote?.delivery_quote_reference || checkoutState === 'submitting') return;
    const refresh = window.setTimeout(() => setDeliveryQuoteRefresh((value) => value + 1), 90_000);
    return () => window.clearTimeout(refresh);
  }, [orderQuote?.delivery_quote_reference, checkoutState]);

  const [categories, setCategories] = useState<PosCategory[]>([{ id: '', name: 'Todas', display_order: -1, selection_group: null }]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [catalogError, setCatalogError] = useState('');
  const [catalogRetryNonce, setCatalogRetryNonce] = useState(0);
  const lastCatalogBranch = useRef('');
  const [editLoadError, setEditLoadError] = useState('');
  const registerIdForDraft = (localStorage.getItem('pos_register_id') || '').trim();
  const draftScope: CashierDraftScope | null = session?.user.id && branchId && registerIdForDraft && !operationalConfigError
    ? { userId: session.user.id, branchId, registerId: registerIdForDraft,
      transport: localOrderConfig ? 'local' : 'online', gatewayUrl: localOrderConfig?.gatewayUrl, deviceId: localOrderConfig?.deviceId }
    : null;
  const draftCustomer = selectedCustomer ? {
    id: selectedCustomer.id, name: selectedCustomer.name,
    addresses: selectedCustomer.addresses.map((address) => ({ id: address.id, alias: address.alias,
      street: address.street, exterior_number: address.exterior_number, interior_number: address.interior_number,
      neighborhood: address.neighborhood, postal_code: address.postal_code, city: address.city,
      municipality: address.municipality, state: address.state, is_default: address.is_default, status: address.status })),
    phones: selectedCustomer.phones?.map((phone) => ({ captured_number: phone.captured_number, normalized_number: phone.normalized_number })),
  } : null;
  const drafts = useCashierDrafts<CartItem>(draftScope, !editOrderId && sessionState.status === 'ok',
    { cart, ownerName, orderType, paymentMethod,
      customerId: selectedCustomer?.id || '', addressId: selectedAddressId, driverId: selectedDriverId, customer: draftCustomer,
      deliverySelection,
      orderModeSelected,
      estimatedPickupTime,
      deliveryCashTender,
      deliveryAddressOverride,
      applyBirthdayCourtesy,
      requiresAdjustmentReview: Boolean(adjustmentAuthorizationId) },
    (draft) => {
      clearCustomer(); setAvailableDrivers([]); setModifierProduct(null); setExtraModalOpen(false); setLineEditor(null);
      setCart(draft?.cart || []); setOwnerName(draft?.ownerName || ''); setOrderType(draft?.orderType || 'takeout');
      setOrderModeSelected(Boolean(draft && (draft.orderModeSelected || draft.cart.length > 0)));
      setPaymentMethod(draft?.paymentMethod || null); setReceivedCash(''); setSelectedCustomer(draft?.customer || null);
      setSelectedAddressId(draft?.addressId || ''); setSelectedDriverId(draft?.driverId || '');
      setEstimatedPickupTime(draft?.estimatedPickupTime || '');
      setDeliveryCashTender(draft?.deliveryCashTender || '');
      setDeliveryAddressOverride(draft?.deliveryAddressOverride ?? null);
      setApplyBirthdayCourtesy(Boolean(draft?.applyBirthdayCourtesy));
      setDeliverySelection(deliverySelectionFromDraft(draft?.deliverySelection));
      setCustomerPhone(draft?.customer?.phones?.[0]?.captured_number || '');
      setAdjustmentAuthorizationId(null); setCourtesyReason(''); setPaymentOpen(false);
      setSplitMode(false); setSplitDrafts(createDefaultSplitDrafts());
      setDraftRestorationNotice(draft?.requiresAdjustmentReview ? 'La captura tenía un ajuste de precio. Revisa el total y solicita nuevamente su autorización antes de confirmar.' : '');
      checkoutIntentRef.current = null;
    }, () => Boolean(readPendingCheckout() || readPaymentAttempt(sessionStorage) || readPendingOrderAction() || checkoutState === 'submitting'));
  useEffect(() => {
    if (!branchId || !drafts.ready || sessionState.status !== 'ok' || checkoutRecoveryStartedRef.current) return;
    let pendingCheckout: PendingCheckout | null;
    try { pendingCheckout = readPendingCheckout(); } catch (reason) {
      setCheckoutState('error'); alert(reason instanceof Error ? reason.message : 'Confirmación guardada inválida.'); return;
    }
    if (!pendingCheckout) return;
    if (pendingCheckout.registerId !== registerIdForDraft || pendingCheckout.branchId !== branchId || (pendingCheckout.userId && pendingCheckout.userId !== session?.user.id)) {
      setCheckoutState('error');
      alert('Hay una confirmación pendiente de otro usuario, sucursal o caja. Restablece su contexto para recuperarla.');
      return;
    }
    checkoutRecoveryStartedRef.current = true;

    const recoverCheckout = async () => {
      const pendingMode = pendingCheckout.transportMode || 'online';
      const currentMode = localOrderConfig ? 'local' : 'online';
      if (operationalConfigError || pendingMode !== currentMode
        || (pendingMode === 'local' && (pendingCheckout.gatewayUrl !== localOrderConfig?.gatewayUrl || pendingCheckout.gatewayDeviceId !== localOrderConfig?.deviceId))) {
        setCheckoutState('error');
        alert('El cobro pendiente pertenece a otro transporte operacional. Restablece su configuración antes de reintentar.');
        return;
      }
      setCheckoutState('submitting');
      try {
        const orderData = await requestOrder<RecoveredOrder>('/orders/recover', {
          method: 'POST',
          headers: { 'Idempotency-Key': pendingCheckout.orderKey },
          body: JSON.stringify({}),
        });
        try {
        if (pendingCheckout.requiresPayment) {
          const payBody = pendingCheckout.paymentLegs?.length
            ? {
              payments: pendingCheckout.paymentLegs,
              register_id: pendingCheckout.registerId,
              ...(pendingCheckout.receivedCash !== undefined ? { received_cash: pendingCheckout.receivedCash } : {}),
            }
            : {
              amount_cents: pendingCheckout.paymentTotalCents ?? orderData.total_cents,
              method: pendingCheckout.paymentMethod,
              register_id: pendingCheckout.registerId,
              ...(pendingCheckout.receivedCash !== undefined ? { received_cash: pendingCheckout.receivedCash } : {}),
            };
          const payment = await submitCashierPayment(requestOrder, orderData.id, {
            method: 'POST',
            headers: { 'Idempotency-Key': pendingCheckout.paymentKey },
            body: JSON.stringify(payBody),
          });
          setConfirmation({ id: orderData.id, folio: orderData.folio, paid: true, change: payment.cash_tender?.change_cents });
        } else {
          setConfirmation({ id: orderData.id, folio: orderData.folio, paid: false });
        }
        } catch (failure) {
          if (!paymentWasDefinitelyRejected(failure)) throw failure;
          setConfirmation({ id: orderData.id, folio: orderData.folio, paid: false, warning: 'El cobro fue rechazado. Revisa el pago de este pedido en Pedidos; no crees otra venta.' });
        }
        drafts.clearActive();
        clearPendingCheckout(pendingCheckout.orderKey);
        checkoutIntentRef.current = null;
        setCart([]); setOrderType('takeout');
        clearCustomer(); setSelectedDriverId(''); setAvailableDrivers([]);
        setAdjustmentAuthorizationId(null); setCourtesyReason(''); setReceivedCash('');
        setPaymentOpen(false);
        setPaymentMethod(null);
        setSplitMode(false);
        setSplitDrafts(createDefaultSplitDrafts());
        setCheckoutState('idle');
      } catch (reason) {
        if (reason instanceof ApiError && reason.code === 'order_create_not_found') {
          clearPendingCheckout(pendingCheckout.orderKey);
          alert('La solicitud anterior no creó un pedido. Puedes capturarlo nuevamente.');
          setCheckoutState('idle');
          return;
        }
        setCheckoutState('error');
        alert(
          reason instanceof ApiError
            ? `No fue posible recuperar el cobro pendiente: ${reason.message}`
            : 'No fue posible recuperar el cobro pendiente. Reintenta al volver a abrir el POS.',
        );
      }
    };
    void recoverCheckout();
  }, [branchId, registerIdForDraft, drafts.ready, localOrderConfig?.gatewayUrl, localOrderConfig?.deviceId, Boolean(operationalConfigError), sessionState.status, session?.user.id]);

  const favoriteProductStorageKey = session?.user?.id && branchId
    ? `pos_product_favorites_v1:${session.user.id}:${branchId}`
    : '';

  useEffect(() => {
    if (!favoriteProductStorageKey) {
      setFavoriteProductIds([]);
      return;
    }
    try {
      const stored = JSON.parse(window.localStorage.getItem(favoriteProductStorageKey) || '[]');
      setFavoriteProductIds(Array.isArray(stored)
        ? [...new Set(stored.filter((id): id is string => typeof id === 'string'))]
        : []);
    } catch {
      setFavoriteProductIds([]);
    }
  }, [favoriteProductStorageKey]);

  // Cargar catálogo al montar (no precarga clientes)
  useEffect(() => {
    if (!branchId) {
      if (sessionState.status !== 'loading') {
        setCatalogError('La sesión no tiene una sucursal activa. Vuelve a iniciar sesión.');
        setLoading(false);
      }
      return;
    }
    let cancelled = false;
    if (lastCatalogBranch.current !== branchId) {
      setProducts([]);
      setCategories([]);
    }
    const fetchData = async () => {
      setLoading(true);
      setCatalogError('');
      try {
        const [catData, prodData] = await Promise.all([
          requestOrder<any[]>(`/categories?branch_id=${encodeURIComponent(branchId)}`),
          requestOrder<any[]>(`/catalog/products?branch_id=${encodeURIComponent(branchId)}`),
        ]);
        if (cancelled) return;
        const mappedCategories: PosCategory[] = Array.isArray(catData)
          ? [{ id: '', name: 'Todas', display_order: -1, selection_group: null }, ...catData]
          : [];
        const mappedProducts: Product[] = Array.isArray(prodData)
          ? prodData
            .filter((p: any) => (
              p.status === 'active'
              && p.is_available !== false
              && Number.isSafeInteger(p.price_cents)
              && p.price_cents > 0
            ))
            .map((p: any) => ({
              id: p.id,
              name: p.name,
              sku: p.sku,
              category: p.category_name,
              category_id: p.category_id,
              price_cents: p.price_cents,
              description: p.description,
              station: p.station,
              classification_code: p.classification_code,
              catalog_classification_mode: p.catalog_classification_mode,
              catalog_generation: p.catalog_generation,
              catalog_hash: p.catalog_hash,
              catalog_projection_hash: p.catalog_projection_hash,
              // Las imágenes de productos solo se muestran en el menú digital móvil, no en el POS
              image_url: undefined,
              selection: p.selection || null,
            }))
          : [];
        validateCatalogClassificationSnapshot(catData, mappedProducts);
        lastCatalogBranch.current = branchId;
        setCategories(mappedCategories);
        setProducts(mappedProducts);
        setActiveMenuGroup('all');
        setActiveCategory('');
      } catch (e) {
        if (cancelled) return;
        console.error('Error al cargar datos del POS:', e);
        setCatalogError('No se pudo cargar un menú coherente de la sucursal. Reintenta la carga.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void fetchData();
    return () => { cancelled = true; };
  }, [branchId, sessionState.status, catalogRetryNonce]);

  useEffect(() => {
    if (!editOrderId) return;
    let cancelled = false;
    setEditLoadError('');
    const protectedRead=protectedPolicy && protectedPolicy.state!=='legacy';
    const version=Number(searchParams.get('version'));
    const read:Promise<EditableOrder>=protectedRead
      ? !Number.isSafeInteger(version) || version<1 || localOrderConfig
        ? Promise.reject(new Error('Abre el pedido desde su contexto central vigente en Pedidos.'))
        : fetchApi(`/orders/${encodeURIComponent(editOrderId)}?expected_version=${version}`,{},'v2').then(value=>{
          const detail=parseAttendedOrder(value,branchId,protectedPolicy.policy_version!,editOrderId,version,session!.scope.authorization_version!);
          return {...detail,owner_name:detail.customer_label || undefined,
            payment_method_intent:detail.payment_method_intent as PaymentMethod|null};
        })
      : requestOrder<EditableOrder>(`/orders/${editOrderId}`);
    read
      .then((order) => {
        if (cancelled) return;
        if (!order.editable) {
          setEditLoadError(order.edit_block_reason || 'Este pedido ya no se puede editar.');
          return;
        }
        const productById = new Map(products.map((product) => [product.id, product]));
        const restored = order.lines.map((line) => {
          const product = resolveEditableLineProduct(line, productById);
          const comments: SelectedOrderComment[] = [];
          const extras: SelectedIngredientExtra[] = [];
          const modifiers: SelectedModifier[] = [];
          for (const selected of line.selected_modifiers || []) {
            if (selected.kind === 'order_comment' || selected.selection_kind === 'order_comment') {
              comments.push({ id: String(selected.comment_preset_id || selected.option_id), text: String(selected.kitchen_text || selected.name || '') });
            } else if (selected.kind === 'ingredient_extra' || selected.selection_kind === 'ingredient_extra') {
              extras.push({
                extra_id: String(selected.extra_id || selected.variation_id || selected.option_id),
                name: String(selected.name || selected.kitchen_text || 'Adicional'),
                portion_quantity: String(selected.portion_quantity || '1'),
                sale_price_cents: Number(selected.price_delta_cents || 0),
                station: (selected.station || line.station) as IngredientExtra['station'],
                portions: Number(selected.portions || 1),
              });
            } else {
              modifiers.push({
                option_id: String(selected.option_id || selected.id),
                option_name: String(selected.option_name || selected.name || selected.kitchen_text || 'Opción'),
                price_delta_cents: Number(selected.price_delta_cents || 0),
                text: selected.text ? String(selected.text) : undefined,
                component_modifiers: Array.isArray(selected.component_modifiers)
                  ? selected.component_modifiers.map((child: Record<string, any>) => ({
                    option_id: String(child.option_id || child.id),
                    option_name: String(child.option_name || child.name || child.kitchen_text || 'Opción'),
                    price_delta_cents: Number(child.price_delta_cents || 0),
                    text: child.text ? String(child.text) : undefined,
                  }))
                  : undefined,
              });
            }
          }
          return {
            ...product,
            lineId: crypto.randomUUID(),
            sourceLineId: line.id,
            quantity: line.quantity,
            modifiers,
            commentPresets: comments,
            ingredientExtras: extras,
            notes: line.line_notes || '',
          };
        });
        setEditingOrder(order);
        setDeliverySelection(deliverySelectionFromDraft(order.delivery_charge?.selection));
        setCart(restored);
        setOwnerName(order.owner_name || '');
        setOrderType((order.order_type as PosOrderMode) || 'takeout');
        setOrderModeSelected(true);
        setPaymentMethod(order.payment_method_intent || null);
      })
      .catch((error) => {
        if (!cancelled) {
          setEditLoadError(error instanceof ApiError ? error.message : 'No fue posible cargar el pedido.');
        }
      });
    return () => { cancelled = true; };
  }, [editOrderId, products]);

  useEffect(() => {
    if (orderType !== 'delivery') {
      setSelectedDriverId('');
      setDriverPickerOpen(false);
      setDriversError('');
    }
  }, [orderType]);

  const selectOrderMode = useCallback((nextMode: PosOrderMode) => {
    if (editingOrder || !canSwitchOrderModePreservingCart()) return;
    setOrderModeSelected(true);
    setOrderType((prevMode) => {
      if (prevMode === nextMode) return prevMode;
      const updated = resetFieldsOnOrderModeChange(nextMode, {
        paymentMethod,
        isScheduled,
        deliveryCashTender,
        deliveryAddressOverride,
        selectedDriverId,
        estimatedPickupTime,
      });
      setPaymentMethod(updated.paymentMethod);
      setIsScheduled(updated.isScheduled);
      setDeliveryCashTender(updated.deliveryCashTender);
      setDeliveryAddressOverride(updated.deliveryAddressOverride);
      setSelectedDriverId(updated.selectedDriverId);
      setEstimatedPickupTime(updated.estimatedPickupTime);
      return updated.orderType;
    });
    setShowAddressForm(false);
    setScheduleError('');
  }, [editingOrder, paymentMethod, isScheduled, deliveryCashTender, deliveryAddressOverride, selectedDriverId, estimatedPickupTime]);

  const selectCustomer = useCallback((customer: PosCustomer) => {
    setSelectedCustomer(customer);
    setOwnerName(customer.name || '');
    setDeliveryAddressOverride(null);
    setApplyBirthdayCourtesy(false);
    setSearchResults([]);
    setCustomerLookupStatus('idle');
    setNewCustomerName('');
    setNewCustomerEmail('');
    setNewCustomerBirthdayDay('');
    setNewCustomerBirthdayMonth('');
    setNewCustomerBirthdayYear('');
    setNewCustomerMarketingOptIn(false);
    setNewCustomerPrivacyAccepted(false);
    setCreateCustomerError('');
    setShowAddressForm(false);
    const activeAddresses = (customer.addresses || []).filter((a) => a.status === 'active');
    const defaultAddr = activeAddresses.find((a) => a.is_default);
    if (defaultAddr) {
      setSelectedAddressId(defaultAddr.id);
    } else if (activeAddresses.length === 1) {
      setSelectedAddressId(activeAddresses[0].id);
    } else {
      setSelectedAddressId('');
    }
  }, []);

  const handleCustomerInlineUpdated = useCallback((updated: PosCustomer) => {
    setSelectedCustomer((prev) => ({
      ...(prev || {}),
      ...updated,
      addresses: updated.addresses || prev?.addresses || [],
    }));
    setOwnerName(updated.name || '');
    if (!updated.birthday_status?.eligible) {
      setApplyBirthdayCourtesy(false);
    }
  }, []);

  // Búsqueda exacta por teléfono compartido entre sucursales (/pos/customers/lookup)
  useEffect(() => {
    const phone = validMexicanPhone(customerPhone);
    const lookupActiveForMode =
      orderType === 'delivery' || orderType === 'takeout' || (orderType === 'dine-in' && dineInWantsLoyalty);
    if (!branchId || !phone || !lookupActiveForMode || selectedCustomer) {
      searchControllerRef.current?.abort();
      setSearchResults([]);
      setCustomerLookupStatus('idle');
      setCustomerSearchError('');
      return undefined;
    }
    setCustomerLookupStatus('searching');
    setCustomerSearchError('');
    searchControllerRef.current?.abort();
    const controller = new AbortController();
    searchControllerRef.current = controller;
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({
        branch_id: branchId,
        phone,
      });
      fetchApi<PosCustomerLookupResponse>(`/pos/customers/lookup?${params.toString()}`, {
        signal: controller.signal,
      })
        .then((res) => {
          const items = res.items || [];
          if (res.exact_match) {
            selectCustomer(res.exact_match);
            return;
          }
          if (items.length === 1) {
            selectCustomer(items[0]);
            return;
          }
          setSearchResults(items);
          setCustomerLookupStatus(items.length > 0 ? 'found' : 'not-found');
        })
        .catch((err) => {
          if (err instanceof DOMException && err.name === 'AbortError') return;
          setCustomerSearchError('No fue posible buscar el teléfono. Intenta nuevamente.');
          setCustomerLookupStatus('error');
        });
    }, 300);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [customerPhone, branchId, orderType, dineInWantsLoyalty, selectedCustomer, selectCustomer]);

  const clearCustomer = useCallback(() => {
    setSelectedCustomer(null);
    setOwnerName('');
    setSelectedAddressId('');
    setDeliveryAddressOverride(null);
    setApplyBirthdayCourtesy(false);
    setCustomerPhone('');
    setSearchResults([]);
    setCustomerLookupStatus('idle');
    setNewCustomerName('');
    setNewCustomerEmail('');
    setNewCustomerBirthdayDay('');
    setNewCustomerBirthdayMonth('');
    setNewCustomerBirthdayYear('');
    setNewCustomerMarketingOptIn(false);
    setNewCustomerPrivacyAccepted(false);
    setTakeoutWantsLoyalty(false);
    setDineInWantsLoyalty(false);
    setCreateCustomerError('');
    setShowAddressForm(false);
  }, []);

  useEffect(() => {
    if (!branchId) {
      setBranchOperatingHours([]);
      return;
    }
    let active = true;
    fetchApi<{ operating_hours: Array<{ day_of_week: number; is_open: boolean; open_time: string | null; close_time: string | null }> }>(
      `/branches/${encodeURIComponent(branchId)}/operating-hours`,
    )
      .then((res) => {
        if (active && Array.isArray(res?.operating_hours)) {
          setBranchOperatingHours(res.operating_hours);
        }
      })
      .catch(() => {
        if (active) setBranchOperatingHours([]);
      });
    return () => { active = false; };
  }, [branchId]);

  const effectiveScheduledPhone = (
    scheduledPhone.trim()
    || selectedCustomer?.phones?.[0]?.captured_number
    || selectedCustomer?.phones?.[0]?.normalized_number
    || customerPhone.trim()
  );

  const selectedDayHoursHint = (() => {
    if (!scheduledDate || branchOperatingHours.length === 0) return null;
    const parsed = new Date(`${scheduledDate}T12:00:00`);
    if (Number.isNaN(parsed.getTime())) return null;
    const pyWeekday = (parsed.getDay() + 6) % 7;
    const entry = branchOperatingHours.find((h) => h.day_of_week === pyWeekday);
    if (!entry) return null;
    if (!entry.is_open) return { open: false, text: 'Sucursal cerrada este día' };
    return { open: true, text: `Horario: ${entry.open_time || ''} - ${entry.close_time || ''}` };
  })();

  const registerCustomer = async () => {
    const phone = normalizeTenDigitPhone(customerPhone);
    const name = newCustomerName.trim();
    if (!phone || !name || !branchId) {
      setCreateCustomerError('Captura un celular válido de 10 dígitos y el nombre completo.');
      return;
    }
    const wantsBirthday =
      orderType === 'delivery' ||
      (orderType === 'takeout' && takeoutWantsLoyalty) ||
      (orderType === 'dine-in' && dineInWantsLoyalty);
    const hasDay = Boolean(newCustomerBirthdayDay.trim());
    const hasMonth = Boolean(newCustomerBirthdayMonth.trim());
    if (orderType === 'delivery' && (!hasDay || !hasMonth)) {
      setCreateCustomerError('En domicilio, el día y mes de cumpleaños son obligatorios.');
      return;
    }
    if (wantsBirthday && hasDay !== hasMonth) {
      setCreateCustomerError('Captura día y mes completos del cumpleaños.');
      return;
    }
    setCreatingCustomer(true);
    setCreateCustomerError('');
    try {
      const customer = await fetchApi<PosCustomer>('/customers', {
        method: 'POST',
        body: JSON.stringify({
          branch_id: branchId,
          name,
          email: newCustomerEmail.trim() || undefined,
          phones: [{ number: phone, is_primary: true, whatsapp_enabled: true }],
          ...(wantsBirthday && hasDay && hasMonth
            ? {
                birthday_day: Number(newCustomerBirthdayDay),
                birthday_month: Number(newCustomerBirthdayMonth),
                birthday_year: newCustomerBirthdayYear.trim()
                  ? Number(newCustomerBirthdayYear)
                  : null,
              }
            : {}),
          marketing_opt_in: wantsBirthday ? newCustomerMarketingOptIn : false,
          privacy_notice_accepted: wantsBirthday ? newCustomerPrivacyAccepted : false,
        }),
      });
      let enrichedCustomer: PosCustomer = customer;
      try {
        const lookup = await fetchApi<PosCustomerLookupResponse>(
          `/pos/customers/lookup?branch_id=${encodeURIComponent(branchId)}&phone=${encodeURIComponent(phone)}`,
        );
        if (lookup.exact_match) {
          enrichedCustomer = lookup.exact_match;
        }
      } catch {
        // Fallback cleanly to freshly created profile if lookup enrichment fails transiently.
      }
      selectCustomer(enrichedCustomer);
      if (orderType === 'delivery') setShowAddressForm(true);
    } catch (err) {
      if (err instanceof ApiError && err.code === 'customer_phone_already_exists') {
        setCreateCustomerError('Ya existe un cliente activo con ese celular.');
      } else {
        setCreateCustomerError(
          err instanceof ApiError ? err.message : 'No se pudo registrar al cliente.',
        );
      }
    } finally {
      setCreatingCustomer(false);
    }
  };

  const groupedProducts = productsForCatalogMenuGroup(
    products, activeMenuGroup, favoriteProductIds,
  );
  const categoryChoices = categoriesForCatalogMenuGroup(
    categories, products, activeMenuGroup, favoriteProductIds,
  );
  const activeCategoryDetails = categories.find((category) => category.name === activeCategory) || null;
  const activeSelectionGroup = activeCategoryDetails?.selection_group || null;
  const projectionState = catalogProjectionState(Boolean(catalogError), activeSelectionGroup);
  const categoryOptionState = activeSelectionGroup && activeCategoryDetails
    ? resolveCategoryOptionState(activeCategoryDetails, selectedOptionValueId)
    : 'products';
  const activeSelectionValue = activeSelectionGroup?.values.find((value) => value.id === selectedOptionValueId) || null;
  const hasCatalogSearch = Boolean(searchQuery.trim());
  const filteredProducts = hasCatalogSearch
    ? filterProductsForCategoryOption(products, '', '', searchQuery)
    : categoryOptionState === 'selection-required'
    ? []
    : filterProductsForCategoryOption(
      groupedProducts,
      activeCategoryDetails?.id || '',
      activeSelectionValue?.id || '',
      searchQuery,
    );
  const catalogStage = progressiveCatalogStage({
    hasCategory: Boolean(activeCategoryDetails),
    selectionRequired: categoryOptionState === 'selection-required',
    hasModifierProduct: Boolean(modifierProduct),
    startsAtProducts: activeMenuGroup === 'favorites',
    hasSearch: hasCatalogSearch,
  });
  const activeModifierGroup = modifierGroups.find((group) => group.id === activeModifierGroupId)
    || modifierGroups[0]
    || null;
  const selectedComponentOptions = modifierGroups.flatMap((group) => group.options.filter(
    (option) => option.effect_type === 'product_component'
      && (modifierSelections[group.id] || []).includes(option.id),
  ));
  const activeComponentOption = selectedComponentOptions.find(
    (option) => option.id === activeComponentOptionId,
  ) || null;
  const componentMinimumsMet = selectedComponentOptions.every((option) => {
    const groups = componentGroups[option.id];
    if (!groups || componentLoading[option.id]) return false;
    return groups.every((group) => (componentSelections[`${option.id}:${group.id}`] || []).length >= group.minimum_selections);
  });
  const modifierMinimumsMet = modifierSelectionsMeetMinimums(modifierGroups, modifierSelections)
    && componentMinimumsMet;

  const addToCart = (product: Product, modifiers: SelectedModifier[] = [], commentPresets: SelectedOrderComment[] = [], ingredientExtras: SelectedIngredientExtra[] = [], quantity: number = 1) => {
    const safeQuantity = Math.max(1, Math.min(99, Math.trunc(quantity)));
    setCart(prev => {
      const existing = modifiers.length === 0 && commentPresets.length === 0 && ingredientExtras.length === 0 ? prev.find(item => item.id === product.id && item.modifiers.length === 0 && item.commentPresets.length === 0 && item.ingredientExtras.length === 0 && !item.notes) : undefined;
      if (existing) {
        return prev.map(item => item.lineId === existing.lineId ? { ...item, quantity: item.quantity + safeQuantity } : item);
      }
      return [...prev, {
        ...product,
        lineId: crypto.randomUUID(),
        quantity: safeQuantity,
        modifiers,
        commentPresets,
        ingredientExtras,
        notes: '',
      }];
    });
  };

  const dismissUpsellRecommendation = (productId: string) => {
    setDismissedUpsellProductIds((current) => addDismissedUpsellProduct(current, productId));
  };

  const addUpsellRecommendationToCart = (product: Product) => {
    addToCart(product);
    setDismissedUpsellProductIds((current) => addDismissedUpsellProduct(current, product.id));
  };

  const closeAssistedCapture = () => {
    assistedDictationStoppedRef.current = true;
    if (assistedDictationRestartRef.current) window.clearTimeout(assistedDictationRestartRef.current);
    if (assistedDictationDeadlineRef.current) window.clearTimeout(assistedDictationDeadlineRef.current);
    try {
      assistedRecognitionRef.current?.stop();
    } catch {
      // The browser may reject stop() when recognition never reached the active state.
    }
    assistedRecognitionRef.current = null;
    assistedTextRef.current = '';
    setAssistedDictating(false);
    setAssistedCaptureOpen(false);
    setAssistedText('');
    setAssistedDraft(null);
    setAssistedLoading(false);
    setAssistedError('');
  };

  const stopAssistedDictation = () => {
    assistedDictationStoppedRef.current = true;
    if (assistedDictationRestartRef.current) window.clearTimeout(assistedDictationRestartRef.current);
    if (assistedDictationDeadlineRef.current) window.clearTimeout(assistedDictationDeadlineRef.current);
    try {
      assistedRecognitionRef.current?.stop();
    } catch {
      // The browser may reject stop() when recognition never reached the active state.
    }
    assistedRecognitionRef.current = null;
    setAssistedDictating(false);
  };

  useEffect(() => () => {
    assistedDictationStoppedRef.current = true;
    if (assistedDictationRestartRef.current) window.clearTimeout(assistedDictationRestartRef.current);
    if (assistedDictationDeadlineRef.current) window.clearTimeout(assistedDictationDeadlineRef.current);
    try {
      assistedRecognitionRef.current?.stop();
    } catch {
      // The browser may reject stop() when recognition never reached the active state.
    }
    assistedRecognitionRef.current = null;
  }, []);

  const previewAssistedCapture = async () => {
    setAssistedLoading(true);
    setAssistedError('');
    try {
      const draft = await fetchApi<AssistedOrderDraft>('/orders/assisted-draft', {
        method: 'POST',
        body: JSON.stringify({ branch_id: branchId, text: assistedText.trim() }),
      });
      setAssistedDraft(draft);
    } catch (reason) {
      setAssistedDraft(null);
      setAssistedError(reason instanceof ApiError ? reason.message : 'Pedido asistido no está disponible. Captura el pedido manualmente.');
    } finally {
      setAssistedLoading(false);
    }
  };

  const toggleAssistedDictation = () => {
    const stopDictation = stopAssistedDictation;
    if (!assistedDictationStoppedRef.current) {
      stopDictation();
      return;
    }
    const recognitionConstructor = (window as unknown as { SpeechRecognition?: BrowserSpeechRecognitionConstructor; webkitSpeechRecognition?: BrowserSpeechRecognitionConstructor }).SpeechRecognition
      || (window as unknown as { webkitSpeechRecognition?: BrowserSpeechRecognitionConstructor }).webkitSpeechRecognition;
    if (!recognitionConstructor) return;
    assistedDictationStoppedRef.current = false;
    assistedTextRef.current = assistedText;
    const armDeadline = () => {
      if (assistedDictationDeadlineRef.current) window.clearTimeout(assistedDictationDeadlineRef.current);
      assistedDictationDeadlineRef.current = window.setTimeout(stopDictation, ASSISTED_DICTATION_SILENCE_MS);
    };
    const startRecognition = () => {
      const sessionBase = assistedTextRef.current.trim();
      const recognition = new recognitionConstructor();
      recognition.lang = 'es-MX';
      recognition.interimResults = true;
      recognition.continuous = true;
      recognition.onresult = (event) => {
        if (assistedRecognitionRef.current !== recognition) return;
        const transcript = Array.from(event.results).map((result) => result[0]?.transcript || '').join('');
        assistedDictationLastResultRef.current = Date.now();
        if (transcript.trim()) armDeadline();
        const nextText = appendDictationText(sessionBase, transcript);
        assistedTextRef.current = nextText;
        setAssistedText(nextText);
        setAssistedDraft(null);
        setAssistedError('');
      };
      recognition.onerror = (event) => {
        if (assistedRecognitionRef.current !== recognition) return;
        if ((event.error || '') !== 'no-speech') stopDictation();
      };
      recognition.onend = () => {
        if (assistedRecognitionRef.current !== recognition) return;
        assistedRecognitionRef.current = null;
        if (shouldRestartDictation(Date.now(), assistedDictationLastResultRef.current, assistedDictationStoppedRef.current)) {
          assistedDictationRestartRef.current = window.setTimeout(startRecognition, 0);
        } else setAssistedDictating(false);
      };
      assistedRecognitionRef.current = recognition;
      setAssistedDictating(true);
      try {
        recognition.start();
      } catch {
        stopDictation();
      }
    };
    assistedDictationLastResultRef.current = Date.now();
    armDeadline();
    startRecognition();
  };

  const applyAssistedCapture = () => {
    if (!assistedDraft || !isAssistedDraftComplete(assistedDraft)) return;
    const resolved = assistedDraft.lines.map((line) => ({ line, product: products.find((product) => product.id === line.product_id) }))
      .filter((item): item is { line: NonNullable<typeof assistedDraft>['lines'][number]; product: Product } => Boolean(item.product));
    if (resolved.length !== assistedDraft.lines.length) return;
    if (assistedDraft.phone) {
      setSelectedCustomer(null);
      setSelectedAddressId('');
      setSearchResults([]);
      setCustomerLookupStatus('idle');
    }
    if (assistedDraft.customer_name) setOwnerName(assistedDraft.customer_name);
    if (assistedDraft.phone) setCustomerPhone(assistedDraft.phone);
    if (assistedDraft.order_type) {
      setOrderType(assistedDraft.order_type as PosOrderMode);
      setOrderModeSelected(true);
    }
    resolved.forEach(({ line, product }) => {
      const comments = line.selected_options.filter((option) => option.kind === 'comment')
        .map((option) => ({ id: option.option_id, text: option.option_name }));
      const modifiers = line.selected_options.filter((option) => option.kind === 'modifier')
        .map((option) => ({ option_id: option.option_id, option_name: option.option_name, price_delta_cents: option.price_delta_cents }));
      addToCart(product, modifiers, comments, [], line.quantity);
    });
    closeAssistedCapture();
  };

  const resetModifierModal = () => {
    setModifierProduct(null);
    setModifierGroups([]);
    setActiveModifierGroupId('');
    setModifierSelections({});
    setModifierText({});
    setComponentGroups({});
    setComponentSelections({});
    setComponentText({});
    setComponentLoading({});
    setActiveComponentOptionId('');
    setModifierQuantity(1);
    setModifierError('');
    setModifierLoadError('');
  };

  const resetCatalogTransientState = () => {
    resetModifierModal();
  };

  const changeActiveCategory = (category: PosCategory) => {
    const next = transitionCatalogNavigation({
      categoryId: activeCategoryDetails?.id || '', valueId: selectedOptionValueId,
      cart, search: searchQuery,
      transient: { modifierProductId: modifierProduct?.id || null, groups: modifierGroups.map((group) => group.id), selections: modifierSelections, error: modifierError },
    }, category.id, '');
    if (next.transient.modifierProductId === null) resetCatalogTransientState();
    setActiveCategory(category.name);
    setSelectedOptionValueId(next.valueId);
    setSearchQuery(next.search);
  };

  const changeActiveMenuGroup = (groupId: CatalogMenuGroupId) => {
    const next = transitionCatalogNavigation({
      categoryId: activeCategoryDetails?.id || '', valueId: selectedOptionValueId,
      cart, search: searchQuery,
      transient: { modifierProductId: modifierProduct?.id || null, groups: modifierGroups.map((group) => group.id), selections: modifierSelections, error: modifierError },
    }, '', '');
    if (next.transient.modifierProductId === null) resetCatalogTransientState();
    setActiveMenuGroup(groupId);
    setActiveCategory('');
    setSelectedOptionValueId(next.valueId);
    setSearchQuery(next.search);
  };

  const toggleFavoriteProduct = (productId: string) => {
    const next = favoriteProductIds.includes(productId)
      ? favoriteProductIds.filter((id) => id !== productId)
      : [...favoriteProductIds, productId];
    setFavoriteProductIds(next);
    if (favoriteProductStorageKey) {
      try {
        window.localStorage.setItem(favoriteProductStorageKey, JSON.stringify(next));
      } catch {
        // Favorites are a local convenience; storage failure must not block catalog navigation.
      }
    }
  };

  const changeCategoryOption = (valueId: string) => {
    if (!activeCategoryDetails) return;
    const next = transitionCatalogNavigation({
      categoryId: activeCategoryDetails.id, valueId: selectedOptionValueId,
      cart, search: searchQuery,
      transient: { modifierProductId: modifierProduct?.id || null, groups: modifierGroups.map((group) => group.id), selections: modifierSelections, error: modifierError },
    }, activeCategoryDetails.id, valueId);
    if (next.transient.modifierProductId === null) resetCatalogTransientState();
    setSelectedOptionValueId(next.valueId);
    setSearchQuery(next.search);
  };

  useEffect(() => {
    if (activeSelectionGroup && categoryOptionState === 'selection-required' && selectedOptionValueId) {
      setSelectedOptionValueId('');
    }
  }, [activeSelectionGroup, categoryOptionState, selectedOptionValueId]);

  const closeExtraModal = () => {
    setExtraModalOpen(false);
    setExtraTargetLineId('');
    setExtraSelections({});
    setExtraError('');
  };

  const openIngredientExtras = async () => {
    if (cart.length === 0) return;
    setExtraModalOpen(true);
    setExtraError('');
    setExtraTargetLineId(cart.length === 1 ? cart[0].lineId : '');
    setExtraSelections(cart.length === 1 ? Object.fromEntries(cart[0].ingredientExtras.map((extra) => [extra.extra_id, extra.portions])) : {});
    setExtrasLoading(true);
    try {
      const extras = await requestOrder<IngredientExtra[]>(`/catalog/ingredient-extras/available?branch_id=${encodeURIComponent(branchId)}`);
      setAvailableExtras(Array.isArray(extras) ? extras.filter((extra) => (
        Number.isSafeInteger(extra.sale_price_cents) && extra.sale_price_cents >= 0
      )) : []);
    } catch (error) {
      setExtraError(error instanceof ApiError ? error.message : 'No fue posible cargar los ingredientes adicionales.');
      setAvailableExtras([]);
    } finally {
      setExtrasLoading(false);
    }
  };

  const selectExtraTarget = (lineId: string) => {
    setExtraTargetLineId(lineId);
    const line = cart.find((item) => item.lineId === lineId);
    setExtraSelections(Object.fromEntries((line?.ingredientExtras || []).map((extra) => [extra.extra_id, extra.portions])));
    setExtraError('');
  };

  const removeIngredientExtra = (lineId: string, extraId: string) => {
    setCart((current) => current.map((item) => item.lineId === lineId ? { ...item, ingredientExtras: item.ingredientExtras.filter((extra) => extra.extra_id !== extraId) } : item));
  };

  const updateExtraSelection = (extra: IngredientExtra, portions: number) => {
    setExtraSelections((current) => {
      const next = { ...current };
      if (portions <= 0) delete next[extra.extra_id || extra.id || ''];
      else next[extra.extra_id || extra.id || ''] = Math.min(99, Math.max(0, Math.trunc(portions)));
      return next;
    });
  };

  const applyIngredientExtras = () => {
    if (!extraTargetLineId) {
      setExtraError('Selecciona la línea del pedido que recibirá los ingredientes adicionales.');
      return;
    }
    const selected = availableExtras.flatMap((extra) => {
      const extraId = extra.extra_id || extra.id || '';
      const portions = extraSelections[extraId] || 0;
      return portions > 0 ? [{ ...extra, extra_id: extraId, portions }] : [];
    });
    setCart((current) => current.map((item) => item.lineId === extraTargetLineId ? { ...item, ingredientExtras: selected } : item));
    closeExtraModal();
  };

  const selectProduct = async (product: Product) => {
    try {
      const groups = await requestOrder<ModifierGroup[]>(
        `/products/${product.id}/modifiers?branch_id=${encodeURIComponent(branchId)}`,
      );
      if (!Array.isArray(groups) || shouldAddProductWithoutModifiers(groups)) {
        resetModifierModal();
        addToCart(product);
        return;
      }
      setModifierProduct(product);
      const orderedGroups = requiredGroupsFirst(groups);
      setModifierGroups(orderedGroups);
      setActiveModifierGroupId(orderedGroups[0]?.id || '');
      setModifierSelections({});
      setModifierQuantity(1);
      setModifierText({});
      setActiveComponentOptionId('');
      setModifierError('');
      setModifierLoadError('');
    } catch {
      setModifierProduct(product);
      setModifierGroups([]);
      setActiveModifierGroupId('');
      setModifierLoadError('No fue posible cargar las variaciones del producto.');
    }
  };

  const toggleModifier = (group: ModifierGroup, optionId: string) => {
    const option = group.options.find((item) => item.id === optionId);
    const wasSelected = (modifierSelections[group.id] || []).includes(optionId);
    setModifierSelections((current) => {
      const selected = current[group.id] || [];
      if (selected.includes(optionId)) return { ...current, [group.id]: selected.filter((id) => id !== optionId) };
      if (group.options.find((option) => option.id === optionId)?.variation_kind === 'ingredient_extra') return { ...current, [group.id]: toggleIngredientVariationSelection(selected, group.options, optionId) };
      if (group.maximum_selections === 1) return { ...current, [group.id]: [optionId] };
      if (selected.length >= group.maximum_selections) return current;
      return { ...current, [group.id]: [...selected, optionId] };
    });
    setActiveComponentOptionId(componentDrilldownAfterToggle({
      activeOptionId: activeComponentOptionId,
      optionId,
      wasSelected,
      isComponentOption: option?.effect_type === 'product_component' && Boolean(option.component_product_id),
    }));
    if (!wasSelected && option?.effect_type === 'product_component' && option.component_product_id) {
      setComponentLoading((current) => ({ ...current, [optionId]: true }));
      void requestOrder<ModifierGroup[]>(
        `/products/${option.component_product_id}/modifiers?branch_id=${encodeURIComponent(branchId)}`,
      ).then((groups) => {
        setComponentGroups((current) => ({ ...current, [optionId]: requiredGroupsFirst(groups || []) }));
      }).catch(() => {
        setModifierError(`No fue posible cargar las opciones de ${option.name}.`);
        setComponentGroups((current) => ({ ...current, [optionId]: [] }));
      }).finally(() => {
        setComponentLoading((current) => ({ ...current, [optionId]: false }));
      });
    }
  };

  const openModifierGroup = (groupId: string) => {
    setActiveModifierGroupId(groupId);
    setActiveComponentOptionId('');
    setModifierError('');
  };

  const toggleComponentModifier = (parentOptionId: string, group: ModifierGroup, optionId: string) => {
    const key = `${parentOptionId}:${group.id}`;
    setComponentSelections((current) => {
      const selected = current[key] || [];
      if (selected.includes(optionId)) return { ...current, [key]: selected.filter((id) => id !== optionId) };
      if (group.maximum_selections === 1) return { ...current, [key]: [optionId] };
      if (selected.length >= group.maximum_selections) return current;
      return { ...current, [key]: [...selected, optionId] };
    });
  };

  const confirmModifiers = () => {
    if (!modifierProduct) return;
    const invalid = modifierGroups.find((group) => (modifierSelections[group.id] || []).length < group.minimum_selections);
    if (invalid) {
      setModifierError(`Selecciona al menos ${invalid.minimum_selections} opción(es) en ${invalid.name}.`);
      return;
    }
    const selected = modifierGroups.flatMap((group) => (modifierSelections[group.id] || []).map((optionId, selectionIndex) => {
      const option = group.options.find((item) => item.id === optionId)!;
      const included = selectionIndex < (group.included_selections || 0);
      const childSelections = (componentGroups[option.id] || []).flatMap((childGroup) => (
        componentSelections[`${option.id}:${childGroup.id}`] || []
      ).map((childOptionId, childIndex) => {
        const childOption = childGroup.options.find((item) => item.id === childOptionId)!;
        return {
          option_id: childOption.id,
          option_name: childOption.name,
          price_delta_cents: childIndex < (childGroup.included_selections || 0) ? 0 : childOption.price_delta_cents,
          text: childOption.effect_type === 'instruction' ? componentText[childOption.id] : undefined,
        };
      }));
      return { option_id: option.id, option_name: option.name, price_delta_cents: included ? 0 : option.price_delta_cents, text: option.effect_type === 'instruction' ? modifierText[option.id] : undefined, component_modifiers: childSelections.length ? childSelections : undefined };
    }));
    const commentOptionIds = new Set(
      modifierGroups.flatMap((group) => group.options)
        .filter((option) => option.variation_kind === 'order_comment')
        .map((option) => option.id),
    );
    const commentPresets = selected
      .filter((selection) => commentOptionIds.has(selection.option_id))
      .map((selection) => ({ id: selection.option_id, text: selection.option_name }));
    const modifiers = selected.filter((selection) => !commentOptionIds.has(selection.option_id));
    addToCart(modifierProduct, modifiers, commentPresets, [], modifierQuantity);
    resetModifierModal();
  };

  const updateQuantity = (lineId: string, delta: number) => {
    setCart(prev => prev.flatMap(item => {
      if (item.lineId === lineId) {
        const newQty = item.quantity + delta;
        if (!Number.isSafeInteger(newQty)) return [item];
        return newQty > 0 ? [{ ...item, quantity: newQty }] : [];
      }
      return [item];
    }));
  };

  const removeCartLine = (lineId: string) => {
    setCart((current) => current.filter((item) => item.lineId !== lineId));
  };

  const openDriverPicker = async () => {
    if (!branchId) return;
    setDriverPickerOpen(true);
    setDriversLoading(true);
    setDriversError('');
    try {
      const drivers = await fetchApi<DeliveryDriver[]>(
        `/delivery/drivers/available?branch_id=${encodeURIComponent(branchId)}`,
      );
      setAvailableDrivers(Array.isArray(drivers) ? drivers : []);
    } catch (reason) {
      setDriversError(
        reason instanceof ApiError
          ? reason.message
          : 'No fue posible cargar los repartidores.',
      );
      setAvailableDrivers([]);
    } finally {
      setDriversLoading(false);
    }
  };

  const processTransaction = async () => {
    if (checkoutState === 'submitting') return;
    if (!editingOrder && !drafts.ready) return;
    try {
      if (readPaymentAttempt(sessionStorage) || readPendingOrderAction()) {
        alert('Hay un cobro pendiente en Pedidos. Recupera su confirmación antes de iniciar otra venta.');
        return;
      }
    } catch (reason) { alert(reason instanceof Error ? reason.message : 'Cobro guardado inválido.'); return; }
    let unresolvedCheckout: PendingCheckout | null;
    try { unresolvedCheckout = readPendingCheckout(); } catch (reason) {
      alert(reason instanceof Error ? reason.message : 'Confirmación guardada inválida.'); return;
    }
    if (unresolvedCheckout) {
      alert('Hay un cobro pendiente de recuperación. Resuélvelo antes de iniciar otra venta.');
      return;
    }
    const registerId = (localStorage.getItem('pos_register_id') || '').trim();
    const schedulingNow = Boolean(isScheduled && !editingOrder);
    if (schedulingNow) {
      if (!scheduledDate || !scheduledTime) {
        setScheduleError('Selecciona día y hora para programar el pedido.');
        return;
      }
      if (!effectiveScheduledPhone) {
        setScheduleError('Captura un teléfono de confirmación para programar el pedido.');
        return;
      }
      setScheduleError('');
    }
    if (
      requiresCheckoutPaymentMethod({
        orderType,
        isScheduled: schedulingNow,
        editingOrder: Boolean(editingOrder),
        immediateSplitActive,
      }) && !paymentMethod
    ) return;
    if (!schedulingNow && !editingOrder && orderType === 'dine-in') {
      if (immediateSplitActive) {
        if (!splitReady) return;
      } else if (paymentMethod === 'cash' && !cashReady) {
        return;
      }
    }
    if (!branchId) {
      alert('No hay sucursal asignada para este POS. Inicia sesión de nuevo o configura la sucursal.');
      return;
    }
    if (!editingOrder && !registerId) {
      alert('No hay una caja configurada. Ve a Configuración > Turno y Caja antes de crear el pedido.');
      return;
    }

    const deliveryChangePreviewNow = formatDeliveryChangePreview(
      deliveryCashTender,
      orderQuote?.total_cents ?? 0,
    );
    if (
      !schedulingNow &&
      orderType === 'delivery' &&
      paymentMethod === 'cash' &&
      deliveryCashTender.trim() &&
      !deliveryChangePreviewNow.valid
    ) {
      alert(deliveryChangePreviewNow.error || 'Monto de efectivo a recibir inválido.');
      return;
    }
    if (!schedulingNow && orderType === 'takeout' && !isValidPickupTime(estimatedPickupTime)) {
      alert('La hora aproximada de recolección debe tener formato HH:MM.');
      return;
    }

    const scheduledIso = schedulingNow
      ? new Date(`${scheduledDate}T${scheduledTime}:00`).toISOString()
      : undefined;

    const payload = {
      owner_name: ownerName || 'Cliente General',
      customer_id: selectedCustomer?.id || undefined,
      customer_phone: schedulingNow ? effectiveScheduledPhone : undefined,
      delivery_address_id:
        orderType === 'delivery' && !deliveryAddressOverride
          ? (selectedAddressId || undefined)
          : undefined,
      delivery_address_override:
        orderType === 'delivery' && deliveryAddressOverride
          ? deliveryAddressOverride
          : undefined,
      payment_method_intent:
        schedulingNow || orderType !== 'delivery' ? undefined : (paymentMethod || undefined),
      delivery_cash_tender:
        !schedulingNow && orderType === 'delivery' && paymentMethod === 'cash' && deliveryCashTender.trim()
          ? deliveryCashTender.trim()
          : undefined,
      estimated_pickup_time:
        !schedulingNow && orderType === 'takeout' && estimatedPickupTime.trim()
          ? estimatedPickupTime.trim()
          : undefined,
      driver_id: !schedulingNow && orderType === 'delivery' && selectedDriverId ? selectedDriverId : undefined,
      order_type: schedulingNow && orderType === 'dine-in' ? 'takeout' : orderType,
      delivery_selection: orderType === 'delivery' ? deliverySelection : undefined,
      delivery_quote_reference: orderQuote?.delivery_quote_reference || undefined,
      branch_id: branchId || undefined,
      register_id: registerId,
      adjustment_authorization_id: adjustmentAuthorizationId || undefined,
      apply_birthday_courtesy:
        !editingOrder && !localOrderConfig && applyBirthdayCourtesy ? true : undefined,
      scheduled_for: scheduledIso,
      lines: buildOrderLines(cart),
    };
    const immediateLegs = immediateSplitActive ? parsedSplit.legs : undefined;
    const immediateHasCash = immediateSplitActive ? splitHasCash : paymentMethod === 'cash';
    const immediatePaymentTotal = immediateLegs
      ? immediateLegs.reduce((sum, leg) => sum + leg.amount_cents, 0)
      : orderQuote?.total_cents;
    const fingerprint = JSON.stringify({
      payload,
      paymentLegs: immediateLegs,
      receivedCash: !schedulingNow && orderType === 'dine-in' && immediateHasCash ? receivedCash : undefined,
    });
    const checkoutIntent = checkoutIntentRef.current?.fingerprint === fingerprint
      ? checkoutIntentRef.current
      : { fingerprint, key: drafts.identity.id, paymentKey: drafts.identity.paymentKey };
    checkoutIntentRef.current = checkoutIntent;
    if (!editingOrder) {
      const pendingCheckout: PendingCheckout = {
        schemaVersion: 2,
        branchId,
        registerId,
        orderKey: checkoutIntent.key,
        paymentKey: checkoutIntent.paymentKey,
        paymentMethod: (immediateLegs?.[0]?.method || paymentMethod || 'cash') as PaymentMethod,
        ...(immediateLegs ? { paymentLegs: immediateLegs } : {}),
        requiresPayment: !schedulingNow && orderType === 'dine-in',
        transportMode: localOrderConfig ? 'local' : 'online',
        gatewayUrl: localOrderConfig?.gatewayUrl,
        gatewayDeviceId: localOrderConfig?.deviceId,
        userId: session?.user.id,
        ...(!schedulingNow && orderType === 'dine-in' ? { paymentTotalCents: immediatePaymentTotal } : {}),
        ...(!schedulingNow && orderType === 'dine-in' && immediateHasCash ? { receivedCash } : {}),
      };
      try {
        sessionStorage.setItem(PENDING_CHECKOUT_STORAGE_KEY, JSON.stringify(pendingCheckout));
      } catch {
        alert('Este navegador no permite conservar el intento de cobro. No se creó ningún pedido.');
        return;
      }
    }
    setCheckoutState('submitting');

    try {
      if (editingOrder) {
        if(protectedPolicy && protectedPolicy.state!=='legacy') {
          if(localOrderConfig) throw new Error('Esta autorización requiere operación central compatible.');
          setExceptionCommand({delivery_selection:payload.delivery_selection,
            delivery_quote_reference:payload.delivery_quote_reference,
            lines:payload.lines.map(line=>({...line,source_line_id:line.source_line_id ?? null}))});
          setCheckoutState('idle');setPaymentOpen(false);return;
        }
        const amendment = await requestOrder(`/orders/${editingOrder.id}/amendments`, {
          method: 'POST',
          headers: { 'Idempotency-Key': crypto.randomUUID() },
          body: JSON.stringify({ expected_version: editingOrder.version,
            delivery_selection: payload.delivery_selection,
            delivery_quote_reference: payload.delivery_quote_reference,
            lines: payload.lines.map((line) => ({ ...line, source_line_id: line.source_line_id ?? null })) }),
        });
        recordOfflineOrderStatus(amendment);
        alert(`Pedido #${editingOrder.folio} actualizado.`);
        checkoutIntentRef.current = null;
        setCheckoutState('idle');
        window.location.href = '/pos/history';
        return;
      }
      const selectedAddr = (selectedCustomer?.addresses || []).find((a) => a.id === selectedAddressId);
      const selectedDriverObj = availableDrivers.find((d) => d.id === selectedDriverId);
      const buildSnapshotOrder = (
        folioVal: string,
        totalVal: number,
        paymentsVal?: Array<{ method: string; amount_cents: number; status?: string }>,
      ): OrderLike => ({
        folio: folioVal,
        created_at: new Date().toISOString(),
        customer_name: selectedCustomer?.name || ownerName || 'Cliente General',
        customer_phone:
          selectedCustomer?.phones?.[0]?.captured_number ||
          selectedCustomer?.phones?.[0]?.normalized_number ||
          customerPhone ||
          null,
        delivery_address: deliveryAddressOverride
          ? `${deliveryAddressOverride.street} ${deliveryAddressOverride.exterior_number}`
          : (selectedAddr?.street || null),
        colonia: deliveryAddressOverride?.neighborhood || selectedAddr?.neighborhood || null,
        order_type: orderType,
        driver_name: selectedDriverObj?.name || null,
        estimated_pickup_time:
          !schedulingNow && orderType === 'takeout' && estimatedPickupTime.trim()
            ? estimatedPickupTime.trim()
            : null,
        delivery_cash_tender_cents: orderQuote?.delivery_cash_tender_cents ?? null,
        delivery_change_cents: orderQuote?.delivery_change_cents ?? null,
        birthday_courtesy_applied: orderQuote?.birthday_courtesy_applied,
        birthday_discount_cents: orderQuote?.birthday_discount_cents ?? null,
        subtotal_cents: orderQuote?.subtotal_cents ?? undefined,
        tax_cents: orderQuote?.tax_cents ?? undefined,
        total_cents: orderQuote?.total_cents || totalVal,
        ...(paymentsVal?.length ? { payments: paymentsVal } : {}),
        lines: cart.map((item, idx) => {
          const quoteLine = orderQuote?.lines?.[idx];
          const selectedModifiers: Array<Record<string, unknown>> = [
            ...item.modifiers.map((m) => ({
              text: m.text || m.option_name,
              kitchen_text: m.text || m.option_name,
              ...(m.component_modifiers?.length
                ? {
                    component_modifiers: m.component_modifiers.map((child) => ({
                      text: child.text || child.option_name,
                      kitchen_text: child.text || child.option_name,
                    })),
                  }
                : {}),
            })),
            ...item.commentPresets.map((c) => ({ text: c.text, kitchen_text: c.text })),
            ...item.ingredientExtras.map((e) => ({
              text: `${e.name} x${e.portions}`,
              kitchen_text: `${e.name} x${e.portions}`,
            })),
          ].filter((m) => Boolean(m.text));
          return {
            product_id: item.id,
            sku: item.sku || null,
            category_id: item.category_id || null,
            category_name: item.category || null,
            station: item.station || null,
            quantity: item.quantity,
            product_name: item.name,
            unit_price_cents: quoteLine?.unit_price_cents ?? item.price_cents,
            line_total_cents: quoteLine?.line_total_cents ?? item.price_cents * item.quantity,
            selected_modifiers: selectedModifiers,
            line_notes: item.notes || null,
          };
        }),
      });

      const triggerAutoPrint = (
        snapshot: OrderLike,
        tender: { receivedCents: number; changeCents: number } | null,
        isCashPaid: boolean
      ) => {
        setConfirmedPrintOrder(snapshot);
        setConfirmedCashTender(tender);
        setAutoPrintStatus('');
        const printerConfig = loadPrinterConfig();
        if (!printerConfig.autoPrintOnConfirm) return;
        void (async () => {
          const tData = buildTicketPrintData(snapshot, { session, cashTender: tender });
          const kData = buildKitchenPrintData(snapshot, { session });
          const res = await dispatchPosPrintJob({
            ticketData: tData,
            kitchenData: kData,
            copies: printerConfig.autoPrintCopies,
            kickDrawer: isCashPaid,
            config: printerConfig,
          });
          if (res.ok) {
            setAutoPrintStatus(`✓ ${res.message}`);
          }
        })();
      };

      const orderData = await requestOrder<{ id: string; folio: string; total_cents: number; _offline?: { status?: OfflineOrderStatus } }>(
        '/orders',
        {
          method: 'POST',
          headers: { 'Idempotency-Key': checkoutIntent.key },
          body: JSON.stringify(payload),
        },
      );
      recordOfflineOrderStatus(orderData);
      if (schedulingNow) {
        drafts.clearActive();
        clearPendingCheckout(checkoutIntent.key);
        checkoutIntentRef.current = null;
        setConfirmedPrintOrder(null);
        setConfirmedCashTender(null);
        setAutoPrintStatus('');
        setConfirmation({ id: orderData.id, folio: orderData.folio, paid: false, scheduledFor: scheduledIso });
        setCart([]); setOrderType('takeout'); setOrderModeSelected(false);
        setEstimatedPickupTime(''); setDeliveryCashTender('');
        setIsScheduled(false);
        setScheduledTime('');
        setScheduledPhone('');
        setScheduleError('');
        setDeliverySelection({ mode: 'AUTO' });
        setAdjustmentAuthorizationId(null);
        setCourtesyReason('');
        setPaymentOpen(false);
        setPaymentMethod(null);
        setSplitMode(false);
        setSplitDrafts(createDefaultSplitDrafts());
        setSelectedDriverId('');
        setAvailableDrivers([]);
        clearCustomer();
        setCheckoutState('idle');
        window.dispatchEvent(new Event('pos:pending-orders-changed'));
        return;
      }
      if (orderType !== 'dine-in') {
        const snapshot = buildSnapshotOrder(orderData.folio, orderData.total_cents);
        triggerAutoPrint(snapshot, null, false);
        drafts.clearActive();
        clearPendingCheckout(checkoutIntent.key);
        checkoutIntentRef.current = null;
        setConfirmation({ id: orderData.id, folio: orderData.folio, paid: false });
        setCart([]); setOrderType('takeout'); setOrderModeSelected(false);
        setEstimatedPickupTime(''); setDeliveryCashTender('');
        setDeliverySelection({ mode: 'AUTO' });
        setAdjustmentAuthorizationId(null);
        setCourtesyReason('');
        setPaymentOpen(false);
        setPaymentMethod(null);
        setSplitMode(false);
        setSplitDrafts(createDefaultSplitDrafts());
        setSelectedDriverId('');
        setAvailableDrivers([]);
        clearCustomer();
        setCheckoutState('idle');
        return;
      }
      // Cobro inmediato en sucursal
      const payBody = immediateLegs
        ? {
          payments: immediateLegs,
          register_id: registerId,
          ...(immediateHasCash ? { received_cash: receivedCash } : {}),
        }
        : {
          amount_cents: orderQuote?.total_cents,
          method: paymentMethod,
          register_id: registerId,
          ...(paymentMethod === 'cash' ? { received_cash: receivedCash } : {}),
        };
      let cashChange: number | undefined;
      let cashReceivedCents: number | undefined;
      let confirmedLegs: Array<{ method: string; amount_cents: number; status?: string }> | undefined;
      try {
        const payment = await submitCashierPayment(requestOrder, orderData.id, {
          method: 'POST',
          headers: { 'Idempotency-Key': checkoutIntent.paymentKey },
          body: JSON.stringify(payBody),
        });
        recordOfflineOrderStatus(payment);
        cashChange = payment.cash_tender?.change_cents;
        cashReceivedCents = payment.cash_tender?.received_cents;
        confirmedLegs = payment.payments?.length
          ? payment.payments
          : (immediateLegs
            ? immediateLegs.map((leg) => ({ ...leg, status: 'CONFIRMED' }))
            : (paymentMethod
              ? [{ method: paymentMethod, amount_cents: orderQuote?.total_cents || orderData.total_cents, status: 'CONFIRMED' }]
              : undefined));
      } catch (payErr) {
        const msg = payErr instanceof ApiError ? payErr.message : 'Error desconocido';
        if (paymentWasDefinitelyRejected(payErr)) {
          drafts.clearActive(); clearPendingCheckout(checkoutIntent.key); checkoutIntentRef.current = null;
          setCart([]); setOrderType('takeout'); setOrderModeSelected(false);
          setEstimatedPickupTime(''); setDeliveryCashTender('');
          setPaymentOpen(false); setPaymentMethod(null); setReceivedCash('');
          setSplitMode(false); setSplitDrafts(createDefaultSplitDrafts()); clearCustomer();
          setConfirmation({ id: orderData.id, folio: orderData.folio, paid: false, warning: `El cobro fue rechazado: ${msg}. Abre este pedido en Pedidos para revisar su pago. No crees otra venta.` });
          setCheckoutState('idle'); return;
        }
        alert(`Orden creada, pero el pago falló: ${msg}`);
        setCheckoutState('idle');
        return;
      }
      const snapshot = buildSnapshotOrder(orderData.folio, orderData.total_cents, confirmedLegs);
      const tenderInfo =
        cashChange !== undefined
          ? {
              receivedCents: cashReceivedCents ?? (orderQuote?.total_cents || orderData.total_cents) + cashChange,
              changeCents: cashChange,
            }
          : null;
      triggerAutoPrint(snapshot, tenderInfo, hasCashLeg(payBody));
      setConfirmation({ id: orderData.id, folio: orderData.folio, paid: true, change: cashChange });
      drafts.clearActive();
      clearPendingCheckout(checkoutIntent.key);
      checkoutIntentRef.current = null;
      setCart([]); setOrderType('takeout'); setOrderModeSelected(false);
      setEstimatedPickupTime(''); setDeliveryCashTender('');
      setAdjustmentAuthorizationId(null);
      setCourtesyReason('');
      setPaymentOpen(false);
      setPaymentMethod(null);
      setSplitMode(false);
      setSplitDrafts(createDefaultSplitDrafts());
      setReceivedCash('');
      setSelectedDriverId('');
      setAvailableDrivers([]);
      clearCustomer();
      setCheckoutState('idle');
    } catch (err) {
      if (err instanceof ApiError && err.status >= 400 && err.status < 500
        && !err.operationalIntentPending
        && err.status !== 401 && !/(idempotency|conflict|unknown|gateway)/.test(err.code)) {
        clearPendingCheckout(checkoutIntent.key);
        checkoutIntentRef.current = null;
      }
      setCheckoutState('error');
      if (err instanceof ApiError && err.code === 'delivery_quote_stale') setDeliveryQuoteRefresh((value) => value + 1);
      if (err instanceof ApiError) {
        alert(orderErrorMessage(err.code, err.message));
      } else {
        alert('Error de conexión.');
      }
    }
  };

  const totalCents = orderQuote?.total_cents ?? 0;
  const subtotalCents = orderQuote?.subtotal_cents ?? 0;
  const effectiveCourtesyCents = orderQuote?.adjustment_cents ?? 0;
  const birthdayDiscountCents = orderQuote?.birthday_discount_cents ?? 0;
  const deliveryChangePreview = formatDeliveryChangePreview(deliveryCashTender, totalCents);

  const handleApplyCourtesy = async () => {
    if (editingOrder) return;
    if (protectedPolicy && protectedPolicy.state !== 'legacy' && !supervisorIdentity.trim()) {
      setPinError('Ingresa el correo o código de empleado de quien autoriza.');
      return;
    }
    if (!supervisorPin || supervisorPin.trim().length < 4) {
      setPinError('Ingresa la contraseña personal de quien autoriza.');
      return;
    }
    setPinError('');
    try {
      const authorization = await fetchApi<{
        authorization_id: string;
        quote: OrderQuote;
      }>('/orders/adjustments/authorize', {
        method: 'POST',
        body: JSON.stringify({
          supervisor_pin: supervisorPin.trim(),
          supervisor_identity: supervisorIdentity.trim(),
          branch_id: branchId,
          lines: buildOrderLines(cart),
          adjustment: {
            type: tempCourtesyType,
            value: tempCourtesyType === 'courtesy' ? '100' : tempCourtesyValue,
            reason: tempReason.trim() || 'Ajuste autorizado',
          },
        }),
      });
      setApplyBirthdayCourtesy(false);
      setAdjustmentAuthorizationId(authorization.authorization_id);
      setOrderQuote(authorization.quote);
      setQuoteState('ready');
      setCourtesyReason(authorization.quote.adjustment_reason || tempReason);
      setIsCourtesyModalOpen(false);
      setSupervisorPin('');
    } catch (authErr) {
      setPinError(
        authErr instanceof ApiError
          ? authErr.message
          : 'No fue posible autorizar el ajuste con el backend.',
      );
    }
  };

  const handleClearCourtesy = () => {
    setAdjustmentAuthorizationId(null);
    setCourtesyReason('');
    setIsCourtesyModalOpen(false);
    setSupervisorPin('');
    setPinError('');
  };

  const repeatRecentOrder = (recentOrder: PosRecentOrder) => {
    const productById = new Map(products.map((product) => [product.id, product]));
    const { available, unavailable } = mapRecentOrderToCart(recentOrder, productById);
    for (const line of available) {
      const prod = productById.get(line.product_id);
      if (!prod) continue;
      addToCart(
        prod,
        (line.modifiers || []).map((mod) => ({
          option_id: mod.option_id,
          option_name: mod.option_name,
          price_delta_cents: mod.price_delta_cents || 0,
          text: mod.text,
        })),
        [],
        [],
        line.quantity,
      );
    }
    setOrderModeSelected(true);
    setRecentRepeatNotice(
      unavailable.length > 0
        ? `Se agregaron ${available.length} producto(s). No disponibles en esta sucursal: ${unavailable.map((u) => u.product_name).join(', ')}.`
        : available.length > 0
          ? `Se cargaron ${available.length} línea(s) del pedido #${recentOrder.folio}.`
          : 'Ningún producto de ese pedido está disponible en esta sucursal.',
    );
  };

  const activeAddresses = (selectedCustomer?.addresses || []).filter((a) => a.status === 'active');
  const selectedDriver = availableDrivers.find((driver) => driver.id === selectedDriverId);
  const canCheckout = Boolean(
    editingOrder ||
      (orderType === 'delivery'
        ? selectedCustomer &&
          (selectedAddressId || deliveryAddressOverride) &&
          (!(!isScheduled && paymentMethod === 'cash' && deliveryCashTender.trim()) ||
            deliveryChangePreview.valid)
        : orderType === 'takeout'
          ? isValidPickupTime(estimatedPickupTime) &&
            Boolean(selectedCustomer || ownerName.trim())
          : true),
  );
  const closingActionsVisible = shouldShowClosingActions({
    cartLength: cart.length,
    editingOrder: Boolean(editingOrder),
  });
  const visibleUpsellRecs = getVisibleUpsellRecommendations(
    upsellRecs,
    dismissedUpsellProductIds,
  );

  if (!editOrderId && drafts.captureBlocked) return <div className="pos-sale-screen">
    <h1>Captura de caja</h1><p role="alert">{drafts.error}</p>
    <Button onClick={() => window.location.reload()}>Volver a comprobar</Button>
  </div>;

  return (
    <div className={`pos-sale-screen pos-sale-palette--${activeMenuGroup}${showCatalogVisuals ? '' : ' pos-sale-screen--catalog-text'}`}>
      {draftRestorationNotice && <p role="status" className="pos-cashier-draft-warning">{draftRestorationNotice}</p>}
      {!editOrderId && !registerIdForDraft && <p role="alert" className="pos-cashier-draft-warning">Configura la caja en Configuración &gt; Turno y Caja antes de capturar.</p>}
      {!editOrderId && (drafts.error || draftActionError) && <p role="alert" className="pos-cashier-draft-warning">
        No se confirmó el guardado local: {draftActionError || drafts.error}
      </p>}
      <header className="pos-sale-header">
        <div className="pos-sale-brand">
          <span className="pos-sale-mark" aria-hidden="true">
            <Utensils size={18} />
          </span>
          <div>
            <strong>Mimenu — <span style={{ color: '#10b981' }}>{session?.user?.display_name || ''}</span></strong>
            <small>Venta rápida</small>
            {offlineOrderStatus && <small role="status">{offlineOrderStatusLabel(offlineOrderStatus)}</small>}
          </div>
        </div>
        <label className="pos-sale-search">
          <Search size={19} />
          <input type="search" placeholder="Buscar producto…" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
        </label>
        <div className="pos-sale-branch-stack">
          <div className="pos-sale-branch">
            {showBranchSelector ? (
              <label className="pos-sale-branch-selector">
                <span aria-hidden="true">📍</span>
                <select
                  aria-label="Sucursal de trabajo"
                  value={branchId}
                  disabled={branchSwitching || !canSelectBranch}
                  aria-describedby={branchSelectionNotice ? 'pos-branch-selection-notice' : undefined}
                  onChange={(event) => {
                    const select = event.currentTarget;
                    const previousBranchId = branchId;
                    void changeActiveBranch(select.value).then((changed) => {
                      if (!changed) select.value = previousBranchId;
                    });
                  }}
                >
                  {allowedBranches.map((branch) => (
                    <option key={branch.id} value={branch.id}>{branch.name}</option>
                  ))}
                </select>
              </label>
            ) : <span>📍 {session?.active_branch?.name || 'Sucursal activa'}</span>}
            <button
              type="button"
              className="pos-assisted-trigger"
              onClick={() => setAssistedCaptureOpen(true)}
              aria-label="Abrir Pedido asistido"
              title="Pedido asistido"
            >
              <UserRound size={20} aria-hidden="true" />
            </button>
          </div>
          {branchSwitching && <small role="status">Validando sucursal…</small>}
          {showBranchSelector && branchSelectionNotice && <small id="pos-branch-selection-notice" role="status">{branchSelectionNotice}</small>}
          {branchSwitchError && <small role="alert">{branchSwitchError}</small>}
        </div>
      </header>

      <div className="pos-sale-workspace">
        <main className="pos-sale-catalog">
          {editingOrder && <div className="pos-sale-edit-banner">Editando pedido <strong>#{editingOrder.folio}</strong> · Guardar no confirma el pago.</div>}
          {editLoadError && <div role="alert" className="pos-sale-feedback error">{editLoadError}</div>}
          <nav className="pos-sale-menu" aria-label="Grupos del menú">
            {CATALOG_MENU_GROUPS.map((group) => {
              const isActive = activeMenuGroup === group.id;
              return (
                <button key={group.id} type="button" className={`pos-sale-menu-group pos-sale-menu-group--${group.id}${isActive ? ' active' : ''}`} aria-pressed={isActive} onClick={() => changeActiveMenuGroup(group.id)}>
                  {getCatalogGroupIcon(group.id)}
                  <span>{group.label}</span>
                </button>
              );
            })}
          </nav>

          {loading ? <section className="pos-sale-products" aria-label="Estado del catálogo"><div role="status" className="pos-sale-feedback">Cargando menú...</div></section>
            : projectionState === 'error' ? <section className="pos-sale-products" aria-label="Estado del catálogo"><div role="alert" className="pos-sale-feedback error">{catalogError}<button type="button" className="pos-sale-retry-control" onClick={() => setCatalogRetryNonce((current) => current + 1)}>Reintentar</button></div></section>
            : <>
          {catalogStage === 'categories' && <section className="pos-sale-category-panel" aria-label={`Grupos de ${CATALOG_MENU_GROUPS.find((group) => group.id === activeMenuGroup)?.label || 'TODO'}`}>
            <div className="pos-sale-category-heading">
              <span>Grupos</span>
              <strong>{categoryChoices.length} disponibles</strong>
            </div>
            {categoryChoices.length === 0 ? (
              <div role="status" className="pos-sale-category-empty">
                No hay grupos disponibles en esta clasificación.
              </div>
            ) : (
              <div className="pos-sale-category-grid">
                {categoryChoices.map((cat) => {
                  const isActive = activeCategory === cat.name;
                  return (
                    <div key={cat.id || cat.name} className={`pos-sale-category-card${isActive ? ' active' : ''}`}>
                      <button type="button" className="pos-sale-category-select" aria-pressed={isActive} onClick={() => changeActiveCategory(cat)}>
                        {showCatalogVisuals ? getProductIcon(cat.name, 42) : null}
                        <span>{cat.name}</span>
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>}

          {catalogStage !== 'categories' && catalogStage !== 'modifiers' && <section className="pos-sale-products" aria-label="Productos disponibles">
            <div className="pos-sale-progressive-context">
              {activeMenuGroup === 'favorites' ? <span>Productos favoritos</span> : <>
                <span>{activeCategoryDetails?.name}</span>
                <button type="button" onClick={() => changeActiveMenuGroup(activeMenuGroup)}>Cambiar grupo</button>
                {activeSelectionValue && <button type="button" onClick={() => changeCategoryOption('')}>Cambiar subgrupo</button>}
              </>}
            </div>
            <div className="pos-sale-products-heading">
              <div><span>{categoryOptionState === 'selection-required' && activeSelectionGroup ? <>Subgrupos · {activeSelectionGroup.name}</> : activeSelectionValue ? `Subgrupo: ${activeSelectionValue.name}` : 'Selecciona un producto'}</span><strong>{categoryOptionState === 'selection-required' ? activeSelectionGroup?.values.length || 0 : filteredProducts.length} disponibles</strong></div>
              {activeSelectionValue && <button type="button" className="pos-sale-selection-control" aria-label="Cambiar subgrupo" onClick={() => changeCategoryOption('')}>Cambiar</button>}
            </div>
            <div className="pos-sale-products-grid">
              {categoryOptionState === 'selection-required' && activeSelectionGroup ? (
                projectionState === 'selection-empty' ? (
                  <div role="status" className="pos-sale-feedback">No hay opciones disponibles para {activeSelectionGroup.name}. <button type="button" className="pos-sale-retry-control" onClick={() => setCatalogRetryNonce((current) => current + 1)}>Reintentar</button></div>
                ) : activeSelectionGroup.values.map((value) => (
                  <button type="button" key={value.id} className="pos-sale-product-card" aria-label={`Seleccionar ${value.name}`} aria-pressed={false} onClick={() => changeCategoryOption(value.id)}>
                    {showCatalogVisuals && <div className="pos-sale-product-visual">{getProductIcon(activeCategory, 48)}</div>}<span>{value.name}</span>
                  </button>
                ))
              ) : filteredProducts.length === 0 ? (
                <div className="pos-sale-feedback">{activeMenuGroup === 'favorites' ? 'Aún no hay productos favoritos. Usa la estrella de un producto para agregarlo aquí.' : 'No hay productos.'}</div>
              ) : (
                filteredProducts.map((product) => {
                  const presentation = productCardPresentation(product.image_url);
                  const isFavorite = favoriteProductIds.includes(product.id);
                  return (
                    <div
                      key={product.id}
                      className={`pos-sale-product-card pos-sale-product-card-shell pos-sale-product-card--${showCatalogVisuals && presentation === 'image' ? 'with-image' : 'without-image'}`}
                    >
                      <button type="button" className="pos-sale-product-card-select" onClick={() => void selectProduct(product)}>
                        {showCatalogVisuals && <div className={`pos-sale-product-visual pos-sale-product-visual--${presentation === 'image' ? 'with-image' : 'fallback'}`}>
                          {showCatalogVisuals && presentation === 'image' ? <img src={product.image_url} alt={product.name} /> : getProductIcon(product.category, 32)}
                        </div>}
                        <span>{product.name}</span>
                        <strong>{formatMxnCents(product.price_cents)}</strong>
                      </button>
                      <button type="button" className="pos-sale-product-favorite" aria-label={`${isFavorite ? 'Quitar' : 'Agregar'} ${product.name} ${isFavorite ? 'de' : 'a'} favoritos`} aria-pressed={isFavorite} onClick={() => toggleFavoriteProduct(product.id)}>
                        <Star size={18} strokeWidth={1.8} fill={isFavorite ? 'currentColor' : 'none'} aria-hidden="true" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </section>}

          {catalogStage === 'modifiers' && <section className="pos-sale-complements is-open" aria-label="Complementos del producto">
            <div className="pos-sale-complements-header">
              <div><span>Complementos</span><strong>{modifierProduct ? modifierProduct.name : 'Personaliza tu producto'}</strong></div>
              {modifierProduct && <button type="button" onClick={resetModifierModal} aria-label="Cerrar complementos"><X size={17} /></button>}
            </div>
            {!modifierProduct ? (
              <p className="pos-sale-complements-empty">Selecciona un producto con opciones para ver aquí sus complementos e indicaciones.</p>
            ) : modifierLoadError ? (
              <div role="alert" className="pos-sale-complements-error"><span>{modifierLoadError}</span><button type="button" onClick={() => void selectProduct(modifierProduct)}>Reintentar</button></div>
            ) : (
              <div className="pos-sale-complement-content">
                <div className="pos-sale-progressive-context">
                  <span>{activeMenuGroup === 'favorites' ? 'FAVORITOS' : `${activeCategoryDetails?.name || ''}${activeSelectionValue ? ` · ${activeSelectionValue.name}` : ''}`}</span>
                  <button type="button" onClick={resetModifierModal}>Volver a productos</button>
                </div>
                <div className="pos-sale-modifier-tabs" role="tablist" aria-label="Grupos de complementos">
                  {modifierGroups.map((group) => (
                    <button
                      key={group.id}
                      type="button"
                      role="tab"
                      aria-selected={activeModifierGroup?.id === group.id}
                      className={activeModifierGroup?.id === group.id ? 'active' : ''}
                      onClick={() => openModifierGroup(group.id)}
                    >
                      <strong>{group.name}</strong>
                      <small>{group.minimum_selections > 0 ? `Obligatorio · ${group.minimum_selections}-${group.maximum_selections}` : `Opcional · hasta ${group.maximum_selections}`}{(group.included_selections || 0) > 0 ? ` · ${group.included_selections} incluida(s)` : ''}</small>
                    </button>
                  ))}
                </div>
                {activeModifierGroup && activeComponentOption ? <section className="pos-sale-complement-group-panel pos-sale-component-detail-panel" role="tabpanel" aria-label={`Opciones de ${activeComponentOption.name}`}>
                  <div className="pos-sale-complement-group-title">
                    <strong>Opciones de {activeComponentOption.name}</strong>
                    <small>Toca {activeModifierGroup.name} arriba para cambiar el producto.</small>
                  </div>
                  <div className="pos-sale-component-modifiers">
                    {componentLoading[activeComponentOption.id] ? <small>Cargando opciones…</small> : (componentGroups[activeComponentOption.id] || []).length === 0 ? (
                      <p>Este producto no requiere opciones adicionales.</p>
                    ) : (componentGroups[activeComponentOption.id] || []).map((childGroup) => {
                      const key = `${activeComponentOption.id}:${childGroup.id}`;
                      return <fieldset key={childGroup.id}>
                        <legend>{childGroup.name}{childGroup.minimum_selections > 0 ? ' · Obligatorio' : ''}</legend>
                        <div className="pos-sale-component-option-grid">
                          {childGroup.options.map((childOption) => {
                            const childChecked = (componentSelections[key] || []).includes(childOption.id);
                            return <div className="pos-sale-component-option" key={childOption.id}>
                              <button
                                type="button"
                                className={`pos-sale-component-option-card${childChecked ? ' active' : ''}`}
                                aria-pressed={childChecked}
                                onClick={() => toggleComponentModifier(activeComponentOption.id, childGroup, childOption.id)}
                              >
                                {childChecked && <Check size={15} />}
                                <span>{childOption.name}</span>
                                {childOption.price_delta_cents > 0 && <small>+{formatMxnCents(childOption.price_delta_cents)}</small>}
                              </button>
                              {childChecked && childOption.effect_type === 'instruction' && <input value={componentText[childOption.id] || ''} onChange={(event) => setComponentText({ ...componentText, [childOption.id]: event.target.value })} placeholder="Instrucción para cocina" maxLength={240} />}
                            </div>;
                          })}
                        </div>
                      </fieldset>;
                    })}
                  </div>
                </section> : activeModifierGroup && <section className="pos-sale-complement-group-panel" role="tabpanel">
                  <div className="pos-sale-complement-group-title">
                    <strong>{activeModifierGroup.name}</strong>
                    <small>{activeModifierGroup.minimum_selections > 0 ? `Obligatorio · mínimo ${activeModifierGroup.minimum_selections}, máximo ${activeModifierGroup.maximum_selections}` : `Opcional · máximo ${activeModifierGroup.maximum_selections}`}{(activeModifierGroup.included_selections || 0) > 0 ? ` · ${activeModifierGroup.included_selections} selección(es) incluida(s)` : ''}</small>
                  </div>
                  <div className="pos-sale-complement-options">
                    {activeModifierGroup.options.map((option) => {
                          const selectedIds = modifierSelections[activeModifierGroup.id] || [];
                          const checked = selectedIds.includes(option.id);
                          const included = checked && selectedIds.indexOf(option.id) < (activeModifierGroup.included_selections || 0);
                          return (
                            <div key={option.id} className="pos-sale-complement-option">
                              <button type="button" className={checked ? 'active' : ''} aria-pressed={checked} onClick={() => toggleModifier(activeModifierGroup, option.id)}>
                                {checked && <Check size={15} />}
                                {option.name}{included ? ' · Incluido' : option.price_delta_cents > 0 ? ' +' + formatMxnCents(option.price_delta_cents) : ''}
                              </button>
                              {checked && option.effect_type === 'instruction' && (
                                <input value={modifierText[option.id] || ''} onChange={(event) => setModifierText({ ...modifierText, [option.id]: event.target.value })} placeholder="Instrucción para cocina" maxLength={240} />
                              )}
                            </div>
                          );
                    })}
                  </div>
                </section>}
                <div className="pos-sale-complement-action">
                  {modifierError && <span>{modifierError}</span>}
                  <button type="button" onClick={confirmModifiers} disabled={!modifierMinimumsMet}>Agregar al pedido</button>
                </div>
              </div>
            )}
          </section>}
            </>}
        </main>

        <aside className="pos-sale-cart">
          <div className="pos-sale-cart-heading">
            <div><span>Cuenta actual</span><strong>Detalle del pedido</strong></div>
            <div className="pos-sale-cart-actions">
              {!closingActionsVisible && !editOrderId && drafts.held.length > 0 && (
                <button
                  type="button"
                  disabled={!drafts.ready || checkoutState === 'submitting'}
                  onClick={() => setHeldOpen(true)}
                >
                  <span>En espera ({drafts.held.length})</span>
                </button>
              )}
              <button type="button" title={selectedCustomer?.name || 'Seleccionar cliente'} onClick={() => setPaymentOpen(true)}><Users size={17} /><span>{selectedCustomer?.name || 'Cliente'}</span></button>
              <button type="button" aria-label="Adicionales" title="Agregar adicionales" onClick={() => void openIngredientExtras()} disabled={cart.length === 0 || extrasLoading}><Plus size={17} /></button>
            </div>
          </div>

          <OrderModeStartPanel
            modeSelected={orderModeSelected}
            orderType={orderType}
            editingOrder={Boolean(editingOrder)}
            isScheduled={isScheduled}
            isLocalOffline={Boolean(localOrderConfig)}
            cartLength={cart.length}
            branchId={branchId}
            ownerName={ownerName}
            onChangeOwnerName={setOwnerName}
            onSelectMode={selectOrderMode}
            customerPhone={customerPhone}
            onChangeCustomerPhone={(value) => {
              setCustomerPhone(value);
              setNewCustomerName('');
              setNewCustomerEmail('');
              setCreateCustomerError('');
            }}
            validPhoneDigits={validMexicanPhone(customerPhone)}
            customerLookupStatus={customerLookupStatus}
            customerSearchError={customerSearchError}
            searchResults={searchResults}
            selectedCustomer={selectedCustomer}
            onSelectCustomer={selectCustomer}
            onClearCustomer={clearCustomer}
            selectedAddressId={selectedAddressId}
            onSelectAddressId={setSelectedAddressId}
            deliveryAddressOverride={deliveryAddressOverride}
            onSetDeliveryAddressOverride={setDeliveryAddressOverride}
            showAddressForm={showAddressForm}
            onSetShowAddressForm={setShowAddressForm}
            onAddressSaved={(addr) => {
              setSelectedCustomer((prev) =>
                prev ? { ...prev, addresses: [...(prev.addresses || []), addr] } : prev,
              );
              setSelectedAddressId(addr.id);
            }}
            newCustomerName={newCustomerName}
            onChangeNewCustomerName={setNewCustomerName}
            newCustomerEmail={newCustomerEmail}
            onChangeNewCustomerEmail={setNewCustomerEmail}
            newCustomerBirthdayDay={newCustomerBirthdayDay}
            onChangeNewCustomerBirthdayDay={setNewCustomerBirthdayDay}
            newCustomerBirthdayMonth={newCustomerBirthdayMonth}
            onChangeNewCustomerBirthdayMonth={setNewCustomerBirthdayMonth}
            newCustomerBirthdayYear={newCustomerBirthdayYear}
            onChangeNewCustomerBirthdayYear={setNewCustomerBirthdayYear}
            newCustomerMarketingOptIn={newCustomerMarketingOptIn}
            onChangeNewCustomerMarketingOptIn={setNewCustomerMarketingOptIn}
            newCustomerPrivacyAccepted={newCustomerPrivacyAccepted}
            onChangeNewCustomerPrivacyAccepted={setNewCustomerPrivacyAccepted}
            takeoutWantsLoyalty={takeoutWantsLoyalty}
            onChangeTakeoutWantsLoyalty={setTakeoutWantsLoyalty}
            dineInWantsLoyalty={dineInWantsLoyalty}
            onChangeDineInWantsLoyalty={setDineInWantsLoyalty}
            creatingCustomer={creatingCustomer}
            createCustomerError={createCustomerError}
            onRegisterCustomer={() => void registerCustomer()}
            estimatedPickupTime={estimatedPickupTime}
            onChangeEstimatedPickupTime={setEstimatedPickupTime}
            applyBirthdayCourtesy={applyBirthdayCourtesy}
            onToggleBirthdayCourtesy={() => {
              if (!applyBirthdayCourtesy && adjustmentAuthorizationId) {
                setAdjustmentAuthorizationId(null);
                setCourtesyReason('');
              }
              setApplyBirthdayCourtesy((prev) => !prev);
            }}
            onOpenInlineEdit={() => setInlineEditCustomerOpen(true)}
            onOpenRecentOrders={() => setRecentOrdersOpen(true)}
          />

          {recentRepeatNotice && (
            <div role="status" className="pos-cashier-draft-warning" style={{ background: '#ecfdf5', color: '#065f46', fontSize: '0.8rem', marginTop: 6 }}>
              {recentRepeatNotice}
            </div>
          )}

          {closingActionsVisible && (
            <div className="pos-sale-order-tools">
              {!editOrderId && <div className="pos-cashier-hold-actions">
                <button type="button" disabled={!drafts.ready || !cart.length || checkoutState === 'submitting'}
                  onClick={() => { try { drafts.hold(); setDraftActionError(''); } catch (reason) {
                    setDraftActionError(reason instanceof Error ? reason.message : 'No se pudo dejar en espera.');
                  } }}>Dejar en espera</button>
                <button type="button" disabled={!drafts.ready || !drafts.held.length || checkoutState === 'submitting'}
                  onClick={() => setHeldOpen(true)}>En espera ({drafts.held.length})</button>
              </div>}
              <button type="button" className="pos-sale-discount"
                disabled={Boolean(editingOrder) || cart.length === 0 || quoteState !== 'ready'}
                aria-label={effectiveCourtesyCents > 0 ? 'Modificar Cortesía / Ajuste' : 'Aplicar Cortesía / Descuento'}
                onClick={() => setIsCourtesyModalOpen(true)}>
                {effectiveCourtesyCents > 0 ? 'Descuento ✓' : 'Descuento'}
              </button>
            </div>
          )}
          {!editingOrder && orderModeSelected && orderType !== 'dine-in' && (
            <div className="pos-cashier-collection-mode" aria-label="Programación del pedido">
              <button type="button" aria-pressed={!isScheduled} onClick={() => { setIsScheduled(false); setScheduleError(''); }}>
                {orderType === 'delivery' ? 'Entrega inmediata' : 'Para recoger hoy'}
              </button>
              <button
                type="button"
                aria-pressed={isScheduled}
                onClick={() => {
                  setIsScheduled(true);
                  setScheduleError('');
                }}
                style={isScheduled ? { background: '#eff6ff', color: '#1d4ed8', borderColor: '#3b82f6' } : undefined}
              >
                <CalendarClock size={14} style={{ marginRight: 4, verticalAlign: '-2px' }} />
                Programar
              </button>
            </div>
          )}
          {isScheduled && !editingOrder && (
            <div
              aria-label="Datos de programación del pedido"
              style={{ margin: '8px 12px 0', padding: '10px 12px', background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', display: 'grid', gap: '8px', fontSize: '0.82rem' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', color: '#1e40af', fontWeight: 700 }}>
                <span>Programar entrega / recolección</span>
                {selectedDayHoursHint && (
                  <small style={{ color: selectedDayHoursHint.open ? '#1d4ed8' : '#b91c1c', fontWeight: 600 }}>
                    {selectedDayHoursHint.text}
                  </small>
                )}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <label style={{ display: 'grid', gap: '3px', color: '#1e3a8a', fontWeight: 600 }}>
                  Día
                  <input
                    type="date"
                    value={scheduledDate}
                    min={new Date().toLocaleDateString('en-CA')}
                    onChange={(e) => { setScheduledDate(e.target.value); setScheduleError(''); }}
                    style={{ padding: '6px 8px', borderRadius: '6px', border: '1px solid #93c5fd', background: '#fff' }}
                  />
                </label>
                <label style={{ display: 'grid', gap: '3px', color: '#1e3a8a', fontWeight: 600 }}>
                  Hora
                  <input
                    type="time"
                    value={scheduledTime}
                    onChange={(e) => { setScheduledTime(e.target.value); setScheduleError(''); }}
                    style={{ padding: '6px 8px', borderRadius: '6px', border: '1px solid #93c5fd', background: '#fff' }}
                  />
                </label>
              </div>
              <label style={{ display: 'grid', gap: '3px', color: '#1e3a8a', fontWeight: 600 }}>
                Teléfono de confirmación *
                <input
                  type="tel"
                  inputMode="tel"
                  placeholder="10 dígitos, ej. 6671234567"
                  value={scheduledPhone || selectedCustomer?.phones?.[0]?.captured_number || customerPhone}
                  onChange={(e) => { setScheduledPhone(e.target.value); setScheduleError(''); }}
                  style={{ padding: '6px 8px', borderRadius: '6px', border: '1px solid #93c5fd', background: '#fff' }}
                />
              </label>
              {scheduleError && <p role="alert" style={{ margin: 0, color: '#b91c1c', fontWeight: 600 }}>{scheduleError}</p>}
            </div>
          )}

          {selectedCustomer && !upsellPanelDismissed && visibleUpsellRecs.length > 0 && (
            <div style={{ margin: '8px 12px 0', padding: '10px 12px', background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: '12px', fontSize: '0.82rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', color: '#15803d', fontWeight: 700, marginBottom: '6px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0 }}>
                  <Sparkles size={15} color="#16a34a" />
                  <span>Sugerencia IA para {selectedCustomer.name.split(' ')[0]}:</span>
                </div>
                <button
                  type="button"
                  aria-label="Ocultar todas las sugerencias"
                  title="Ocultar todas las sugerencias"
                  onClick={() => setUpsellPanelDismissed(true)}
                  style={{ width: '28px', height: '28px', border: '1px solid #86efac', borderRadius: '999px', background: '#ffffff', color: '#15803d', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}
                >
                  <X size={15} aria-hidden="true" />
                </button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                {visibleUpsellRecs.map((rec) => {
                  const matchedProd = products.find((p) => p.id === rec.product_id);
                  return (
                    <div key={rec.product_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#ffffff', padding: '6px 10px', borderRadius: '8px', border: '1px solid #dcfce7', boxShadow: '0 1px 2px rgba(0,0,0,0.03)' }}>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <strong style={{ color: '#15803d', display: 'block', fontSize: '0.85rem' }}>{rec.product_name}</strong>
                        <span style={{ color: '#64748b', fontSize: '0.75rem' }}>{rec.reason} · +{formatMxnCents(rec.price_cents)}</span>
                      </div>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', marginLeft: '8px' }}>
                        {matchedProd && (
                        <button
                          type="button"
                          onClick={() => addUpsellRecommendationToCart(matchedProd)}
                          style={{ background: '#16a34a', color: '#ffffff', border: 'none', borderRadius: '6px', padding: '4px 10px', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '3px' }}
                        >
                          <Plus size={13} />
                          Agregar
                        </button>
                        )}
                        <button
                          type="button"
                          aria-label={`Quitar sugerencia ${rec.product_name}`}
                          title="Quitar sugerencia"
                          onClick={() => dismissUpsellRecommendation(rec.product_id)}
                          style={{ width: '28px', height: '28px', border: '1px solid #bbf7d0', borderRadius: '999px', background: '#ffffff', color: '#64748b', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}
                        >
                          <X size={14} aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="pos-sale-cart-items">
            {cart.length === 0 ? (
              <div className="pos-sale-empty-cart">
                <span><ShoppingBag size={32} /></span>
                <strong>La cuenta está vacía</strong>
                <p>Elige el tipo de pedido y toca productos del menú</p>
              </div>
            ) : (
              cart.map((item, index) => (
                <div key={item.lineId} className="pos-sale-cart-item">
                  <div className="pos-sale-cart-copy">
                    <div className="pos-sale-cart-product-heading">
                      <strong>{item.name}</strong>
                      <strong className="pos-sale-cart-line-amount">{orderQuote?.lines[index] ? formatMxnCents(orderQuote.lines[index].line_total_cents) : '—'}</strong>
                    </div>
                    <span>Precio base {formatMxnCents(item.price_cents)}</span>
                    {item.commentPresets.map((comment) => <small key={comment.id}>Comentario: {comment.text}</small>)}
                    {item.notes && <small className="pos-cashier-line-note">Nota: {item.notes}</small>}
                    {item.modifiers.flatMap((modifier) => [
                      <small key={modifier.option_id}>
                        + {modifier.text || modifier.option_name} · {modifier.price_delta_cents > 0
                          ? `Recargo +${formatMxnCents(modifier.price_delta_cents)}`
                          : 'Sin recargo'}
                      </small>,
                      ...(modifier.component_modifiers || []).map((child) => (
                        <small key={`${modifier.option_id}-${child.option_id}`} style={{ paddingLeft: '12px' }}>
                          ↳ {child.text || child.option_name} · {child.price_delta_cents > 0
                            ? `Recargo +${formatMxnCents(child.price_delta_cents)}`
                            : 'Sin recargo'}
                        </small>
                      )),
                    ])}
                    {item.ingredientExtras.map((extra) => (
                      <small key={extra.extra_id}>
                        + {extra.name} × {extra.portions}
                        <button type="button" aria-label={`Quitar ${extra.name}`} onClick={() => removeIngredientExtra(item.lineId, extra.extra_id)}><X size={12} /></button>
                      </small>
                    ))}
                  </div>
                  <div className="pos-sale-cart-line-footer">
                    <div className="pos-sale-cart-controls">
                      <div>
                        <button type="button" onClick={() => updateQuantity(item.lineId, -1)} aria-label={`Restar ${item.name}`}><Minus size={18} /></button>
                        <button type="button" className="pos-cashier-quantity" aria-label={`Cantidad de ${item.name}: ${item.quantity}`} onClick={() => setLineEditor({ lineId: item.lineId, quantity: String(item.quantity), notes: item.notes })}>{item.quantity}</button>
                        <button type="button" onClick={() => updateQuantity(item.lineId, 1)} aria-label={`Sumar ${item.name}`}><Plus size={18} /></button>
                      </div>
                    </div>
                    <button className="pos-cashier-note-control" type="button" onClick={() => setLineEditor({ lineId: item.lineId, quantity: String(item.quantity), notes: item.notes })} aria-label={`Nota de ${item.name}`}>{item.notes ? 'Editar nota' : '+ Nota'}</button>
                    <button type="button" className="pos-sale-cart-remove" title="Eliminar producto" onClick={() => removeCartLine(item.lineId)} aria-label={`Eliminar ${item.name} del pedido`}><Trash2 size={16} /></button>
                  </div>
                </div>
              ))
            )}
          </div>

          {closingActionsVisible && (
            <div className="pos-sale-checkout">
              {orderType === 'delivery' && branchId && <DeliveryFeeControl branchId={branchId}
                selection={deliverySelection} charge={orderQuote?.delivery_charge || null}
                onChange={(selection) => { setOrderQuote(null); setQuoteState('loading'); setDeliverySelection(selection); }} />}
              <div className="pos-sale-summary">
                <div><span>Subtotal de productos</span><span>{orderQuote ? formatMxnCents(subtotalCents) : '—'}</span></div>
                {birthdayDiscountCents > 0 && (
                  <div style={{ color: '#b45309', fontWeight: 700 }}>
                    <span>🎂 Cortesía de cumpleaños</span>
                    <span>-{formatMxnCents(birthdayDiscountCents)}</span>
                  </div>
                )}
                {effectiveCourtesyCents > 0 && (
                  <div style={{ color: '#059669', fontWeight: 600 }}>
                    <span>Cortesía / Descuento ({courtesyReason})</span>
                    <span>-{formatMxnCents(effectiveCourtesyCents)}</span>
                  </div>
                )}
                <div><span>Impuesto</span><span>{orderQuote?.tax_cents == null ? 'No determinado' : formatMxnCents(orderQuote.tax_cents)}</span></div>
                <div className="total"><strong>Total</strong><strong>{orderQuote ? formatMxnCents(totalCents) : '—'}</strong></div>
                {quoteState === 'loading' && <div><span>Calculando total en servidor…</span></div>}
                {quoteState === 'error' && <div role="alert"><span>{quoteError}</span></div>}
              </div>

              <button
                type="button"
                className="pos-sale-pay"
                onClick={() => {
                  setPaymentOpen(true);
                }}
                disabled={cart.length === 0 || quoteState !== 'ready' || (!editOrderId && !drafts.ready)}
              >
                {editingOrder
                  ? 'Guardar cambios'
                  : orderType === 'dine-in'
                    ? `Cobrar y confirmar ${cart.length > 0 && orderQuote ? formatMxnCents(totalCents) : ''}`
                    : `Confirmar pedido ${cart.length > 0 && orderQuote ? formatMxnCents(totalCents) : ''}`}
              </button>
              {!editingOrder && <p className="pos-cashier-next-action">{orderType === 'dine-in' ? 'Cobro inmediato. La confirmación crea el pedido y sus tareas de cocina.' : 'Pasa a cocina y queda pendiente de pago.'}</p>}
            </div>
          )}
        </aside>
      </div>
      <Modal isOpen={Boolean(confirmation)} onClose={() => setConfirmation(null)} title="Pedido confirmado">
        {confirmation && <section className="pos-cashier-payment-result" role="status">
          <strong>Pedido #{confirmation.folio} · {confirmation.paid ? 'Pagado' : 'Pago pendiente'}</strong>
          <p>El pedido y sus tareas están en cocina (KDS). Aceptado no significa preparado ni entregado.</p>
          {confirmation.change !== undefined && <p>Cambio: <strong>{formatMxnCents(confirmation.change)}</strong></p>}
          {confirmation.warning && <p role="alert">{confirmation.warning}</p>}
          {confirmation.paid && <p>Las impresiones están en cola; no se ha confirmado impresión física.</p>}
          {autoPrintStatus && <p style={{ color: '#059669', fontWeight: 600 }}>{autoPrintStatus}</p>}
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
            <Button onClick={() => setConfirmation(null)}>Nueva captura</Button>
            {confirmedPrintOrder && (
              <Button variant="secondary" onClick={() => setConfirmedReceiptOpen(true)} title="Ver o reimprimir Ticket de Venta y Comanda de Cocina">
                <Printer size={16} /> Imprimir Ticket / Comanda
              </Button>
            )}
            <Button variant="secondary" onClick={() => {
              if (confirmation) navigate(`/history?order_id=${encodeURIComponent(confirmation.id)}&branch_id=${encodeURIComponent(branchId)}`);
            }}>Ver pedidos</Button>
          </div>
        </section>}
      </Modal>
      {confirmedReceiptOpen && confirmedPrintOrder && (
        <ThermalReceiptModal
          isOpen={confirmedReceiptOpen}
          onClose={() => setConfirmedReceiptOpen(false)}
          ticketData={buildTicketPrintData(confirmedPrintOrder, {
            session,
            cashTender: confirmedCashTender,
          })}
          kitchenData={buildKitchenPrintData(confirmedPrintOrder, { session })}
        />
      )}
      <Modal isOpen={Boolean(lineEditor)} onClose={() => setLineEditor(null)} title="Editar producto">
        {lineEditor && <div className="pos-cashier-line-editor">
          <label>Cantidad<input aria-label="Cantidad del producto" inputMode="numeric" value={lineEditor.quantity} onChange={(event) => setLineEditor({ ...lineEditor, quantity: event.target.value })} /></label>
          <label>Nota para cocina<textarea aria-label="Nota para cocina" maxLength={500} value={lineEditor.notes} onChange={(event) => setLineEditor({ ...lineEditor, notes: event.target.value })} /></label>
          {lineEditor.notes.length > 500 && <p role="status">Nota histórica conservada. Las notas nuevas admiten hasta 500 caracteres.</p>}
          {parseCartQuantity(lineEditor.quantity) === null && <p role="alert">Captura una cantidad entera mayor que cero.</p>}
          <Button disabled={parseCartQuantity(lineEditor.quantity) === null} onClick={() => {
            const quantity = parseCartQuantity(lineEditor.quantity);
            if (quantity === null) return;
            setCart((current) => current.map((item) => item.lineId === lineEditor.lineId ? { ...item, quantity, notes: lineEditor.notes } : item));
            setLineEditor(null);
          }}>Aplicar cambios</Button>
        </div>}
      </Modal>
      <Modal isOpen={heldOpen} onClose={() => { setHeldOpen(false); setConfirmDiscardDraftId(null); }} title="Capturas en espera">
        <p>Guardadas sólo en este navegador y contexto de caja. Todavía no se han enviado a cocina.</p>
        <div className="pos-cashier-held-list">{drafts.held.map((draft) => {
          const ownerLabel = draft.ownerName || draft.customer?.name || 'Cliente General';
          const confirming = confirmDiscardDraftId === draft.id;
          return <div key={draft.id} className="pos-cashier-held-card">
            <div className="pos-cashier-held-info">
              <strong>{ownerLabel}</strong>
              <span>{draft.orderType === 'delivery' ? 'Domicilio' : 'Recoger en caja'} · {draft.cart.length} línea(s)</span>
              <small>{new Date(draft.createdAt).toLocaleString('es-MX')}</small>
            </div>
            <div className="pos-cashier-held-actions">
              <button type="button" className="pos-cashier-held-restore"
                onClick={() => { try { drafts.restore(draft.id); setHeldOpen(false); setConfirmDiscardDraftId(null); setDraftActionError(''); }
                  catch (reason) { setDraftActionError(reason instanceof Error ? reason.message : 'No se pudo recuperar.'); } }}>Restablecer</button>
              {confirming ? <>
                <button type="button" className="pos-cashier-held-delete-confirm"
                  onClick={() => { try { drafts.discardHeld(draft.id); setConfirmDiscardDraftId(null); setDraftActionError(''); if (drafts.held.length <= 1) setHeldOpen(false); }
                    catch (reason) { setDraftActionError(reason instanceof Error ? reason.message : 'No se pudo eliminar.'); } }}>Confirmar eliminar</button>
                <button type="button" onClick={() => setConfirmDiscardDraftId(null)}>Cancelar</button>
              </> : <button type="button" className="pos-cashier-held-delete"
                onClick={() => { setConfirmDiscardDraftId(draft.id); setDraftActionError(''); }}>Eliminar</button>}
            </div>
          </div>;
        })}</div>
        <p>Al restablecer, tu captura actual pasa a espera y Python vuelve a validar productos y precios.</p>
        {draftActionError && <p role="alert">{draftActionError}</p>}
      </Modal>
      <Modal isOpen={assistedCaptureOpen} onClose={closeAssistedCapture} title="Pedido asistido" size="lg">
        <div className="pos-assisted-dialog">
          <div className="pos-assisted-intro">
            <span><Sparkles size={22} aria-hidden="true" /></span>
            <div>
              <strong>Cuéntame el pedido como te lo dijeron</strong>
              <p>Te preguntaré cualquier dato obligatorio que falte antes de agregarlo.</p>
            </div>
          </div>

          <label className="pos-assisted-composer" htmlFor="assisted-order-text">
            <span>Solicitud del cliente</span>
            <textarea
              id="assisted-order-text"
              value={assistedText}
              onChange={(event) => {
                stopAssistedDictation();
                assistedTextRef.current = event.target.value;
                setAssistedText(event.target.value);
                setAssistedDraft(null);
                setAssistedError('');
              }}
              rows={4}
              maxLength={1000}
              autoFocus
              placeholder="Ej. Pedido para Miguel González con teléfono 6672013019: un baguette BBQ sin cebolla para recoger."
            />
            <small>{assistedText.length}/1000</small>
          </label>

          <div className="pos-assisted-compose-actions">
            {typeof window !== 'undefined' && ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window) ? (
              <button type="button" className={assistedDictating ? 'is-recording' : ''} aria-pressed={assistedDictating} onClick={toggleAssistedDictation} title="El navegador solicitará permiso para usar el micrófono">
                <Mic size={18} aria-hidden="true" />{assistedDictating ? 'Detener' : 'Dictar'}
              </button>
            ) : <small>Este navegador no ofrece dictado · puedes escribir normalmente.</small>}
            <button type="button" className="primary" onClick={() => void previewAssistedCapture()} disabled={!assistedText.trim() || assistedLoading}>
              {assistedLoading ? <span className="pos-assisted-loader" aria-hidden="true" /> : <Send size={18} aria-hidden="true" />}
              {assistedLoading ? 'Interpretando…' : 'Interpretar pedido'}
            </button>
          </div>

          {assistedError && <div className="pos-assisted-error" role="alert"><strong>No pude interpretar el pedido</strong><span>{assistedError}</span></div>}

          {assistedDraft && (
            <section className="pos-assisted-conversation" aria-live="polite">
              <div className="pos-assisted-bubble user"><span>Tú</span><p>{assistedText}</p></div>
              <div className="pos-assisted-bubble assistant">
                <span>Asistente</span>
                <strong>{assistedDraft.lines.map((line) => `${line.quantity} × ${line.product_name}`).join(' · ')}</strong>
                <p>
                  {[assistedDraft.customer_name || 'Cliente por confirmar', assistedDraft.phone || 'Sin teléfono', assistedDraft.order_type === 'takeout' ? 'Para llevar' : assistedDraft.order_type === 'delivery' ? 'A domicilio' : 'Modalidad sin cambio'].join(' · ')}
                </p>
              </div>

              {assistedDraft.questions.map((question) => {
                const selected = selectedForQuestion(assistedDraft, question);
                return (
                  <fieldset className="pos-assisted-question" key={`${question.line_index}-${question.group_id}`}>
                    <legend>{question.prompt}</legend>
                    <small>Selecciona {question.minimum_selections === question.maximum_selections ? question.minimum_selections : `${question.minimum_selections} a ${question.maximum_selections}`}</small>
                    <div>
                      {question.options.map((option) => {
                        const selectionIndex = selected.findIndex((item) => item.option_id === option.id);
                        const active = selectionIndex >= 0;
                        const included = active && selectionIndex < (question.included_selections || 0);
                        return (
                          <button
                            type="button"
                            key={option.id}
                            className={active ? 'active' : ''}
                            aria-pressed={active}
                            onClick={() => setAssistedDraft((current) => current ? toggleAssistedOption(current, question, option) : current)}
                          >
                            {active && <Check size={15} aria-hidden="true" />}{option.name}
                            {included
                              ? <small>Incluido</small>
                              : option.price_delta_cents > 0 && <small>+{formatMxnCents(option.price_delta_cents)}</small>}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>
                );
              })}

              <div className={isAssistedDraftComplete(assistedDraft) ? 'pos-assisted-status ready' : 'pos-assisted-status pending'}>
                {isAssistedDraftComplete(assistedDraft) ? <Check size={18} aria-hidden="true" /> : <Sparkles size={18} aria-hidden="true" />}
                <span>{isAssistedDraftComplete(assistedDraft) ? 'Pedido completo y listo para agregar' : 'Faltan respuestas obligatorias'}</span>
              </div>
            </section>
          )}

          <div className="pos-assisted-footer">
            <button type="button" className="secondary" onClick={closeAssistedCapture}>Cancelar</button>
            <button type="button" className="primary" onClick={applyAssistedCapture} disabled={!isAssistedDraftComplete(assistedDraft) || assistedLoading}>Agregar al pedido</button>
          </div>
        </div>
      </Modal>
      <Modal
        isOpen={isCourtesyModalOpen}
        onClose={() => {setSupervisorPin('');setSupervisorIdentity('');setIsCourtesyModalOpen(false);}}
        title="Autorización de Cortesía o Descuento"
      >
        <div style={{ display: 'grid', gap: 14 }}>
          <p style={{ margin: 0, color: '#64748b', fontSize: '0.85rem' }}>
            El backend calculará el ajuste y emitirá una autorización de un solo uso vinculada a este carrito.
          </p>
          {pinError && <div role="alert" style={{ color: '#b91c1c', fontSize: '0.85rem' }}>{pinError}</div>}
          <div>
            <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, marginBottom: 6 }}>
              Tipo de aplicación
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
              {([
                ['percent', 'Porcentaje (%)'],
                ['fixed', 'Monto fijo ($)'],
                ['courtesy', 'Cortesía 100%'],
              ] as const).map(([kind, label]) => (
                <button
                  key={kind}
                  type="button"
                  style={{
                    padding: '8px',
                    borderRadius: 8,
                    border: `1px solid ${tempCourtesyType === kind ? '#10b981' : '#cbd5e1'}`,
                    background: tempCourtesyType === kind ? '#ecfdf5' : '#fff',
                    fontWeight: tempCourtesyType === kind ? 700 : 500,
                    cursor: 'pointer',
                  }}
                  onClick={() => {
                    setTempCourtesyType(kind);
                    if (kind === 'courtesy') setTempReason('Cortesía 100% autorizada');
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          {tempCourtesyType !== 'courtesy' && (
            <label>
              {tempCourtesyType === 'percent' ? 'Porcentaje de ajuste (%)' : 'Monto de ajuste ($ MXN)'}
              <input
                type="number"
                min="0"
                max={tempCourtesyType === 'percent' ? '100' : undefined}
                step="any"
                value={tempCourtesyValue}
                onChange={(event) => setTempCourtesyValue(event.target.value)}
                style={{ width: '100%', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8 }}
              />
            </label>
          )}
          <label>
            Motivo / razón *
            <select
              value={tempReason}
              onChange={(event) => setTempReason(event.target.value)}
              style={{ width: '100%', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8 }}
            >
              <option value="Cortesía de la casa">Cortesía de la casa</option>
              <option value="Cortesía por demora / error">Cortesía por demora / inconformidad</option>
              <option value="Descuento de empleado">Descuento de empleado (personal)</option>
              <option value="Promoción comercial">Promoción comercial / convenio</option>
              <option value="Autorización de Gerencia">Autorización de Gerencia</option>
              <option value="Cortesía 100% autorizada">Cortesía 100% autorizada</option>
            </select>
          </label>
          <label>
            Correo o código de empleado de quien autoriza
            <input value={supervisorIdentity} maxLength={180} autoComplete="username"
              onChange={(event) => setSupervisorIdentity(event.target.value)}
              style={{ width: '100%', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8 }} />
          </label>
          <label>
            Contraseña personal *
            <input
              type="password"
              maxLength={64}
              placeholder="••••"
              value={supervisorPin}
              onChange={(event) => setSupervisorPin(event.target.value)}
              style={{ width: '100%', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8 }}
            />
          </label>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, marginTop: 8 }}>
            {effectiveCourtesyCents > 0 ? (
              <Button variant="secondary" onClick={handleClearCourtesy} style={{ color: '#dc2626' }}>
                Quitar cortesía
              </Button>
            ) : <span />}
            <div style={{ display: 'flex', gap: 8 }}>
              <Button variant="secondary" onClick={() => {setSupervisorPin('');setSupervisorIdentity('');setIsCourtesyModalOpen(false);}}>Cancelar</Button>
              <Button variant="primary" onClick={() => void handleApplyCourtesy()}>Autorizar y aplicar</Button>
            </div>
          </div>
        </div>
      </Modal>
      <Modal isOpen={extraModalOpen} onClose={closeExtraModal} title="Ingredientes adicionales">
        <div style={{ display: 'grid', gap: 14, maxHeight: '65vh', overflowY: 'auto' }}>
          <p style={{ margin: 0, color: '#64748b' }}>Los adicionales son corporativos y se aplican a una línea específica del pedido. El backend recalcula precio, cantidad e inventario al confirmar.</p>
          {cart.length > 1 ? <label>Línea destino<select value={extraTargetLineId} onChange={(event) => selectExtraTarget(event.target.value)} style={{ width: '100%', padding: 10, border: '1px solid #cbd5e1', borderRadius: 8 }}><option value="">Selecciona una línea</option>{cart.map((item) => <option key={item.lineId} value={item.lineId}>{item.name} · {item.quantity} pieza(s)</option>)}</select></label> : <p style={{ margin: 0 }}><strong>Línea destino:</strong> {cart[0]?.name}</p>}
          {extraError && <div role="alert" style={{ color: '#b91c1c' }}>{extraError}</div>}
          {extrasLoading ? <p>Cargando ingredientes adicionales…</p> : availableExtras.length === 0 ? <p style={{ color: '#64748b' }}>No hay ingredientes adicionales corporativos disponibles.</p> : <div style={{ display: 'grid', gap: 8 }}>{availableExtras.map((extra) => { const extraId = extra.extra_id || extra.id || ''; const portions = extraSelections[extraId] || 0; return <div key={extraId} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center', padding: 10, border: `1px solid ${portions > 0 ? '#10b981' : '#e2e8f0'}`, borderRadius: 8 }}><div><strong>{extra.name}</strong><div style={{ color: '#64748b', fontSize: 13 }}>{extra.portion_quantity} {extra.unit_code || 'unidad'} · {formatMxnCents(extra.sale_price_cents)} · {extra.station}</div></div><div style={{ display: 'flex', alignItems: 'center', gap: 8 }}><button type="button" aria-label={`Quitar ${extra.name}`} onClick={() => updateExtraSelection(extra, portions - 1)} disabled={portions === 0} style={{ width: 32, height: 32 }}>−</button><span aria-label={`Porciones de ${extra.name}`}>{portions}</span><button type="button" aria-label={`Agregar ${extra.name}`} onClick={() => updateExtraSelection(extra, portions + 1)} style={{ width: 32, height: 32 }}>+</button></div></div>; })}</div>}
          <button type="button" onClick={applyIngredientExtras} disabled={extrasLoading || availableExtras.length === 0} style={{ padding: 14, border: 0, borderRadius: 8, background: '#10b981', color: '#fff', fontWeight: 700 }}>Aplicar a la línea</button>
        </div>
      </Modal>
      {/* Payment Modal */}
      {exceptionCommand && editingOrder && protectedPolicy && <OrderExceptionDialog
        authority={JSON.stringify([session?.user.id,branchId])} orderId={editingOrder.id} folio={editingOrder.folio}
        version={editingOrder.version} policyVersion={protectedPolicy.policy_version!} action="amend" command={exceptionCommand}
        onClose={()=>setExceptionCommand(null)} onApplied={()=>{window.location.href='/pos/history';}}>
        <ul>{cart.map(line=><li key={line.lineId}>{line.quantity} × {line.name}{line.notes ? ` · ${line.notes}`:''}</li>)}</ul>
      </OrderExceptionDialog>}
      <Modal isOpen={isPaymentOpen} onClose={() => setPaymentOpen(false)} title={editingOrder ? 'Revisar cambios del pedido' : orderType === 'dine-in' ? 'Cobrar y confirmar pedido' : 'Revisar y confirmar pedido'}>
        {/* Cliente seleccionado o búsqueda */}
        {!editingOrder && (selectedCustomer ? (
          <div style={{ marginBottom: 16, padding: 12, borderRadius: 8, border: '1px solid #e2e8f0', background: '#f8fafc' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <strong>{selectedCustomer.name}</strong>
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <button
                  type="button"
                  onClick={() => setInlineEditCustomerOpen(true)}
                  style={{ border: '1px solid #cbd5e1', borderRadius: 6, background: '#fff', padding: '3px 8px', fontSize: '0.78rem', cursor: 'pointer' }}
                >
                  Editar datos
                </button>
                <button
                  type="button"
                  onClick={() => setRecentOrdersOpen(true)}
                  style={{ border: '1px solid #cbd5e1', borderRadius: 6, background: '#fff', padding: '3px 8px', fontSize: '0.78rem', cursor: 'pointer' }}
                >
                  Repetir pedido
                </button>
                <button
                  onClick={clearCustomer}
                  aria-label="Quitar cliente seleccionado"
                  style={{ border: 'none', background: 'transparent', cursor: 'pointer', color: '#64748b' }}
                >
                  <X size={16} />
                </button>
              </div>
            </div>
            {selectedCustomer.phones && selectedCustomer.phones.length > 0 && (
              <div style={{ fontSize: '0.8rem', color: '#64748b' }}>
                {selectedCustomer.phones[0].captured_number || selectedCustomer.phones[0].normalized_number}
              </div>
            )}
            {selectedCustomer.birthday_status?.eligible && (
              <div style={{ marginTop: 8, padding: '6px 8px', borderRadius: 6, background: '#fffbeb', border: '1px solid #fcd34d', fontSize: '0.8rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <span>🎂 {selectedCustomer.birthday_status.policy.benefit_description}</span>
                <button
                  type="button"
                  disabled={Boolean(localOrderConfig)}
                  onClick={() => {
                    if (!applyBirthdayCourtesy && adjustmentAuthorizationId) {
                      setAdjustmentAuthorizationId(null);
                      setCourtesyReason('');
                    }
                    setApplyBirthdayCourtesy((prev) => !prev);
                  }}
                  style={{ border: '1px solid #d97706', borderRadius: 6, background: applyBirthdayCourtesy ? '#16a34a' : '#fff', color: applyBirthdayCourtesy ? '#fff' : '#b45309', padding: '3px 8px', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' }}
                >
                  {applyBirthdayCourtesy ? 'Aplicada ✓' : 'Aplicar cortesía'}
                </button>
              </div>
            )}
            {selectedCustomer.legacy_address_reference && (
              <div style={{ marginTop: 8, padding: 8, borderRadius: 6, border: '1px dashed #cbd5e1', fontSize: '0.8rem', color: '#64748b' }}>
                <strong>Domicilio heredado por confirmar:</strong> {selectedCustomer.legacy_address_reference}
                <div style={{ marginTop: 4 }}>
                  No se usará para entregar hasta que captures y guardes un domicilio estructurado.
                </div>
              </div>
            )}
          </div>
        ) : orderType === 'dine-in' ? null : (
          <div style={{ marginBottom: 16 }}>
            <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, marginBottom: 8 }}>
              Teléfono del cliente
            </label>
            <input
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              value={customerPhone}
              onChange={(e) => {
                setCustomerPhone(e.target.value);
                setNewCustomerName('');
                setNewCustomerEmail('');
                setCreateCustomerError('');
              }}
              placeholder="10 dígitos, por ejemplo 6691234567"
              style={{ width: '100%', padding: '12px 16px', borderRadius: 12, border: '1px solid var(--glass-border)' }}
            />
            {!validMexicanPhone(customerPhone) && customerPhone.trim() && (
              <div style={{ color: '#64748b', fontSize: '0.8rem', marginTop: 8 }}>
                Completa un teléfono mexicano de 10 dígitos.
              </div>
            )}
            {customerLookupStatus === 'searching' && (
              <div style={{ color: '#64748b', fontSize: '0.85rem', marginTop: 8 }}>
                Buscando el teléfono…
              </div>
            )}
            {customerSearchError && <div style={{ color: '#dc2626', fontSize: '0.85rem', marginTop: 8 }}>{customerSearchError}</div>}
            {customerLookupStatus === 'found' && searchResults.length > 0 && (
              <section
                aria-label="Clientes encontrados por teléfono"
                style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}
              >
                {searchResults.map((c) => {
                  const phone = c.phones?.[0]?.captured_number || c.phones?.[0]?.normalized_number || '';
                  const addrCount = (c.addresses || []).filter((a) => a.status === 'active').length;
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => selectCustomer(c)}
                      style={{ textAlign: 'left', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, background: '#fff', cursor: 'pointer' }}
                    >
                      <div style={{ fontWeight: 600 }}>{c.name}</div>
                      <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                        {phone && <span>{phone} · </span>}
                        {addrCount} domicilio(s)
                      </div>
                    </button>
                  );
                })}
              </section>
            )}
            {customerLookupStatus === 'not-found' && (
              <div style={{ marginTop: 12, padding: 12, borderRadius: 8, border: '1px solid #d1fae5', background: '#f0fdf4' }}>
                <strong style={{ fontSize: '0.9rem', color: '#166534' }}>
                  Teléfono no registrado
                </strong>
                <p style={{ margin: '4px 0 10px', color: '#64748b', fontSize: '0.8rem' }}>
                  Captura los datos para dar de alta al cliente sin perder esta venta.
                </p>
                <div style={{ display: 'grid', gap: 8 }}>
                  <input
                    type="text"
                    value={newCustomerName}
                    onChange={(e) => setNewCustomerName(e.target.value)}
                    placeholder="Nombre completo *"
                    autoComplete="name"
                    style={{ width: '100%', padding: '10px 12px', borderRadius: 8, border: '1px solid #d1d5db', boxSizing: 'border-box' }}
                  />
                  <input
                    type="email"
                    value={newCustomerEmail}
                    onChange={(e) => setNewCustomerEmail(e.target.value)}
                    placeholder="Correo (opcional)"
                    autoComplete="email"
                    style={{ width: '100%', padding: '10px 12px', borderRadius: 8, border: '1px solid #d1d5db', boxSizing: 'border-box' }}
                  />
                  {createCustomerError && (
                    <div style={{ color: '#dc2626', fontSize: '0.8rem' }}>{createCustomerError}</div>
                  )}
                  <button
                    type="button"
                    onClick={() => void registerCustomer()}
                    disabled={creatingCustomer || !newCustomerName.trim()}
                    style={{ padding: '10px 12px', border: 0, borderRadius: 8, background: '#10b981', color: '#fff', fontWeight: 700, cursor: creatingCustomer || !newCustomerName.trim() ? 'not-allowed' : 'pointer', opacity: creatingCustomer || !newCustomerName.trim() ? 0.6 : 1 }}
                  >
                    {creatingCustomer ? 'Registrando…' : 'Registrar y seleccionar cliente'}
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}

        {/* Domicilios para delivery */}
        {orderType === 'delivery' && selectedCustomer && !editingOrder && (
          <div style={{ marginBottom: 16 }}>
            <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, marginBottom: 8 }}>Domicilio de entrega</label>
            {deliveryAddressOverride ? (
              <div style={{ padding: '10px 12px', borderRadius: 8, border: '1px solid #3b82f6', background: '#eff6ff', display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <div>
                  <strong>Solo este pedido · {deliveryAddressOverride.alias || 'Entrega'}</strong>
                  <div style={{ fontSize: '0.82rem', color: '#334155' }}>
                    {deliveryAddressOverride.street} {deliveryAddressOverride.exterior_number}, {deliveryAddressOverride.neighborhood}
                  </div>
                </div>
                <button type="button" onClick={() => setDeliveryAddressOverride(null)} style={{ border: '1px solid #93c5fd', borderRadius: 6, background: '#fff', padding: '4px 8px', cursor: 'pointer' }}>
                  Quitar
                </button>
              </div>
            ) : activeAddresses.length === 0 ? (
              <p style={{ color: '#64748b', fontSize: '0.85rem' }}>Este cliente todavía no tiene domicilios confirmados.</p>
            ) : (
              <div style={{ display: 'grid', gap: 8 }}>
                {activeAddresses.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => {
                      setDeliveryAddressOverride(null);
                      setSelectedAddressId(a.id);
                    }}
                    style={{
                      padding: '10px 12px',
                      borderRadius: 8,
                      border: `1px solid ${selectedAddressId === a.id ? '#10b981' : '#d1d5db'}`,
                      background: selectedAddressId === a.id ? '#ecfdf5' : '#fff',
                      textAlign: 'left',
                      cursor: 'pointer',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <strong>{a.alias}</strong>
                      {a.is_default && <span style={{ color: '#047857', fontSize: '0.75rem' }}>Predeterminado</span>}
                    </div>
                    <div style={{ color: '#475569', fontSize: '0.82rem', marginTop: 2 }}>
                      {a.street} {a.exterior_number}
                      {a.interior_number ? ` Int. ${a.interior_number}` : ''}, {a.neighborhood}
                    </div>
                  </button>
                ))}
              </div>
            )}
            {!showAddressForm && (
              <button onClick={() => setShowAddressForm(true)} style={{ marginTop: 8, padding: '6px 12px', border: '1px solid #10b981', borderRadius: 6, background: '#fff', color: '#10b981', cursor: 'pointer', fontSize: '0.85rem' }}>
                + Agregar domicilio
              </button>
            )}
            {showAddressForm && (
              <CustomerAddressForm
                customerId={selectedCustomer.id}
                branchId={branchId}
                legacyAddressReference={selectedCustomer.legacy_address_reference || ''}
                onSaved={(addr) => {
                  setDeliveryAddressOverride(null);
                  setSelectedCustomer((prev) => prev ? { ...prev, addresses: [...(prev.addresses || []), addr] } : prev);
                  setSelectedAddressId(addr.id);
                  setShowAddressForm(false);
                }}
                onCancel={() => setShowAddressForm(false)}
              />
            )}
          </div>
        )}

        {orderType === 'delivery' && !editingOrder && (
          <section style={{ marginBottom: 16, padding: 12, border: '1px solid #d1fae5', borderRadius: 10, background: '#f7fefb' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <div>
                <strong style={{ display: 'block', fontSize: '.9rem' }}>Repartidor</strong>
                <span style={{ color: '#64748b', fontSize: '.78rem' }}>Opcional · sólo aparecen activos de esta sucursal</span>
              </div>
              <button
                type="button"
                onClick={() => void openDriverPicker()}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 11px', border: '1px solid #10b981', borderRadius: 8, background: '#fff', color: '#047857', fontWeight: 700, cursor: 'pointer' }}
              >
                <Bike size={17} />
                {selectedDriverId ? 'Cambiar repartidor' : 'Asignar repartidor'}
              </button>
            </div>
            {selectedDriverId && (
              <div style={{ marginTop: 10, padding: 10, borderRadius: 8, background: '#ecfdf5', color: '#065f46' }}>
                <strong>{selectedDriver?.name || 'Repartidor asignado'}</strong>
                {selectedDriver && (
                  <div style={{ marginTop: 2, fontSize: '.78rem' }}>
                    {selectedDriver.motorcycle_plate}
                    {' · '}
                    {selectedDriver.phone}
                  </div>
                )}
              </div>
            )}
            {driverPickerOpen && (
              <div style={{ marginTop: 10, display: 'grid', gap: 7 }}>
                {driversLoading ? (
                  <span style={{ color: '#64748b', fontSize: '.82rem' }}>Cargando repartidores…</span>
                ) : driversError ? (
                  <div role="alert" style={{ color: '#b91c1c', fontSize: '.82rem' }}>
                    {driversError}{' '}
                    <button type="button" onClick={() => void openDriverPicker()}>Reintentar</button>
                  </div>
                ) : availableDrivers.length === 0 ? (
                  <span style={{ color: '#64748b', fontSize: '.82rem' }}>No hay repartidores activos en esta sucursal.</span>
                ) : (
                  availableDrivers.map((driver) => (
                    <button
                      key={driver.id}
                      type="button"
                      aria-pressed={selectedDriverId === driver.id}
                      onClick={() => {
                        setSelectedDriverId(driver.id);
                        setDriverPickerOpen(false);
                      }}
                      style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: 10, border: `1px solid ${selectedDriverId === driver.id ? '#10b981' : '#d1d5db'}`, borderRadius: 8, background: selectedDriverId === driver.id ? '#ecfdf5' : '#fff', textAlign: 'left', cursor: 'pointer' }}
                    >
                      <strong>{driver.name}</strong>
                      <span style={{ color: '#64748b', fontSize: '.78rem' }}>{driver.motorcycle_plate} · {driver.phone}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </section>
        )}

        {/* Validación delivery / takeout */}
        {!editingOrder && !canCheckout && (
          <div style={{ marginBottom: 12, color: '#b91c1c', fontSize: '0.85rem' }}>
            {orderType === 'delivery' && !selectedCustomer ? 'Falta seleccionar cliente. ' : ''}
            {orderType === 'delivery' && !(selectedAddressId || deliveryAddressOverride) ? 'Falta domicilio de entrega. ' : ''}
            {orderType === 'delivery' && paymentMethod === 'cash' && deliveryCashTender.trim() && deliveryChangePreview.error ? deliveryChangePreview.error : ''}
            {orderType === 'takeout' && !isValidPickupTime(estimatedPickupTime) ? 'Hora aproximada de recolección inválida. ' : ''}
            {orderType === 'takeout' && !selectedCustomer && !ownerName.trim() ? 'Captura cliente o nombre para recoger.' : ''}
          </div>
        )}

        <div style={{ marginBottom: 16 }}>
          <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: 8 }}>Nombre del cliente</label>
          <input
            type="text"
            value={ownerName}
            disabled={Boolean(editingOrder)}
            onChange={(e) => setOwnerName(e.target.value)}
            placeholder="Ej. Juan Pérez"
            style={{ width: '100%', padding: '12px 16px', borderRadius: '12px', border: '1px solid var(--glass-border)', fontSize: '1rem', outline: 'none' }}
          />
        </div>
        {showsCheckoutPaymentMethods({ orderType, isScheduled, editingOrder: Boolean(editingOrder) }) && <section className="pos-payment-methods" aria-labelledby="payment-method-title">
          <div className="pos-payment-heading">
            <div><span>{orderType === 'dine-in' ? 'Confirmar cobro' : 'Pago contra entrega · no confirma cobro'}</span><strong id="payment-method-title">¿Cómo pagará el cliente?</strong></div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              {orderType === 'dine-in' && (
                <button
                  type="button"
                  disabled={checkoutState === 'submitting'}
                  onClick={() => {
                    if (!splitMode) {
                      setSplitDrafts(createDefaultSplitDrafts(paymentMethod || undefined));
                      setSplitMode(true);
                    } else {
                      setSplitMode(false);
                    }
                  }}
                  style={{
                    padding: '5px 10px',
                    borderRadius: 8,
                    border: '1px solid #cbd5e1',
                    background: splitMode ? '#eff6ff' : '#ffffff',
                    color: splitMode ? '#1d4ed8' : '#334155',
                    fontSize: '0.78rem',
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  {splitMode ? 'Volver a un solo método' : 'Dividir pago (varios métodos)'}
                </button>
              )}
              <strong>{orderQuote ? formatMxnCents(totalCents) : '—'}</strong>
            </div>
          </div>
          {immediateSplitActive ? (
            <SplitPaymentEditor
              totalCents={totalCents}
              drafts={splitDrafts}
              onChangeDrafts={setSplitDrafts}
              receivedCash={receivedCash}
              onChangeReceivedCash={setReceivedCash}
              remainingCents={splitRemainingCents}
              isBalanced={splitIsBalanced}
              cashTotalCents={cashPreview?.data?.payment_split?.cash_total_cents ?? 0}
              cashTender={cashPreview?.data?.cash_tender}
              previewError={cashPreview?.error}
              disabled={checkoutState === 'submitting'}
            />
          ) : (
            <div className="pos-payment-grid">
              {PAYMENT_METHODS.map((method) => {
                const Icon = method.icon;
                const selected = paymentMethod === method.value;
                return (
                  <button key={method.value} type="button" className={selected ? 'active' : ''} aria-pressed={selected} onClick={() => setPaymentMethod((current) => nextCheckoutPaymentMethod(current, method.value, orderType))}>
                    <span><Icon size={21} /></span>
                    <div><strong>{method.label}</strong><small>{method.description}</small></div>
                    {selected && <Check size={17} />}
                  </button>
                );
              })}
            </div>
          )}
        </section>}
        {!editingOrder && !isScheduled && orderType === 'dine-in' && !immediateSplitActive && paymentMethod === 'cash' && <CashTenderFields
          received={receivedCash} onChange={setReceivedCash} tender={cashPreview?.data?.cash_tender}
          error={cashPreview?.error} disabled={checkoutState === 'submitting'} />}
        {!editingOrder && !isScheduled && orderType === 'delivery' && paymentMethod === 'cash' && (
          <div className="pos-cash-tender">
            <label>
              ¿Con cuánto efectivo paga al repartidor? (opcional)
              <input
                type="text"
                inputMode="decimal"
                placeholder={`Ej. 500.00 (Total ${formatMxnCents(totalCents)})`}
                value={deliveryCashTender}
                onChange={(e) => setDeliveryCashTender(e.target.value)}
                disabled={checkoutState === 'submitting'}
              />
            </label>
            {deliveryCashTender.trim() && (
              deliveryChangePreview.error ? (
                <p role="alert">{deliveryChangePreview.error}</p>
              ) : deliveryChangePreview.changeCents !== null ? (
                <div>
                  <span>Cambio a mandar con repartidor</span>
                  <strong>{formatMxnCents(deliveryChangePreview.changeCents)}</strong>
                </div>
              ) : null
            )}
          </div>
        )}
        <button
          onClick={() => void processTransaction()}
          disabled={checkoutState === 'submitting' || (!editingOrder && !drafts.ready) || !canCheckout || quoteState !== 'ready' || (requiresCheckoutPaymentMethod({ orderType, isScheduled, editingOrder: Boolean(editingOrder), immediateSplitActive }) && !paymentMethod) || (!isScheduled && !editingOrder && orderType === 'dine-in' && ((immediateSplitActive && !splitReady) || (!immediateSplitActive && paymentMethod === 'cash' && !cashReady)))}
          className="pos-payment-confirm"
        >
          {checkoutConfirmButtonLabel({
            checkoutState,
            editingOrder: Boolean(editingOrder),
            isScheduled,
            immediateSplitActive,
            splitReady,
            paymentMethod,
            orderType,
            formattedTotal: formatMxnCents(totalCents),
          })}
        </button>
      </Modal>
      <CustomerInlineEditModal
        isOpen={inlineEditCustomerOpen}
        customer={selectedCustomer}
        branchId={branchId}
        onClose={() => setInlineEditCustomerOpen(false)}
        onUpdated={handleCustomerInlineUpdated}
      />
      <CustomerRecentOrdersModal
        isOpen={recentOrdersOpen}
        customerId={selectedCustomer?.id || ''}
        customerName={selectedCustomer?.name || ''}
        branchId={branchId}
        onClose={() => setRecentOrdersOpen(false)}
        onRepeatOrder={repeatRecentOrder}
      />
    </div>
  );
};

// ---------------------------------------------------------------------------
// CustomerAddressForm — crear domicilio ágil desde el checkout
// ---------------------------------------------------------------------------

interface CustomerAddressFormProps {
  customerId: string;
  branchId: string;
  legacyAddressReference: string;
  onSaved: (addr: PosCustomerAddress) => void;
  onCancel: () => void;
}

function CustomerAddressForm({
  customerId,
  branchId,
  legacyAddressReference,
  onSaved,
  onCancel,
}: CustomerAddressFormProps) {
  const [form, setForm] = useState({
    alias: 'Casa',
    street: '',
    exterior_number: '',
    interior_number: '',
    neighborhood: '',
    postal_code: '',
    city: '',
    municipality: '',
    state: '',
    cross_streets: '',
    references: '',
    delivery_instructions: '',
    is_default: false,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const set = (key: keyof typeof form, value: string | boolean) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const submit = async () => {
    const required = ['alias', 'street', 'exterior_number', 'neighborhood'];
    if (required.some((f) => !String(form[f as keyof typeof form]).trim())) {
      setError('Completa etiqueta, calle, número exterior y colonia.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const result = await fetchApi<PosCustomerAddress>(
        `/customers/${encodeURIComponent(customerId)}/addresses`,
        {
          method: 'POST',
          body: JSON.stringify({
            branch_id: branchId,
            alias: form.alias.trim(),
            street: form.street.trim(),
            exterior_number: form.exterior_number.trim(),
            ...(form.interior_number.trim() ? { interior_number: form.interior_number.trim() } : {}),
            neighborhood: form.neighborhood.trim(),
            ...(form.postal_code.trim() ? { postal_code: form.postal_code.trim() } : {}),
            ...(form.city.trim() ? { city: form.city.trim() } : {}),
            ...(form.municipality.trim() ? { municipality: form.municipality.trim() } : {}),
            ...(form.state.trim() ? { state: form.state.trim() } : {}),
            ...(form.cross_streets.trim() ? { cross_streets: form.cross_streets.trim() } : {}),
            ...(form.references.trim() ? { references: form.references.trim() } : {}),
            ...(form.delivery_instructions.trim() ? { delivery_instructions: form.delivery_instructions.trim() } : {}),
            is_default: form.is_default,
          }),
        },
      );
      onSaved(result);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError('No se pudo guardar el domicilio.');
      }
    } finally {
      setSaving(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '8px 12px',
    borderRadius: 6,
    border: '1px solid #d1d5db',
    fontSize: '0.9rem',
    boxSizing: 'border-box',
  };

  return (
    <div style={{ marginTop: 8, padding: 12, border: '1px solid #e2e8f0', borderRadius: 8, display: 'grid', gap: 8 }}>
      <input placeholder="Etiqueta (Casa, Oficina, Otro)" value={form.alias} onChange={(e) => set('alias', e.target.value)} style={inputStyle} />
      <input placeholder="Calle *" value={form.street} onChange={(e) => set('street', e.target.value)} style={inputStyle} />
      <div style={{ display: 'flex', gap: 8 }}>
        <input placeholder="No. exterior *" value={form.exterior_number} onChange={(e) => set('exterior_number', e.target.value)} style={inputStyle} />
        <input placeholder="No. interior (opcional)" value={form.interior_number} onChange={(e) => set('interior_number', e.target.value)} style={inputStyle} />
      </div>
      <input placeholder="Colonia *" value={form.neighborhood} onChange={(e) => set('neighborhood', e.target.value)} style={inputStyle} />
      <input placeholder="Entre calles (opcional)" value={form.cross_streets} onChange={(e) => set('cross_streets', e.target.value)} style={inputStyle} />
      <input placeholder="Referencias (opcional)" value={form.references} onChange={(e) => set('references', e.target.value)} style={inputStyle} />
      {legacyAddressReference && form.references !== legacyAddressReference && (
        <button
          type="button"
          onClick={() => set('references', legacyAddressReference)}
          style={{ justifySelf: 'start', padding: '6px 10px', border: '1px solid #10b981', borderRadius: 6, background: '#fff', color: '#047857', cursor: 'pointer' }}
        >
          Copiar domicilio heredado a Referencias
        </button>
      )}
      <textarea
        placeholder="Instrucciones de entrega (opcional)"
        value={form.delivery_instructions}
        onChange={(e) => set('delivery_instructions', e.target.value)}
        style={{ ...inputStyle, minHeight: 64, resize: 'vertical' }}
      />
      <label style={{ fontSize: '0.85rem', display: 'flex', alignItems: 'center', gap: 4 }}>
        <input type="checkbox" checked={form.is_default} onChange={(e) => set('is_default', e.target.checked)} />
        Marcar como predeterminado
      </label>
      {error && <div style={{ color: '#dc2626', fontSize: '0.85rem' }}>{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button onClick={() => void submit()} disabled={saving} style={{ flex: 1, padding: '8px', borderRadius: 6, border: 'none', background: '#10b981', color: '#fff', cursor: 'pointer', fontWeight: 600 }}>
          {saving ? 'Guardando…' : 'Guardar domicilio'}
        </button>
        <button onClick={onCancel} style={{ padding: '8px 16px', borderRadius: 6, border: '1px solid #d1d5db', background: '#fff', cursor: 'pointer' }}>
          Cancelar
        </button>
      </div>
    </div>
  );
}

const PointOfSaleBranchBoundary = () => {
  const {session} = usePosSession();
  return <PointOfSale key={session?.active_branch?.id || 'no-branch'} />;
};

export default PointOfSaleBranchBoundary;

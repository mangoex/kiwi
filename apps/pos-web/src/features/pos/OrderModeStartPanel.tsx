import React from 'react';
import { Bike, Cake, Edit3, History, ShoppingBag, Store, UserPlus, X } from 'lucide-react';
import { AgileAddressForm, type AgileCustomerAddress } from './AgileAddressForm';
import type {
  OneOffDeliveryAddress,
  PosBirthdayStatus,
  PosOrderMode,
} from './posOrderFlow';

export interface PanelPosCustomer {
  id: string;
  name: string;
  email?: string | null;
  birthday_day?: number | null;
  birthday_month?: number | null;
  birthday_year?: number | null;
  marketing_opt_in?: boolean;
  privacy_notice_accepted_at?: string | null;
  has_mobile_identity?: boolean;
  birthday_status?: PosBirthdayStatus | null;
  addresses: AgileCustomerAddress[];
  legacy_address_reference?: string | null;
  phones?: { captured_number?: string; normalized_number?: string }[];
}

export interface OrderModeStartPanelProps {
  modeSelected: boolean;
  orderType: PosOrderMode;
  editingOrder: boolean;
  isScheduled: boolean;
  isLocalOffline: boolean;
  cartLength: number;
  branchId: string;
  ownerName: string;
  onChangeOwnerName: (value: string) => void;
  onSelectMode: (mode: PosOrderMode) => void;
  customerPhone: string;
  onChangeCustomerPhone: (value: string) => void;
  validPhoneDigits: string;
  customerLookupStatus: 'idle' | 'searching' | 'found' | 'not-found' | 'error';
  customerSearchError: string;
  searchResults: PanelPosCustomer[];
  selectedCustomer: PanelPosCustomer | null;
  onSelectCustomer: (customer: PanelPosCustomer) => void;
  onClearCustomer: () => void;
  selectedAddressId: string;
  onSelectAddressId: (id: string) => void;
  deliveryAddressOverride: OneOffDeliveryAddress | null;
  onSetDeliveryAddressOverride: (addr: OneOffDeliveryAddress | null) => void;
  showAddressForm: boolean;
  onSetShowAddressForm: (open: boolean) => void;
  onAddressSaved: (addr: AgileCustomerAddress) => void;
  newCustomerName: string;
  onChangeNewCustomerName: (value: string) => void;
  newCustomerEmail: string;
  onChangeNewCustomerEmail: (value: string) => void;
  newCustomerBirthdayDay: string;
  onChangeNewCustomerBirthdayDay: (value: string) => void;
  newCustomerBirthdayMonth: string;
  onChangeNewCustomerBirthdayMonth: (value: string) => void;
  newCustomerBirthdayYear: string;
  onChangeNewCustomerBirthdayYear: (value: string) => void;
  newCustomerMarketingOptIn: boolean;
  onChangeNewCustomerMarketingOptIn: (checked: boolean) => void;
  newCustomerPrivacyAccepted: boolean;
  onChangeNewCustomerPrivacyAccepted: (checked: boolean) => void;
  takeoutWantsLoyalty: boolean;
  onChangeTakeoutWantsLoyalty: (checked: boolean) => void;
  dineInWantsLoyalty: boolean;
  onChangeDineInWantsLoyalty: (checked: boolean) => void;
  creatingCustomer: boolean;
  createCustomerError: string;
  onRegisterCustomer: () => void;
  estimatedPickupTime: string;
  onChangeEstimatedPickupTime: (value: string) => void;
  applyBirthdayCourtesy: boolean;
  onToggleBirthdayCourtesy: () => void;
  onOpenInlineEdit: () => void;
  onOpenRecentOrders: () => void;
}

const MODE_OPTIONS: Array<{
  value: PosOrderMode;
  label: string;
  hint: string;
  icon: typeof Bike;
}> = [
  { value: 'delivery', label: 'A domicilio', hint: 'Celular y dirección', icon: Bike },
  { value: 'takeout', label: 'Para recoger', hint: 'Celular y hora', icon: ShoppingBag },
  { value: 'dine-in', label: 'En tienda', hint: 'Nombre rápido', icon: Store },
];

export function OrderModeStartPanel(props: OrderModeStartPanelProps) {
  const {
    modeSelected,
    orderType,
    editingOrder,
    isScheduled,
    isLocalOffline,
    cartLength,
    branchId,
    ownerName,
    onChangeOwnerName,
    onSelectMode,
    customerPhone,
    onChangeCustomerPhone,
    validPhoneDigits,
    customerLookupStatus,
    customerSearchError,
    searchResults,
    selectedCustomer,
    onSelectCustomer,
    onClearCustomer,
    selectedAddressId,
    onSelectAddressId,
    deliveryAddressOverride,
    onSetDeliveryAddressOverride,
    showAddressForm,
    onSetShowAddressForm,
    onAddressSaved,
    newCustomerName,
    onChangeNewCustomerName,
    newCustomerEmail,
    onChangeNewCustomerEmail,
    newCustomerBirthdayDay,
    onChangeNewCustomerBirthdayDay,
    newCustomerBirthdayMonth,
    onChangeNewCustomerBirthdayMonth,
    newCustomerBirthdayYear,
    onChangeNewCustomerBirthdayYear,
    newCustomerMarketingOptIn,
    onChangeNewCustomerMarketingOptIn,
    newCustomerPrivacyAccepted,
    onChangeNewCustomerPrivacyAccepted,
    takeoutWantsLoyalty,
    onChangeTakeoutWantsLoyalty,
    dineInWantsLoyalty,
    onChangeDineInWantsLoyalty,
    creatingCustomer,
    createCustomerError,
    onRegisterCustomer,
    estimatedPickupTime,
    onChangeEstimatedPickupTime,
    applyBirthdayCourtesy,
    onToggleBirthdayCourtesy,
    onOpenInlineEdit,
    onOpenRecentOrders,
  } = props;

  const activeAddresses = (selectedCustomer?.addresses || []).filter((a) => a.status === 'active');
  const stageChooseMode = !editingOrder && !modeSelected && cartLength === 0;
  const requiresBirthdayOnCreate = orderType === 'delivery';
  const showBirthdayFieldsOnCreate =
    requiresBirthdayOnCreate ||
    (orderType === 'takeout' && takeoutWantsLoyalty) ||
    (orderType === 'dine-in' && dineInWantsLoyalty);
  const showPhoneLookup =
    !editingOrder &&
    !selectedCustomer &&
    (orderType === 'delivery' ||
      orderType === 'takeout' ||
      (orderType === 'dine-in' && dineInWantsLoyalty));

  if (stageChooseMode) {
    return (
      <section className="pos-crm-start-panel" aria-label="Elegir tipo de pedido">
        <strong>¿Cómo es este pedido?</strong>
        <p>Elige primero el tipo de pedido para mostrar únicamente los datos necesarios.</p>
        <div className="pos-crm-start-cards">
          {MODE_OPTIONS.map((option) => {
            const Icon = option.icon;
            return (
              <button
                key={option.value}
                type="button"
                className="pos-crm-start-card"
                onClick={() => onSelectMode(option.value)}
              >
                <span>
                  <Icon size={20} aria-hidden="true" />
                </span>
                <div>
                  <strong>{option.label}</strong>
                  <small>{option.hint}</small>
                </div>
              </button>
            );
          })}
        </div>
      </section>
    );
  }

  return (
    <div className="pos-crm-flow">
      <div className="pos-sale-order-types pos-sale-order-types--three" role="group" aria-label="Tipo de pedido">
        {MODE_OPTIONS.map((type) => (
          <button
            key={type.value}
            type="button"
            disabled={editingOrder}
            aria-pressed={orderType === type.value}
            className={orderType === type.value ? 'active' : ''}
            onClick={() => onSelectMode(type.value)}
          >
            {type.label}
          </button>
        ))}
      </div>

      {!editingOrder && (
        <div className="pos-crm-panel">
          {orderType === 'dine-in' && !selectedCustomer && (
            <div className="pos-crm-field-group">
              <label className="pos-crm-label">
                Nombre para llamarlo *
                <input
                  type="text"
                  value={ownerName}
                  onChange={(e) => onChangeOwnerName(e.target.value)}
                  placeholder="Ej. Juan Pérez"
                />
              </label>
              <button
                type="button"
                className="pos-crm-invite-btn"
                aria-pressed={dineInWantsLoyalty}
                onClick={() => onChangeDineInWantsLoyalty(!dineInWantsLoyalty)}
              >
                <Cake size={15} aria-hidden="true" />
                <span>
                  {dineInWantsLoyalty
                    ? 'Ocultar registro de cumpleaños'
                    : '¿Quieres registrarte para recibir un regalo en tu cumpleaños?'}
                </span>
              </button>
            </div>
          )}

          {selectedCustomer && (
            <section className="pos-crm-customer-card" aria-label="Cliente identificado">
              <div className="pos-crm-customer-header">
                <div>
                  <strong>{selectedCustomer.name}</strong>
                  <small>
                    {selectedCustomer.phones?.[0]?.captured_number ||
                      selectedCustomer.phones?.[0]?.normalized_number ||
                      'Sin celular'}
                  </small>
                </div>
                <div className="pos-crm-customer-actions">
                  <button
                    type="button"
                    title="Editar datos sin perder el pedido"
                    onClick={onOpenInlineEdit}
                  >
                    <Edit3 size={14} aria-hidden="true" />
                    <span>Editar</span>
                  </button>
                  <button
                    type="button"
                    title="Ver pedidos recientes para repetir"
                    onClick={onOpenRecentOrders}
                  >
                    <History size={14} aria-hidden="true" />
                    <span>Repetir</span>
                  </button>
                  <button
                    type="button"
                    aria-label="Cambiar cliente"
                    title="Quitar cliente"
                    onClick={onClearCustomer}
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </div>
              </div>

              {selectedCustomer.birthday_status?.eligible && (
                <div className="pos-crm-birthday-banner" role="status">
                  <div>
                    <strong>
                      🎂 ¡Cumpleaños elegible! ({selectedCustomer.birthday_status.policy.benefit_description})
                    </strong>
                    {isLocalOffline && (
                      <small>La cortesía de cumpleaños requiere conexión central.</small>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={isLocalOffline}
                    aria-pressed={applyBirthdayCourtesy}
                    className={applyBirthdayCourtesy ? 'active' : ''}
                    onClick={onToggleBirthdayCourtesy}
                  >
                    {applyBirthdayCourtesy ? 'Cortesía aplicada ✓' : 'Aplicar cortesía'}
                  </button>
                </div>
              )}

              {selectedCustomer.birthday_status?.already_redeemed && (
                <small className="pos-crm-muted-note">
                  Cortesía de cumpleaños ya utilizada este año.
                </small>
              )}
            </section>
          )}

          {showPhoneLookup && (
            <div className="pos-crm-phone-lookup">
              <label className="pos-crm-label">
                {orderType === 'delivery'
                  ? 'Celular del cliente (10 dígitos) *'
                  : 'Celular (10 dígitos)'}
                <input
                  type="tel"
                  inputMode="tel"
                  autoComplete="tel"
                  value={customerPhone}
                  onChange={(e) => onChangeCustomerPhone(e.target.value)}
                  placeholder="Ej. 6671234567"
                />
              </label>

              {customerPhone.trim() && !validPhoneDigits && (
                <small className="pos-crm-muted-note">Captura 10 dígitos para buscar o registrar.</small>
              )}
              {customerLookupStatus === 'searching' && (
                <small role="status" className="pos-crm-muted-note">
                  Buscando cliente en sucursales…
                </small>
              )}
              {customerSearchError && (
                <small role="alert" className="pos-crm-error">
                  {customerSearchError}
                </small>
              )}

              {customerLookupStatus === 'found' && searchResults.length > 0 && (
                <div className="pos-crm-lookup-results">
                  {searchResults.map((c) => {
                    const phone =
                      c.phones?.[0]?.captured_number || c.phones?.[0]?.normalized_number || '';
                    return (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => onSelectCustomer(c)}
                      >
                        <strong>{c.name}</strong>
                        <small>{phone}</small>
                      </button>
                    );
                  })}
                </div>
              )}

              {customerLookupStatus === 'not-found' && (
                <div className="pos-crm-new-customer">
                  <div className="pos-crm-new-customer-title">
                    <UserPlus size={15} aria-hidden="true" />
                    <strong>Cliente nuevo ({validPhoneDigits.slice(-10)})</strong>
                  </div>
                  <input
                    type="text"
                    value={newCustomerName}
                    onChange={(e) => onChangeNewCustomerName(e.target.value)}
                    placeholder="Nombre completo *"
                    autoComplete="name"
                  />
                  <input
                    type="email"
                    value={newCustomerEmail}
                    onChange={(e) => onChangeNewCustomerEmail(e.target.value)}
                    placeholder="Correo (opcional)"
                    autoComplete="email"
                  />

                  {orderType === 'takeout' && (
                    <label className="pos-crm-checkbox">
                      <input
                        type="checkbox"
                        checked={takeoutWantsLoyalty}
                        onChange={(e) => onChangeTakeoutWantsLoyalty(e.target.checked)}
                      />
                      <span>¿Registrarse como cliente frecuente para regalo de cumpleaños?</span>
                    </label>
                  )}

                  {showBirthdayFieldsOnCreate && (
                    <div className="pos-crm-birthday-inputs">
                      <span className="pos-crm-sublabel">
                        Cumpleaños {requiresBirthdayOnCreate ? '(día y mes obligatorios, año opcional)' : '(año opcional)'}
                      </span>
                      <div className="pos-crm-birthday-grid">
                        <input
                          type="number"
                          min={1}
                          max={31}
                          value={newCustomerBirthdayDay}
                          onChange={(e) => onChangeNewCustomerBirthdayDay(e.target.value)}
                          placeholder="Día *"
                          aria-label="Día de cumpleaños"
                        />
                        <input
                          type="number"
                          min={1}
                          max={12}
                          value={newCustomerBirthdayMonth}
                          onChange={(e) => onChangeNewCustomerBirthdayMonth(e.target.value)}
                          placeholder="Mes *"
                          aria-label="Mes de cumpleaños"
                        />
                        <input
                          type="number"
                          min={1900}
                          max={new Date().getFullYear()}
                          value={newCustomerBirthdayYear}
                          onChange={(e) => onChangeNewCustomerBirthdayYear(e.target.value)}
                          placeholder="Año (opc.)"
                          aria-label="Año de cumpleaños"
                        />
                      </div>
                      <label className="pos-crm-checkbox">
                        <input
                          type="checkbox"
                          checked={newCustomerMarketingOptIn}
                          onChange={(e) => onChangeNewCustomerMarketingOptIn(e.target.checked)}
                        />
                        <span>Acepta recibir promociones y regalo de cumpleaños</span>
                      </label>
                      <label className="pos-crm-checkbox">
                        <input
                          type="checkbox"
                          checked={newCustomerPrivacyAccepted}
                          onChange={(e) => onChangeNewCustomerPrivacyAccepted(e.target.checked)}
                        />
                        <span>Aceptó aviso de privacidad (LFPDPPP)</span>
                      </label>
                    </div>
                  )}

                  {createCustomerError && (
                    <small role="alert" className="pos-crm-error">
                      {createCustomerError}
                    </small>
                  )}
                  <button
                    type="button"
                    className="pos-crm-register-btn"
                    disabled={creatingCustomer || !newCustomerName.trim()}
                    onClick={onRegisterCustomer}
                  >
                    {creatingCustomer ? 'Registrando…' : 'Registrar y continuar'}
                  </button>
                </div>
              )}
            </div>
          )}

          {orderType === 'takeout' && !isScheduled && (
            <label className="pos-crm-label">
              Hora aprox. en que pasa (opcional)
              <input
                type="time"
                value={estimatedPickupTime}
                onChange={(e) => onChangeEstimatedPickupTime(e.target.value)}
              />
            </label>
          )}

          {orderType === 'delivery' && selectedCustomer && (
            <div className="pos-crm-addresses">
              <div className="pos-crm-addresses-head">
                <span>Dirección de entrega *</span>
                {!showAddressForm && (
                  <button type="button" onClick={() => onSetShowAddressForm(true)}>
                    + Nueva dirección
                  </button>
                )}
              </div>

              {deliveryAddressOverride && (
                <div className="pos-crm-oneoff-badge">
                  <div>
                    <strong>Solo este pedido · {deliveryAddressOverride.alias || 'Entrega'}</strong>
                    <small>
                      {deliveryAddressOverride.street} {deliveryAddressOverride.exterior_number},{' '}
                      {deliveryAddressOverride.neighborhood}
                    </small>
                  </div>
                  <button type="button" onClick={() => onSetDeliveryAddressOverride(null)}>
                    Quitar
                  </button>
                </div>
              )}

              {activeAddresses.length > 0 && (
                <div className="pos-crm-address-list">
                  {activeAddresses.map((a) => {
                    const isSelected = !deliveryAddressOverride && selectedAddressId === a.id;
                    return (
                      <button
                        key={a.id}
                        type="button"
                        className={isSelected ? 'active' : ''}
                        aria-pressed={isSelected}
                        onClick={() => {
                          onSetDeliveryAddressOverride(null);
                          onSelectAddressId(a.id);
                        }}
                      >
                        <div>
                          <strong>{a.alias}</strong>
                          {a.is_default && <span className="pos-crm-default-pill">Predeterminada</span>}
                        </div>
                        <small>
                          {a.street} {a.exterior_number}
                          {a.interior_number ? ` Int. ${a.interior_number}` : ''}, {a.neighborhood}
                        </small>
                      </button>
                    );
                  })}
                </div>
              )}

              {activeAddresses.length === 0 && !deliveryAddressOverride && !showAddressForm && (
                <small className="pos-crm-muted-note">
                  Sin direcciones guardadas. Agrega una nueva o solo para este pedido.
                </small>
              )}

              {showAddressForm && (
                <AgileAddressForm
                  customerId={selectedCustomer.id}
                  branchId={branchId}
                  legacyAddressReference={selectedCustomer.legacy_address_reference}
                  onSavedAddress={(addr) => {
                    onSetDeliveryAddressOverride(null);
                    onAddressSaved(addr);
                    onSetShowAddressForm(false);
                  }}
                  onUseOneOffAddress={(addr) => {
                    onSelectAddressId('');
                    onSetDeliveryAddressOverride(addr);
                    onSetShowAddressForm(false);
                  }}
                  onCancel={() => onSetShowAddressForm(false)}
                />
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

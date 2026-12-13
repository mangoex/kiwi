import React, { useEffect, useState } from 'react';
import { ApiError, fetchApi } from '@restaurantos/api-client';
import { Button, Modal } from '@restaurantos/ui';
import { normalizeTenDigitPhone, type PosBirthdayStatus } from './posOrderFlow';

export interface EditablePosCustomer {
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
  phones?: { captured_number?: string; normalized_number?: string }[];
}

interface CustomerInlineEditModalProps<TCustomer extends EditablePosCustomer> {
  isOpen: boolean;
  customer: TCustomer | null;
  branchId: string;
  onClose: () => void;
  onUpdated: (updated: TCustomer) => void;
}

export function CustomerInlineEditModal<TCustomer extends EditablePosCustomer>({
  isOpen,
  customer,
  branchId,
  onClose,
  onUpdated,
}: CustomerInlineEditModalProps<TCustomer>) {
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [birthdayDay, setBirthdayDay] = useState('');
  const [birthdayMonth, setBirthdayMonth] = useState('');
  const [birthdayYear, setBirthdayYear] = useState('');
  const [marketingOptIn, setMarketingOptIn] = useState(false);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen || !customer) return;
    const rawPhone = customer.phones?.[0]?.captured_number || customer.phones?.[0]?.normalized_number || '';
    setName(customer.name || '');
    setPhone(normalizeTenDigitPhone(rawPhone) || rawPhone);
    setEmail(customer.email || '');
    setBirthdayDay(customer.birthday_day ? String(customer.birthday_day) : '');
    setBirthdayMonth(customer.birthday_month ? String(customer.birthday_month) : '');
    setBirthdayYear(customer.birthday_year ? String(customer.birthday_year) : '');
    setMarketingOptIn(Boolean(customer.marketing_opt_in));
    setPrivacyAccepted(Boolean(customer.privacy_notice_accepted_at));
    setError('');
  }, [isOpen, customer]);

  if (!customer) return null;

  const handleSave = async () => {
    if (!name.trim()) {
      setError('El nombre del cliente es obligatorio.');
      return;
    }
    const cleanPhone = normalizeTenDigitPhone(phone);
    if (phone.trim() && !cleanPhone) {
      setError('Captura un teléfono celular válido de 10 dígitos.');
      return;
    }
    const hasDay = Boolean(birthdayDay.trim());
    const hasMonth = Boolean(birthdayMonth.trim());
    if (hasDay !== hasMonth) {
      setError('Captura día y mes completos del cumpleaños.');
      return;
    }
    if (hasDay && !cleanPhone) {
      setError('Para guardar cumpleaños es obligatorio capturar un teléfono de 10 dígitos.');
      return;
    }

    const birthday =
      hasDay && hasMonth
        ? {
            day: Number(birthdayDay),
            month: Number(birthdayMonth),
            year: birthdayYear.trim() ? Number(birthdayYear) : null,
          }
        : null;

    setSaving(true);
    setError('');
    try {
      const updated = await fetchApi<TCustomer>(
        `/customers/${encodeURIComponent(customer.id)}/pos-profile`,
        {
          method: 'PUT',
          body: JSON.stringify({
            branch_id: branchId,
            name: name.trim(),
            email: email.trim() || null,
            ...(cleanPhone ? { phone: cleanPhone } : {}),
            birthday,
            marketing_opt_in: marketingOptIn,
            privacy_notice_accepted: privacyAccepted,
          }),
        },
      );
      onUpdated(updated);
      onClose();
    } catch (reason) {
      if (reason instanceof ApiError) {
        if (reason.code === 'customer_phone_already_exists') {
          setError('Ese teléfono ya está registrado en otro cliente.');
        } else if (
          reason.status === 403
          || reason.code === 'authorization_denied'
          || reason.code === 'permission_denied'
        ) {
          setError('Este cliente tiene cuenta móvil: solo gerente o administrador puede cambiar su teléfono.');
        } else if (reason.code === 'customer_phone_required') {
          setError('Este cliente tiene cuenta móvil activa y no puede quedar sin teléfono.');
        } else {
          setError(reason.message);
        }
      } else {
        setError('No fue posible actualizar los datos del cliente.');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Editar datos del cliente (sin perder pedido)">
      <div style={{ display: 'grid', gap: 12 }}>
        {error && (
          <div role="alert" style={{ color: '#b91c1c', background: '#fef2f2', padding: '8px 12px', borderRadius: 8, fontSize: '0.84rem' }}>
            {error}
          </div>
        )}

        <label style={{ display: 'grid', gap: 4, fontSize: '0.85rem', fontWeight: 600 }}>
          Nombre completo *
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            style={{ padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1' }}
          />
        </label>

        <label style={{ display: 'grid', gap: 4, fontSize: '0.85rem', fontWeight: 600 }}>
          Celular (10 dígitos)
          <input
            type="tel"
            inputMode="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="6671234567"
            style={{ padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1' }}
          />
          {customer.has_mobile_identity && (
            <small style={{ color: '#64748b', fontWeight: 400 }}>
              Cuenta móvil vinculada: cambiar teléfono requiere permiso de gerente.
            </small>
          )}
        </label>

        <label style={{ display: 'grid', gap: 4, fontSize: '0.85rem', fontWeight: 600 }}>
          Correo (opcional)
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="correo@ejemplo.com"
            style={{ padding: '9px 12px', borderRadius: 8, border: '1px solid #cbd5e1' }}
          />
        </label>

        <fieldset style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: 10 }}>
          <legend style={{ fontSize: '0.82rem', fontWeight: 600 }}>Cumpleaños (año opcional)</legend>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1.2fr', gap: 8 }}>
            <label style={{ display: 'grid', gap: 3, fontSize: '0.78rem' }}>
              Día
              <input
                type="number"
                min={1}
                max={31}
                value={birthdayDay}
                onChange={(e) => setBirthdayDay(e.target.value)}
                style={{ padding: '7px 8px', borderRadius: 6, border: '1px solid #cbd5e1' }}
              />
            </label>
            <label style={{ display: 'grid', gap: 3, fontSize: '0.78rem' }}>
              Mes
              <input
                type="number"
                min={1}
                max={12}
                value={birthdayMonth}
                onChange={(e) => setBirthdayMonth(e.target.value)}
                style={{ padding: '7px 8px', borderRadius: 6, border: '1px solid #cbd5e1' }}
              />
            </label>
            <label style={{ display: 'grid', gap: 3, fontSize: '0.78rem' }}>
              Año (opcional)
              <input
                type="number"
                min={1900}
                max={new Date().getFullYear()}
                value={birthdayYear}
                onChange={(e) => setBirthdayYear(e.target.value)}
                style={{ padding: '7px 8px', borderRadius: 6, border: '1px solid #cbd5e1' }}
              />
            </label>
          </div>
        </fieldset>

        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.83rem' }}>
          <input
            type="checkbox"
            checked={marketingOptIn}
            onChange={(e) => setMarketingOptIn(e.target.checked)}
          />
          <span>Acepta recibir promociones y cortesía de cumpleaños</span>
        </label>

        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.83rem' }}>
          <input
            type="checkbox"
            checked={privacyAccepted}
            onChange={(e) => setPrivacyAccepted(e.target.checked)}
          />
          <span>Aceptó aviso de privacidad</span>
        </label>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
          <Button variant="secondary" disabled={saving} onClick={onClose}>
            Cancelar
          </Button>
          <Button variant="primary" disabled={saving} onClick={() => void handleSave()}>
            {saving ? 'Guardando…' : 'Guardar cambios'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

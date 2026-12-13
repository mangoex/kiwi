import React, { useEffect, useState } from 'react';
import { ApiError, fetchApi } from '@restaurantos/api-client';
import { Button, Input, Modal } from '@restaurantos/ui';
import { mapCustomerAdminError } from './customerAdminState';

interface BirthdayPolicy {
  organization_id: string;
  enabled: boolean;
  window_mode: 'day' | 'week' | 'month';
  benefit_type: 'percent' | 'fixed' | 'courtesy' | 'product';
  benefit_value: string;
  benefit_product_id: string | null;
  benefit_description: string;
  requires_supervisor: boolean;
}

interface AdminProductOption {
  id: string;
  name: string;
  status: string;
}

interface BirthdayPolicyModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (policy: BirthdayPolicy) => void;
}

const twoDecimalRegex = /^\d{1,10}(?:[.,]\d{1,2})?$/;

export function BirthdayPolicyModal({ isOpen, onClose, onSaved }: BirthdayPolicyModalProps) {
  const [policy, setPolicy] = useState<BirthdayPolicy>({
    organization_id: '',
    enabled: true,
    window_mode: 'month',
    benefit_type: 'percent',
    benefit_value: '100.00',
    benefit_product_id: null,
    benefit_description: 'Cortesía de cumpleaños',
    requires_supervisor: false,
  });
  const [products, setProducts] = useState<AdminProductOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      fetchApi<BirthdayPolicy>('/customers/birthday-policy'),
      fetchApi<AdminProductOption[] | { items?: AdminProductOption[] }>('/products').catch(() => []),
    ])
      .then(([pol, rawProds]) => {
        if (!active) return;
        setPolicy(pol);
        const list = Array.isArray(rawProds) ? rawProds : rawProds?.items || [];
        setProducts(list.filter((p) => p.status === 'active'));
      })
      .catch((err) => {
        if (active) setError(mapCustomerAdminError(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isOpen]);

  const handleSave = async () => {
    const cleanVal = policy.benefit_value.trim().replace(',', '.');
    if (policy.benefit_type !== 'courtesy' && policy.benefit_type !== 'product') {
      if (!twoDecimalRegex.test(cleanVal)) {
        setError('Captura un valor numérico válido con máximo 2 decimales.');
        return;
      }
    }
    if (policy.benefit_type === 'product' && !policy.benefit_product_id) {
      setError('Selecciona el producto de regalo para la cortesía.');
      return;
    }

    setSaving(true);
    setError('');
    try {
      const saved = await fetchApi<BirthdayPolicy>('/customers/birthday-policy', {
        method: 'PUT',
        body: JSON.stringify({
          enabled: policy.enabled,
          window_mode: policy.window_mode,
          benefit_type: policy.benefit_type,
          benefit_value: policy.benefit_type === 'courtesy' ? '100.00' : cleanVal || '1.00',
          benefit_product_id: policy.benefit_type === 'product' ? policy.benefit_product_id : null,
          benefit_description: policy.benefit_description.trim() || 'Cortesía de cumpleaños',
          requires_supervisor: policy.requires_supervisor,
        }),
      });
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : mapCustomerAdminError(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Configurar cortesía de cumpleaños">
      <div style={{ display: 'grid', gap: 14, paddingTop: 6 }}>
        {loading && <p role="status">Cargando política actual…</p>}
        {error && (
          <div role="alert" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 12px', borderRadius: 8, fontSize: '0.85rem' }}>
            {error}
          </div>
        )}

        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.9rem', fontWeight: 600 }}>
          <input
            type="checkbox"
            checked={policy.enabled}
            onChange={(e) => setPolicy({ ...policy, enabled: e.target.checked })}
          />
          <span>Habilitar cortesía de cumpleaños corporativa (máximo 1 por año por cliente)</span>
        </label>

        <label style={{ display: 'grid', gap: 4, fontSize: '0.88rem', fontWeight: 600 }}>
          Vigencia de aplicación
          <select
            value={policy.window_mode}
            onChange={(e) => setPolicy({ ...policy, window_mode: e.target.value as BirthdayPolicy['window_mode'] })}
            style={{ height: 40, borderRadius: 8, border: '1px solid #cbd5e1', padding: '0 10px' }}
          >
            <option value="day">Exactamente el día de su cumpleaños</option>
            <option value="week">Semana de cumpleaños (±3 días)</option>
            <option value="month">Todo el mes de su cumpleaños</option>
          </select>
        </label>

        <label style={{ display: 'grid', gap: 4, fontSize: '0.88rem', fontWeight: 600 }}>
          Tipo de beneficio
          <select
            value={policy.benefit_type}
            onChange={(e) => setPolicy({ ...policy, benefit_type: e.target.value as BirthdayPolicy['benefit_type'] })}
            style={{ height: 40, borderRadius: 8, border: '1px solid #cbd5e1', padding: '0 10px' }}
          >
            <option value="percent">Porcentaje de descuento (%)</option>
            <option value="fixed">Monto fijo ($ MXN)</option>
            <option value="courtesy">Cortesía 100% del consumo</option>
            <option value="product">Producto gratis específico</option>
          </select>
        </label>

        {(policy.benefit_type === 'percent' || policy.benefit_type === 'fixed') && (
          <label style={{ display: 'grid', gap: 4, fontSize: '0.88rem', fontWeight: 600 }}>
            {policy.benefit_type === 'percent' ? 'Porcentaje (ej. 15.00)' : 'Monto en pesos MXN (ej. 100.00)'}
            <Input
              value={policy.benefit_value}
              onChange={(e) => setPolicy({ ...policy, benefit_value: e.target.value })}
              placeholder="10.00"
            />
          </label>
        )}

        {policy.benefit_type === 'product' && (
          <label style={{ display: 'grid', gap: 4, fontSize: '0.88rem', fontWeight: 600 }}>
            Producto de regalo activo
            <select
              value={policy.benefit_product_id || ''}
              onChange={(e) => setPolicy({ ...policy, benefit_product_id: e.target.value || null })}
              style={{ height: 40, borderRadius: 8, border: '1px solid #cbd5e1', padding: '0 10px' }}
            >
              <option value="">Selecciona un producto…</option>
              {products.map((prod) => (
                <option key={prod.id} value={prod.id}>
                  {prod.name}
                </option>
              ))}
            </select>
          </label>
        )}

        <label style={{ display: 'grid', gap: 4, fontSize: '0.88rem', fontWeight: 600 }}>
          Descripción visible en POS y ticket
          <Input
            value={policy.benefit_description}
            onChange={(e) => setPolicy({ ...policy, benefit_description: e.target.value })}
            placeholder="Cortesía de cumpleaños"
          />
        </label>

        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.85rem' }}>
          <input
            type="checkbox"
            checked={policy.requires_supervisor}
            onChange={(e) => setPolicy({ ...policy, requires_supervisor: e.target.checked })}
          />
          <span>Requiere visto bueno de supervisor en POS</span>
        </label>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
          <Button variant="secondary" disabled={saving} onClick={onClose}>
            Cancelar
          </Button>
          <Button variant="primary" disabled={saving || loading} onClick={() => void handleSave()}>
            {saving ? 'Guardando…' : 'Guardar política'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

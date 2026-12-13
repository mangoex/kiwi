import React, { useEffect, useState } from 'react';
import { ApiError, fetchApi } from '@restaurantos/api-client';
import { Button, Modal } from '@restaurantos/ui';
import { formatMxnCents } from './cartMoney';
import type { PosRecentOrder } from './posOrderFlow';

interface CustomerRecentOrdersModalProps {
  isOpen: boolean;
  customerId: string;
  customerName: string;
  branchId: string;
  onClose: () => void;
  onRepeatOrder: (order: PosRecentOrder) => void;
}

export function CustomerRecentOrdersModal({
  isOpen,
  customerId,
  customerName,
  branchId,
  onClose,
  onRepeatOrder,
}: CustomerRecentOrdersModalProps) {
  const [orders, setOrders] = useState<PosRecentOrder[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen || !customerId || !branchId) return;
    let active = true;
    setLoading(true);
    setError('');
    fetchApi<{ items: PosRecentOrder[] }>(
      `/customers/${encodeURIComponent(customerId)}/recent-orders?branch_id=${encodeURIComponent(branchId)}&limit=5`,
    )
      .then((res) => {
        if (active) setOrders(Array.isArray(res?.items) ? res.items : []);
      })
      .catch((reason) => {
        if (active) {
          setError(reason instanceof ApiError ? reason.message : 'No fue posible consultar el historial.');
          setOrders([]);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isOpen, customerId, branchId]);

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={`Pedidos recientes · ${customerName}`}>
      <div style={{ display: 'grid', gap: 12, maxHeight: '65vh', overflowY: 'auto' }}>
        {loading && <p role="status">Cargando historial del cliente…</p>}
        {error && (
          <div role="alert" style={{ color: '#b91c1c', fontSize: '0.85rem' }}>
            {error}
          </div>
        )}
        {!loading && !error && orders.length === 0 && (
          <p style={{ color: '#64748b', fontSize: '0.9rem' }}>
            Este cliente aún no tiene pedidos anteriores registrados.
          </p>
        )}
        {orders.map((order) => {
          const hasAnyAvailable = order.lines.some((line) => line.available_in_branch);
          return (
            <section
              key={order.order_id}
              style={{
                border: '1px solid #cbd5e1',
                borderRadius: 10,
                padding: 12,
                background: '#f8fafc',
                display: 'grid',
                gap: 8,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <div>
                  <strong>Folio #{order.folio}</strong>
                  <div style={{ fontSize: '0.78rem', color: '#64748b' }}>
                    {order.branch_name} · {new Date(order.created_at).toLocaleString('es-MX')}
                  </div>
                </div>
                <Button
                  variant="primary"
                  disabled={!hasAnyAvailable}
                  onClick={() => {
                    onRepeatOrder(order);
                    onClose();
                  }}
                >
                  Repetir pedido
                </Button>
              </div>
              <div style={{ display: 'grid', gap: 4 }}>
                {order.lines.map((line, idx) => (
                  <div
                    key={`${order.order_id}-${line.product_id}-${idx}`}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontSize: '0.84rem',
                      color: line.available_in_branch ? '#0f172a' : '#94a3b8',
                    }}
                  >
                    <span>
                      {line.quantity} × {line.product_name}
                      {!line.available_in_branch && ' (No disponible en esta sucursal)'}
                    </span>
                    <span>
                      {line.current_unit_price_cents != null
                        ? formatMxnCents(line.current_unit_price_cents)
                        : '—'}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <Button variant="secondary" onClick={onClose}>
            Cerrar
          </Button>
        </div>
      </div>
    </Modal>
  );
}

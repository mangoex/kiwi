import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '@restaurantos/ui';
import { downloadBirthdaysCsv, fetchApi } from '@restaurantos/api-client';
import { Download, MessageCircle } from 'lucide-react';
import { mapCustomerAdminError } from './customerAdminState';

interface BirthdayCustomerRow {
  customer_id: string;
  name: string;
  phone: string;
  normalized_phone: string;
  whatsapp_phone: string;
  birthday_day: number;
  birthday_month: number;
  birthday_year: number | null;
  marketing_opt_in: boolean;
  marketing_opt_in_at: string | null;
  redeemed_this_year: boolean;
  in_window: boolean;
  eligible_now: boolean;
}

interface BirthdaysReportResponse {
  month: number;
  year: number;
  policy: {
    enabled: boolean;
    window_mode: string;
    benefit_description: string;
  };
  items: BirthdayCustomerRow[];
}

const MONTHS_ES = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
];

export function MonthlyBirthdaysPanel() {
  const [month, setMonth] = useState<number>(() => new Date().getMonth() + 1);
  const [marketingOnly, setMarketingOnly] = useState<boolean>(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');

  const { data, isLoading, isError, error, refetch } = useQuery<BirthdaysReportResponse>({
    queryKey: ['admin_customer_birthdays', month, marketingOnly],
    queryFn: async () => {
      const params = new URLSearchParams({ month: String(month) });
      if (marketingOnly) params.set('marketing_opt_in', 'true');
      return fetchApi<BirthdaysReportResponse>(`/customers/birthdays?${params.toString()}`);
    },
  });

  const handleExportCsv = async () => {
    setExporting(true);
    setExportError('');
    try {
      await downloadBirthdaysCsv(month, { marketingOptInOnly: marketingOnly });
    } catch (err) {
      setExportError(mapCustomerAdminError(err));
    } finally {
      setExporting(false);
    }
  };

  const items = data?.items || [];

  return (
    <div style={{ padding: 20 }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 12,
          marginBottom: 16,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.9rem', fontWeight: 600 }}>
            <span>Mes:</span>
            <select
              aria-label="Mes de cumpleaños"
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              style={{ height: 38, padding: '0 10px', borderRadius: 8, border: '1px solid #cbd5e1' }}
            >
              {MONTHS_ES.map((label, idx) => (
                <option key={label} value={idx + 1}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.88rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={marketingOnly}
              onChange={(e) => setMarketingOnly(e.target.checked)}
            />
            <span>Solo con consentimiento promocional</span>
          </label>
        </div>

        <Button
          variant="secondary"
          disabled={exporting || isLoading}
          onClick={() => void handleExportCsv()}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
        >
          <Download size={16} />
          <span>{exporting ? 'Exportando…' : 'Exportar CSV'}</span>
        </Button>
      </div>

      {exportError && (
        <div role="alert" style={{ color: '#b91c1c', marginBottom: 12, fontSize: '0.85rem' }}>
          {exportError}
        </div>
      )}

      {data?.policy && (
        <div
          style={{
            marginBottom: 14,
            padding: '10px 14px',
            borderRadius: 10,
            background: '#fffbeb',
            border: '1px solid #fde68a',
            fontSize: '0.85rem',
            color: '#92400e',
          }}
        >
          Política actual: <strong>{data.policy.enabled ? data.policy.benefit_description : 'Deshabilitada'}</strong> · Vigencia:{' '}
          <strong>
            {data.policy.window_mode === 'day'
              ? 'Día exacto'
              : data.policy.window_mode === 'week'
                ? 'Semana'
                : 'Todo el mes'}
          </strong>
        </div>
      )}

      {isLoading ? (
        <div style={{ padding: 40, textAlign: 'center', color: '#64748b' }}>Cargando cumpleañeros…</div>
      ) : isError ? (
        <div style={{ padding: 40, textAlign: 'center', color: '#dc2626' }}>
          <p>{mapCustomerAdminError(error)}</p>
          <Button variant="secondary" onClick={() => refetch()}>
            Reintentar
          </Button>
        </div>
      ) : items.length === 0 ? (
        <div style={{ padding: 40, textAlign: 'center', color: '#64748b' }}>
          No hay clientes registrados con cumpleaños en {MONTHS_ES[month - 1]} y celular válido.
        </div>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
            <thead>
              <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', color: '#475569', fontSize: '0.82rem', textTransform: 'uppercase' }}>
                <th style={{ padding: '12px' }}>Cliente</th>
                <th style={{ padding: '12px' }}>Celular</th>
                <th style={{ padding: '12px' }}>Fecha</th>
                <th style={{ padding: '12px' }}>Promociones</th>
                <th style={{ padding: '12px' }}>Cortesía {data?.year}</th>
                <th style={{ padding: '12px', textAlign: 'right' }}>WhatsApp</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const dateStr = `${String(item.birthday_day).padStart(2, '0')}/${String(item.birthday_month).padStart(2, '0')}`;
                const waText = encodeURIComponent(
                  `¡Hola ${item.name}! En Kiwi te deseamos feliz cumpleaños. Tienes disponible tu cortesía de cumpleaños.`,
                );
                return (
                  <tr key={item.customer_id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                    <td style={{ padding: '12px', fontWeight: 700, color: '#0f172a' }}>{item.name}</td>
                    <td style={{ padding: '12px', color: '#334155' }}>{item.phone}</td>
                    <td style={{ padding: '12px', color: '#334155' }}>{dateStr}</td>
                    <td style={{ padding: '12px', fontSize: '0.84rem' }}>
                      {item.marketing_opt_in ? 'Acepta ✓' : 'No'}
                    </td>
                    <td style={{ padding: '12px', fontSize: '0.84rem' }}>
                      {item.redeemed_this_year
                        ? 'Canjeada'
                        : item.eligible_now
                          ? 'Elegible hoy'
                          : 'Pendiente'}
                    </td>
                    <td style={{ padding: '12px', textAlign: 'right' }}>
                      {item.whatsapp_phone ? (
                        <a
                          href={`https://wa.me/${item.whatsapp_phone}?text=${waText}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 5,
                            color: '#16a34a',
                            fontWeight: 600,
                            fontSize: '0.85rem',
                            textDecoration: 'none',
                          }}
                        >
                          <MessageCircle size={15} />
                          <span>Enviar saludo</span>
                        </a>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

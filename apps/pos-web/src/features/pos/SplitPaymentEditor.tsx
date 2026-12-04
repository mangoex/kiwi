import React from 'react';
import { formatMxnCents } from './cartMoney';
import { CashTenderFields } from './CashTenderFields';
import type { CashTender } from './useCashTenderPreview';
import { MAX_PAYMENT_LEGS, parseMxnToCents, type PaymentLeg, type PaymentMethod } from './cashierPayment';

export interface SplitLegDraft {
  id: string;
  method: PaymentMethod;
  amountText: string;
}

const SPLIT_METHOD_OPTIONS: ReadonlyArray<{ value: PaymentMethod; label: string }> = [
  { value: 'cash', label: 'Efectivo' },
  { value: 'debit_card', label: 'Tarjeta débito' },
  { value: 'credit_card', label: 'Tarjeta crédito' },
  { value: 'transfer', label: 'Transferencia' },
];

let splitDraftSeq = 0;

function nextDraftId(): string {
  splitDraftSeq += 1;
  return `leg-${splitDraftSeq}`;
}

export function createDefaultSplitDrafts(initialMethod?: string): SplitLegDraft[] {
  const firstMethod: PaymentMethod = (
    initialMethod === 'cash' || initialMethod === 'debit_card'
    || initialMethod === 'credit_card' || initialMethod === 'transfer'
  ) ? initialMethod : 'cash';
  const secondMethod: PaymentMethod = firstMethod === 'cash' ? 'debit_card' : 'cash';
  return [
    { id: nextDraftId(), method: firstMethod, amountText: '' },
    { id: nextDraftId(), method: secondMethod, amountText: '' },
  ];
}

export function formatCentsForInput(cents: number): string {
  const safe = Math.max(0, Math.trunc(cents));
  const whole = Math.trunc(safe / 100);
  const frac = String(safe % 100).padStart(2, '0');
  return `${whole}.${frac}`;
}

export function parseSplitDrafts(drafts: readonly SplitLegDraft[]): {
  legs: PaymentLeg[];
  previewLegs: PaymentLeg[];
  errors: Record<string, string>;
  hasSyntaxErrors: boolean;
  valid: boolean;
} {
  const legs: PaymentLeg[] = [];
  const previewLegs: PaymentLeg[] = [];
  const errors: Record<string, string> = {};
  let hasSyntaxErrors = false;

  for (const draft of drafts) {
    const trimmed = draft.amountText.trim();
    if (!trimmed) {
      errors[draft.id] = 'Captura un importe mayor a 0.';
      continue;
    }
    const cents = parseMxnToCents(trimmed);
    if (cents === null) {
      hasSyntaxErrors = true;
      errors[draft.id] = 'Captura un importe válido con hasta 2 decimales (ej. 150.00).';
      continue;
    }
    const leg: PaymentLeg = { method: draft.method, amount_cents: cents };
    legs.push(leg);
    previewLegs.push(leg);
  }

  const valid = drafts.length >= 2
    && drafts.length <= MAX_PAYMENT_LEGS
    && Object.keys(errors).length === 0
    && legs.length === drafts.length;

  return { legs, previewLegs, errors, hasSyntaxErrors, valid };
}

export function SplitPaymentEditor({
  totalCents,
  drafts,
  onChangeDrafts,
  receivedCash,
  onChangeReceivedCash,
  remainingCents,
  isBalanced,
  cashTotalCents,
  cashTender,
  previewError,
  disabled = false,
}: {
  totalCents: number;
  drafts: SplitLegDraft[];
  onChangeDrafts: (next: SplitLegDraft[]) => void;
  receivedCash: string;
  onChangeReceivedCash: (value: string) => void;
  remainingCents: number | null;
  isBalanced: boolean;
  cashTotalCents: number;
  cashTender?: CashTender;
  previewError?: string;
  disabled?: boolean;
}) {
  const parsed = parseSplitDrafts(drafts);
  const hasCash = cashTotalCents > 0 || drafts.some((draft) => draft.method === 'cash');

  const updateMethod = (id: string, method: PaymentMethod) => {
    const next = drafts.map((draft) => (draft.id === id ? { ...draft, method } : draft));
    onChangeDrafts(next);
    if (!next.some((draft) => draft.method === 'cash') && receivedCash) {
      onChangeReceivedCash('');
    }
  };

  const updateAmount = (id: string, amountText: string) => {
    onChangeDrafts(drafts.map((draft) => (draft.id === id ? { ...draft, amountText } : draft)));
  };

  const addLeg = () => {
    if (drafts.length >= MAX_PAYMENT_LEGS || disabled) return;
    onChangeDrafts([...drafts, { id: nextDraftId(), method: 'credit_card', amountText: '' }]);
  };

  const removeLeg = (id: string) => {
    if (drafts.length <= 2 || disabled) return;
    const next = drafts.filter((draft) => draft.id !== id);
    onChangeDrafts(next);
    if (!next.some((draft) => draft.method === 'cash') && receivedCash) {
      onChangeReceivedCash('');
    }
  };

  const fillRemaining = (draft: SplitLegDraft) => {
    if (disabled || remainingCents === null || remainingCents <= 0) return;
    const current = parseMxnToCents(draft.amountText) ?? 0;
    const target = current + remainingCents;
    if (target <= 0) return;
    updateAmount(draft.id, formatCentsForInput(target));
  };

  return (
    <section
      aria-label="Pago mixto atómico"
      style={{
        display: 'grid',
        gap: 10,
        margin: '12px 0',
        padding: 12,
        borderRadius: 12,
        border: '1px solid #cbd5e1',
        background: '#f8fafc',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        <strong style={{ fontSize: '0.92rem' }}>Dividir pago (Pago mixto)</strong>
        <span style={{ fontSize: '0.82rem', color: '#475569' }}>
          Total: <strong>{totalCents > 0 ? formatMxnCents(totalCents) : '—'}</strong> · {drafts.length}/{MAX_PAYMENT_LEGS} métodos
        </span>
      </div>

      {drafts.map((draft, index) => {
        const legError = parsed.errors[draft.id];
        return (
          <div
            key={draft.id}
            style={{
              display: 'grid',
              gap: 6,
              padding: 8,
              borderRadius: 8,
              background: '#ffffff',
              border: legError ? '1px solid #fca5a5' : '1px solid #e2e8f0',
            }}
          >
            <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 130px auto auto', gap: 8, alignItems: 'center' }}>
              <select
                aria-label={`Método tramo ${index + 1}`}
                value={draft.method}
                disabled={disabled}
                onChange={(event) => updateMethod(draft.id, event.target.value as PaymentMethod)}
                style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', font: 'inherit' }}
              >
                {SPLIT_METHOD_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
              <input
                aria-label={`Importe tramo ${index + 1}`}
                inputMode="decimal"
                placeholder="0.00"
                maxLength={18}
                value={draft.amountText}
                disabled={disabled}
                onChange={(event) => updateAmount(draft.id, event.target.value)}
                style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid #cbd5e1', font: 'inherit', textAlign: 'right' }}
              />
              <button
                type="button"
                disabled={disabled || remainingCents === null || remainingCents <= 0 || parsed.hasSyntaxErrors}
                onClick={() => fillRemaining(draft)}
                style={{
                  padding: '6px 9px',
                  borderRadius: 8,
                  border: '1px solid #cbd5e1',
                  background: '#f1f5f9',
                  fontSize: '0.78rem',
                  cursor: 'pointer',
                }}
              >
                Completar resto
              </button>
              {drafts.length > 2 ? (
                <button
                  type="button"
                  aria-label={`Quitar tramo ${index + 1}`}
                  disabled={disabled}
                  onClick={() => removeLeg(draft.id)}
                  style={{
                    padding: '6px 9px',
                    borderRadius: 8,
                    border: '1px solid #fecaca',
                    background: '#fef2f2',
                    color: '#b91c1c',
                    fontSize: '0.78rem',
                    cursor: 'pointer',
                  }}
                >
                  Quitar
                </button>
              ) : null}
            </div>
            {legError ? <small role="alert" style={{ color: '#b91c1c' }}>{legError}</small> : null}
          </div>
        );
      })}

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <button
          type="button"
          disabled={disabled || drafts.length >= MAX_PAYMENT_LEGS}
          onClick={addLeg}
          style={{
            padding: '7px 12px',
            borderRadius: 8,
            border: '1px solid #cbd5e1',
            background: '#ffffff',
            fontWeight: 600,
            fontSize: '0.84rem',
            cursor: 'pointer',
          }}
        >
          + Agregar método
        </button>

        <div aria-live="polite" style={{ fontSize: '0.86rem', fontWeight: 600 }}>
          {remainingCents === null ? (
            <span style={{ color: '#64748b' }}>Captura importes válidos para validar cuadre</span>
          ) : isBalanced && parsed.valid ? (
            <span style={{ color: '#059669' }}>✓ Cuadre exacto</span>
          ) : remainingCents > 0 ? (
            <span style={{ color: '#b45309' }}>Falta por asignar: {formatMxnCents(remainingCents)}</span>
          ) : remainingCents < 0 ? (
            <span style={{ color: '#b91c1c' }}>Excede total por: {formatMxnCents(Math.abs(remainingCents))}</span>
          ) : (
            <span style={{ color: '#b45309' }}>Completa todos los tramos</span>
          )}
        </div>
      </div>

      {hasCash ? (
        <CashTenderFields
          received={receivedCash}
          onChange={onChangeReceivedCash}
          tender={cashTender}
          error={previewError}
          disabled={disabled}
        />
      ) : previewError ? (
        <p role="alert" style={{ color: '#b91c1c', fontSize: '0.85rem' }}>{previewError}</p>
      ) : null}
    </section>
  );
}

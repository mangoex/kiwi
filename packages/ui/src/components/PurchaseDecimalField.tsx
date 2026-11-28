import { useId, useState } from 'react';
import { formatPurchaseDecimal, purchaseCaptureError } from './purchaseDraft';

export function PurchaseDecimalField({ label, value, input, onChange, disabled = false, title, error: customError }: {
  label: string; value: string; input?: string; onChange: (value: string) => void; disabled?: boolean; title?: string; error?: string;
}) {
  const [editingText, setEditingText] = useState<string | null>(null);
  const errorId = useId();
  const error = customError !== undefined ? customError : purchaseCaptureError(input);
  const shown = editingText ?? (error ? input : value ? formatPurchaseDecimal(value) : '');
  return <label>{label}<input inputMode="decimal" value={shown} disabled={disabled} title={title} aria-label={label} aria-invalid={Boolean(error)} aria-describedby={error ? errorId : undefined}
    onFocus={event => setEditingText(event.currentTarget.value)} onBlur={() => setEditingText(null)}
    onChange={event => { setEditingText(event.target.value); onChange(event.target.value); }} />
    {error && <span id={errorId} className="purchase-field-error" role="alert">{error}</span>}
  </label>;
}

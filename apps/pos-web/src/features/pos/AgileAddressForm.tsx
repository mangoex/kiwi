import React, { useState } from 'react';
import { ApiError, fetchApi } from '@restaurantos/api-client';
import type { OneOffDeliveryAddress } from './posOrderFlow';

export interface AgileCustomerAddress {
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

interface AgileAddressFormProps {
  customerId: string;
  branchId: string;
  legacyAddressReference?: string | null;
  onSavedAddress: (addr: AgileCustomerAddress) => void;
  onUseOneOffAddress: (addr: OneOffDeliveryAddress) => void;
  onCancel: () => void;
}

const ALIAS_CHIPS = ['Casa', 'Oficina', 'Otro'] as const;

export function AgileAddressForm({
  customerId,
  branchId,
  legacyAddressReference,
  onSavedAddress,
  onUseOneOffAddress,
  onCancel,
}: AgileAddressFormProps) {
  const [saveMode, setSaveMode] = useState<'profile' | 'one_off'>('profile');
  const [alias, setAlias] = useState('Casa');
  const [street, setStreet] = useState('');
  const [exteriorNumber, setExteriorNumber] = useState('');
  const [interiorNumber, setInteriorNumber] = useState('');
  const [neighborhood, setNeighborhood] = useState('');
  const [crossStreets, setCrossStreets] = useState('');
  const [references, setReferences] = useState('');
  const [deliveryInstructions, setDeliveryInstructions] = useState('');
  const [latitudeText, setLatitudeText] = useState('');
  const [longitudeText, setLongitudeText] = useState('');
  const [isDefault, setIsDefault] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async () => {
    const cleanAlias = alias.trim() || 'Otro';
    if (!street.trim() || !exteriorNumber.trim() || !neighborhood.trim()) {
      setError('Captura calle, número exterior y colonia.');
      return;
    }
    let parsedLat: number | null = null;
    let parsedLng: number | null = null;
    if (latitudeText.trim() || longitudeText.trim()) {
      if (!latitudeText.trim() || !longitudeText.trim()) {
        setError('Si capturas ubicación en mapa, indica latitud y longitud.');
        return;
      }
      const lat = Number(latitudeText.trim());
      const lng = Number(longitudeText.trim());
      if (!Number.isFinite(lat) || lat < -90 || lat > 90 || !Number.isFinite(lng) || lng < -180 || lng > 180) {
        setError('Las coordenadas del mapa son inválidas.');
        return;
      }
      parsedLat = lat;
      parsedLng = lng;
    }

    if (saveMode === 'one_off') {
      setError('');
      onUseOneOffAddress({
        alias: cleanAlias,
        street: street.trim(),
        exterior_number: exteriorNumber.trim(),
        ...(interiorNumber.trim() ? { interior_number: interiorNumber.trim() } : {}),
        neighborhood: neighborhood.trim(),
        ...(crossStreets.trim() ? { cross_streets: crossStreets.trim() } : {}),
        ...(references.trim() ? { references: references.trim() } : {}),
        ...(deliveryInstructions.trim() ? { delivery_instructions: deliveryInstructions.trim() } : {}),
        ...(parsedLat !== null && parsedLng !== null ? { latitude: parsedLat, longitude: parsedLng } : {}),
      });
      return;
    }

    setSaving(true);
    setError('');
    try {
      const created = await fetchApi<AgileCustomerAddress>(
        `/customers/${encodeURIComponent(customerId)}/addresses`,
        {
          method: 'POST',
          body: JSON.stringify({
            branch_id: branchId,
            alias: cleanAlias,
            street: street.trim(),
            exterior_number: exteriorNumber.trim(),
            ...(interiorNumber.trim() ? { interior_number: interiorNumber.trim() } : {}),
            neighborhood: neighborhood.trim(),
            ...(crossStreets.trim() ? { cross_streets: crossStreets.trim() } : {}),
            ...(references.trim() ? { references: references.trim() } : {}),
            ...(deliveryInstructions.trim() ? { delivery_instructions: deliveryInstructions.trim() } : {}),
            ...(parsedLat !== null && parsedLng !== null ? { latitude: parsedLat, longitude: parsedLng } : {}),
            is_default: isDefault,
          }),
        },
      );
      onSavedAddress(created);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'No se pudo guardar el domicilio.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="pos-crm-address-form" aria-label="Nueva dirección de entrega">
      <div className="pos-crm-toggle-row" role="group" aria-label="Destino de la dirección">
        <button
          type="button"
          className={saveMode === 'profile' ? 'active' : ''}
          aria-pressed={saveMode === 'profile'}
          onClick={() => setSaveMode('profile')}
        >
          Guardar en perfil
        </button>
        <button
          type="button"
          className={saveMode === 'one_off' ? 'active' : ''}
          aria-pressed={saveMode === 'one_off'}
          onClick={() => setSaveMode('one_off')}
        >
          Solo para este pedido
        </button>
      </div>

      <div className="pos-crm-alias-chips" role="group" aria-label="Etiqueta de domicilio">
        {ALIAS_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            className={alias === chip ? 'active' : ''}
            aria-pressed={alias === chip}
            onClick={() => setAlias(chip)}
          >
            {chip}
          </button>
        ))}
        <input
          type="text"
          value={alias}
          onChange={(e) => setAlias(e.target.value)}
          placeholder="Etiqueta (Casa, Oficina, Otro)"
          maxLength={60}
        />
      </div>

      <div className="pos-crm-address-grid">
        <input
          type="text"
          value={street}
          onChange={(e) => setStreet(e.target.value)}
          placeholder="Calle *"
          maxLength={160}
        />
        <input
          type="text"
          value={exteriorNumber}
          onChange={(e) => setExteriorNumber(e.target.value)}
          placeholder="No. ext *"
          maxLength={40}
        />
        <input
          type="text"
          value={interiorNumber}
          onChange={(e) => setInteriorNumber(e.target.value)}
          placeholder="No. int"
          maxLength={40}
        />
      </div>

      <input
        type="text"
        value={neighborhood}
        onChange={(e) => setNeighborhood(e.target.value)}
        placeholder="Colonia *"
        maxLength={140}
      />

      <input
        type="text"
        value={crossStreets}
        onChange={(e) => setCrossStreets(e.target.value)}
        placeholder="Entre calles (opcional)"
        maxLength={200}
      />

      <input
        type="text"
        value={references}
        onChange={(e) => setReferences(e.target.value)}
        placeholder="Referencias (ej. portón negro)"
        maxLength={240}
      />

      {legacyAddressReference && references !== legacyAddressReference && (
        <button
          type="button"
          className="pos-crm-link-btn"
          onClick={() => setReferences(legacyAddressReference)}
        >
          Copiar domicilio heredado a Referencias
        </button>
      )}

      <input
        type="text"
        value={deliveryInstructions}
        onChange={(e) => setDeliveryInstructions(e.target.value)}
        placeholder="Indicaciones de entrega (opcional)"
        maxLength={240}
      />

      <details className="pos-crm-map-details">
        <summary>Ubicación en mapa (opcional)</summary>
        <div className="pos-crm-address-grid">
          <input
            type="text"
            value={latitudeText}
            onChange={(e) => setLatitudeText(e.target.value)}
            placeholder="Latitud (ej. 24.8091)"
          />
          <input
            type="text"
            value={longitudeText}
            onChange={(e) => setLongitudeText(e.target.value)}
            placeholder="Longitud (ej. -107.3940)"
          />
        </div>
      </details>

      {saveMode === 'profile' && (
        <label className="pos-crm-checkbox">
          <input
            type="checkbox"
            checked={isDefault}
            onChange={(e) => setIsDefault(e.target.checked)}
          />
          <span>Marcar como predeterminada</span>
        </label>
      )}

      {error && (
        <p role="alert" className="pos-crm-error">
          {error}
        </p>
      )}

      <div className="pos-crm-form-actions">
        <button type="button" className="primary" disabled={saving} onClick={() => void handleSubmit()}>
          {saving
            ? 'Guardando…'
            : saveMode === 'one_off'
              ? 'Usar solo en este pedido'
              : 'Guardar domicilio'}
        </button>
        <button type="button" onClick={onCancel}>
          Cancelar
        </button>
      </div>
    </div>
  );
}

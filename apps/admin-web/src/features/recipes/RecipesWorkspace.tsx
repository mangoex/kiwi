import React, { useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { fetchApi } from '@restaurantos/api-client';
import { Button, Input, Modal, Select } from '@restaurantos/ui';
import { RecipeManager, RecipeWorkspaceItem } from '../catalog/RecipeManager';
import { recipeCaptureError } from '../catalog/recipeDecimal';
import { useAdminPermission } from '../../lib/adminSession';
import { ChefHat, Search, SlidersHorizontal, BookOpen, Plus, Trash2, Layers, CheckCircle2, AlertCircle } from 'lucide-react';
import '../../premium-catalogs.css';

type Branch = { id: string; name: string; code: string };
type Product = { id: string; name: string; sku: string; has_recipe?: boolean };
type Category = { id: string; name: string; status?: string };
type InventoryUnit = { id: string; code: string; name?: string };
type Workspace = {
  selected_branch_id: string | null;
  corporate_allowed: boolean;
  scopes: { branches: Branch[] };
  products: Product[];
  items: RecipeWorkspaceItem[];
};
type RecipeFilter = 'all' | 'missing' | 'configured';
type SubrecipeComponent = { item_id: string; net_quantity: string; waste_percent: string };

const emptySubrecipeForm = () => ({
  output_item_id: '',
  new_item_name: '',
  new_item_sku: '',
  new_item_unit_id: '',
  yield_quantity: '1',
  components: [{ item_id: '', net_quantity: '1', waste_percent: '0' }] as SubrecipeComponent[],
});

const emptyNewProductForm = () => ({
  name: '',
  sku: '',
  category_id: '',
  price_mxn: '',
  station: 'kitchen' as 'kitchen' | 'bar' | 'packaging',
});

function parsePriceToCents(raw: string): number | null {
  const normalized = raw.trim().replace(',', '.');
  if (!/^\d+(?:\.\d{1,2})?$/.test(normalized)) return null;
  const [whole, fraction = ''] = normalized.split('.');
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
}

export default function RecipesWorkspace() {
  const queryClient = useQueryClient();
  const canManageCatalog = useAdminPermission('catalog.manage');
  const productIntentKeyRef = useRef(`recipe-new-product-${crypto.randomUUID()}`);
  const [scope, setScope] = useState<string | null>(null);
  const [selected, setSelected] = useState<Product | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [recipeFilter, setRecipeFilter] = useState<RecipeFilter>('all');

  const [newProductRecipeOpen, setNewProductRecipeOpen] = useState(false);
  const [productModalMode, setProductModalMode] = useState<'new' | 'existing'>('new');
  const [pickedProductId, setPickedProductId] = useState('');
  const [newProductForm, setNewProductForm] = useState(emptyNewProductForm);
  const [newProductError, setNewProductError] = useState('');

  const [subrecipeOpen, setSubrecipeOpen] = useState(false);
  const [subrecipeMode, setSubrecipeMode] = useState<'new' | 'existing'>('new');
  const [subrecipeForm, setSubrecipeForm] = useState(emptySubrecipeForm);
  const [subrecipeError, setSubrecipeError] = useState('');
  const [workspaceNotice, setWorkspaceNotice] = useState('');
  const [searchParams] = useSearchParams();

  const query = useQuery<Workspace>({
    queryKey: ['recipes-workspace', scope],
    queryFn: () => fetchApi<Workspace>(`/recipes/workspace${scope === null ? '' : `?branch_id=${encodeURIComponent(scope)}`}`),
  });

  const categoriesQuery = useQuery<Category[]>({
    queryKey: ['categories'],
    queryFn: () => fetchApi<Category[]>('/categories').catch(() => []),
    enabled: newProductRecipeOpen && canManageCatalog,
  });

  const unitsQuery = useQuery<InventoryUnit[]>({
    queryKey: ['inventory', 'units'],
    queryFn: () => fetchApi<InventoryUnit[]>('/inventory/units').catch(() => []),
    enabled: subrecipeOpen && canManageCatalog,
  });

  const workspace = query.data;
  const branches = workspace?.scopes.branches || [];
  const selectedScope = useMemo(() => scope, [scope]);
  const activeCategories = useMemo(
    () => (Array.isArray(categoriesQuery.data) ? categoriesQuery.data : []).filter((c) => !c.status || c.status === 'active'),
    [categoriesQuery.data]
  );
  const units = useMemo(
    () => (Array.isArray(unitsQuery.data) ? unitsQuery.data : []),
    [unitsQuery.data]
  );

  const counts = useMemo(() => {
    const all = workspace?.products || [];
    const configured = all.filter((p) => Boolean(p.has_recipe)).length;
    return { all: all.length, configured, missing: all.length - configured };
  }, [workspace?.products]);

  const productsWithoutRecipe = useMemo(
    () => (workspace?.products || []).filter((p) => !p.has_recipe),
    [workspace?.products]
  );
  const productsWithRecipe = useMemo(
    () => (workspace?.products || []).filter((p) => Boolean(p.has_recipe)),
    [workspace?.products]
  );

  const filteredProducts = useMemo(() => {
    if (!workspace?.products) return [];
    const needle = searchTerm.toLowerCase();
    return workspace.products.filter((p) => {
      const matchesFilter =
        recipeFilter === 'all'
        || (recipeFilter === 'missing' && !p.has_recipe)
        || (recipeFilter === 'configured' && Boolean(p.has_recipe));
      if (!matchesFilter) return false;
      return p.name.toLowerCase().includes(needle) || p.sku.toLowerCase().includes(needle);
    });
  }, [workspace?.products, searchTerm, recipeFilter]);

  const elaboratedItems = useMemo(
    () => (workspace?.items || []).filter((item) => item.item_type === 'elaborated'),
    [workspace?.items]
  );
  const selectedOutput = useMemo(
    () => elaboratedItems.find((item) => item.id === subrecipeForm.output_item_id),
    [elaboratedItems, subrecipeForm.output_item_id]
  );
  const selectedNewUnit = useMemo(
    () => units.find((u) => u.id === subrecipeForm.new_item_unit_id),
    [units, subrecipeForm.new_item_unit_id]
  );
  const subrecipeCaptureInvalid = useMemo(() => {
    if (recipeCaptureError(subrecipeForm.yield_quantity)) return true;
    return subrecipeForm.components.some(
      (c) => Boolean(recipeCaptureError(c.net_quantity) || recipeCaptureError(c.waste_percent))
    );
  }, [subrecipeForm]);

  const createProductAndOpenRecipe = useMutation({
    mutationFn: async () => {
      const trimmedName = newProductForm.name.trim().toLocaleUpperCase('es-MX');
      const trimmedSku = newProductForm.sku.trim().toLocaleUpperCase('es-MX');
      const priceCents = parsePriceToCents(newProductForm.price_mxn);
      if (!trimmedName) throw new Error('Ingresa el nombre del producto.');
      if (!trimmedSku) throw new Error('Ingresa un SKU o código para el producto.');
      if (!newProductForm.category_id) throw new Error('Selecciona una categoría.');
      if (priceCents === null) throw new Error('Ingresa un precio válido con máximo 2 decimales.');
      return fetchApi<Product>('/catalog/product-configurations', {
        method: 'POST',
        headers: { 'Idempotency-Key': productIntentKeyRef.current },
        body: JSON.stringify({
          name: trimmedName,
          sku: trimmedSku,
          category_id: newProductForm.category_id,
          subgroup_option_value_id: null,
          price_cents: priceCents,
          station: newProductForm.station,
          image_url: null,
          status: 'active',
        }),
      });
    },
    onSuccess: async (created) => {
      productIntentKeyRef.current = `recipe-new-product-${crypto.randomUUID()}`;
      setNewProductRecipeOpen(false);
      setNewProductForm(emptyNewProductForm());
      setNewProductError('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['recipes-workspace'] }),
        queryClient.invalidateQueries({ queryKey: ['products'] }),
      ]);
      setSelected({
        id: created.id,
        name: created.name,
        sku: created.sku,
        has_recipe: false,
      });
    },
    onError: (reason) => {
      setNewProductError(reason instanceof Error ? reason.message : 'No fue posible crear el producto.');
    },
  });

  const createSubrecipe = useMutation({
    mutationFn: async () => {
      if (subrecipeCaptureInvalid) {
        throw new Error('Corrige los campos numéricos: máximo 2 decimales, sin signos ni exponentes.');
      }
      let outputItemId = subrecipeForm.output_item_id;
      let yieldUnitId = selectedOutput?.unit_id || '';
      let outputLabel = selectedOutput?.name || 'la subreceta';

      if (subrecipeMode === 'new') {
        const itemName = subrecipeForm.new_item_name.trim().toLocaleUpperCase('es-MX');
        const itemSku = subrecipeForm.new_item_sku.trim().toLocaleUpperCase('es-MX');
        if (!itemName) throw new Error('Ingresa el nombre de la subreceta / insumo elaborado.');
        if (!itemSku) throw new Error('Ingresa un SKU o código para el insumo elaborado.');
        if (!subrecipeForm.new_item_unit_id) throw new Error('Selecciona la unidad base del elaborado.');
        const createdItem = await fetchApi<{ id: string; name: string; base_unit_id?: string }>('/inventory/items', {
          method: 'POST',
          body: JSON.stringify({
            name: itemName,
            sku: itemSku,
            base_unit_id: subrecipeForm.new_item_unit_id,
            item_type: 'elaborated',
          }),
        });
        outputItemId = createdItem.id;
        yieldUnitId = createdItem.base_unit_id || subrecipeForm.new_item_unit_id;
        outputLabel = createdItem.name || itemName;
      }

      await fetchApi('/production-recipes', {
        method: 'POST',
        body: JSON.stringify({
          output_item_id: outputItemId,
          yield_quantity: subrecipeForm.yield_quantity.trim().replace(',', '.'),
          yield_unit_id: yieldUnitId,
          branch_id: selectedScope || null,
          components: subrecipeForm.components.map((c) => ({
            item_id: c.item_id,
            net_quantity: c.net_quantity.trim().replace(',', '.'),
            waste_percent: c.waste_percent.trim().replace(',', '.'),
          })),
        }),
      });
      return outputLabel;
    },
    onSuccess: async (outputLabel) => {
      setSubrecipeOpen(false);
      setSubrecipeForm(emptySubrecipeForm());
      setSubrecipeError('');
      setWorkspaceNotice(`Subreceta de producción guardada para ${outputLabel}.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['recipes'] }),
        queryClient.invalidateQueries({ queryKey: ['recipes-workspace'] }),
        queryClient.invalidateQueries({ queryKey: ['inventory', 'items'] }),
      ]);
    },
    onError: (reason) => {
      setSubrecipeError(reason instanceof Error ? reason.message : 'No fue posible guardar la subreceta.');
    },
  });

  const updateSubrecipeComponent = (index: number, field: keyof SubrecipeComponent, value: string) => {
    setSubrecipeError('');
    setSubrecipeForm((current) => ({
      ...current,
      components: current.components.map((component, i) =>
        i === index ? { ...component, [field]: value } : component
      ),
    }));
  };

  const linkedProductId = searchParams.get('product_id');
  const linkedRecipeId = searchParams.get('recipe_id');
  React.useEffect(() => {
    if (!linkedProductId || !workspace?.products) return;
    const linkedProduct = workspace.products.find((product) => product.id === linkedProductId);
    if (linkedProduct) setSelected(linkedProduct);
  }, [linkedProductId, workspace?.products]);

  if (query.isLoading) {
    return (
      <div className="premium-card" style={{ padding: 40, textAlign: 'center', color: 'var(--color-text-muted)' }}>
        Cargando catálogo de productos y recetas...
      </div>
    );
  }

  if (query.isError || !workspace) {
    return (
      <div role="alert" className="premium-card" style={{ padding: 32, color: 'var(--color-red)', textAlign: 'center' }}>
        No fue posible cargar las recetas autorizadas.
      </div>
    );
  }

  const subrecipeOutputReady =
    subrecipeMode === 'new'
      ? Boolean(subrecipeForm.new_item_name.trim() && subrecipeForm.new_item_sku.trim() && subrecipeForm.new_item_unit_id)
      : Boolean(subrecipeForm.output_item_id);

  const subrecipeYieldUnitCode =
    subrecipeMode === 'new' ? selectedNewUnit?.code : selectedOutput?.unit_code;

  return (
    <section>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24, flexWrap: 'wrap', gap: 16 }}>
        <div>
          <h1 className="premium-header-title">Escandallo y Recetas por Producto</h1>
          <p className="premium-header-subtitle">
            Selecciona un producto del menú o da de alta una nueva receta o subreceta para definir sus ingredientes y costo teórico.
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <SlidersHorizontal size={18} style={{ color: 'var(--color-text-muted)' }} />
          <label style={{ fontSize: '0.875rem', fontWeight: 600, color: 'var(--color-text)' }}>
            Alcance:
          </label>
          <select
            aria-label="Alcance de receta"
            value={selectedScope ?? ''}
            onChange={(event) => setScope(event.target.value === '' ? null : event.target.value)}
            style={{
              padding: '8px 12px',
              borderRadius: 8,
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontWeight: 500,
            }}
          >
            <option value="">🌐 Corporativa (Todas las sucursales)</option>
            {branches.map((branch) => (
              <option key={branch.id} value={branch.id}>📍 {branch.name}</option>
            ))}
          </select>

          {canManageCatalog && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setSubrecipeError('');
                setSubrecipeForm(emptySubrecipeForm());
                setSubrecipeMode('new');
                setSubrecipeOpen(true);
              }}
            >
              <Layers size={16} /> Nueva subreceta
            </Button>
          )}

          <button
            type="button"
            className="premium-add-btn"
            onClick={() => {
              productIntentKeyRef.current = `recipe-new-product-${crypto.randomUUID()}`;
              setNewProductError('');
              setNewProductForm(emptyNewProductForm());
              setPickedProductId(productsWithoutRecipe[0]?.id || workspace.products[0]?.id || '');
              setProductModalMode(canManageCatalog ? 'new' : 'existing');
              setNewProductRecipeOpen(true);
            }}
          >
            <Plus size={16} /> Nueva receta
          </button>
        </div>
      </div>

      {workspaceNotice && (
        <div
          role="status"
          style={{
            background: '#f0fdf4',
            color: '#166534',
            border: '1px solid #bbf7d0',
            padding: '12px 16px',
            borderRadius: 12,
            marginBottom: 16,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 10,
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <CheckCircle2 size={18} />
            {workspaceNotice}
          </span>
          <button
            type="button"
            onClick={() => setWorkspaceNotice('')}
            style={{ background: 'transparent', border: 'none', color: '#166534', cursor: 'pointer', fontWeight: 600 }}
          >
            Cerrar
          </button>
        </div>
      )}

      <div className="premium-card" style={{ marginBottom: 20, padding: 16 }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <Search size={18} style={{ color: 'var(--color-text-muted)' }} />
          <input
            type="text"
            placeholder="Buscar producto por nombre o SKU para configurar su receta..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            style={{
              flex: 1,
              minWidth: 220,
              padding: '8px 12px',
              borderRadius: 8,
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
            }}
          />
          <div role="group" aria-label="Filtrar por estado de receta" style={{ display: 'flex', gap: 6 }}>
            {(
              [
                ['all', `Todos (${counts.all})`],
                ['missing', `Sin receta (${counts.missing})`],
                ['configured', `Configuradas (${counts.configured})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={recipeFilter === key}
                onClick={() => setRecipeFilter(key)}
                style={{
                  padding: '6px 12px',
                  borderRadius: 8,
                  fontSize: '0.8125rem',
                  fontWeight: 600,
                  cursor: 'pointer',
                  border: '1px solid var(--color-border)',
                  background: recipeFilter === key ? '#111827' : 'var(--color-surface)',
                  color: recipeFilter === key ? '#ffffff' : 'var(--color-text)',
                }}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="premium-card">
        {filteredProducts.length === 0 ? (
          <div className="premium-empty-state">
            <BookOpen size={64} className="premium-empty-icon" />
            <h3 style={{ marginBottom: 8, fontSize: '1.25rem', fontWeight: 600 }}>No se encontraron productos</h3>
            <p style={{ color: 'var(--color-text-muted)' }}>Prueba con otro término de búsqueda o cambia el filtro.</p>
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="premium-table">
              <thead>
                <tr>
                  <th style={{ width: 120 }}>SKU</th>
                  <th>Producto del Menú</th>
                  <th style={{ textAlign: 'right' }}>Acción</th>
                </tr>
              </thead>
              <tbody>
                {filteredProducts.map((product) => {
                  const hasRecipe = Boolean(product.has_recipe);
                  return (
                    <tr key={product.id}>
                      <td style={{ fontWeight: 600, color: 'var(--color-text-muted)', fontSize: '0.875rem' }}>
                        {product.sku}
                      </td>
                      <td style={{ fontWeight: 500 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                          <div
                            style={{
                              padding: 8,
                              background: hasRecipe ? 'rgba(34, 197, 94, 0.12)' : '#f1f5f9',
                              color: hasRecipe ? '#16a34a' : '#94a3b8',
                              borderRadius: 8,
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                            }}
                            title={hasRecipe ? 'Receta configurada' : 'Sin receta configurada'}
                          >
                            <ChefHat size={18} />
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span style={{ fontSize: '0.9375rem', fontWeight: 600 }}>{product.name}</span>
                            {hasRecipe ? (
                              <span style={{ fontSize: '0.75rem', color: '#16a34a', background: '#dcfce7', padding: '2px 8px', borderRadius: 9999, fontWeight: 600 }}>
                                Configurada
                              </span>
                            ) : (
                              <span style={{ fontSize: '0.75rem', color: '#64748b', background: '#f1f5f9', padding: '2px 8px', borderRadius: 9999, fontWeight: 500 }}>
                                Sin receta
                              </span>
                            )}
                          </div>
                        </div>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          className="premium-add-btn"
                          style={{
                            padding: '6px 14px',
                            fontSize: '0.875rem',
                            display: 'inline-flex',
                            background: '#fff',
                            color: '#111827',
                            borderColor: hasRecipe ? undefined : '#cbd5e1',
                          }}
                          onClick={() => setSelected(product)}
                        >
                          <ChefHat size={16} />
                          {hasRecipe ? 'Editar receta' : 'Configurar receta'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        isOpen={newProductRecipeOpen}
        onClose={() => setNewProductRecipeOpen(false)}
        title="Nueva receta de producto"
        maxWidth="580px"
      >
        <div className="premium-form-layout">
          {canManageCatalog && (
            <div role="tablist" aria-label="Modo de alta de receta" style={{ display: 'flex', gap: 8 }}>
              <Button
                type="button"
                variant={productModalMode === 'new' ? 'primary' : 'secondary'}
                onClick={() => {
                  setNewProductError('');
                  setProductModalMode('new');
                }}
              >
                Crear producto nuevo
              </Button>
              <Button
                type="button"
                variant={productModalMode === 'existing' ? 'primary' : 'secondary'}
                onClick={() => {
                  setNewProductError('');
                  setProductModalMode('existing');
                }}
              >
                Producto existente
              </Button>
            </div>
          )}

          {newProductError && (
            <div role="alert" style={{ background: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca', padding: '10px 14px', borderRadius: 10, display: 'flex', alignItems: 'center', gap: 8 }}>
              <AlertCircle size={16} />
              <span>{newProductError}</span>
            </div>
          )}

          {productModalMode === 'new' && canManageCatalog ? (
            <>
              <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-text-muted)' }}>
                Da de alta el nuevo producto del menú y enseguida se abrirá el editor para capturar sus ingredientes.
              </p>
              <div className="premium-form-grid">
                <div className="premium-form-group">
                  <label className="premium-form-label" htmlFor="new-product-name">
                    Nombre del producto
                  </label>
                  <Input
                    id="new-product-name"
                    type="text"
                    placeholder="Ej. ENSALADA TROPICAL"
                    value={newProductForm.name}
                    onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                      setNewProductError('');
                      setNewProductForm({ ...newProductForm, name: event.target.value });
                    }}
                  />
                </div>

                <div className="premium-form-group">
                  <label className="premium-form-label" htmlFor="new-product-sku">
                    SKU / Código
                  </label>
                  <Input
                    id="new-product-sku"
                    type="text"
                    placeholder="Ej. ENS-TROP-01"
                    value={newProductForm.sku}
                    onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                      setNewProductError('');
                      setNewProductForm({ ...newProductForm, sku: event.target.value });
                    }}
                  />
                </div>

                <div className="premium-form-group">
                  <label className="premium-form-label" htmlFor="new-product-category">
                    Categoría
                  </label>
                  <Select
                    id="new-product-category"
                    value={newProductForm.category_id}
                    onChange={(event) => {
                      setNewProductError('');
                      setNewProductForm({ ...newProductForm, category_id: event.target.value });
                    }}
                  >
                    <option value="">Selecciona categoría</option>
                    {activeCategories.map((cat) => (
                      <option key={cat.id} value={cat.id}>
                        {cat.name}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="premium-form-group">
                  <label className="premium-form-label" htmlFor="new-product-price">
                    Precio de venta (MXN)
                  </label>
                  <Input
                    id="new-product-price"
                    type="text"
                    inputMode="decimal"
                    placeholder="0.00"
                    value={newProductForm.price_mxn}
                    onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                      setNewProductError('');
                      setNewProductForm({ ...newProductForm, price_mxn: event.target.value });
                    }}
                  />
                </div>

                <div className="premium-form-group">
                  <label className="premium-form-label" htmlFor="new-product-station">
                    Estación de preparación
                  </label>
                  <Select
                    id="new-product-station"
                    value={newProductForm.station}
                    onChange={(event) =>
                      setNewProductForm({
                        ...newProductForm,
                        station: event.target.value as 'kitchen' | 'bar' | 'packaging',
                      })
                    }
                  >
                    <option value="kitchen">Cocina</option>
                    <option value="bar">Barra</option>
                    <option value="packaging">Empaque</option>
                  </Select>
                </div>
              </div>

              <div className="premium-footer-actions">
                <Button variant="secondary" onClick={() => setNewProductRecipeOpen(false)}>
                  Cancelar
                </Button>
                <Button
                  variant="primary"
                  disabled={
                    createProductAndOpenRecipe.isPending
                    || !newProductForm.name.trim()
                    || !newProductForm.sku.trim()
                    || !newProductForm.category_id
                    || parsePriceToCents(newProductForm.price_mxn) === null
                  }
                  onClick={() => createProductAndOpenRecipe.mutate()}
                >
                  {createProductAndOpenRecipe.isPending ? 'Creando producto…' : 'Crear y capturar receta'}
                </Button>
              </div>
            </>
          ) : (
            <>
              <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-text-muted)' }}>
                Elige un producto existente del menú para capturar su primera receta (o registrar una nueva versión).
              </p>
              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="new-recipe-product-select">
                  Producto del menú
                </label>
                <Select
                  id="new-recipe-product-select"
                  value={pickedProductId}
                  onChange={(event) => setPickedProductId(event.target.value)}
                >
                  <option value="">Selecciona un producto</option>
                  {productsWithoutRecipe.length > 0 && (
                    <optgroup label={`Sin receta configurada (${productsWithoutRecipe.length})`}>
                      {productsWithoutRecipe.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} · {p.sku}
                        </option>
                      ))}
                    </optgroup>
                  )}
                  {productsWithRecipe.length > 0 && (
                    <optgroup label={`Con receta existente (${productsWithRecipe.length})`}>
                      {productsWithRecipe.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} · {p.sku}
                        </option>
                      ))}
                    </optgroup>
                  )}
                </Select>
              </div>
              <div className="premium-footer-actions">
                <Button variant="secondary" onClick={() => setNewProductRecipeOpen(false)}>
                  Cancelar
                </Button>
                <Button
                  variant="primary"
                  disabled={!pickedProductId}
                  onClick={() => {
                    const target = workspace.products.find((p) => p.id === pickedProductId) || null;
                    if (target) {
                      setNewProductRecipeOpen(false);
                      setSelected(target);
                    }
                  }}
                >
                  Continuar a captura
                </Button>
              </div>
            </>
          )}
        </div>
      </Modal>

      <Modal
        isOpen={subrecipeOpen}
        onClose={() => setSubrecipeOpen(false)}
        title="Nueva receta de producción (Subreceta)"
        maxWidth="720px"
      >
        <div className="premium-form-layout">
          <div role="tablist" aria-label="Modo de alta de subreceta" style={{ display: 'flex', gap: 8 }}>
            <Button
              type="button"
              variant={subrecipeMode === 'new' ? 'primary' : 'secondary'}
              onClick={() => {
                setSubrecipeError('');
                setSubrecipeMode('new');
              }}
            >
              Crear elaborado nuevo
            </Button>
            <Button
              type="button"
              variant={subrecipeMode === 'existing' ? 'primary' : 'secondary'}
              disabled={elaboratedItems.length === 0}
              onClick={() => {
                setSubrecipeError('');
                setSubrecipeMode('existing');
              }}
            >
              Elaborado existente ({elaboratedItems.length})
            </Button>
          </div>

          {subrecipeError && (
            <div role="alert" style={{ background: '#fef2f2', color: '#b91c1c', border: '1px solid #fecaca', padding: '10px 14px', borderRadius: 10, display: 'flex', alignItems: 'center', gap: 8 }}>
              <AlertCircle size={16} />
              <span>{subrecipeError}</span>
            </div>
          )}

          {subrecipeMode === 'new' ? (
            <div className="premium-form-grid">
              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-new-name">
                  Nombre de la subreceta / elaborado
                </label>
                <Input
                  id="subrecipe-new-name"
                  type="text"
                  placeholder="Ej. ADEREZO MANGO HABANERO"
                  value={subrecipeForm.new_item_name}
                  onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, new_item_name: event.target.value });
                  }}
                />
              </div>

              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-new-sku">
                  SKU / Código
                </label>
                <Input
                  id="subrecipe-new-sku"
                  type="text"
                  placeholder="Ej. SUB-MANGO-01"
                  value={subrecipeForm.new_item_sku}
                  onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, new_item_sku: event.target.value });
                  }}
                />
              </div>

              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-new-unit">
                  Unidad base
                </label>
                <Select
                  id="subrecipe-new-unit"
                  value={subrecipeForm.new_item_unit_id}
                  onChange={(event) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, new_item_unit_id: event.target.value });
                  }}
                >
                  <option value="">Selecciona unidad</option>
                  {units.map((unit) => (
                    <option key={unit.id} value={unit.id}>
                      {unit.code}{unit.name ? ` · ${unit.name}` : ''}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-yield-input">
                  Rendimiento esperado {subrecipeYieldUnitCode ? `(${subrecipeYieldUnitCode})` : ''}
                </label>
                <Input
                  id="subrecipe-yield-input"
                  type="text"
                  inputMode="decimal"
                  placeholder="1.00"
                  value={subrecipeForm.yield_quantity}
                  onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, yield_quantity: event.target.value });
                  }}
                />
              </div>
            </div>
          ) : (
            <div className="premium-form-grid">
              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-output-select">
                  Insumo elaborado a producir
                </label>
                <Select
                  id="subrecipe-output-select"
                  value={subrecipeForm.output_item_id}
                  onChange={(event) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, output_item_id: event.target.value });
                  }}
                >
                  <option value="">Selecciona elaborado</option>
                  {elaboratedItems.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} ({item.unit_code})
                    </option>
                  ))}
                </Select>
              </div>

              <div className="premium-form-group">
                <label className="premium-form-label" htmlFor="subrecipe-yield-input">
                  Rendimiento esperado {subrecipeYieldUnitCode ? `(${subrecipeYieldUnitCode})` : ''}
                </label>
                <Input
                  id="subrecipe-yield-input"
                  type="text"
                  inputMode="decimal"
                  placeholder="1.00"
                  value={subrecipeForm.yield_quantity}
                  onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
                    setSubrecipeError('');
                    setSubrecipeForm({ ...subrecipeForm, yield_quantity: event.target.value });
                  }}
                />
              </div>
            </div>
          )}

          <div className="premium-section-box">
            <div className="premium-section-title">
              <span>Componentes e insumos requeridos ({subrecipeForm.components.length})</span>
              <Button
                type="button"
                variant="secondary"
                onClick={() =>
                  setSubrecipeForm({
                    ...subrecipeForm,
                    components: [...subrecipeForm.components, { item_id: '', net_quantity: '1', waste_percent: '0' }],
                  })
                }
              >
                <Plus size={15} /> Agregar insumo
              </Button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {subrecipeForm.components.map((component, index) => (
                <div key={index} className="premium-line-item">
                  <div style={{ flex: 1 }}>
                    <Select
                      aria-label={`Insumo ${index + 1}`}
                      value={component.item_id}
                      onChange={(event) => updateSubrecipeComponent(index, 'item_id', event.target.value)}
                    >
                      <option value="">Selecciona insumo</option>
                      {workspace.items
                        .filter((item) => subrecipeMode === 'new' || item.id !== subrecipeForm.output_item_id)
                        .map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.name} ({item.unit_code})
                          </option>
                        ))}
                    </Select>
                  </div>

                  <div style={{ width: '110px' }}>
                    <Input
                      type="text"
                      inputMode="decimal"
                      placeholder="Cant. neta"
                      value={component.net_quantity}
                      onChange={(event: React.ChangeEvent<HTMLInputElement>) =>
                        updateSubrecipeComponent(index, 'net_quantity', event.target.value)
                      }
                      aria-label="Cantidad neta"
                    />
                  </div>

                  <div style={{ width: '100px' }}>
                    <Input
                      type="text"
                      inputMode="decimal"
                      placeholder="Merma %"
                      value={component.waste_percent}
                      onChange={(event: React.ChangeEvent<HTMLInputElement>) =>
                        updateSubrecipeComponent(index, 'waste_percent', event.target.value)
                      }
                      aria-label="Merma porcentual"
                    />
                  </div>

                  {subrecipeForm.components.length > 1 && (
                    <button
                      type="button"
                      className="premium-action-btn delete"
                      title="Eliminar insumo"
                      aria-label="Eliminar insumo"
                      onClick={() =>
                        setSubrecipeForm({
                          ...subrecipeForm,
                          components: subrecipeForm.components.filter((_, itemIndex) => itemIndex !== index),
                        })
                      }
                    >
                      <Trash2 size={16} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="premium-footer-actions">
            <Button variant="secondary" onClick={() => setSubrecipeOpen(false)}>
              Cancelar
            </Button>
            <Button
              variant="primary"
              onClick={() => createSubrecipe.mutate()}
              disabled={
                createSubrecipe.isPending
                || subrecipeCaptureInvalid
                || !subrecipeOutputReady
                || subrecipeForm.components.some((c) => !c.item_id || !c.net_quantity.trim())
              }
            >
              {createSubrecipe.isPending ? 'Guardando...' : 'Guardar subreceta'}
            </Button>
          </div>
        </div>
      </Modal>

      {selected && (
        <RecipeManager
          isOpen
          productId={selected.id}
          productName={selected.name}
          requestedRecipeId={linkedRecipeId}
          branchId={selectedScope || null}
          items={workspace.items}
          onClose={() => setSelected(null)}
        />
      )}
    </section>
  );
}

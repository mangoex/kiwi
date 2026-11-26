import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';

console.log('--- Verificando Contratos UI/UX y Sistema de Diseño (KiwiPOS Admin) ---');

// 1. Verificar existencia de componentes atómicos del Sistema de Diseño
const fastTabPath = 'apps/admin-web/src/components/FastTabDrawer.tsx';
const modernStylesPath = 'apps/admin-web/src/kiwi-modern-admin.css';
const dagTreePath = 'apps/admin-web/src/components/DagTreeView.tsx';
const copilotPath = 'apps/admin-web/src/components/KiwiCopilotWidget.tsx';
const metricPath = 'apps/admin-web/src/components/MetricDataViz.tsx';

assert.ok(existsSync(fastTabPath), 'El componente FastTabDrawer debe existir');
assert.ok(existsSync(dagTreePath), 'El componente DagTreeView debe existir');
assert.ok(existsSync(copilotPath), 'El componente KiwiCopilotWidget debe existir');
assert.ok(existsSync(metricPath), 'El componente MetricDataViz debe existir');

// 2. Verificar contenido y contratos de FastTabDrawer (Cero Modales)
const fastTabContent = readFileSync(fastTabPath, 'utf8');
const modernStylesContent = readFileSync(modernStylesPath, 'utf8');
assert.match(fastTabContent, /FastTabDrawer/, 'Debe exportar FastTabDrawer');
assert.match(fastTabContent, /AccordionSection|FastTabAccordion/, 'Debe soportar acordeones contextuales (FastTabs)');
assert.match(fastTabContent, /data-size=\{size\}/, 'Debe exponer el ancho elegido del slide-over');
assert.match(modernStylesContent, /\.fast-tab-drawer[^}]*\{[^}]*width:\s*480px/s, 'Debe tener ancho estándar adecuado de slide-over');
assert.doesNotMatch(fastTabContent, /<dialog|<Modal.*isOpen.*centered/i, 'No debe usar modales centradas bloqueantes');

// 3. Verificar contenido de DagTreeView (BOM recursivo y modificadores)
const dagTreeContent = readFileSync(dagTreePath, 'utf8');
assert.match(dagTreeContent, /DagTreeView|DagNodeItem/, 'Debe exportar componentes de árbol DAG');
assert.match(dagTreeContent, /cost|costo/i, 'Debe recalcular o mostrar costos por nodo');
assert.match(dagTreeContent, /merma/i, 'Debe mostrar porcentaje o factor de merma');
assert.match(dagTreeContent, /modifier|modificador/i, 'Debe integrar modificadores de secuencia embebidos en el árbol');

// 4. Verificar KiwiCopilotWidget (Morado AI + Human-in-the-loop)
const copilotContent = readFileSync(copilotPath, 'utf8');
assert.match(copilotContent, /KiwiCopilotWidget|AdminCopilotWidget/, 'Debe exportar KiwiCopilotWidget');
assert.match(copilotContent, /human-in-the-loop|confirm|confirmación/i, 'Debe implementar paso de confirmación humana');
assert.match(copilotContent, /voice|mic|micrófono/i, 'Debe contemplar disparador o soporte para voz');
assert.match(copilotContent, /violet|purple|#7c3aed|#6b21a8/, 'Debe usar el acento Morado de IA');

// 5. Verificar integración en ProductsList
const productsPath = 'apps/admin-web/src/features/catalog/ProductsList.tsx';
const productsContent = readFileSync(productsPath, 'utf8');
assert.match(productsContent, /FastTabDrawer|FastTab/, 'ProductsList debe integrar el panel FastTab');
assert.match(productsContent, /selectedProduct/, 'ProductsList debe conservar el producto seleccionado');
assert.match(productsContent, /htmlFor="product-selection"/, 'El selector superior debe tener etiqueta accesible');
assert.match(productsContent, /value=\{isNew \? '' : selectedProduct\?\.id \|\| ''\}/, 'El selector debe reflejar el producto o borrador activo');
assert.match(productsContent, /productos-workspace-layout/, 'El detalle debe usar el espacio bajo el selector');

// 6. Verificar integración en SuppliersList (Proveedores y CXP)
const suppliersPath = 'apps/admin-web/src/features/purchasing/SuppliersList.tsx';
const suppliersContent = readFileSync(suppliersPath, 'utf8');
assert.match(suppliersContent, /FastTabDrawer|FastTab/, 'SuppliersList debe integrar el panel FastTab');
assert.match(suppliersContent, /saldo|balance|vencimiento|plazo/i, 'SuppliersList debe mostrar métricas de CXP y plazos');

// 7. Verificar contrato de UsersList (sin preselección silenciosa de sucursal al crear usuario)
const usersPath = 'apps/admin-web/src/features/users/UsersList.tsx';
const usersContent = readFileSync(usersPath, 'utf8');
assert.doesNotMatch(usersContent, /branches\?\.\[0\]\?\.id/, 'UsersList no debe preseleccionar silenciosamente la primera sucursal');
assert.match(usersContent, /branch_id:\s*nextRole\?\.scope\s*===\s*'branch'\s*\?\s*formData\.branch_id\s*:\s*''/, 'UsersList debe limpiar branch_id al elegir un rol corporativo');
assert.match(usersContent, /editingUser\?\.status === 'suspended'/, 'UsersList debe mostrar acciones de recuperación/eliminación para cuentas suspendidas');
assert.match(usersContent, /\/users\/\$\{.*\}\/restore/, 'UsersList debe invocar POST /users/{id}/restore al restablecer');
assert.match(usersContent, /permanent=true/, 'UsersList debe invocar DELETE /users/{id}?permanent=true al eliminar definitivamente');

console.log('✔ Todos los contratos del Sistema de Diseño UI/UX pasaron satisfactoriamente.');

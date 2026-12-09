# TDD — Acceso y perfil móvil

## TDD-TS-153 CRM-MOBILE-001

## TDD-TC-435 Identidad, aislamiento y calendario

apps/api/tests/test_mobile_customer_profile.py (15 casos): OTP falso por puerto (sin red), código inválido,
consumo único, expiración, agotamiento, cookie, cierre/revocación, alcance organizacional,
campos prohibidos, coincidencia única/ambigua, cumpleaños parcial, 29/02, futuro y año opcional.
Incluye errores privados SQL, body 64 KiB y límite agotado/no disponible que nunca envía SMS.
apps/api/tests/test_phone_verification.py (2 casos): contrato del adaptador HTTP sin red,
SID conservado, timeout, host fijo sin redirects, estados denegados e indisponibilidad.

## TDD-TC-436 Perfil, delivery y consumo

Misma suite: edición de perfil, cambio de teléfono verificado, domicilios ajenos, email obligatorio,
intención idempotente vinculada, aceptación y snapshots inmutables. Regresiones de clientes,
intenciones públicas y seguimiento. tests/frontend/test_mobile_customer_profile.mjs verifica
semántica renderizada y cliente HTTP (5 casos). tests/browser/test_mobile_customer_profile.mjs
verifica registro real contra API local, perfil, reintento sin duplicación, delivery que solicita
completar datos y regresa al carrito, error de envío y reintento exitoso, en 320/390/1280 px;
además edición CRM a 1366 px. Capturas sintéticas en output/playwright/crm-mobile-journey/.

## TDD-TC-437 Migración y concurrencia

apps/api/tests/test_mobile_customer_migration.py: roundtrip SQLite/PostgreSQL aislado, datos
anteriores y pedido/intención aceptados intactos, downgrade protegido con información nueva.
apps/api/tests/test_mobile_customer_postgres.py (3 casos): login simultáneo con identidad única,
materialización de perfil/domicilio una sola vez y cambios de teléfono solapados con rechazo
del obsoleto. PostgreSQL17 local aislado, sin skips en los cinco casos de migración/concurrencia.
Gates: Ruff, mypy focal, typecheck, build móvil, trazabilidad, QA móvil y auditoría R3 independiente.
La ejecución productiva y CI se reportan aparte; ningún skip acredita PostgreSQL.


CRM-MOBILE-002 amplía esta misma suite/casos: test_mobile_customer_password.py cubre registro,
login, hashes, errores privados, colisiones CRM/identidad, throttle persistente, CSRF, cierre,
contraseña/teléfono y revocación. La compatibilidad OTP conserva sus regresiones existentes.
Producción sin Redis con Twilio configurado: OTP falla antes de llamar al proveedor y las rutas
de registro/login por contraseña siguen disponibles mediante su throttle SQL.
La suite PG prueba altas y rotaciones concurrentes, rechazo de la contraseña anterior y throttle
atómico entre conexiones; migración 0099
SQLite/PG conserva identidades/sesiones y bloquea downgrade con credenciales.
El recorrido de navegador y semántica cambian al alta/login por contraseña sin proveedor;
prueban formulario bloqueado en 503, reintento, error de contraseña y carrito conservado.

## TDD-TC-506 Política exacta de 6 caracteres, compatibilidad histórica y límite 5/15 min

`apps/api/tests/test_mobile_customer_password.py` verifica rechazo 422 sin eco de credenciales para longitudes
distintas de 6 (`0`, `5`, `7`, `15`) en registro, cambio de contraseña y dominio (`require_password`);
aceptación exacta de 6 caracteres libres (dígitos, alfanumérico con símbolos y espacios preservados);
compatibilidad histórica en `POST /access/login`, `PUT /profile/phone` y rotación desde contraseña de 26 caracteres;
y throttle persistente de 5 intentos/15 minutos (900 s) por teléfono con rechazo 429 hasta cruzar la ventana.
`apps/api/tests/test_mobile_customer_postgres.py` verifica registro/rotación concurrentes con 6 caracteres y
exactamente 5 aceptados / 11 limitados sobre 16 conexiones paralelas en PostgreSQL.
`tests/frontend/test_mobile_customer_profile.mjs` verifica atributos `minLength="6"` / `maxLength="6"`, mensajes y
ayudas de exactamente 6 dígitos o caracteres en registro y cambio de contraseña manteniendo `maxLength="128"` en login.
`tests/browser/test_mobile_customer_profile.mjs` y `tests/browser/test_public_order_tracking.mjs` usan contraseñas
sintéticas de 6 caracteres y validan el aviso visible de 6 dígitos o caracteres sin overflow horizontal.

## TDD-TS-165 CRM-ADMIN-001

## TDD-TC-509 Autorización administrativa de clientes y restablecimiento de contraseña móvil

`apps/api/tests/test_customer_admin.py` verifica: capacidad `customers.manage` proyectada en
`/auth/session` (`admin_capabilities["customers.manage"]`); aceptación para Dueño/Administrador
organizacional y Gerente de la sucursal de origen; rechazo `403` para Cajero, Líder (`orders.cancel`),
Gerente de otra sucursal y Gerente de sucursal sobre clientes globales (`origin_branch_id=None`);
restablecimiento exacto a `6` caracteres libres confirmando últimos `4` dígitos (`422` si falla
longitud o confirmación), revocación inmediata de sesiones previas, limpieza del throttle telefónico
tras 5 intentos fallidos, creación/vinculación de identidad cuando el cliente sólo tiene teléfono,
rechazo `409` ante cliente inactivo o identidad vinculada a otro cliente duplicado, y auditoría
`customer.mobile_password_reset` sin eco de credenciales.

## TDD-TC-510 Eliminación exclusiva sin historial, fusión de duplicados y teléfonos de 10 dígitos

`apps/api/tests/test_customer_admin.py` verifica: bloqueo `409 customer_has_history` ante pedidos
activos o `CANCELLED`, `public_order_intents` o `delivery_assignments`; eliminación limpia de cliente
sin historial con sus teléfonos, domicilios, perfil fiscal e identidad/sesiones móviles vinculadas y
auditoría `customer.deleted`; fusión con vista previa de sólo lectura (`dry_run=true`), preservación
estricta de snapshots históricos (`customer_snapshot`, `delivery_address_snapshot`,
`customer_name_snapshot`), consolidación de teléfonos deduplicados, domicilios y perfil fiscal sin
sobrescribir el destino, cumpleaños atómico sin mezclar `birthday_year` ajeno, conservación de una
única identidad móvil (transferida si el destino carece o desactivada en origen) y auditoría
`customer.merged`; normalización de `captured_number` a `10` dígitos sin `+52`, actualización
sincronizada de identidad móvil en `PUT /customers/{id}` y búsqueda compatible con `+52`/espacios.

## TDD-TC-511 Concurrencia PostgreSQL R3 y verificación frontend admin-web

`apps/api/tests/test_customer_admin_postgres.py` verifica contra `postgres:16` aislado (0 skips):
carrera `delete_customer` vs inserción concurrente de orden (FK real), doble fusión concurrente sobre
el mismo origen (serializada por `_organization_lock`, exactamente un ganador y rechazo limpio del
segundo), restablecimiento de contraseña concurrente con login móvil revocando sesiones anteriores y
carrera `update_customer` vs `delete_customer` (`test_concurrent_update_vs_delete_returns_not_found_without_503`,
verificando `404 customer_not_found` y `0` auditorías fantasma `customer.updated`).
`tests/frontend/test_admin_customer_management.mjs` verifica los helpers de `customerAdminState.ts`,
el alcance fail-closed de UI, la normalización a `10` dígitos, la validación previa a enviar y la
estructura conectada en `apps/admin-web/src/features/customers/CustomersList.tsx`.

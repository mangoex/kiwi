# BDD — Acceso y perfil móvil

## BDD-FEAT-153 CRM-MOBILE-001

```gherkin
@PRD-FR-281 @PRD-FR-282
Feature: Consultar y pedir con identidad propia

  @BDD-SC-740
  Scenario: Alta mínima con cumpleaños parcial
    Given un visitante sin sesión móvil
    When crea su cuenta con teléfono y contraseña y registra nombre y cumpleaños sin año
    Then puede consultar el menú y el CRM conserva día y mes sin inventar año

  @BDD-SC-741
  Scenario: Acceso y aislamiento
    Given una contraseña incorrecta, una sesión vencida o un límite agotado
    When intenta acceder o editar un perfil ajeno
    Then no obtiene sesión ni datos personales
    And una sesión móvil no autoriza endpoints de empleados

  @BDD-SC-742
  Scenario: No reclamar CRM por teléfono capturado
    Given un teléfono con coincidencias históricas en la organización
    When se registra una nueva cuenta con contraseña
    Then obtiene un perfil propio vacío sin revelar ni modificar las coincidencias
    And si ya hay una cuenta móvil el registro no reemplaza sus credenciales

  @BDD-SC-743
  Scenario: Delivery y consumo histórico
    Given un perfil móvil completo y carrito
    When elige delivery sin correo o domicilio completo
    Then se rechaza sin perder el carrito ni crear una orden
    When completa esos datos y la intención es aceptada
    Then el pedido se vincula al cliente y conserva los snapshots al editar el perfil

  @BDD-SC-744
  Scenario: Editar perfil y teléfono
    Given un cliente con sesión
    When edita cumpleaños, correo y domicilio propios
    Then el CRM recibe los cambios válidos
    And cambiar teléfono o contraseña requiere la contraseña actual sin tomar otra identidad
    And revoca las sesiones anteriores y conserva el historial
    And un servicio indisponible impide mostrar el formulario como si estuviera operativo

  @BDD-SC-835
  Scenario: Contraseña exacta de 6 caracteres, compatibilidad previa y límite endurecido
    Given un visitante en el registro móvil del menú digital
    When captura una contraseña de menos o más de 6 caracteres
    Then el sistema la rechaza indicando que debe tener exactamente 6 dígitos o caracteres sin exponer el valor
    When se registra con exactamente 6 caracteres libres (letras, números o símbolos) y confirma la contraseña
    Then crea su cuenta y puede cambiar después su contraseña únicamente por otra de exactamente 6 caracteres
    And una cuenta previa con contraseña de 15 o más caracteres sigue pudiendo iniciar sesión y rotarla a 6 caracteres
    And tras 5 intentos en 15 minutos sobre el mismo teléfono el sexto intento se rechaza con límite alcanzado
```

## BDD-FEAT-162 CRM-ADMIN-001

```gherkin
@PRD-FR-309 @crm @admin @r3
Feature: Administración segura de clientes, contraseña móvil, eliminación y fusión

  @BDD-SC-838
  Scenario: Restablecer o crear contraseña móvil de 6 caracteres con confirmación y alcance
    Given un cliente activo en el directorio y un actor con permiso de administración o gerencia en su sucursal
    When restablece la contraseña móvil a exactamente 6 caracteres confirmando los últimos 4 dígitos del teléfono
    Then se almacena el hash, se crea y vincula identidad móvil si sólo existía teléfono sin duplicar cuentas, se limpia el throttle del teléfono, se revocan sesiones previas y se audita sin registrar la contraseña
    And se rechaza si la contraseña no tiene 6 caracteres, si los últimos 4 dígitos no coinciden, si el cliente está inactivo, si la identidad móvil pertenece a otro cliente o si el actor es Cajero, Líder, otro gerente de distinta sucursal o carece de alcance organizacional sobre clientes globales

  @BDD-SC-839
  Scenario: Eliminar cliente únicamente sin historial operativo ni rastro de acceso móvil
    Given un cliente sin pedidos ni intenciones públicas ni asignaciones de entrega y otro cliente con un pedido incluso cancelado
    When un actor autorizado solicita eliminar ambos clientes
    Then el cliente con historial es rechazado con 409 customer_has_history
    And el cliente sin historial se elimina junto con sus teléfonos, domicilios, perfil fiscal e identidad o sesiones móviles vinculadas generando auditoría customer.deleted

  @BDD-SC-840
  Scenario: Fusionar duplicados con vista previa, snapshots intactos y teléfonos de 10 dígitos
    Given dos clientes duplicados donde el teléfono se captura o busca con +52 o a 10 dígitos y existen pedidos históricos y perfiles móviles
    When el actor autorizado ejecuta la vista previa (dry_run) de fusión y luego confirma la fusión hacia el cliente destino activo
    Then la vista previa no modifica datos en base de datos
    And la fusión reasigna customer_id manteniendo intactos customer_snapshot, delivery_address_snapshot y customer_name_snapshot, conserva una única identidad móvil, no sobrescribe datos del destino ni mezcla años de cumpleaños parciales y deja auditoría customer.merged
    And crear o editar teléfonos guarda captured_number a 10 dígitos sin +52 permitiendo búsqueda por 10 dígitos o +52
```

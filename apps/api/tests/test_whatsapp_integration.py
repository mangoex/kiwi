# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-whatsapp-asistto-fixtures-v1
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from restaurant_os import models
from restaurant_os.auth import create_session_token
from restaurant_os.config import get_settings
from restaurant_os.database import get_session
from restaurant_os.integrations import WhatsAppAdapter
from restaurant_os.main import create_app
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

app = create_app()

ORGANIZATION_ID = "018f6f73-2d0a-74f0-8f1c-000000000001"
BRANCH_ID = "018f6f73-2d0a-74f0-8f1c-000000000002"
USER_ID = "018f6f73-2d0a-74f0-8f1c-000000000003"
ROLE_ID = "018f6f73-2d0a-74f0-8f1c-000000000004"
CUSTOMER_ID = "018f6f73-2d0a-74f0-8f1c-000000000005"
PHONE_ID = "018f6f73-2d0a-74f0-8f1c-000000000006"
PRODUCT_ID = "018f6f73-2d0a-74f0-8f1c-000000000007"


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    models.metadata.create_all(engine)
    SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)
    session = SessionFactory()

    # Seed base organization and branch
    now = datetime.now(timezone.utc)
    session.execute(
        models.organizations.insert().values(
            id=ORGANIZATION_ID,
            name="Kiwi Corporativo",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.legal_entities.insert().values(
            id=str(uuid.uuid4()),
            organization_id=ORGANIZATION_ID,
            name="Kiwi SA de CV",
            created_at=now,
            updated_at=now,
        )
    )
    legal_id = session.execute(models.legal_entities.select()).scalar_one()
    session.execute(
        models.business_units.insert().values(
            id=str(uuid.uuid4()),
            organization_id=ORGANIZATION_ID,
            legal_entity_id=legal_id,
            name="Kiwi Fast Food",
            code="KFF",
            unit_type="restaurant",
            created_at=now,
            updated_at=now,
        )
    )
    bu_id = session.execute(models.business_units.select()).scalar_one()
    session.execute(
        models.branches.insert().values(
            id=BRANCH_ID,
            organization_id=ORGANIZATION_ID,
            legal_entity_id=legal_id,
            business_unit_id=bu_id,
            name="Sucursal Principal",
            code="SUC01",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.users.insert().values(
            id=USER_ID,
            organization_id=ORGANIZATION_ID,
            email="admin@kiwi.com",
            display_name="Admin",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.roles.insert().values(
            id=ROLE_ID,
            organization_id=ORGANIZATION_ID,
            name="Dueño",
            scope="organization",
            created_at=now,
        )
    )
    session.execute(
        models.user_roles.insert().values(user_id=USER_ID, role_id=ROLE_ID, branch_id=BRANCH_ID)
    )
    for perm in ["admin.manage", "orders.read", "orders.create", "orders.manage"]:
        perm_id = str(uuid.uuid4())
        session.execute(
            models.permissions.insert().values(
                id=perm_id, code=perm, description=perm, created_at=now
            )
        )
        session.execute(
            models.role_permissions.insert().values(role_id=ROLE_ID, permission_id=perm_id)
        )

    # Seed product catalog
    cat_id = str(uuid.uuid4())
    session.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Hamburguesas",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.products.insert().values(
            id=PRODUCT_ID,
            organization_id=ORGANIZATION_ID,
            category_id=cat_id,
            name="Hamburguesa Clásica",
            sku="HAM-01",
            status="active",
            station="kitchen",
            created_at=now,
            updated_at=now,
        )
    )

    # Seed CRM customer with phone and address
    session.execute(
        models.customers.insert().values(
            id=CUSTOMER_ID,
            organization_id=ORGANIZATION_ID,
            name="Carlos Mendoza",
            email="carlos@example.com",
            customer_type="person",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.customer_phones.insert().values(
            id=PHONE_ID,
            customer_id=CUSTOMER_ID,
            captured_number="3312345678",
            normalized_number="3312345678",
            phone_type="mobile",
            is_primary=True,
            whatsapp_enabled=True,
            is_verified=True,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.customer_addresses.insert().values(
            id=str(uuid.uuid4()),
            customer_id=CUSTOMER_ID,
            alias="Casa",
            street="Av. Hidalgo",
            exterior_number="123",
            neighborhood="Americana",
            postal_code="44100",
            city="Guadalajara",
            municipality="Guadalajara",
            state="Jalisco",
            country="MX",
            references="Portón negro, timbre 2",
            is_default=True,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )

    session.commit()
    yield session
    session.close()


@pytest.fixture
def auth_headers():
    token = create_session_token({"sub": USER_ID}, get_settings().secret_key)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client(test_db):
    def override_get_session():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# TDD-TC-398: Autenticación de Webhook y Control de Idempotencia
# ---------------------------------------------------------------------------


def test_tc398_whatsapp_webhook_authentication_and_idempotency(client, test_db, auth_headers):
    secret = "asistto_test_secret_key_123"
    client.post(
        "/api/v1/integrations/whatsapp/config",
        json={
            "is_enabled": True,
            "webhook_secret": secret,
            "return_url": "https://asistto.humanio.ai/api/v1/meta/whatsapp/webhook/kiwi-return",
            "auto_accept": False,
        },
        headers=auth_headers,
    )

    order_payload = {
        "event_type": "NEW_ORDER",
        "order_id": "wa_order_tc398_abc",
        "display_id": "W001",
        "customer": {"name": "Carlos Mendoza", "phone": "3312345678"},
        "delivery_address": "Av. Hidalgo 123",
        "items": [
            {
                "item_id": "item_1",
                "name": "Hamburguesa Clásica",
                "quantity": 1,
                "unit_price_cents": 12000,
            }
        ],
        "total_cents": 12000,
        "currency": "MXN",
    }
    raw_body = json.dumps(order_payload).encode("utf-8")

    # 1. Invalid token / signature -> 401
    resp_invalid = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        content=raw_body,
        headers={"Authorization": "Bearer wrong_secret", "Content-Type": "application/json"},
    )
    assert resp_invalid.status_code == 401

    # 2. Valid bearer token -> 200
    resp_valid = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        content=raw_body,
        headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
    )
    assert resp_valid.status_code == 200
    data = resp_valid.json()
    assert data["status"] == "ok"
    assert data["result"]["status"] == "created"
    order_id = data["result"]["order_id"]

    # 3. Duplicate payload -> Idempotent already_processed
    resp_duplicate = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        content=raw_body,
        headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
    )
    assert resp_duplicate.status_code == 200
    dup_data = resp_duplicate.json()
    assert dup_data["result"]["status"] == "already_processed"
    assert dup_data["result"]["order_id"] == order_id


# ---------------------------------------------------------------------------
# TDD-TC-399: Identificación del Cliente, Dirección y Favoritos
# ---------------------------------------------------------------------------


def test_tc399_customer_identification_and_address_lookup(test_db):
    adapter = WhatsAppAdapter()

    # Match by 10-digit national number
    customer = adapter.lookup_customer(test_db, ORGANIZATION_ID, "3312345678")
    assert customer is not None
    assert customer["found"] is True
    assert customer["name"] == "Carlos Mendoza"
    assert len(customer["addresses"]) > 0
    assert "Hidalgo" in customer["addresses"][0]["street"]

    # Match by E.164 international format (+52 1 33 1234 5678 or +52 33 1234 5678)
    customer_intl = adapter.lookup_customer(test_db, ORGANIZATION_ID, "+523312345678")
    assert customer_intl is not None
    assert customer_intl["found"] is True
    assert customer_intl["customer_id"] == CUSTOMER_ID

    # Non-existent customer -> returns found: False without error
    unknown = adapter.lookup_customer(test_db, ORGANIZATION_ID, "5500000000")
    assert unknown is not None
    assert unknown["found"] is False


# ---------------------------------------------------------------------------
# TDD-TC-400: Persistencia de Orden de WhatsApp con Caja Cerrada
# ---------------------------------------------------------------------------


def test_tc400_whatsapp_order_persistence_with_closed_shift(client, test_db, auth_headers):
    # Setup mapping of WA to main branch
    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": BRANCH_ID, "external_store_id": "wa_branch_01", "is_active": True},
        headers=auth_headers,
    )

    # Disable auto_accept so it stays PENDING
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False},
        headers=auth_headers,
    )
    secret = cfg_resp.json().get("webhook_secret")

    # Simulate WhatsApp order webhook
    payload = {
        "event_type": "NEW_ORDER",
        "order_id": "wa_order_shift_closed_101",
        "display_id": "W101",
        "store_id": "wa_branch_01",
        "customer": {"name": "Carlos Mendoza", "phone": "3312345678"},
        "delivery_address": "Av. Hidalgo 123",
        "delivery_notes": "Dejar con el portero",
        "items": [
            {
                "item_id": "item_1",
                "name": "Hamburguesa Clásica",
                "quantity": 2,
                "unit_price_cents": 12000,
            }
        ],
        "total_cents": 24000,
        "currency": "MXN",
    }

    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    res_data = resp.json()["result"]
    assert res_data["status"] == "created"
    order_id = res_data["order_id"]

    # Verify order in DB: cash_shift_id is None, channel is WHATSAPP, branch_id is BRANCH_ID
    order_row = (
        test_db.execute(models.orders.select().where(models.orders.c.id == order_id))
        .mappings()
        .first()
    )
    assert order_row is not None
    assert order_row["cash_shift_id"] is None
    assert order_row["channel"] == "WHATSAPP"
    assert order_row["branch_id"] == BRANCH_ID
    assert order_row["status"] == "PENDING"
    assert order_row["customer_id"] == CUSTOMER_ID

    # Verify POS list includes this order
    pos_resp = client.get(
        f"/api/v1/pos/whatsapp/orders?branch_id={BRANCH_ID}",
        headers=auth_headers,
    )
    assert pos_resp.status_code == 200
    pos_orders = pos_resp.json()
    assert any(o["id"] == order_id for o in pos_orders)


# ---------------------------------------------------------------------------
# TDD-TC-401: Configuración en Administrador y Master Prompt
# ---------------------------------------------------------------------------


def test_tc401_whatsapp_admin_config_and_outbound_dispatch(client, test_db, auth_headers):
    # Save config with master_prompt and return_url
    prompt_text = (
        "Eres el sommelier virtual de Kiwi. Conoce a Carlos, "
        "recomiéndale sus hamburguesas favoritas."
    )
    return_url = "https://asistto.humanio.ai/api/v1/meta/whatsapp/webhook/kiwi-return"

    put_resp = client.put(
        "/api/v1/integrations/whatsapp/config",
        json={
            "is_enabled": True,
            "environment": "production",
            "client_id": "asistto_waba_123",
            "webhook_secret": "my_secret_token",
            "return_url": return_url,
            "master_prompt": prompt_text,
            "auto_accept": False,
        },
        headers=auth_headers,
    )
    assert put_resp.status_code == 200

    # Retrieve config
    get_resp = client.get("/api/v1/integrations/whatsapp/config", headers=auth_headers)
    assert get_resp.status_code == 200
    cfg = get_resp.json()
    assert cfg["is_enabled"] is True
    assert cfg["return_url"] == return_url
    assert cfg["master_prompt"] == prompt_text
    assert cfg["client_id"] == "asistto_waba_123"

    # Test outgoing dispatch with adapter
    adapter = WhatsAppAdapter()
    sent = adapter.dispatch_outgoing_response(
        return_url="https://mock.localhost/return",
        outgoing_secret="test_token",
        recipient_phone="3312345678",
        message_text="¡Hola Carlos! Tu pedido ha sido recibido.",
    )
    assert sent is True


# ---------------------------------------------------------------------------
# TDD-TC-402: Autogeneración, Preservación y Regeneración de Webhook Secret
# ---------------------------------------------------------------------------


def test_tc402_whatsapp_autogenerate_and_regenerate_webhook_secret(client, test_db, auth_headers):
    # 1. Al consultar configuración por primera vez sin registro en base de datos,
    # debe autogenerar un webhook_secret válido que comience con 'whsec_'
    get_resp = client.get("/api/v1/integrations/whatsapp/config", headers=auth_headers)
    assert get_resp.status_code == 200
    cfg1 = get_resp.json()
    secret1 = cfg1.get("webhook_secret")
    assert secret1 is not None
    assert secret1.startswith("whsec_")
    assert len(secret1) > 10

    # 2. Al guardar la configuración sin modificar el webhook_secret (o enviando string vacío),
    # el secreto existente debe preservarse y no borrarse ni quedar en blanco.
    put_resp = client.put(
        "/api/v1/integrations/whatsapp/config",
        json={
            "is_enabled": True,
            "environment": "production",
            "client_id": "phone_12345",
            "webhook_secret": "",  # Formulario enviado sin tocar secreto
            "master_prompt": "Prompt de prueba",
        },
        headers=auth_headers,
    )
    assert put_resp.status_code == 200
    cfg2 = put_resp.json()
    assert cfg2.get("webhook_secret") == secret1
    assert cfg2.get("is_enabled") is True

    # 3. Al llamar al endpoint de regeneración explícita, debe generar un nuevo secreto con 'whsec_'
    # diferente al anterior y persistirlo en la base de datos.
    regen_resp = client.post(
        "/api/v1/integrations/whatsapp/regenerate-secret",
        headers=auth_headers,
    )
    assert regen_resp.status_code == 200
    regen_data = regen_resp.json()
    secret2 = regen_data["webhook_secret"]
    assert secret2.startswith("whsec_")
    assert secret2 != secret1

    # Verificar que al volver a consultar la configuración persista el nuevo secreto
    get_resp_after = client.get("/api/v1/integrations/whatsapp/config", headers=auth_headers)
    assert get_resp_after.status_code == 200
    assert get_resp_after.json()["webhook_secret"] == secret2


# ---------------------------------------------------------------------------
# TDD-TC-403: Verificación GET de Meta / Asistto y Compatibilidad Dual de Rutas
# ---------------------------------------------------------------------------


def test_tc403_meta_webhook_get_verification_and_dual_routing(client, test_db, auth_headers):
    # Configure webhook secret
    secret = "whsec_meta_handshake_secret_123"
    client.put(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "webhook_secret": secret},
        headers=auth_headers,
    )

    challenge_val = "1158201444983271"

    # 1. GET con /api/v1 y token correcto -> 200 con challenge en texto plano
    resp_api = client.get(
        f"/api/v1/integrations/whatsapp/webhook?hub.mode=subscribe&hub.challenge={challenge_val}&hub.verify_token={secret}"
    )
    assert resp_api.status_code == 200
    assert resp_api.text == challenge_val

    # 2. GET con /v1 (ruta de compatibilidad sin /api) -> 200 con challenge en texto plano
    resp_v1 = client.get(
        f"/v1/integrations/whatsapp/webhook?hub.mode=subscribe&hub.challenge={challenge_val}&hub.verify_token={secret}"
    )
    assert resp_v1.status_code == 200
    assert resp_v1.text == challenge_val

    # 3. GET con token incorrecto -> 403 Forbidden
    resp_forbidden = client.get(
        f"/api/v1/integrations/whatsapp/webhook?hub.mode=subscribe&hub.challenge={challenge_val}&hub.verify_token=wrong_token"
    )
    assert resp_forbidden.status_code == 403


# ---------------------------------------------------------------------------
# TDD-TC-404: Respuesta Conversacional Inteligente y Despacho Saliente
# ---------------------------------------------------------------------------


def test_tc404_conversational_message_reply_and_outbound_dispatch(client, test_db, auth_headers):
    secret = "whsec_convo_secret_999"
    client.put(
        "/api/v1/integrations/whatsapp/config",
        json={
            "is_enabled": True,
            "webhook_secret": secret,
            "return_url": "https://mock.localhost/return-asistto",
            "client_secret": "asistto_bearer_outbound",
            "master_prompt": (
                "Eres el asistente saludable de Kiwi. Saluda a Carlos y recomienda ensaladas."
            ),
        },
        headers=auth_headers,
    )

    # 1. Mensaje de Carlos Mendoza pidiendo opciones
    msg_payload = {
        "event": "message",
        "from": "3312345678",
        "message": "Hola, qué opciones tienen?",
    }
    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=msg_payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["event_type"] == "MESSAGE"
    assert data["customer"]["found"] is True
    assert data["customer"]["name"] == "Carlos Mendoza"
    assert data["reply"] is not None
    assert "Carlos" in data["reply"]
    assert "Kiwi" in data["reply"]
    assert data["dispatched"] is True

    # 2. Mensaje enviado a la ruta de compatibilidad /v1/...
    resp_v1 = client.post(
        "/v1/integrations/whatsapp/webhook",
        json=msg_payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp_v1.status_code == 200
    data_v1 = resp_v1.json()
    assert data_v1["status"] == "ok"
    assert data_v1["customer"]["found"] is True

    # 3. Formato anidado de Meta Cloud API con mensaje
    meta_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba_1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "contacts": [{"wa_id": "3312345678", "profile": {"name": "Carlos"}}],
                            "messages": [
                                {
                                    "from": "3312345678",
                                    "id": "wamid.HBgL",
                                    "text": {"body": "Menú por favor"},
                                    "type": "text",
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    resp_meta = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=meta_payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp_meta.status_code == 200
    meta_data = resp_meta.json()
    assert meta_data["status"] == "ok"
    assert "Menú" in meta_data["reply"] or "Kiwi" in meta_data["reply"]

    # 4. Notificación de entrega / lectura de Meta (statuses) no debe reaccionar ni fallar
    status_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba_1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "statuses": [
                                {
                                    "id": "wamid.HBgL",
                                    "status": "delivered",
                                    "recipient_id": "3312345678",
                                }
                            ]
                        },
                    }
                ],
            }
        ],
    }
    resp_status = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=status_payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp_status.status_code == 200
    assert resp_status.json()["event_type"] == "STATUS_RECEIPT"


# ---------------------------------------------------------------------------
# TDD-TC-405: Interpolación de Variables en Tiempo de Ejecución
# ---------------------------------------------------------------------------


def test_tc405_master_prompt_interpolation_and_live_db_context(client, test_db, auth_headers):
    now = datetime.now(timezone.utc)
    # Seed official price for Hamburguesa Clásica ($145.00 MXN = 14500 cents)
    test_db.execute(
        models.price_versions.insert().values(
            id=str(uuid.uuid4()),
            organization_id=ORGANIZATION_ID,
            product_id=PRODUCT_ID,
            price_cents=14500,
            currency="MXN",
            valid_from=now,
            valid_to=None,
            created_at=now,
        )
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    ctx = adapter.build_runtime_context(
        session=test_db,
        organization_id=ORGANIZATION_ID,
        sender_phone="5213312345678",
        payload={"from": "5213312345678", "message": "Qué tienen en el menú?"},
        default_prep_time_minutes=25,
    )

    assert ctx["customer_found"] is True
    assert ctx["customer_name"] == "Carlos Mendoza"
    assert "Av. Hidalgo #123" in ctx["delivery_address"]
    assert "Hamburguesa Clásica — $145.00 MXN" in ctx["menu_items"]
    assert "Sucursal Principal (SUC01)" in ctx["branches"]

    raw_prompt = (
        "Hola {customer_name}, tu dirección es {delivery_address}. "
        "Menú: {menu_items}. Favoritos: {favorite_dishes}. "
        "Sucursales: {active_branch}. Tiempo: {default_prep_time_minutes} min."
    )
    rendered = adapter.render_system_prompt(
        system_prompt=raw_prompt,
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        context=ctx,
    )

    assert "{customer_name}" not in rendered
    assert "{menu_items}" not in rendered
    assert "{delivery_address}" not in rendered
    assert "{favorite_dishes}" not in rendered
    assert "{active_branch}" not in rendered
    assert "{default_prep_time_minutes}" not in rendered
    assert "Carlos Mendoza" in rendered
    assert "$145.00 MXN" in rendered
    assert "Sucursal Principal" in rendered


# ---------------------------------------------------------------------------
# TDD-TC-406: Endpoint de Agente Asistto / GrokBot para WhatsApp
# ---------------------------------------------------------------------------


def test_tc406_asistto_agent_webhook_get_handshake(client):
    # 1. Verification challenge
    resp = client.get("/api/v1/integrations/asistto/agent-webhook?hub.challenge=test_challenge_123")
    assert resp.status_code == 200
    assert resp.text == "test_challenge_123"

    # 2. Ping without challenge
    resp_ping = client.get("/api/v1/integrations/asistto/agent-webhook")
    assert resp_ping.status_code == 200
    data = resp_ping.json()
    assert data["ok"] is True
    assert data["status"] == "active"

    # 3. GrokBot alias and /v1 compatibility route
    resp_grok = client.get("/v1/integrations/grokbot/agent-webhook?challenge=grok_456")
    assert resp_grok.status_code == 200
    assert resp_grok.text == "grok_456"


def test_tc406_asistto_agent_webhook_admin_queries(client, test_db, auth_headers):
    # Configure return_url in WHATSAPP config
    client.put(
        "/api/v1/integrations/whatsapp/config",
        json={
            "is_enabled": True,
            "return_url": "https://mock.localhost/webhooks/grok/212",
        },
        headers=auth_headers,
    )

    # 1. Query for cash registers / status
    cash_query = {
        "message": "¿Qué cajas están abiertas actualmente?",
        "from": "526672013019",
        "return_url": "https://mock.localhost/webhooks/grok/212",
    }
    resp = client.post("/api/v1/integrations/asistto/agent-webhook", json=cash_query)
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["ok"] is True
    assert res_data["status"] == "ok"
    assert res_data["reply"] is not None
    assert "caja" in res_data["reply"].lower()
    assert res_data["sender"] == "526672013019"
    assert "get_cash_status" in res_data["tools_used"]
    assert res_data["dispatched"] is True

    # 2. Query for inventory thresholds via /grokbot alias and Meta payload format
    meta_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "526672013019",
                                    "text": {"body": "¿Cuáles son los umbrales de insumos?"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    resp_meta = client.post("/api/v1/integrations/grokbot/agent-webhook", json=meta_payload)
    assert resp_meta.status_code == 200
    meta_data = resp_meta.json()
    assert meta_data["ok"] is True
    assert meta_data["reply"] is not None
    assert meta_data["sender"] == "526672013019"
    assert "get_inventory_stock_and_thresholds" in meta_data["tools_used"]

    # 3. Compatibility route /v1/integrations/asistto/agent-webhook
    v1_resp = client.post(
        "/v1/integrations/asistto/agent-webhook",
        json={"prompt": "Ventas de hoy", "phone": "526672013019"},
    )
    assert v1_resp.status_code == 200
    v1_data = v1_resp.json()
    assert v1_data["ok"] is True
    assert "get_sales_performance" in v1_data["tools_used"]

    # 4. Empty ping handling
    empty_resp = client.post("/api/v1/integrations/asistto/agent-webhook", json={})
    assert empty_resp.status_code == 200
    assert empty_resp.json()["status"] == "acknowledged"

    # 5. Verify webhook log was written
    logs = list(
        test_db.execute(
            models.integration_webhook_logs.select().where(
                models.integration_webhook_logs.c.event_type == "asistto_agent_query"
            )
        ).mappings().all()
    )
    assert len(logs) >= 3
    assert any(log["payload_raw"]["sender_phone"] == "526672013019" for log in logs)


def test_whatsapp_ai_context_includes_variations_and_asks_for_them(test_db):
    from decimal import Decimal

    now = datetime.now(timezone.utc)
    cat_id = str(uuid.uuid4())
    prod_id = str(uuid.uuid4())
    unit_id = str(uuid.uuid4())
    inv_item_id = str(uuid.uuid4())
    direct_group_id = str(uuid.uuid4())
    shared_set_id = str(uuid.uuid4())
    shared_group_id = str(uuid.uuid4())
    variation_id = str(uuid.uuid4())
    comment_id = str(uuid.uuid4())

    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Ensaladas",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.products.insert().values(
            id=prod_id,
            organization_id=ORGANIZATION_ID,
            category_id=cat_id,
            name="Ensalada Kiwi",
            sku="ENS-001",
            description="Mix de lechugas y toppings",
            station="kitchen",
            catalog_scope="organization",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.price_versions.insert().values(
            id=str(uuid.uuid4()),
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            price_cents=14500,
            valid_from=now,
            valid_to=None,
            created_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=direct_group_id,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Aderezo",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=1,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=str(uuid.uuid4()),
            group_id=direct_group_id,
            name="César",
            kitchen_text="César",
            effect_type="addon",
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=str(uuid.uuid4()),
            group_id=direct_group_id,
            name="Ranch",
            kitchen_text="Ranch",
            effect_type="addon",
            price_delta_cents=1500,
            display_order=2,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_sets.insert().values(
            id=shared_set_id,
            organization_id=ORGANIZATION_ID,
            name="Set Proteínas",
            station="kitchen",
            updated_by=USER_ID,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_set_products.insert().values(
            modifier_set_id=shared_set_id,
            product_id=prod_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=shared_group_id,
            organization_id=ORGANIZATION_ID,
            modifier_set_id=shared_set_id,
            name="Proteína",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=1,
            display_order=2,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=str(uuid.uuid4()),
            group_id=shared_group_id,
            name="Pollo a la plancha",
            kitchen_text="Pollo a la plancha",
            effect_type="addon",
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.inventory_units.insert().values(
            id=unit_id,
            organization_id=ORGANIZATION_ID,
            code="KG",
            name="Kilogramo",
            precision_scale=3,
            created_at=now,
        )
    )
    test_db.execute(
        models.inventory_items.insert().values(
            id=inv_item_id,
            organization_id=ORGANIZATION_ID,
            name="Aguacate",
            sku="INS-AGU",
            item_type="ingredient",
            base_unit_id=unit_id,
            catalog_scope="organization",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.ingredient_variations.insert().values(
            id=variation_id,
            organization_id=ORGANIZATION_ID,
            inventory_item_id=inv_item_id,
            add_label="Aguacate extra",
            remove_label="Sin aguacate",
            portion_quantity=Decimal("0.050000"),
            sale_price_cents=2500,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.ingredient_variation_products.insert().values(
            id=str(uuid.uuid4()),
            variation_id=variation_id,
            product_id=prod_id,
            allow_add=True,
            allow_remove=True,
            add_quantity=Decimal("0.050000"),
            remove_quantity=Decimal("0.050000"),
            charge_additional=True,
            add_price_delta_cents=2500,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.order_comment_presets.insert().values(
            id=comment_id,
            organization_id=ORGANIZATION_ID,
            text="Aderezo aparte",
            text_normalized="aderezo aparte",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.order_comment_products.insert().values(
            id=str(uuid.uuid4()),
            comment_preset_id=comment_id,
            product_id=prod_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    ctx = adapter.build_runtime_context(test_db, ORGANIZATION_ID, "6671234567")
    menu = ctx["menu_items"]
    assert "Ensalada Kiwi" in menu
    assert "Aderezo [OBLIGATORIO" in menu
    assert "César" in menu
    assert "Ranch (+$15.00)" in menu
    assert "Proteína [OBLIGATORIO" in menu
    assert "Pollo a la plancha" in menu
    assert "+Aguacate extra (+$25.00)" in menu
    assert "Sin aguacate" in menu
    assert "Aderezo aparte" in menu

    rendered = adapter.render_system_prompt(
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=menu,
        context=ctx,
    )
    assert "OBLIGATORIAS" in rendered
    assert "preguntar" in rendered.lower()


def test_tc496_whatsapp_branch_schedules_closed_notice_and_la_primavera(test_db):
    from types import SimpleNamespace

    from restaurant_os.branch_schedule import upsert_branch_operating_hours

    now = datetime.now(timezone.utc)
    legal_id = test_db.execute(models.legal_entities.select()).scalar_one()
    bu_id = test_db.execute(models.business_units.select()).scalar_one()
    primavera_id = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"

    # Keep BRANCH_ID with table default timezone (must default to America/Mazatlan UTC-7)
    test_db.execute(
        models.branches.insert().values(
            id=primavera_id,
            organization_id=ORGANIZATION_ID,
            legal_entity_id=legal_id,
            business_unit_id=bu_id,
            name="La Primavera",
            code="SUC06",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    primavera_hours = [
        {"day_of_week": day, "is_open": True, "open_time": "08:00", "close_time": "16:00"}
        for day in range(7)
    ]
    upsert_branch_operating_hours(
        test_db,
        organization_id=ORGANIZATION_ID,
        branch_id=primavera_id,
        hours=primavera_hours,
        now=now,
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    dummy_settings = SimpleNamespace(
        openrouter_api_key=None,
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="google/gemini-3.1-flash-lite",
    )

    # Boundary check UTC-7 (America/Mazatlan) vs UTC-6 (America/Chihuahua):
    # 2026-12-03 00:30 UTC is Wednesday 17:30 in America/Mazatlan (18:30 in America/Chihuahua).
    # Sucursal Principal (07:00-18:00) must be ABIERTA at 17:30, La Primavera (08:00-16:00) CERRADA.
    wed_1730_mazatlan_utc = datetime(2026, 12, 3, 0, 30, tzinfo=timezone.utc)
    ctx_boundary = adapter.build_runtime_context(
        test_db,
        ORGANIZATION_ID,
        "6671234567",
        now_utc=wed_1730_mazatlan_utc,
    )
    branches_boundary = ctx_boundary["branches"]
    principal_boundary_line = next(
        line for line in branches_boundary.splitlines() if "Sucursal Principal (SUC01)" in line
    )
    primavera_boundary_line = next(
        line for line in branches_boundary.splitlines() if "La Primavera (SUC06)" in line
    )
    assert "Estado: ABIERTA ahora (Miércoles 17:30)" in principal_boundary_line
    assert (
        "Estado: CERRADA en este momento (Miércoles 17:30, abre mañana a las 08:00)"
    ) in primavera_boundary_line

    # Wednesday 2026-12-02 20:00 America/Mazatlan (UTC-7) -> 2026-12-03 03:00 UTC
    # Both branches are closed
    wed_night_utc = datetime(2026, 12, 3, 3, 0, tzinfo=timezone.utc)
    ctx_wed = adapter.build_runtime_context(
        test_db,
        ORGANIZATION_ID,
        "6671234567",
        now_utc=wed_night_utc,
    )
    rendered_wed = adapter.render_system_prompt(
        system_prompt="",
        customer_name=ctx_wed["customer_name"],
        menu_items=ctx_wed["menu_items"],
        context=ctx_wed,
    )
    assert "CERRADA" in rendered_wed
    assert "en cuanto abran" in rendered_wed.lower()
    assert "08:00" in rendered_wed and "16:00" in rendered_wed

    # Fallback precedence & singular verb checks:
    # At sunday_morning_utc, La Primavera is ABIERTA while Sucursal Principal (SOLO CONSULTA)
    # is CERRADA. The bot must NOT promise pending closed-order capture for Sucursal Principal,
    # while still clarifying WhatsApp ordering is exclusively for La Primavera.
    sunday_morning_utc = datetime(2026, 11, 29, 17, 0, tzinfo=timezone.utc)
    ctx_sun_default = adapter.build_runtime_context(
        test_db,
        ORGANIZATION_ID,
        "6671234567",
        now_utc=sunday_morning_utc,
    )
    for query in (
        "Hola, ¿cuáles son sus horarios?",
        "Buenas tardes, ¿a qué hora cierra la sucursal Centro?",
        "¿A qué hora abre hoy?",
    ):
        reply = adapter.generate_ai_reply(
            incoming_text=query,
            system_prompt="",
            customer_name=ctx_sun_default["customer_name"],
            menu_items=ctx_sun_default["menu_items"],
            settings=dummy_settings,
            context=ctx_sun_default,
        )
        assert "⏰ *Horarios de Atención Kiwi:*" in reply
        assert "Sucursal Principal" in reply
        assert "La Primavera" in reply
        assert "08:00 - 16:00" in reply
        assert "en cuanto abran" not in reply
        assert "La Primavera" in reply and "únicamente" in reply.lower()

    # When La Primavera is CERRADA (ctx_boundary: Wed 17:30 Mazatlan), closed-order notice applies
    reply_closed = adapter.generate_ai_reply(
        incoming_text="Hola, ¿cuáles son sus horarios?",
        system_prompt="",
        customer_name=ctx_boundary["customer_name"],
        menu_items=ctx_boundary["menu_items"],
        settings=dummy_settings,
        context=ctx_boundary,
    )
    assert "en cuanto abran" in reply_closed
    assert "La Primavera" in reply_closed

    pure_greeting = adapter.generate_ai_reply(
        incoming_text="Hola, buenas tardes",
        system_prompt="",
        customer_name=ctx_sun_default["customer_name"],
        menu_items=ctx_sun_default["menu_items"],
        settings=dummy_settings,
        context=ctx_sun_default,
    )
    assert "⏰ *Horarios de Atención Kiwi:*" not in pure_greeting
    assert "Kiwi - Comida Saludable" in pure_greeting

    pure_menu = adapter.generate_ai_reply(
        incoming_text="Hola, qué opciones tienen?",
        system_prompt="",
        customer_name=ctx_sun_default["customer_name"],
        menu_items=ctx_sun_default["menu_items"],
        settings=dummy_settings,
        context=ctx_sun_default,
    )
    assert "⏰ *Horarios de Atención Kiwi:*" not in pure_menu
    assert "Menú Saludable de Kiwi" in pure_menu

    # Single source of truth check: updating La Primavera in DB updates WhatsApp context
    updated_primavera_hours = [
        {"day_of_week": day, "is_open": True, "open_time": "09:00", "close_time": "15:00"}
        for day in range(6)
    ] + [{"day_of_week": 6, "is_open": False, "open_time": None, "close_time": None}]
    upsert_branch_operating_hours(
        test_db,
        organization_id=ORGANIZATION_ID,
        branch_id=primavera_id,
        hours=updated_primavera_hours,
        now=now,
    )
    test_db.commit()

    ctx_sun_updated = adapter.build_runtime_context(
        test_db,
        ORGANIZATION_ID,
        "6671234567",
        now_utc=sunday_morning_utc,
    )
    branches_sun_updated = ctx_sun_updated["branches"]
    primavera_line = next(
        line for line in branches_sun_updated.splitlines() if "La Primavera" in line
    )
    assert "CERRADA en este momento (Domingo 10:00" in primavera_line
    assert "09:00 - 15:00" in primavera_line
    assert "Domingo: Cerrado" in primavera_line
    assert "08:00 - 16:00" not in primavera_line


def test_tc496b_whatsapp_order_persists_in_pos_even_when_branch_closed(
    client, test_db, auth_headers
):
    now = datetime.now(timezone.utc)
    legal_id = test_db.execute(models.legal_entities.select()).scalar_one()
    bu_id = test_db.execute(models.business_units.select()).scalar_one()
    primavera_id = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"

    test_db.execute(
        models.branches.insert().values(
            id=primavera_id,
            organization_id=ORGANIZATION_ID,
            legal_entity_id=legal_id,
            business_unit_id=bu_id,
            name="La Primavera",
            code="SUC06",
            timezone="America/Mazatlan",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    # Mark all 7 days as closed in branch_operating_hours and ensure 0 open cash shifts
    for day in range(7):
        test_db.execute(
            models.branch_operating_hours.insert().values(
                branch_id=primavera_id,
                day_of_week=day,
                organization_id=ORGANIZATION_ID,
                is_open=False,
                open_time=None,
                close_time=None,
                updated_at=now,
            )
        )
    test_db.commit()

    # Map WhatsApp store to La Primavera and enable integration (auto_accept=False)
    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": primavera_id, "external_store_id": "wa_primavera", "is_active": True},
        headers=auth_headers,
    )
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False},
        headers=auth_headers,
    )
    secret = cfg_resp.json().get("webhook_secret")

    order_payload = {
        "event_type": "NEW_ORDER",
        "order_id": "wa_order_closed_primavera_001",
        "display_id": "W901",
        "external_store_id": "wa_primavera",
        "customer": {"name": "Carlos Mendoza", "phone": "3312345678"},
        "delivery_address": "Calle Industrial 6 #37",
        "items": [
            {
                "item_id": "item_1",
                "name": "Hamburguesa Clásica",
                "quantity": 1,
                "unit_price_cents": 12000,
            }
        ],
        "total_cents": 12000,
        "currency": "MXN",
    }

    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=order_payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    res_data = resp.json()["result"]
    assert res_data["status"] == "created"
    order_id = res_data["order_id"]

    order_row = (
        test_db.execute(models.orders.select().where(models.orders.c.id == order_id))
        .mappings()
        .first()
    )
    assert order_row is not None
    assert order_row["branch_id"] == primavera_id
    assert order_row["channel"] == "WHATSAPP"
    assert order_row["status"] == "PENDING"
    assert order_row["cash_shift_id"] is None

    pos_resp = client.get(
        f"/api/v1/pos/whatsapp/orders?branch_id={primavera_id}",
        headers=auth_headers,
    )
    assert pos_resp.status_code == 200
    assert any(o["id"] == order_id and o["status"] == "PENDING" for o in pos_resp.json())


def test_tc496c_whatsapp_launch_scope_info_all_branches_orders_only_la_primavera(test_db):
    from types import SimpleNamespace

    from restaurant_os.branch_schedule import upsert_branch_operating_hours

    now = datetime.now(timezone.utc)
    legal_id = test_db.execute(models.legal_entities.select()).scalar_one()
    bu_id = test_db.execute(models.business_units.select()).scalar_one()
    primavera_id = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"

    test_db.execute(
        models.branches.update()
        .where(models.branches.c.id == BRANCH_ID)
        .values(
            street="Av. Álvaro Obregón",
            exterior_number="420",
            interior_number="B",
            neighborhood="Centro",
            city="Culiacán",
            cross_streets="Entre Rosales y Escobedo",
            phone="6677123456",
            updated_at=now,
        )
    )
    test_db.execute(
        models.branches.insert().values(
            id=primavera_id,
            organization_id=ORGANIZATION_ID,
            legal_entity_id=legal_id,
            business_unit_id=bu_id,
            name="La Primavera",
            code="SUC06",
            street="Paseo de los Olivos",
            exterior_number="100",
            neighborhood="La Primavera",
            city="Culiacán",
            cross_streets="Junto a plaza",
            phone=None,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    primavera_hours = [
        {"day_of_week": day, "is_open": True, "open_time": "08:00", "close_time": "16:00"}
        for day in range(7)
    ]
    upsert_branch_operating_hours(
        test_db,
        organization_id=ORGANIZATION_ID,
        branch_id=primavera_id,
        hours=primavera_hours,
        now=now,
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    dummy_settings = SimpleNamespace(
        openrouter_api_key=None,
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="google/gemini-3.1-flash-lite",
    )

    # Wednesday 2026-12-02 17:30 Mazatlan -> Sucursal Principal ABIERTA, La Primavera CERRADA
    wed_1730_mazatlan_utc = datetime(2026, 12, 3, 0, 30, tzinfo=timezone.utc)
    ctx = adapter.build_runtime_context(
        test_db,
        ORGANIZATION_ID,
        "6671234567",
        now_utc=wed_1730_mazatlan_utc,
    )

    assert ctx["order_branch_name"] == "La Primavera"
    assert ctx["order_branch_closed"] is True

    principal_line = next(
        line for line in ctx["branches"].splitlines() if "Sucursal Principal (SUC01)" in line
    )
    primavera_line = next(
        line for line in ctx["branches"].splitlines() if "La Primavera (SUC06)" in line
    )
    assert "Int. B" in principal_line
    assert "(Entre Rosales y Escobedo)" in principal_line
    assert "Tel: 6677123456" in principal_line
    assert "Pedidos por WhatsApp: SOLO CONSULTA" in principal_line

    assert "(Junto a plaza)" in primavera_line
    assert "Tel: No registrado" in primavera_line
    assert "Pedidos por WhatsApp: DISPONIBLE" in primavera_line

    rendered = adapter.render_system_prompt(
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        context=ctx,
    )
    assert "REGLAS DE COBERTURA DE PEDIDOS POR WHATSAPP (LANZAMIENTO)" in rendered
    assert "ubicación" in rendered.lower()
    assert "teléfono" in rendered.lower()
    assert "Tel: No registrado" in rendered
    assert "La Primavera" in rendered
    assert "SOLO CONSULTA" in rendered
    assert "REGLAS DE HORARIOS Y SUCURSAL CERRADA" in rendered
    closed_section = rendered.split("REGLAS DE HORARIOS Y SUCURSAL CERRADA:")[1].split(
        "REGLAS DE VARIACIONES"
    )[0]
    assert "La Primavera" in closed_section

    # 1. Location & phone inquiry
    location_reply = adapter.generate_ai_reply(
        incoming_text="¿Cuál es la ubicación y teléfono de la sucursal Principal?",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "Sucursal Principal (SUC01)" in location_reply
    assert "Entre Rosales y Escobedo" in location_reply
    assert "6677123456" in location_reply
    assert "La Primavera (SUC06)" in location_reply
    assert "Junto a plaza" in location_reply
    assert "No registrado" in location_reply
    assert "08:00 - 16:00" in location_reply
    assert "únicamente" in location_reply.lower() and "La Primavera" in location_reply

    # 2. Order attempt targeting another branch
    other_branch_order_reply = adapter.generate_ai_reply(
        incoming_text="Quiero pedir una ensalada para sucursal Principal",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "Sucursal Principal (SUC01)" in other_branch_order_reply
    assert "La Primavera" in other_branch_order_reply
    assert "únicamente" in other_branch_order_reply.lower()

    # 3. General order intent without branch
    general_order_reply = adapter.generate_ai_reply(
        incoming_text="Quiero ordenar una ensalada fresca",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "La Primavera" in general_order_reply
    assert "únicamente" in general_order_reply.lower()
    assert "¿en qué sucursal" not in general_order_reply.lower()

    # 4. Menu inquiry
    menu_reply = adapter.generate_ai_reply(
        incoming_text="¿Qué opciones tienen en el menú?",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "Menú Saludable de Kiwi" in menu_reply
    assert "La Primavera" in menu_reply
    assert "únicamente" in menu_reply.lower()

    # 5. Greeting
    greeting_reply = adapter.generate_ai_reply(
        incoming_text="Hola, buenas tardes",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "ubicación" in greeting_reply.lower()
    assert "teléfono" in greeting_reply.lower()
    assert "horarios" in greeting_reply.lower()
    assert "La Primavera" in greeting_reply
    assert "únicamente" in greeting_reply.lower()

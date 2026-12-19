# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-whatsapp-asistto-fixtures-v1
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import sqlalchemy as sa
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


# ---------------------------------------------------------------------------
# TDD-TC-505: Cobertura completa de modificadores en KiwiBot y validación
# ---------------------------------------------------------------------------


def _seed_primavera_branch(test_db, now: datetime) -> str:
    legal_id = test_db.execute(models.legal_entities.select()).scalar_one()
    bu_id = test_db.execute(models.business_units.select()).scalar_one()
    primavera_id = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"
    existing = test_db.execute(
        models.branches.select().where(models.branches.c.id == primavera_id)
    ).first()
    if not existing:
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
    return primavera_id


def test_tc505a_whatsapp_context_applies_branch_overrides_excludes_legacy_and_includes_nested_component_modifiers(  # noqa: E501
    test_db,
):
    from decimal import Decimal

    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_baguettes_id = str(uuid.uuid4())
    cat_combos_id = str(uuid.uuid4())
    baguette_id = str(uuid.uuid4())
    combo_id = str(uuid.uuid4())

    for cid, cname, order in (
        (cat_baguettes_id, "Baguettes", 1),
        (cat_combos_id, "Combos", 2),
    ):
        test_db.execute(
            models.product_categories.insert().values(
                id=cid,
                organization_id=ORGANIZATION_ID,
                name=cname,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

    for pid, cid, pname, sku, price in (
        (baguette_id, cat_baguettes_id, "Baguette de Pollo", "BAG-POL", 13500),
        (combo_id, cat_combos_id, "Combo Ejecutivo", "CMB-EJE", 18500),
    ):
        test_db.execute(
            models.products.insert().values(
                id=pid,
                organization_id=ORGANIZATION_ID,
                category_id=cid,
                name=pname,
                sku=sku,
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
                product_id=pid,
                price_cents=price,
                currency="MXN",
                valid_from=now,
                valid_to=None,
                created_at=now,
            )
        )

    # Direct required group: Tipo de pan
    pan_group_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=pan_group_id,
            organization_id=ORGANIZATION_ID,
            product_id=baguette_id,
            name="Tipo de pan",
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
    opt_integral_id = str(uuid.uuid4())
    opt_blanco_id = str(uuid.uuid4())
    opt_ajonjoli_id = str(uuid.uuid4())
    opt_centeno_id = str(uuid.uuid4())
    for oid, oname, delta, order in (
        (opt_integral_id, "Integral", 0, 1),
        (opt_blanco_id, "Blanco", 0, 2),
        (opt_ajonjoli_id, "Ajonjolí", 500, 3),
        (opt_centeno_id, "Centeno", 0, 4),
    ):
        test_db.execute(
            models.modifier_options.insert().values(
                id=oid,
                group_id=pan_group_id,
                name=oname,
                kitchen_text=oname,
                effect_type="addon",
                price_delta_cents=delta,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

    # Branch overrides in La Primavera: disable Centeno, override Ajonjolí to +$12.00
    test_db.execute(
        models.branch_modifier_options.insert().values(
            branch_id=primavera_id,
            option_id=opt_centeno_id,
            is_enabled=False,
            price_delta_cents=None,
            updated_at=now,
        )
    )
    test_db.execute(
        models.branch_modifier_options.insert().values(
            branch_id=primavera_id,
            option_id=opt_ajonjoli_id,
            is_enabled=True,
            price_delta_cents=1200,
            updated_at=now,
        )
    )

    # Shared optional group: Tipo de queso
    queso_set_id = str(uuid.uuid4())
    queso_group_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_sets.insert().values(
            id=queso_set_id,
            organization_id=ORGANIZATION_ID,
            name="Set Quesos",
            station="kitchen",
            updated_by=USER_ID,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_set_products.insert().values(
            modifier_set_id=queso_set_id,
            product_id=baguette_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=queso_group_id,
            organization_id=ORGANIZATION_ID,
            modifier_set_id=queso_set_id,
            name="Tipo de queso",
            is_required=False,
            minimum_selections=0,
            maximum_selections=1,
            included_selections=0,
            display_order=2,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    for oname, delta, order in (
        ("Panela", 0, 1),
        ("Manchego", 1000, 2),
        ("Gouda", 1500, 3),
    ):
        test_db.execute(
            models.modifier_options.insert().values(
                id=str(uuid.uuid4()),
                group_id=queso_group_id,
                name=oname,
                kitchen_text=oname,
                effect_type="addon",
                price_delta_cents=delta,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

    # Legacy ingredient option (must be excluded from modifier_groups) + variation extra
    legacy_group_id = str(uuid.uuid4())
    legacy_opt_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=legacy_group_id,
            organization_id=ORGANIZATION_ID,
            product_id=baguette_id,
            name="Extras Legacy",
            is_required=False,
            minimum_selections=0,
            maximum_selections=2,
            included_selections=0,
            display_order=3,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=legacy_opt_id,
            group_id=legacy_group_id,
            name="Extra Aguacate Legacy",
            kitchen_text="Extra Aguacate Legacy",
            effect_type="addon",
            price_delta_cents=2500,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    unit_id = str(uuid.uuid4())
    inv_item_id = str(uuid.uuid4())
    variation_id = str(uuid.uuid4())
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
            sku="INS-AGU-505",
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
            product_id=baguette_id,
            allow_add=True,
            allow_remove=False,
            add_quantity=Decimal("0.050000"),
            remove_quantity=Decimal("0.000000"),
            charge_additional=True,
            add_price_delta_cents=2500,
            add_option_id=legacy_opt_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )

    # Order comment preset + duplicate preset_instruction modifier option
    comment_id = str(uuid.uuid4())
    test_db.execute(
        models.order_comment_presets.insert().values(
            id=comment_id,
            organization_id=ORGANIZATION_ID,
            text="Sin cebolla",
            text_normalized="sin cebolla",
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
            product_id=baguette_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    dup_group_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=dup_group_id,
            organization_id=ORGANIZATION_ID,
            product_id=baguette_id,
            name="Notas duplicadas",
            is_required=False,
            minimum_selections=0,
            maximum_selections=1,
            included_selections=0,
            display_order=4,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=str(uuid.uuid4()),
            group_id=dup_group_id,
            name="Sin cebolla",
            kitchen_text="Sin cebolla",
            effect_type="preset_instruction",
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )

    # Combo Ejecutivo with product_component pointing to Baguette de Pollo
    combo_group_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=combo_group_id,
            organization_id=ORGANIZATION_ID,
            product_id=combo_id,
            name="Elige tu Baguette",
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
            group_id=combo_group_id,
            name="Baguette de Pollo",
            kitchen_text="Baguette de Pollo",
            effect_type="product_component",
            component_product_id=baguette_id,
            component_quantity=Decimal("1.000000"),
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    ctx = adapter.build_runtime_context(test_db, ORGANIZATION_ID, "6671234567")
    menu = ctx["menu_items"]

    assert "Centeno" not in menu
    assert "Ajonjolí (+$12.00)" in menu
    assert "Ajonjolí (+$5.00)" not in menu
    assert "Tipo de queso [opcional (máx 1)]: Panela, Manchego (+$10.00), Gouda (+$15.00)" in menu
    assert "Extra Aguacate Legacy" not in menu
    assert "+Aguacate extra (+$25.00)" in menu
    assert "Comentarios: Sin cebolla" in menu
    assert "Notas duplicadas" not in menu

    combo_section = menu.split("• Combo Ejecutivo")[1]
    assert "Elige tu Baguette [OBLIGATORIO" in combo_section
    assert "Tipo de pan" in combo_section
    assert "Tipo de queso" in combo_section

    catalog_by_name = {item["name"]: item for item in ctx["menu_catalog"]}
    assert "Baguette de Pollo" in catalog_by_name
    assert "Combo Ejecutivo" in catalog_by_name
    combo_opt = catalog_by_name["Combo Ejecutivo"]["modifier_groups"][0]["options"][0]
    nested_names = [g["name"] for g in combo_opt["component_modifier_groups"]]
    assert "Tipo de pan" in nested_names
    assert "Tipo de queso" in nested_names


def test_tc505b_whatsapp_prompt_and_fallback_ask_all_groups_and_options_per_product(test_db):
    from decimal import Decimal
    from types import SimpleNamespace

    from restaurant_os.branch_schedule import upsert_branch_operating_hours

    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)
    upsert_branch_operating_hours(
        test_db,
        organization_id=ORGANIZATION_ID,
        branch_id=primavera_id,
        hours=[
            {"day_of_week": d, "is_open": True, "open_time": "08:00", "close_time": "16:00"}
            for d in range(7)
        ],
        now=now,
    )

    cat_bag_id = str(uuid.uuid4())
    cat_ens_id = str(uuid.uuid4())
    cat_cmb_id = str(uuid.uuid4())
    bag_id = str(uuid.uuid4())
    ens_id = str(uuid.uuid4())
    cmb_id = str(uuid.uuid4())
    for cid, cname, order in (
        (cat_bag_id, "Baguettes", 1),
        (cat_ens_id, "Ensaladas", 2),
        (cat_cmb_id, "Combos", 3),
    ):
        test_db.execute(
            models.product_categories.insert().values(
                id=cid,
                organization_id=ORGANIZATION_ID,
                name=cname,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
    for pid, cid, pname, sku, price in (
        (bag_id, cat_bag_id, "Baguette de Pollo", "BAG-505B", 13500),
        (ens_id, cat_ens_id, "Ensalada Kiwi", "ENS-505B", 14500),
        (cmb_id, cat_cmb_id, "Combo Ejecutivo", "CMB-505B", 18500),
    ):
        test_db.execute(
            models.products.insert().values(
                id=pid,
                organization_id=ORGANIZATION_ID,
                category_id=cid,
                name=pname,
                sku=sku,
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
                product_id=pid,
                price_cents=price,
                currency="MXN",
                valid_from=now,
                valid_to=None,
                created_at=now,
            )
        )

    def _add_group(pid: str, name: str, required: bool, opts: list[tuple[str, int]], order: int):
        gid = str(uuid.uuid4())
        test_db.execute(
            models.modifier_groups.insert().values(
                id=gid,
                organization_id=ORGANIZATION_ID,
                product_id=pid,
                name=name,
                is_required=required,
                minimum_selections=1 if required else 0,
                maximum_selections=1,
                included_selections=1 if required else 0,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        for idx, (oname, delta) in enumerate(opts, 1):
            test_db.execute(
                models.modifier_options.insert().values(
                    id=str(uuid.uuid4()),
                    group_id=gid,
                    name=oname,
                    kitchen_text=oname,
                    effect_type="addon",
                    price_delta_cents=delta,
                    display_order=idx,
                    status="active",
                    created_at=now,
                    updated_at=now,
                )
            )

    _add_group(
        bag_id, "Tipo de pan", True, [("Integral", 0), ("Blanco", 0), ("Ajonjolí", 1000)], 1
    )
    _add_group(bag_id, "Tipo de queso", False, [("Panela", 0), ("Manchego", 1200)], 2)
    _add_group(ens_id, "Aderezo", True, [("César", 0), ("Ranch", 1500)], 1)
    _add_group(ens_id, "Proteína", True, [("Pollo a la plancha", 0), ("Atún", 0)], 2)

    unit_id = str(uuid.uuid4())
    inv_id = str(uuid.uuid4())
    var_id = str(uuid.uuid4())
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
            id=inv_id,
            organization_id=ORGANIZATION_ID,
            name="Aguacate",
            sku="INS-505B",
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
            id=var_id,
            organization_id=ORGANIZATION_ID,
            inventory_item_id=inv_id,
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
            variation_id=var_id,
            product_id=bag_id,
            allow_add=True,
            allow_remove=False,
            add_quantity=Decimal("0.050000"),
            remove_quantity=Decimal("0.000000"),
            charge_additional=True,
            add_price_delta_cents=2500,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    cmt_id = str(uuid.uuid4())
    test_db.execute(
        models.order_comment_presets.insert().values(
            id=cmt_id,
            organization_id=ORGANIZATION_ID,
            text="Pan bien tostado",
            text_normalized="pan bien tostado",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.order_comment_products.insert().values(
            id=str(uuid.uuid4()),
            comment_preset_id=cmt_id,
            product_id=bag_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    cmb_gid = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=cmb_gid,
            organization_id=ORGANIZATION_ID,
            product_id=cmb_id,
            name="Elige tu Baguette",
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
            group_id=cmb_gid,
            name="Baguette de Pollo",
            kitchen_text="Baguette de Pollo",
            effect_type="product_component",
            component_product_id=bag_id,
            component_quantity=Decimal("1.000000"),
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    wed_1000_mazatlan_utc = datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc)
    ctx = adapter.build_runtime_context(
        test_db, ORGANIZATION_ID, "6671234567", now_utc=wed_1000_mazatlan_utc
    )

    rendered = adapter.render_system_prompt(
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        context=ctx,
    )
    assert "REGLAS DE VARIACIONES Y MODIFICADORES:" in rendered
    assert "TODOS los grupos" in rendered
    assert "tipo de pan" in rendered.lower()
    assert "tipo de queso" in rendered.lower()
    assert "TODAS las opciones" in rendered
    assert "CADA platillo" in rendered

    dummy_settings = SimpleNamespace(
        openrouter_api_key=None,
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="google/gemini-3.1-flash-lite",
    )

    multi_reply = adapter.generate_ai_reply(
        incoming_text="Hola, quiero un Baguette de Pollo y una Ensalada Kiwi",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    for expected in (
        "Baguette de Pollo",
        "Tipo de pan",
        "Integral",
        "Blanco",
        "Ajonjolí (+$10.00)",
        "Tipo de queso",
        "Panela",
        "Manchego (+$12.00)",
        "Aguacate extra",
        "Pan bien tostado",
        "Ensalada Kiwi",
        "Aderezo",
        "César",
        "Ranch (+$15.00)",
        "Proteína",
        "Pollo a la plancha",
        "Atún",
        "La Primavera",
    ):
        assert expected in multi_reply, f"Falta '{expected}' en respuesta: {multi_reply}"

    combo_reply = adapter.generate_ai_reply(
        incoming_text="Quiero un Combo Ejecutivo",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    for expected in (
        "Combo Ejecutivo",
        "Elige tu Baguette",
        "Baguette de Pollo",
        "Tipo de pan",
        "Integral",
        "Tipo de queso",
        "Manchego (+$12.00)",
    ):
        assert expected in combo_reply, f"Falta '{expected}' en combo_reply: {combo_reply}"

    greeting = adapter.generate_ai_reply(
        incoming_text="Hola, buenas tardes",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "Kiwi - Comida Saludable" in greeting

    schedule = adapter.generate_ai_reply(
        incoming_text="Hola, ¿cuáles son sus horarios?",
        system_prompt="",
        customer_name=ctx["customer_name"],
        menu_items=ctx["menu_items"],
        settings=dummy_settings,
        context=ctx,
    )
    assert "⏰ *Horarios de Atención Kiwi:*" in schedule


def test_tc505c_whatsapp_order_registration_enforces_required_direct_shared_and_nested_modifiers_atomically(  # noqa: E501
    client, test_db, auth_headers
):
    from decimal import Decimal

    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    bag_id = str(uuid.uuid4())
    cmb_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Baguettes y Combos",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    for pid, pname, sku, price in (
        (bag_id, "Baguette de Pollo", "BAG-505C", 13500),
        (cmb_id, "Combo Ejecutivo", "CMB-505C", 18500),
    ):
        test_db.execute(
            models.products.insert().values(
                id=pid,
                organization_id=ORGANIZATION_ID,
                category_id=cat_id,
                name=pname,
                sku=sku,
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
                product_id=pid,
                price_cents=price,
                currency="MXN",
                valid_from=now,
                valid_to=None,
                created_at=now,
            )
        )

    pan_gid = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=pan_gid,
            organization_id=ORGANIZATION_ID,
            product_id=bag_id,
            name="Tipo de pan",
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
    opt_integral_id = str(uuid.uuid4())
    opt_blanco_id = str(uuid.uuid4())
    opt_centeno_id = str(uuid.uuid4())
    for oid, oname, order in (
        (opt_integral_id, "Integral", 1),
        (opt_blanco_id, "Blanco", 2),
        (opt_centeno_id, "Centeno", 3),
    ):
        test_db.execute(
            models.modifier_options.insert().values(
                id=oid,
                group_id=pan_gid,
                name=oname,
                kitchen_text=oname,
                effect_type="addon",
                price_delta_cents=0,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
    test_db.execute(
        models.branch_modifier_options.insert().values(
            branch_id=primavera_id,
            option_id=opt_centeno_id,
            is_enabled=False,
            price_delta_cents=None,
            updated_at=now,
        )
    )

    queso_set_id = str(uuid.uuid4())
    queso_gid = str(uuid.uuid4())
    test_db.execute(
        models.modifier_sets.insert().values(
            id=queso_set_id,
            organization_id=ORGANIZATION_ID,
            name="Set Quesos 505C",
            station="kitchen",
            updated_by=USER_ID,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_set_products.insert().values(
            modifier_set_id=queso_set_id,
            product_id=bag_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=queso_gid,
            organization_id=ORGANIZATION_ID,
            modifier_set_id=queso_set_id,
            name="Tipo de queso",
            is_required=False,
            minimum_selections=0,
            maximum_selections=1,
            included_selections=0,
            display_order=2,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    opt_panela_id = str(uuid.uuid4())
    opt_manchego_id = str(uuid.uuid4())
    for oid, oname, delta, order in (
        (opt_panela_id, "Panela", 0, 1),
        (opt_manchego_id, "Manchego", 1200, 2),
    ):
        test_db.execute(
            models.modifier_options.insert().values(
                id=oid,
                group_id=queso_gid,
                name=oname,
                kitchen_text=oname,
                effect_type="addon",
                price_delta_cents=delta,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

    cmb_gid = str(uuid.uuid4())
    opt_comp_bag_id = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=cmb_gid,
            organization_id=ORGANIZATION_ID,
            product_id=cmb_id,
            name="Elige tu Baguette",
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
            id=opt_comp_bag_id,
            group_id=cmb_gid,
            name="Baguette de Pollo",
            kitchen_text="Baguette de Pollo",
            effect_type="product_component",
            component_product_id=bag_id,
            component_quantity=Decimal("1.000000"),
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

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
    secret = cfg_resp.json()["webhook_secret"]

    def _post_order(ext_id: str, items: list[dict]):
        return client.post(
            "/api/v1/integrations/whatsapp/webhook",
            json={
                "event_type": "NEW_ORDER",
                "order_id": ext_id,
                "display_id": ext_id[-4:].upper(),
                "external_store_id": "wa_primavera",
                "customer": {"name": "Carlos Mendoza", "phone": "3312345678"},
                "delivery_address": "Av. Hidalgo 123",
                "items": items,
                "total_cents": 18500,
                "currency": "MXN",
            },
            headers={"Authorization": f"Bearer {secret}"},
        )

    # 1. Missing required modifier Tipo de pan -> rejected atomically
    r1 = _post_order(
        "wa_505c_missing_pan",
        [{"product_id": bag_id, "name": "Baguette de Pollo", "quantity": 1, "price_cents": 13500}],
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "error_logged"
    assert "Tipo de pan" in r1.json()["detail"]
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0
    assert (
        test_db.execute(sa.select(sa.func.count()).select_from(models.order_lines)).scalar_one()
        == 0
    )

    # 2. Disabled branch option Centeno -> rejected (missing valid required selection)
    r2 = _post_order(
        "wa_505c_disabled_centeno",
        [
            {
                "product_id": bag_id,
                "name": "Baguette de Pollo",
                "quantity": 1,
                "price_cents": 13500,
                "modifiers": [{"option_id": opt_centeno_id, "name": "Centeno"}],
            }
        ],
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "error_logged"
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0

    # 3. Exceeding max=1 on Tipo de queso -> rejected
    r3 = _post_order(
        "wa_505c_max_queso",
        [
            {
                "product_id": bag_id,
                "name": "Baguette de Pollo",
                "quantity": 1,
                "price_cents": 14700,
                "modifiers": [
                    {"option_id": opt_integral_id, "name": "Integral"},
                    {"option_id": opt_panela_id, "name": "Panela"},
                    {"option_id": opt_manchego_id, "name": "Manchego"},
                ],
            }
        ],
    )
    assert r3.status_code == 200
    assert r3.json()["status"] == "error_logged"
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0

    # 4. Combo with component Baguette de Pollo but missing nested Tipo de pan -> rejected
    r4 = _post_order(
        "wa_505c_missing_nested_pan",
        [
            {
                "product_id": cmb_id,
                "name": "Combo Ejecutivo",
                "quantity": 1,
                "price_cents": 18500,
                "modifiers": [
                    {
                        "option_id": opt_comp_bag_id,
                        "name": "Baguette de Pollo",
                        "component_modifiers": [],
                    }
                ],
            }
        ],
    )
    assert r4.status_code == 200
    assert r4.json()["status"] == "error_logged"
    assert "Tipo de pan" in r4.json()["detail"]
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0

    # 5. Baguette with required Tipo de pan and omitted optional Tipo de queso -> accepted
    r5 = _post_order(
        "wa_505c_valid_baguette",
        [
            {
                "product_id": bag_id,
                "name": "Baguette de Pollo",
                "quantity": 1,
                "price_cents": 13500,
                "modifiers": [{"option_id": opt_integral_id, "name": "Integral"}],
            }
        ],
    )
    assert r5.status_code == 200
    assert r5.json()["result"]["status"] == "created"
    line5 = (
        test_db.execute(
            models.order_lines.select().where(
                models.order_lines.c.order_id == r5.json()["result"]["order_id"]
            )
        )
        .mappings()
        .first()
    )
    assert line5 is not None
    assert len(line5["selected_modifiers"]) == 1

    # 6. Combo with component Baguette de Pollo + nested Tipo de pan -> accepted
    r6 = _post_order(
        "wa_505c_valid_combo",
        [
            {
                "product_id": cmb_id,
                "name": "Combo Ejecutivo",
                "quantity": 1,
                "price_cents": 18500,
                "modifiers": [
                    {
                        "option_id": opt_comp_bag_id,
                        "name": "Baguette de Pollo",
                        "component_modifiers": [{"option_id": opt_integral_id, "name": "Integral"}],
                    }
                ],
            }
        ],
    )
    assert r6.status_code == 200
    assert r6.json()["result"]["status"] == "created"


def test_tc527a_whatsapp_conversational_confirmation_persists_pending_order_with_db_prices_and_idempotency(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    prod_id = str(uuid.uuid4())
    gid = str(uuid.uuid4())
    opt_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Bowls 527A",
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
            name="Bowl Proteina 527A",
            sku="BWL-527A",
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
            currency="MXN",
            valid_from=now,
            valid_to=None,
            created_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=gid,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Base",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=opt_id,
            group_id=gid,
            name="Quinoa",
            kitchen_text="Quinoa",
            effect_type="addon",
            price_delta_cents=1500,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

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
    secret = cfg_resp.json()["webhook_secret"]

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")

    class _FakeHttpResp:
        def __init__(self, data: dict):
            self._raw = json.dumps(data).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=12.0):
        return _FakeHttpResp(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_527a",
                                    "type": "function",
                                    "function": {
                                        "name": "register_whatsapp_order",
                                        "arguments": json.dumps(
                                            {
                                                "branch_id": primavera_id,
                                                "order_type": "takeout",
                                                "customer_name": "Lucía Pérez",
                                                "items": [
                                                    {
                                                        "product_id": prod_id,
                                                        "product_name": "Bowl Proteina 527A",
                                                        "quantity": 2,
                                                        "price_cents": 100,
                                                        "modifiers": [
                                                            {"option_id": opt_id, "name": "Quinoa"}
                                                        ],
                                                    }
                                                ],
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _fake_urlopen)

    payload = {
        "event": "MESSAGE",
        "message_id": "wamid.conv.527a",
        "bot_id": "wa_primavera",
        "from": "5216671234567",
        "text": "Sí, confirmo mis 2 bowls con quinoa para recoger en sucursal",
    }
    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_created"] is True
    assert body["order_status"] == "PENDING"
    assert body["order_id"]
    assert body["folio"]
    assert "$320.00" in body["reply"]
    assert body["folio"] in body["reply"]

    orders = test_db.execute(models.orders.select()).mappings().all()
    assert len(orders) == 1
    row = orders[0]
    assert row["channel"] == "WHATSAPP"
    assert row["status"] == "PENDING"
    assert row["cash_shift_id"] is None
    assert row["order_type"] == "takeout"
    assert row["branch_id"] == primavera_id
    assert row["total_cents"] == 32000

    # Idempotent replay with same message_id must not duplicate orders
    replay = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json=payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert replay.status_code == 200
    assert replay.json()["order_id"] == body["order_id"]
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 1

    # Visible in POS pending count and /pos/whatsapp/orders
    pending = client.get(
        f"/api/v1/orders/pending-count?branch_id={primavera_id}",
        headers=auth_headers,
    )
    assert pending.status_code == 200
    assert pending.json()["count"] >= 1

    pos_wa = client.get(
        f"/api/v1/pos/whatsapp/orders?branch_id={primavera_id}",
        headers=auth_headers,
    )
    assert pos_wa.status_code == 200
    assert any(o["id"] == body["order_id"] for o in pos_wa.json())


def test_tc527b_whatsapp_conversational_order_fails_closed_on_missing_required_modifier_or_wrong_branch(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    prod_id = str(uuid.uuid4())
    gid = str(uuid.uuid4())
    opt_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Baguettes 527B",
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
            name="Baguette 527B",
            sku="BAG-527B",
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
            price_cents=12000,
            currency="MXN",
            valid_from=now,
            valid_to=None,
            created_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=gid,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Tipo de pan",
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
            id=opt_id,
            group_id=gid,
            name="Integral",
            kitchen_text="Integral",
            effect_type="addon",
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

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
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")

    class _FakeHttpResp:
        def __init__(self, data: dict):
            self._raw = json.dumps(data).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    scenario_args = {}

    def _fake_urlopen(req, timeout=12.0):
        return _FakeHttpResp(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_527b",
                                    "type": "function",
                                    "function": {
                                        "name": "register_whatsapp_order",
                                        "arguments": json.dumps(scenario_args),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _fake_urlopen)

    # Case A: Missing required modifier
    scenario_args = {
        "branch_id": primavera_id,
        "order_type": "takeout",
        "items": [
            {
                "product_id": prod_id,
                "product_name": "Baguette 527B",
                "quantity": 1,
                "modifiers": [],
            }
        ],
    }
    r_mod = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.527b.mod",
            "bot_id": "wa_primavera",
            "from": "5216671112233",
            "text": "Confirmo mi baguette",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_mod.status_code == 200
    assert r_mod.json()["order_created"] is False
    assert "Tipo de pan" in r_mod.json()["reply"]
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0

    # Case B: Unauthorized SOLO CONSULTA branch (BRANCH_ID != primavera_id)
    scenario_args = {
        "branch_id": BRANCH_ID,
        "order_type": "takeout",
        "items": [
            {
                "product_id": prod_id,
                "product_name": "Baguette 527B",
                "quantity": 1,
                "modifiers": [{"option_id": opt_id, "name": "Integral"}],
            }
        ],
    }
    r_branch = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.527b.branch",
            "bot_id": "wa_primavera",
            "from": "5216671112233",
            "text": "Confirmo para Sucursal Principal",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_branch.status_code == 200
    assert r_branch.json()["order_created"] is False
    assert "La Primavera" in r_branch.json()["reply"]
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0

    # Case C: Delivery without address
    scenario_args = {
        "branch_id": primavera_id,
        "order_type": "delivery",
        "items": [
            {
                "product_id": prod_id,
                "product_name": "Baguette 527B",
                "quantity": 1,
                "modifiers": [{"option_id": opt_id, "name": "Integral"}],
            }
        ],
    }
    r_addr = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.527b.addr",
            "bot_id": "wa_primavera",
            "from": "5216671112233",
            "text": "Confirmo a domicilio",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_addr.status_code == 200
    assert r_addr.json()["order_created"] is False
    assert "dirección" in r_addr.json()["reply"].lower()
    assert test_db.execute(sa.select(sa.func.count()).select_from(models.orders)).scalar_one() == 0


def test_tc528_pos_module_availability_exposes_whatsapp_when_enabled_and_mapped(
    client, test_db, auth_headers
):
    from restaurant_os.operations import _pos_module_availability

    assert _pos_module_availability(test_db, BRANCH_ID)["whatsapp"] is False

    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": BRANCH_ID, "external_store_id": "wa_528", "is_active": True},
        headers=auth_headers,
    )
    client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False},
        headers=auth_headers,
    )

    assert _pos_module_availability(test_db, BRANCH_ID)["whatsapp"] is True


def test_tc529a_whatsapp_agile_master_prompt_respects_no_variation_asking_and_applies_default_required_modifiers(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    prod_id = str(uuid.uuid4())
    gid_queso = str(uuid.uuid4())
    gid_fritura = str(uuid.uuid4())
    opt_manchego = str(uuid.uuid4())
    opt_panela = str(uuid.uuid4())
    opt_fritura = str(uuid.uuid4())

    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="ENSALADAS",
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
            name="ENSALADA CLASICA CHICA",
            description="Producto creado desde Admin.",
            sku="ENS-529A",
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
            price_cents=12500,
            currency="MXN",
            valid_from=now,
            valid_to=None,
            created_at=now,
        )
    )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=gid_queso,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="QUESO CH.",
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
    for oid, oname, order in (
        (opt_manchego, "QUESO MANCHEGO CH", 1),
        (opt_panela, "QUESO PANELA CH", 2),
    ):
        test_db.execute(
            models.modifier_options.insert().values(
                id=oid,
                group_id=gid_queso,
                name=oname,
                kitchen_text=oname,
                effect_type="addon",
                price_delta_cents=0,
                display_order=order,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
    test_db.execute(
        models.modifier_groups.insert().values(
            id=gid_fritura,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="TIPO DE FRITURAS CH",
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
            id=opt_fritura,
            group_id=gid_fritura,
            name="FRITURAS CH",
            kitchen_text="FRITURAS CH",
            effect_type="addon",
            price_delta_cents=0,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

    agile_prompt = (
        "Eres el asistente de Kiwi La Primavera. "
        "Toma cada producto exactamente como está en el menú, con su tamaño predeterminado. "
        "No preguntes tamaño ni muestres opciones para personalizar."
    )
    adapter = WhatsAppAdapter()
    ctx = adapter.build_runtime_context(test_db, ORGANIZATION_ID, "5216679998877")
    assert "Producto creado desde Admin" not in ctx["menu_items"]
    rendered = adapter.render_system_prompt(
        agile_prompt, ctx["customer_name"], ctx["menu_items"], ctx
    )
    assert (
        "SIEMPRE debes preguntar al cliente por TODOS los grupos de modificadores" not in rendered
    )
    assert "Tiempo estimado de preparación: 25 minutos" not in rendered

    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": primavera_id, "external_store_id": "wa_primavera", "is_active": True},
        headers=auth_headers,
    )
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False, "master_prompt": agile_prompt},
        headers=auth_headers,
    )
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")

    class _FakeHttpResp:
        def __init__(self, data: dict):
            self._raw = json.dumps(data).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=12.0):
        return _FakeHttpResp(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_529a",
                                    "type": "function",
                                    "function": {
                                        "name": "register_whatsapp_order",
                                        "arguments": json.dumps(
                                            {
                                                "branch_id": primavera_id,
                                                "order_type": "takeout",
                                                "customer_name": "Miguel",
                                                "items": [
                                                    {
                                                        "product_id": prod_id,
                                                        "product_name": "ENSALADA CLASICA CHICA",
                                                        "quantity": 1,
                                                        "modifiers": [],
                                                    }
                                                ],
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _fake_urlopen)

    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.529a",
            "bot_id": "wa_primavera",
            "from": "5216679998877",
            "text": "Una ensalada clásica para pasar por ella",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_created"] is True
    assert body["order_status"] == "PENDING"

    line = (
        test_db.execute(
            models.order_lines.select().where(models.order_lines.c.order_id == body["order_id"])
        )
        .mappings()
        .first()
    )
    assert line is not None
    mod_names = {m["name"] for m in line["selected_modifiers"]}
    assert "QUESO PANELA CH" in mod_names
    assert "FRITURAS CH" in mod_names


def test_tc529b_whatsapp_logs_openrouter_error_and_fallback_stays_concise_under_4096(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    from io import BytesIO
    from urllib.error import HTTPError

    now = datetime.now(timezone.utc)
    _seed_primavera_branch(test_db, now)
    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": BRANCH_ID, "external_store_id": "wa_primavera", "is_active": True},
        headers=auth_headers,
    )
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False},
        headers=auth_headers,
    )
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-secret-should-not-leak")

    def _failing_urlopen(req, timeout=12.0):
        raise HTTPError(
            req.full_url,
            401,
            "Unauthorized",
            {},  # type: ignore[arg-type]
            BytesIO(b'{"error":{"message":"Invalid API key"}}'),
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _failing_urlopen)

    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.529b",
            "bot_id": "wa_primavera",
            "from": "5216671110000",
            "text": "Voy a pasar por ella",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    reply = resp.json()["reply"]
    assert "Recibí tu mensaje" not in reply
    assert len(reply) < 800

    err_log = (
        test_db.execute(
            models.integration_webhook_logs.select().where(
                models.integration_webhook_logs.c.event_type == "ai_provider_error"
            )
        )
        .mappings()
        .first()
    )
    assert err_log is not None
    assert err_log["status"] == "error"
    assert "HTTP 401" in (err_log["error_message"] or "")
    assert "sk-secret-should-not-leak" not in (err_log["error_message"] or "")


def test_tc529c_whatsapp_conversation_pause_on_escalation_media_team_and_reopen_on_new_order(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    _seed_primavera_branch(test_db, now)
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False},
        headers=auth_headers,
    )
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("RESTAURANTOS_OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Case A: Escalation (complaint / human request)
    r_esc = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.529c.1",
            "from": "5216673334455",
            "text": "Tengo una queja con mi pedido",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_esc.status_code == 200
    assert r_esc.json()["paused"] is True
    assert r_esc.json()["reply"] == "En un momento te atiende una persona del equipo."

    # Case B: Subsequent message while paused stays silent
    r_sil = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.529c.2",
            "from": "5216673334455",
            "text": "¿hola?",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_sil.status_code == 200
    assert r_sil.json()["paused"] is True
    assert r_sil.json()["reply"] is None

    # Case C: Explicit new order reopens conversation
    r_reopen = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.529c.3",
            "from": "5216673334455",
            "text": "Quiero levantar un nuevo pedido de una ensalada",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_reopen.status_code == 200
    assert r_reopen.json()["paused"] is False
    assert r_reopen.json()["reply"] is not None

    # Case D: Team writes from WhatsApp Business mobile (from_me=True) -> silent pause
    r_team = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.529c.4",
            "from": "5216673334466",
            "from_me": True,
            "text": "Hola, te atiende Ana de caja",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_team.status_code == 200
    assert r_team.json()["paused"] is True
    assert r_team.json()["reply"] is None

    # Case E: Unsolicited audio/sticker pauses and sends handoff message
    r_media = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.529c.5",
            "from": "5216673334477",
            "type": "audio",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert r_media.status_code == 200
    assert r_media.json()["paused"] is True
    assert r_media.json()["reply"] == "En un momento te atiende una persona del equipo."


def test_tc529d_whatsapp_included_selections_pricing_and_free_default_modifiers(  # noqa: E501
    test_db,
):
    from restaurant_os.integrations.whatsapp import (
        compute_whatsapp_line_modifier_cents,
        resolve_default_whatsapp_modifiers,
    )

    now = datetime.now(timezone.utc)
    _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Ensaladas 529D",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    prod_id = str(uuid.uuid4())
    test_db.execute(
        models.products.insert().values(
            id=prod_id,
            organization_id=ORGANIZATION_ID,
            category_id=cat_id,
            sku="ENS-CHEF-G-529D",
            name="Ensalada Chef Grande",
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
            price_cents=18500,
            currency="MXN",
            valid_from=now,
            created_at=now,
        )
    )

    # Group 1: Aderezo (optional, max 2, 1 included, +$24 extra)
    g_aderezo = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=g_aderezo,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Aderezo",
            is_required=False,
            minimum_selections=0,
            maximum_selections=2,
            included_selections=1,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    o_cil = str(uuid.uuid4())
    o_ranch = str(uuid.uuid4())
    test_db.execute(
        models.modifier_options.insert(),
        [
            {
                "id": o_cil,
                "group_id": g_aderezo,
                "name": "Cilantro",
                "price_delta_cents": 2400,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 1,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": o_ranch,
                "group_id": g_aderezo,
                "name": "Ranch",
                "price_delta_cents": 2400,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 2,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )

    # Group 2: Fritura (required, free) — "Sin fritura" listed first to test preference
    g_fritura = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=g_fritura,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Fritura",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=0,
            display_order=2,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert(),
        [
            {
                "id": str(uuid.uuid4()),
                "group_id": g_fritura,
                "name": "Sin fritura",
                "price_delta_cents": 0,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 1,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "group_id": g_fritura,
                "name": "Fritura",
                "price_delta_cents": 0,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 2,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )

    # Group 3: Pan (required, free) — "Ajo" listed first, must prefer "Integral"
    g_pan = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=g_pan,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Pan",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=0,
            display_order=3,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert(),
        [
            {
                "id": str(uuid.uuid4()),
                "group_id": g_pan,
                "name": "Ajo",
                "price_delta_cents": 0,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 1,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "group_id": g_pan,
                "name": "Integral",
                "price_delta_cents": 0,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 2,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )

    # Group 4: Queso (required) — paid option first, free Panela second
    g_queso = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=g_queso,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Queso",
            is_required=True,
            minimum_selections=1,
            maximum_selections=1,
            included_selections=0,
            display_order=4,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert(),
        [
            {
                "id": str(uuid.uuid4()),
                "group_id": g_queso,
                "name": "Panela Extra",
                "price_delta_cents": 2500,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 1,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "group_id": g_queso,
                "name": "Panela",
                "price_delta_cents": 0,
                "effect_type": "instruction",
                "kitchen_text": "MOD",
                "display_order": 2,
                "status": "active",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )
    test_db.commit()

    # 1 included dressing must cost 0 cents (not 2400)
    assert (
        compute_whatsapp_line_modifier_cents(
            test_db, ORGANIZATION_ID, BRANCH_ID, prod_id, [{"option_id": o_cil, "name": "Cilantro"}]
        )
        == 0
    )
    # 2 dressings (1 included + 1 extra) must cost exactly 2400 cents
    assert (
        compute_whatsapp_line_modifier_cents(
            test_db,
            ORGANIZATION_ID,
            BRANCH_ID,
            prod_id,
            [
                {"option_id": o_cil, "name": "Cilantro"},
                {"option_id": o_ranch, "name": "Ranch"},
            ],
        )
        == 2400
    )

    # Default modifier resolution must pick Fritura, Integral, and free Panela
    defaults = resolve_default_whatsapp_modifiers(test_db, ORGANIZATION_ID, BRANCH_ID, prod_id, [])
    chosen_names = {d["name"] for d in defaults}
    assert "Fritura" in chosen_names
    assert "Integral" in chosen_names
    assert "Panela" in chosen_names
    assert "Panela Extra" not in chosen_names
    assert (
        compute_whatsapp_line_modifier_cents(
            test_db, ORGANIZATION_ID, BRANCH_ID, prod_id, defaults
        )
        == 0
    )


def test_tc529e_whatsapp_agile_confirmation_hides_internal_fields_and_fallback_escalates(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    cat_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Ensaladas 529E",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    prod_id = str(uuid.uuid4())
    test_db.execute(
        models.products.insert().values(
            id=prod_id,
            organization_id=ORGANIZATION_ID,
            category_id=cat_id,
            sku="ENS-CHEF-529E",
            name="Ensalada Chef Grande",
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
            price_cents=18500,
            currency="MXN",
            valid_from=now,
            created_at=now,
        )
    )
    g_aderezo = str(uuid.uuid4())
    o_cil = str(uuid.uuid4())
    test_db.execute(
        models.modifier_groups.insert().values(
            id=g_aderezo,
            organization_id=ORGANIZATION_ID,
            product_id=prod_id,
            name="Aderezo",
            is_required=False,
            minimum_selections=0,
            maximum_selections=2,
            included_selections=1,
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.execute(
        models.modifier_options.insert().values(
            id=o_cil,
            group_id=g_aderezo,
            name="Cilantro",
            price_delta_cents=2400,
            effect_type="instruction",
            kitchen_text="CILANTRO",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    test_db.commit()

    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": primavera_id, "external_store_id": "wa_primavera", "is_active": True},
        headers=auth_headers,
    )
    agile_prompt = (
        "Eres el asistente de pedidos de Kiwi La Primavera. "
        "Nunca preguntes tamaño ni muestres opciones de personalización; "
        "aplica resolución silenciosa de modificadores."
    )
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False, "master_prompt": agile_prompt},
        headers=auth_headers,
    )
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-529e")

    class _FakeResp:
        def __init__(self, payload: dict):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen_order(req, timeout=20.0):
        return _FakeResp(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_529e",
                                    "type": "function",
                                    "function": {
                                        "name": "register_whatsapp_order",
                                        "arguments": json.dumps(
                                            {
                                                "branch_id": primavera_id,
                                                "order_type": "takeout",
                                                "customer_name": "Miguel",
                                                "items": [
                                                    {
                                                        "product_id": prod_id,
                                                        "name": "Ensalada Chef Grande",
                                                        "quantity": 1,
                                                        "selected_modifiers": [
                                                            {"option_id": o_cil, "name": "Cilantro"}
                                                        ],
                                                    }
                                                ],
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _fake_urlopen_order)
    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.529e.1",
            "bot_id": "wa_primavera",
            "from": "5216674445566",
            "text": "Chef grande para recoger",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_created"] is True
    reply = body["reply"]
    assert "Folio" not in reply
    assert "PENDING" not in reply
    assert "POS" not in reply
    assert "Tu pedido quedó registrado" in reply
    assert "$185.00" in reply
    assert "$209.00" not in reply

    # Case 2: OpenRouter timeout in agile mode must escalate cleanly without launch notice
    def _timeout_urlopen(req, timeout=20.0):
        raise TimeoutError("timed out")

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _timeout_urlopen)
    resp_err = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.529e.2",
            "bot_id": "wa_primavera",
            "from": "5216674445577",
            "text": "Quiero un combo clásico",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp_err.status_code == 200
    assert resp_err.json()["reply"] == "En un momento te atiende una persona del equipo."


def test_tc529f_whatsapp_history_resets_after_order_created_or_escalation(  # noqa: E501
    test_db,
):
    from restaurant_os.integrations.whatsapp import (
        WhatsAppAdapter,
        _prompt_uses_default_product_mode,
    )

    # Positive prompt asking to show personalization options must NOT trigger agile mode
    assert (
        _prompt_uses_default_product_mode(
            "Muestra todas las opciones de personalización al cliente"
        )
        is False
    )

    now = datetime.now(timezone.utc)
    _seed_primavera_branch(test_db, now)

    phone = "6675551234"
    t1 = now - timedelta(minutes=10)
    t2 = now - timedelta(minutes=9)
    t3 = now - timedelta(minutes=8)
    t4 = now - timedelta(minutes=1)

    # Match real api.py log order: conversational_order_created (t2) BEFORE assistant_reply (t3)
    test_db.execute(
        models.integration_webhook_logs.insert(),
        [
            {
                "id": str(uuid.uuid4()),
                "organization_id": ORGANIZATION_ID,
                "provider": "WHATSAPP",
                "event_type": "MESSAGE",
                "external_event_id": "ev_529f_1",
                "payload_raw": {"from": f"521{phone}", "text": "Una ensalada clásica chica"},
                "status": "processed",
                "created_at": t1,
            },
            {
                "id": str(uuid.uuid4()),
                "organization_id": ORGANIZATION_ID,
                "provider": "WHATSAPP",
                "event_type": "conversational_order_created",
                "external_event_id": "ev_529f_2",
                "payload_raw": {"phone": phone, "order_id": "ord-old-1", "order_type": "takeout"},
                "status": "processed",
                "created_at": t2,
            },
            {
                "id": str(uuid.uuid4()),
                "organization_id": ORGANIZATION_ID,
                "provider": "WHATSAPP",
                "event_type": "assistant_reply",
                "external_event_id": "ev_529f_3",
                "payload_raw": {"to": phone, "reply": "Tu pedido quedó registrado."},
                "status": "processed",
                "created_at": t3,
            },
            {
                "id": str(uuid.uuid4()),
                "organization_id": ORGANIZATION_ID,
                "provider": "WHATSAPP",
                "event_type": "MESSAGE",
                "external_event_id": "ev_529f_4",
                "payload_raw": {"from": f"521{phone}", "text": "Hola"},
                "status": "processed",
                "created_at": t4,
            },
        ],
    )
    test_db.commit()

    adapter = WhatsAppAdapter()
    ctx = adapter.build_runtime_context(
        session=test_db,
        organization_id=ORGANIZATION_ID,
        sender_phone=phone,
        payload={"from": f"521{phone}", "text": "Hola"},
    )
    assert ctx["conversation_history"] == []


def test_tc529g_whatsapp_delivery_order_with_enabled_tariff_policy_applies_and_captures_delivery_fee(  # noqa: E501
    client, test_db, auth_headers, monkeypatch
):
    now = datetime.now(timezone.utc)
    primavera_id = _seed_primavera_branch(test_db, now)

    # Enable a $28.00 delivery tariff policy on La Primavera (exact production setup)
    tariff_id = str(uuid.uuid4())
    test_db.execute(
        models.delivery_tariffs.insert().values(
            id=tariff_id,
            organization_id=ORGANIZATION_ID,
            code="TARIFA_28",
            created_at=now,
        )
    )
    test_db.execute(
        models.delivery_tariff_versions.insert().values(
            id=str(uuid.uuid4()),
            tariff_id=tariff_id,
            version=1,
            name="Envío La Primavera",
            amount_cents=2800,
            active=True,
            fiscal_mapping={},
            actor_id=USER_ID,
            created_at=now,
        )
    )
    test_db.execute(
        models.delivery_policies.insert().values(
            id=str(uuid.uuid4()),
            organization_id=ORGANIZATION_ID,
            scope_key=primavera_id,
            version=1,
            enabled=True,
            eligible_tariff_ids=[tariff_id],
            default_tariff_id=tariff_id,
            free_threshold_cents=None,
            actor_id=USER_ID,
            created_at=now,
        )
    )

    cat_id = str(uuid.uuid4())
    test_db.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORGANIZATION_ID,
            name="Baguettes 529G",
            display_order=1,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    prod_id = str(uuid.uuid4())
    test_db.execute(
        models.products.insert().values(
            id=prod_id,
            organization_id=ORGANIZATION_ID,
            category_id=cat_id,
            sku="BAG-BBQ-529G",
            name="Baguette BBQ",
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
            price_cents=12000,
            currency="MXN",
            valid_from=now,
            created_at=now,
        )
    )
    test_db.commit()

    client.post(
        "/api/v1/integrations/whatsapp/stores",
        json={"branch_id": primavera_id, "external_store_id": "wa_primavera", "is_active": True},
        headers=auth_headers,
    )
    agile_prompt = (
        "Eres el asistente de pedidos de Kiwi La Primavera. "
        "No preguntes tamaño ni muestres opciones para personalizar."
    )
    cfg_resp = client.post(
        "/api/v1/integrations/whatsapp/config",
        json={"is_enabled": True, "auto_accept": False, "master_prompt": agile_prompt},
        headers=auth_headers,
    )
    secret = cfg_resp.json()["webhook_secret"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-529g")

    class _FakeResp:
        def __init__(self, payload: dict):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=20.0):
        return _FakeResp(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_529g",
                                    "type": "function",
                                    "function": {
                                        "name": "register_whatsapp_order",
                                        "arguments": json.dumps(
                                            {
                                                "branch_id": primavera_id,
                                                "order_type": "delivery",
                                                "customer_name": "Miguel",
                                                "delivery_address": (
                                                    "Rafael Buelna #575, Col. Centro"
                                                ),
                                                "items": [
                                                    {
                                                        "product_id": prod_id,
                                                        "name": "Baguette BBQ",
                                                        "quantity": 1,
                                                    }
                                                ],
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("restaurant_os.integrations.whatsapp.urlopen", _fake_urlopen)
    resp = client.post(
        "/api/v1/integrations/whatsapp/webhook",
        json={
            "event": "MESSAGE",
            "message_id": "wamid.conv.529g.1",
            "bot_id": "wa_primavera",
            "from": "5216678889900",
            "text": "Un baguette de BBQ a domicilio",
        },
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_created"] is True
    assert "Tu pedido quedó registrado" in body["reply"]
    assert "1 Baguette BBQ ($120.00)" in body["reply"]
    assert "Envío: $28.00" in body["reply"]
    assert "$148.00" in body["reply"]
    assert "¿Pagas en efectivo o por transferencia?" not in body["reply"]

    order_row = (
        test_db.execute(models.orders.select().where(models.orders.c.id == body["order_id"]))
        .mappings()
        .first()
    )
    assert order_row is not None
    assert order_row["total_cents"] == 14800

    charge_row = (
        test_db.execute(
            models.delivery_charge_revisions.select().where(
                models.delivery_charge_revisions.c.order_id == body["order_id"]
            )
        )
        .mappings()
        .first()
    )
    assert charge_row is not None
    assert charge_row["snapshot"]["charged_cents"] == 2800

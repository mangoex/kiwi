# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-mobile-password-tests-v1
# Password literals are synthetic fixtures scoped to the local test database.
"""Password access must work without a provider and must not claim existing CRM data."""

from typing import Any

import sqlalchemy as sa
from restaurant_os import models
from restaurant_os.config import Settings
from test_mobile_customer_profile import BASE, HEADERS, PROFILE, client_with_mobile
from test_platform_api import BRANCH_ID, _admin_headers, _test_session_factory

PASSWORD = "Kw26!a"


def register(client: Any, phone: str = "6691234567") -> Any:
    return client.post(BASE + "/access/register", headers=HEADERS,
                       json={"phone": phone, "password": PASSWORD})


def test_production_otp_without_redis_fails_closed_but_password_access_works(
    monkeypatch: Any,
) -> None:
    from restaurant_os.main import create_app

    settings = Settings(
        _env_file=None, environment="production", secret_key="x" * 32,
        redis_url=None, twilio_account_sid="AC" + "1" * 32,
        twilio_auth_token="synthetic-fixture", twilio_verify_service_sid="VA" + "2" * 32,
    )
    monkeypatch.setattr("restaurant_os.main.get_settings", lambda: settings)
    configured = create_app()
    client = client_with_mobile()
    client.app.state.mobile_customer_rate_limiter = configured.state.mobile_customer_rate_limiter

    class UncalledVerifier:
        def start(self, phone: str) -> str:
            raise AssertionError("OTP must not reach the provider without a shared limiter")

    client.app.state.mobile_phone_verifier = UncalledVerifier()
    response = client.post(BASE + "/access/start", headers=HEADERS, json={"phone": "6691234567"})
    assert response.status_code == 503, response.text
    assert configured.state.mobile_customer_rate_limiter is None
    assert register(client).status_code == 200
    assert client.post(BASE + "/logout", headers=HEADERS).status_code == 200
    assert client.post(BASE + "/access/login", headers=HEADERS,
                       json={"phone": "6691234567", "password": PASSWORD}).status_code == 200


def test_password_access_works_without_sms_and_defaults_enabled() -> None:
    settings = Settings(_env_file=None, environment="production", secret_key="x" * 32)
    assert settings.mobile_customer_access_enabled
    client = client_with_mobile()
    client.app.state.mobile_phone_verifier = None
    client.app.state.mobile_customer_rate_limiter = None
    response = register(client)
    assert response.status_code == 200, response.text
    assert response.json()["complete"] is False
    assert "HttpOnly" in response.headers["set-cookie"]
    assert client.get(BASE + "/catalog").status_code == 409
    assert client.put(BASE + "/profile", headers=HEADERS, json=PROFILE).status_code == 200
    assert client.get(BASE + "/catalog").status_code == 200
    assert client.post(BASE + "/logout", headers=HEADERS).status_code == 200
    result = client.post(BASE + "/access/login", headers=HEADERS,
                         json={"phone": "6691234567", "password": PASSWORD})
    assert result.status_code == 200, result.text
    assert result.json()["name"] == PROFILE["name"]


def test_password_registration_cannot_read_or_modify_existing_crm() -> None:
    client = client_with_mobile()
    historical = client.post("/api/v1/customers", headers=_admin_headers(), json={
        "name": "Nombre privado anterior", "branch_id": BRANCH_ID,
        "phones": [{"number": "6691234567"}],
    }).json()
    result = register(client)
    assert result.status_code == 200, result.text
    assert result.json()["name"] is None
    assert result.json()["addresses"] == []
    profile = client.put(BASE + "/profile", headers=HEADERS, json=PROFILE)
    assert profile.status_code == 200, profile.text
    assert profile.json()["id"] != historical["id"]
    with _test_session_factory(client)() as session:
        assert session.scalar(sa.select(models.customers.c.name).where(
            models.customers.c.id == historical["id"])) == "Nombre privado anterior"
        phone = session.execute(sa.select(models.customer_phones).where(
            models.customer_phones.c.customer_id == profile.json()["id"])).mappings().one()
        assert phone["is_verified"] is False


def test_login_and_validation_errors_do_not_echo_credentials() -> None:
    client = client_with_mobile()
    assert register(client).status_code == 200
    bad = "wrong-but-private-password"
    responses = [client.post(BASE + "/access/login", headers=HEADERS,
                 json={"phone": phone, "password": bad})
                 for phone in ("6691234567", "6690000000")]
    assert all(r.status_code == 401 for r in responses)
    assert responses[0].json() == responses[1].json()
    result = client.post(BASE + "/access/register", headers=HEADERS,
                         json={"phone": "6691234568", "password": "private"})
    assert result.status_code == 422
    assert "private" not in result.text
    assert client.post(BASE + "/access/login", json={
        "phone": "6691234567", "password": PASSWORD}).status_code == 403


def test_password_hashes_and_repeated_registration_preserve_the_owner() -> None:
    client = client_with_mobile()
    assert register(client).status_code == 200
    assert register(client).status_code == 409
    assert register(client, "6691234568").status_code == 200
    with _test_session_factory(client)() as session:
        rows = session.execute(sa.select(models.mobile_customer_credentials)).mappings().all()
        assert len(rows) == 2
        assert rows[0]["password_hash"] != rows[1]["password_hash"]
        assert rows[0]["password_salt"] != rows[1]["password_salt"]
        assert PASSWORD not in str(rows)
    result = client.post(BASE + "/access/login", headers=HEADERS,
                         json={"phone": "6691234567", "password": PASSWORD})
    assert result.status_code == 200


def test_password_rotation_rejects_wrong_password_and_revokes_previous_sessions() -> None:
    from restaurant_os.mobile_customers import COOKIE

    client = client_with_mobile()
    assert register(client).status_code == 200
    previous = client.cookies.get(COOKIE)
    updated = "Ab94#z"
    wrong = client.put(BASE + "/profile/password", headers=HEADERS, json={
        "current_password": "Incorrecta", "new_password": updated,
    })
    assert wrong.status_code == 401
    assert client.get(BASE + "/profile").status_code == 200
    response = client.put(BASE + "/profile/password", headers=HEADERS, json={
        "current_password": PASSWORD, "new_password": updated,
    })
    assert response.status_code == 200, response.text
    assert client.cookies.get(COOKIE) != previous
    stale = client.get(BASE + "/profile", headers={"Cookie": f"{COOKIE}={previous}"})
    assert stale.status_code == 401
    for password, expected in ((PASSWORD, 401), (updated, 200)):
        assert client.post(BASE + "/access/login", headers=HEADERS, json={
            "phone": "6691234567", "password": password,
        }).status_code == expected


def test_phone_change_requires_password_and_keeps_the_customer() -> None:
    from restaurant_os.mobile_customers import COOKIE

    client = client_with_mobile()
    assert register(client).status_code == 200
    customer = client.put(BASE + "/profile", headers=HEADERS, json=PROFILE).json()
    previous = client.cookies.get(COOKIE)
    assert client.put(BASE + "/profile/phone", headers=HEADERS, json={
        "phone": "6691112222", "current_password": "incorrecta",
    }).status_code == 401
    response = client.put(BASE + "/profile/phone", headers=HEADERS, json={
        "phone": "6691112222", "current_password": PASSWORD,
    })
    assert response.status_code == 200, response.text
    assert response.json()["id"] == customer["id"]
    assert response.json()["phone"] == "+526691112222"
    stale = client.get(BASE + "/profile", headers={"Cookie": f"{COOKIE}={previous}"})
    assert stale.status_code == 401
    assert client.post(BASE + "/access/login", headers=HEADERS, json={
        "phone": "6691112222", "password": PASSWORD,
    }).status_code == 200
    with _test_session_factory(client)() as session:
        phones = session.execute(sa.select(models.customer_phones).where(
            models.customer_phones.c.customer_id == customer["id"],
            models.customer_phones.c.status == "active",
        )).mappings().all()
        assert len(phones) == 1 and phones[0]["is_primary"]
        assert not phones[0]["is_verified"]


def test_phone_change_does_not_take_an_existing_identity_or_crm_phone() -> None:
    client = client_with_mobile()
    assert register(client).status_code == 200
    client.post("/api/v1/customers", headers=_admin_headers(), json={
        "name": "Otro cliente", "branch_id": BRANCH_ID,
        "phones": [{"number": "6691112222"}],
    })
    assert client.put(BASE + "/profile/phone", headers=HEADERS, json={
        "phone": "6691112222", "current_password": PASSWORD,
    }).status_code == 409
    assert client.get(BASE + "/profile").json()["phone"] == "+526691234567"


def test_password_throttle_survives_a_new_http_client_and_does_not_store_pii() -> None:
    from fastapi.testclient import TestClient

    client = client_with_mobile()
    for _ in range(5):
        response = client.post(BASE + "/access/login", headers=HEADERS, json={
            "phone": "6691234567", "password": PASSWORD,
        })
        assert response.status_code == 401, response.text
    other = TestClient(client.app)
    response = other.post(BASE + "/access/login", headers=HEADERS, json={
        "phone": "+526691234567", "password": PASSWORD,
    })
    assert response.status_code == 429
    with _test_session_factory(client)() as session:
        rows = session.execute(sa.select(models.mobile_auth_attempts)).mappings().all()
        assert len(rows) == 3
        assert "6691234567" not in str(rows)
        assert all(len(row["bucket_key"]) == 64 for row in rows)


def test_legacy_session_can_set_password_but_registration_and_otp_cannot_replace_it() -> None:
    from test_mobile_customer_profile import login

    client = client_with_mobile()
    login(client)
    assert register(client).status_code == 409
    # An approved old challenge must not bypass a subsequently established password.
    challenge = client.post(BASE + "/access/start", headers=HEADERS,
                            json={"phone": "6691234567"}).json()["challenge"]
    phone_challenge = client.post(BASE + "/profile/phone/start", headers=HEADERS,
                                  json={"phone": "6691112222"}).json()["challenge"]
    assert client.put(BASE + "/profile/password", headers=HEADERS,
                       json={"new_password": PASSWORD}).status_code == 200
    for token in (challenge, phone_challenge):
        result = client.post(BASE + "/access/verify", headers=HEADERS,
                             json={"challenge": token, "code": "123456"})
        assert result.status_code == 409, result.text
    assert client.get(BASE + "/profile").json()["phone"] == "+526691234567"


def test_disabled_access_blocks_registration_and_storage_failure_remains_private() -> None:
    client = client_with_mobile()
    client.app.state.mobile_customer_access_enabled = False
    assert register(client).status_code == 503
    client.app.state.mobile_customer_access_enabled = True
    with _test_session_factory(client)() as session:
        session.execute(sa.text("DROP TABLE mobile_auth_attempts"))
        session.commit()
    response = register(client)
    assert response.status_code == 503
    assert "mobile_storage_unavailable" in response.text
    assert "password" not in response.text and "SELECT" not in response.text


def test_tc506_exact_six_char_policy_accepts_free_chars_and_rejects_other_lengths() -> None:
    import pytest
    from restaurant_os import mobile_customers, mobile_passwords

    client = client_with_mobile()
    for bad in ("", "12345", "1234567", "Exactamente15ch"):
        with pytest.raises(mobile_customers.MobileError, match="mobile_password_policy"):
            mobile_passwords.require_password(bad)
        reg = client.post(
            BASE + "/access/register",
            headers=HEADERS,
            json={"phone": "6698887001", "password": bad},
        )
        assert reg.status_code == 422, reg.text
        if bad:
            assert bad not in reg.text

    for index, valid in enumerate(("123456", "Ab12#9", " a1b2 ")):
        mobile_passwords.require_password(valid)
        phone = f"669888701{index}"
        reg = client.post(
            BASE + "/access/register",
            headers=HEADERS,
            json={"phone": phone, "password": valid},
        )
        assert reg.status_code == 200, reg.text
        assert client.post(BASE + "/logout", headers=HEADERS).status_code == 200
        login_res = client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": phone, "password": valid},
        )
        assert login_res.status_code == 200, login_res.text

    # Leading/trailing spaces must not be stripped or truncated.
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6698887012", "password": "a1b2"},
        ).status_code
        == 401
    )

    # Password change must also enforce exact 6 chars without echoing bad values.
    for bad in ("", "12345", "1234567", "Exactamente15ch"):
        res = client.put(
            BASE + "/profile/password",
            headers=HEADERS,
            json={"current_password": " a1b2 ", "new_password": bad},
        )
        assert res.status_code == 422, res.text
        if bad:
            assert bad not in res.text


def test_tc506_legacy_long_password_can_login_change_phone_and_rotate_to_six() -> None:
    from datetime import datetime, timezone

    from restaurant_os.auth import generate_password_salt, hash_password
    from restaurant_os.mobile_customers import COOKIE

    client = client_with_mobile()
    legacy_password = "Legacy-Account-2026-Secure!"
    salt = generate_password_salt()
    with _test_session_factory(client)() as session:
        organization_id = session.scalar(sa.select(models.organizations.c.id).limit(1))
        session.execute(
            models.mobile_customer_identities.insert().values(
                id="legacy-long-pw-id",
                organization_id=organization_id,
                phone="+526698887701",
                customer_id=None,
                created_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
            )
        )
        session.execute(
            models.mobile_customer_credentials.insert().values(
                identity_id="legacy-long-pw-id",
                password_salt=salt,
                password_hash=hash_password(legacy_password, salt),
                updated_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
            )
        )
        session.commit()

    logged_in = client.post(
        BASE + "/access/login",
        headers=HEADERS,
        json={"phone": "6698887701", "password": legacy_password},
    )
    assert logged_in.status_code == 200, logged_in.text
    changed_phone = client.put(
        BASE + "/profile/phone",
        headers=HEADERS,
        json={"phone": "6698887702", "current_password": legacy_password},
    )
    assert changed_phone.status_code == 200, changed_phone.text
    previous_cookie = client.cookies.get(COOKIE)
    rotated = client.put(
        BASE + "/profile/password",
        headers=HEADERS,
        json={"current_password": legacy_password, "new_password": "Nw26#1"},
    )
    assert rotated.status_code == 200, rotated.text
    assert client.cookies.get(COOKIE) != previous_cookie
    assert (
        client.get(BASE + "/profile", headers={"Cookie": f"{COOKIE}={previous_cookie}"}).status_code
        == 401
    )
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6698887702", "password": legacy_password},
        ).status_code
        == 401
    )
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6698887702", "password": "Nw26#1"},
        ).status_code
        == 200
    )


def test_tc506_phone_throttle_blocks_after_five_attempts_for_fifteen_minutes(
    monkeypatch: Any,
) -> None:
    from datetime import datetime, timedelta, timezone

    from fastapi.testclient import TestClient
    from restaurant_os import mobile_customers

    current = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(mobile_customers, "now", lambda: current)
    client = client_with_mobile()

    for _ in range(5):
        res = client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6698887703", "password": "Kw26!a"},
        )
        assert res.status_code == 401, res.text

    other = TestClient(client.app)
    blocked = other.post(
        BASE + "/access/login",
        headers=HEADERS,
        json={"phone": "+526698887703", "password": "Kw26!a"},
    )
    assert blocked.status_code == 429

    current = current + timedelta(minutes=14)
    still_blocked = other.post(
        BASE + "/access/login",
        headers=HEADERS,
        json={"phone": "+526698887703", "password": "Kw26!a"},
    )
    assert still_blocked.status_code == 429

    current = current + timedelta(minutes=1)
    allowed_again = other.post(
        BASE + "/access/login",
        headers=HEADERS,
        json={"phone": "+526698887703", "password": "Kw26!a"},
    )
    assert allowed_again.status_code == 401

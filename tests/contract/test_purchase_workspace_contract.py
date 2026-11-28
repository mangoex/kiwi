from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator


def test_online_capture_contract_is_separate_from_offline_envelope() -> None:
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    http = json.loads((root / "purchase-create-http-v1.schema.json").read_text())
    offline = json.loads((root / "purchase-command.schema.json").read_text())
    assert http["additionalProperties"] is False
    assert "command_id" not in http["properties"]
    assert "command_id" in offline["$defs"]["create"]["required"]
    assert http["properties"]["lines"]["maxItems"] == 200
    assert "unit_price" in http["$defs"]["line"]["required"]
    assert {option["format"] for option in http["properties"]["document_date"]["oneOf"]} == {
        "date",
        "date-time",
    }
    assert http["properties"]["notes"]["maxLength"] == 600
    assert http["properties"]["delivered_by_name"]["maxLength"] == 160
    assert "delivered_by_name" not in http["required"]
    assert http["properties"]["supplier_catalog_exception"]["type"] == "boolean"
    assert http["properties"]["supplier_catalog_exception_reason"]["maxLength"] == 240
    assert "supplier_catalog_exception" not in http["required"]


@pytest.mark.parametrize(
    "method,paid,valid",
    [
        ("cash", True, True),
        ("card", False, True),
        ("transfer", False, True),
        ("other", False, True),
        ("cash", False, False),
        ("transfer", True, False),
        ("credit", False, False),
        ("unknown", False, False),
    ],
)
def test_capture_schema_closes_payment_methods_and_derives_cash(method, paid, valid):
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    schema = json.loads((root / "purchase-create-http-v1.schema.json").read_text())
    payload = {
        "branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "supplier_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "document_type": "note",
        "folio": "Contract",
        "document_date": "2026-10-09",
        "payment_method": method,
        "paid_from_cash": paid,
        "lines": [
            {
                "presentation_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
                "quantity": "1",
                "unit_price": "0",
                "discount": "0",
                "tax": "0",
            }
        ],
    }
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    assert validator.is_valid(payload) is valid


def test_optional_delivery_name_is_bounded_text():
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    schema = json.loads((root / "purchase-create-http-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    payload = {
        "branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "supplier_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "document_type": "note",
        "folio": "Contract",
        "document_date": "2026-10-09",
        "payment_method": "other",
        "paid_from_cash": False,
        "lines": [{
            "presentation_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
            "quantity": "1", "unit_price": "0", "discount": "0", "tax": "0",
        }],
    }
    assert validator.is_valid({**payload, "delivered_by_name": "Ana López"})
    assert validator.is_valid(payload)
    assert not validator.is_valid({**payload, "delivered_by_name": "x" * 161})
    assert not validator.is_valid({**payload, "delivered_by_name": 123})


def test_purchase_update_contract_requires_the_reviewed_version():
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    schema = json.loads((root / "purchase-update-http-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    payload = {
        "branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "supplier_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "document_type": "note",
        "folio": "Contract",
        "document_date": "2026-10-09",
        "payment_method": "other",
        "paid_from_cash": False,
        "expected_version": 1,
        "lines": [{
            "presentation_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
            "quantity": "1", "unit_price": "0", "discount": "0", "tax": "0",
        }],
    }
    assert validator.is_valid(payload)
    assert not validator.is_valid(
        {key: value for key, value in payload.items() if key != "expected_version"}
    )
    assert not validator.is_valid({**payload, "expected_version": 0})
    assert not validator.is_valid({**payload, "version": 1})


@pytest.mark.parametrize(
    "patch,valid",
    [
        ({}, True),
        (
            {
                "register_id": "CAJA-01",
                "expected_cash_shift_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
            },
            True,
        ),
        ({"register_id": "CAJA-01"}, False),
        ({"expected_cash_shift_id": "018f6f73-2d0a-74f0-8f1c-000000000003"}, False),
        ({"expected_version": 1}, True),
        ({"expected_version": 0}, False),
        (
            {"register_id": " ", "expected_cash_shift_id": "018f6f73-2d0a-74f0-8f1c-000000000003"},
            False,
        ),
        ({"expected_cash_shift_id": "invalid", "register_id": "CAJA-01"}, False),
        ({"total": 300}, False),
    ],
)
def test_reviewed_confirmation_schema_requires_exact_paired_cash_context(patch, valid):
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    schema = json.loads((root / "purchase-confirm-http-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    assert (
        validator.is_valid({"branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003", **patch}) is valid
    )


def test_purchase_cash_context_contract_is_minimal_and_validates_identity():
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    schema = json.loads((root / "purchase-cash-context-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    payload = {
        "branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "open_registers": [
            {
                "register_id": "CAJA-01",
                "cash_shift_id": "018f6f73-2d0a-74f0-8f1c-000000000004",
                "opened_at": "2026-10-09T12:00:00Z",
            }
        ],
    }
    assert validator.is_valid(payload)
    assert validator.is_valid({**payload, "open_registers": []})
    assert not validator.is_valid({**payload, "expected_cash_cents": 200000})
    for patch in ({"cash_shift_id": "invalid"}, {"opened_at": "2026-10-09"}, {"balance": 100}):
        assert not validator.is_valid(
            {**payload, "open_registers": [{**payload["open_registers"][0], **patch}]}
        )


def test_general_discount_percent_is_optional_exact_decimal():
    root = Path(__file__).resolve().parents[2] / "packages/contracts/schemas"
    base_payload = {
        "branch_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "supplier_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
        "document_type": "invoice",
        "folio": "GEN-DISC-1",
        "document_date": "2026-11-28",
        "payment_method": "other",
        "paid_from_cash": False,
        "lines": [{
            "presentation_id": "018f6f73-2d0a-74f0-8f1c-000000000003",
            "quantity": "5", "unit_price": "45", "discount": "0", "tax": "0",
        }],
    }
    for filename, extra in (
        ("purchase-create-http-v1.schema.json", {}),
        ("purchase-update-http-v1.schema.json", {"expected_version": 1}),
    ):
        schema = json.loads((root / filename).read_text())
        assert "general_discount_percent" not in schema["required"]
        validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
        payload = {**base_payload, **extra}
        assert validator.is_valid(payload)
        assert validator.is_valid({**payload, "general_discount_percent": "10"})
        assert validator.is_valid({**payload, "general_discount_percent": "12.50"})
        assert not validator.is_valid({**payload, "general_discount_percent": 10})
        assert not validator.is_valid({**payload, "general_discount_percent": "-5"})
        assert not validator.is_valid({**payload, "general_discount_percent": ""})

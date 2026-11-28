from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = (
    ROOT
    / "apps/api/alembic/versions/202611281200_0109_purchase_general_discount.py"
)


def _migration():
    spec = importlib.util.spec_from_file_location("purchase_general_discount_migration", MIGRATION)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_general_discount_migration_is_additive_and_blocks_destructive_downgrade(tmp_path):
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'general_discount.db'}")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE purchase_documents (id VARCHAR(36) PRIMARY KEY)"))
        connection.execute(sa.text("INSERT INTO purchase_documents (id) VALUES ('legacy-1')"))
        module = _migration()
        module.op = Operations(MigrationContext.configure(connection))

        module.upgrade()
        columns = {
            column["name"]: column
            for column in sa.inspect(connection).get_columns("purchase_documents")
        }
        assert "general_discount_percent" in columns
        assert columns["general_discount_percent"]["nullable"] is False
        legacy_val = connection.execute(
            sa.text("SELECT general_discount_percent FROM purchase_documents WHERE id = 'legacy-1'")
        ).scalar_one()
        assert float(legacy_val) == 0.0

        connection.execute(
            sa.text(
                "INSERT INTO purchase_documents (id, general_discount_percent) "
                "VALUES ('purchase-1', 10.5)"
            )
        )
        with pytest.raises(RuntimeError, match="general_discount_percent > 0 exist"):
            module.downgrade()

        connection.execute(
            sa.text("UPDATE purchase_documents SET general_discount_percent = 0")
        )
        module.downgrade()
        assert "general_discount_percent" not in {
            column["name"] for column in sa.inspect(connection).get_columns("purchase_documents")
        }

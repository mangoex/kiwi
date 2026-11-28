"""Grant organization_branch_workspaces to legacy Administrador corporativo role.

Revision ID: 0108_corporate_admin_workspace_grant
Revises: 0107_scheduled_orders
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision = "0108_corporate_admin_workspace_grant"
down_revision = "0107_scheduled_orders"
branch_labels = depends_on = None

ORGANIZATION_ID = "018f6f73-2d0a-74f0-8f1c-000000000001"
CORPORATE_ADMIN_ROLE_ID = "018f6f73-2d0a-74f0-8f1c-000000000005"
AUTHORITY_KIND = "organization_branch_workspaces"
AUDIT_ID = str(uuid5(NAMESPACE_URL, "restaurantos:migration:0108_corporate_admin_workspace_grant"))


def upgrade() -> None:
    bind = op.get_bind()
    role = bind.execute(
        sa.text("SELECT organization_id, scope FROM roles WHERE id = :role_id"),
        {"role_id": CORPORATE_ADMIN_ROLE_ID},
    ).mappings().first()
    if not role or role["organization_id"] != ORGANIZATION_ID or role["scope"] != "organization":
        return

    exists = bind.execute(
        sa.text(
            "SELECT 1 FROM role_authority_grants "
            "WHERE role_id = :role_id AND authority_kind = :kind"
        ),
        {"role_id": CORPORATE_ADMIN_ROLE_ID, "kind": AUTHORITY_KIND},
    ).first()
    if exists:
        return

    now = datetime.now(timezone.utc)
    bind.execute(
        sa.text(
            "INSERT INTO role_authority_grants (role_id, authority_kind, created_at) "
            "VALUES (:role_id, :kind, :created_at)"
        ),
        {"role_id": CORPORATE_ADMIN_ROLE_ID, "kind": AUTHORITY_KIND, "created_at": now},
    )
    if not bind.execute(
        sa.text("SELECT 1 FROM audit_events WHERE id = :id"),
        {"id": AUDIT_ID},
    ).first():
        bind.execute(
            sa.text(
                "INSERT INTO audit_events "
                "(id, organization_id, branch_id, actor_user_id, action, entity_type, entity_id, "
                "payload, correlation_id, created_at) "
                "VALUES (:id, :organization_id, NULL, NULL, "
                "'rbac.corporate_admin_workspace_grant_enabled', 'role', :entity_id, :payload, "
                "NULL, :created_at)"
            ).bindparams(sa.bindparam("payload", type_=sa.JSON())),
            {
                "id": AUDIT_ID,
                "organization_id": ORGANIZATION_ID,
                "entity_id": CORPORATE_ADMIN_ROLE_ID,
                "payload": {"revision": revision, "authority_kind": AUTHORITY_KIND},
                "created_at": now,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM audit_events WHERE id = :id"), {"id": AUDIT_ID})
    bind.execute(
        sa.text(
            "DELETE FROM role_authority_grants "
            "WHERE role_id = :role_id AND authority_kind = :kind"
        ),
        {"role_id": CORPORATE_ADMIN_ROLE_ID, "kind": AUTHORITY_KIND},
    )

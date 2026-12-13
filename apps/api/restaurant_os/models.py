from __future__ import annotations

import sqlalchemy as sa

from restaurant_os.blind_cash_phase2_schema import tables as blind_cash_phase2_tables
from restaurant_os.delivery_fee_schema import tables as delivery_fee_tables
from restaurant_os.expense_schema_v1 import tables as expense_tables
from restaurant_os.financial_access_schema import tables as financial_access_tables
from restaurant_os.fiscal_command_schema import ORDER_SCOPE_INDEX
from restaurant_os.fiscal_command_schema import tables as fiscal_command_tables
from restaurant_os.fiscal_emitter_schema import LEGAL_ENTITY_INDEX
from restaurant_os.fiscal_emitter_schema import tables as fiscal_emitter_tables
from restaurant_os.mobile_customer_schema import mobile_tables as _mobile_tables
from restaurant_os.mobile_password_schema import password_tables as _mobile_password_tables
from restaurant_os.offline_authorization_schema import USER_SCOPE_INDEX
from restaurant_os.offline_authorization_schema import tables as offline_authorization_tables
from restaurant_os.offline_cutover_schema import table as offline_cutover_table
from restaurant_os.operational_intent_schema import WORKSPACE_SCOPE_INDEX
from restaurant_os.operational_intent_schema import table as operational_intent_table
from restaurant_os.order_exception_schema import tables as order_exception_tables
from restaurant_os.supplier_xml_schema import tables as supplier_xml_tables

metadata = sa.MetaData()
order_exception_authorizations, order_exception_consumptions = order_exception_tables(metadata)

(
    financial_owner_reviews, financial_access_grants, financial_access_grant_scopes,
    financial_access_commands, financial_access_grant_revocations, blind_cash_policy_revisions,
) = financial_access_tables(metadata)

(delivery_tariffs, delivery_tariff_versions, delivery_policies, delivery_charge_revisions,
 delivery_sale_snapshots, delivery_catalog_commands) = delivery_fee_tables(metadata)
expense_concepts, expense_documents, expense_commands = expense_tables(metadata)
(
    supplier_document_imports,
    supplier_document_import_conflicts,
    supplier_document_import_commands,
) = supplier_xml_tables(metadata)


organizations = sa.Table(
    "organizations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

legal_entities = sa.Table(
    "legal_entities",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(180), nullable=False),
    sa.Column("tax_id", sa.String(32), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)
sa.Index(
    LEGAL_ENTITY_INDEX, legal_entities.c.organization_id, legal_entities.c.id, unique=True
)

business_units = sa.Table(
    "business_units",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("legal_entity_id", sa.String(36), sa.ForeignKey("legal_entities.id"), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("code", sa.String(32), nullable=False),
    sa.Column("unit_type", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_business_units_organization_code"),
)

branches = sa.Table(
    "branches",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("legal_entity_id", sa.String(36), sa.ForeignKey("legal_entities.id"), nullable=False),
    sa.Column(
        "business_unit_id", sa.String(36), sa.ForeignKey("business_units.id"), nullable=False
    ),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("code", sa.String(32), nullable=False),
    sa.Column("timezone", sa.String(64), nullable=False, server_default="America/Mazatlan"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column(
        "pos_catalog_visuals_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
    ),
    sa.Column("street", sa.String(200), nullable=True),
    sa.Column("exterior_number", sa.String(32), nullable=True),
    sa.Column("interior_number", sa.String(32), nullable=True),
    sa.Column("neighborhood", sa.String(120), nullable=True),
    sa.Column("postal_code", sa.String(12), nullable=True),
    sa.Column("city", sa.String(100), nullable=True, server_default="CuliacÃ¡n"),
    sa.Column("state", sa.String(100), nullable=True, server_default="Sinaloa"),
    sa.Column("cross_streets", sa.String(250), nullable=True),
    sa.Column("latitude", sa.Numeric(10, 7), nullable=True),
    sa.Column("longitude", sa.Numeric(10, 7), nullable=True),
    sa.Column("phone", sa.String(32), nullable=True),
    sa.Column("google_review_url", sa.String(500), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_branches_organization_code"),
    sa.Index("uq_branches_organization_id_id", "organization_id", "id", unique=True),
)

branch_operating_hours = sa.Table(
    "branch_operating_hours",
    metadata,
    sa.Column(
        "branch_id",
        sa.String(36),
        sa.ForeignKey("branches.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("day_of_week", sa.SmallInteger(), primary_key=True),
    sa.Column(
        "organization_id",
        sa.String(36),
        sa.ForeignKey("organizations.id"),
        nullable=False,
    ),
    sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("open_time", sa.String(5), nullable=True),
    sa.Column("close_time", sa.String(5), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "day_of_week >= 0 AND day_of_week <= 6",
        name="ck_branch_operating_hours_day",
    ),
    sa.CheckConstraint(
        "(is_open = false AND open_time IS NULL AND close_time IS NULL) OR "
        "(is_open = true AND open_time IS NOT NULL "
        "AND close_time IS NOT NULL AND open_time < close_time)",
        name="ck_branch_operating_hours_times",
    ),
)

employee_code_registry = sa.Table(
    "employee_code_registry",
    metadata,
    sa.Column(
        "organization_id",
        sa.String(36),
        sa.ForeignKey("organizations.id"),
        primary_key=True,
    ),
    sa.Column("employee_code", sa.String(6), primary_key=True),
    sa.Column("subject_type", sa.String(16), nullable=False),
    sa.Column("subject_id", sa.String(36), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "length(employee_code) = 6",
        name="ck_employee_code_registry_length",
    ),
    sa.CheckConstraint(
        "subject_type IN ('user', 'driver')",
        name="ck_employee_code_registry_subject_type",
    ),
    sa.UniqueConstraint(
        "organization_id",
        "subject_type",
        "subject_id",
        name="uq_employee_code_registry_subject",
    ),
    sa.UniqueConstraint(
        "organization_id",
        "employee_code",
        "subject_id",
        name="uq_employee_code_registry_reference",
    ),
)

drivers = sa.Table(
    "drivers",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("employee_code", sa.String(6), nullable=True),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("license_number", sa.String(80), nullable=False),
    sa.Column("motorcycle_plate", sa.String(32), nullable=False),
    sa.Column("phone", sa.String(32), nullable=False),
    sa.Column("address", sa.String(500), nullable=False),
    sa.Column("emergency_contact_name", sa.String(160), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "employee_code", name="uq_drivers_organization_employee_code"
    ),
    sa.CheckConstraint(
        "employee_code IS NULL OR length(employee_code) = 6",
        name="ck_drivers_employee_code_length",
    ),
    sa.ForeignKeyConstraint(
        ["organization_id", "employee_code", "id"],
        [
            "employee_code_registry.organization_id",
            "employee_code_registry.employee_code",
            "employee_code_registry.subject_id",
        ],
        name="fk_drivers_employee_code_registry",
        onupdate="CASCADE",
    ),
)

warehouses = sa.Table(
    "warehouses",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column(
        "branch_id",
        sa.String(36),
        sa.ForeignKey("branches.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

roles = sa.Table(
    "roles",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("scope", sa.String(32), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "name", name="uq_roles_organization_name"),
)

permissions = sa.Table(
    "permissions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("code", sa.String(120), nullable=False, unique=True),
    sa.Column("description", sa.String(240), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("email", sa.String(180), nullable=False, unique=True),
    sa.Column("display_name", sa.String(160), nullable=False),
    sa.Column("employee_code", sa.String(6), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="invited"),
    sa.Column(
        "authorization_version",
        sa.Integer(),
        nullable=False,
        server_default="1",
        # Expansion compatibility: code may deploy before migration 0077.
        # Explicit version reads use the schema-aware helper in operations.py.
        _omit_from_statements=True,
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Index(USER_SCOPE_INDEX, "organization_id", "id", unique=True),
    sa.UniqueConstraint(
        "organization_id", "employee_code", name="uq_users_organization_employee_code"
    ),
    sa.CheckConstraint(
        "employee_code IS NULL OR length(employee_code) = 6",
        name="ck_users_employee_code_length",
    ),
    sa.CheckConstraint("authorization_version >= 1", name="ck_users_authorization_version"),
    sa.ForeignKeyConstraint(
        ["organization_id", "employee_code", "id"],
        [
            "employee_code_registry.organization_id",
            "employee_code_registry.employee_code",
            "employee_code_registry.subject_id",
        ],
        name="fk_users_employee_code_registry",
        onupdate="CASCADE",
    ),
)

user_credentials = sa.Table(
    "user_credentials",
    metadata,
    sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
    sa.Column("password_hash", sa.String(96), nullable=False),
    sa.Column("password_salt", sa.String(32), nullable=False),
    sa.Column("password_algorithm", sa.String(32), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

role_permissions = sa.Table(
    "role_permissions",
    metadata,
    sa.Column("role_id", sa.String(36), sa.ForeignKey("roles.id"), primary_key=True),
    sa.Column("permission_id", sa.String(36), sa.ForeignKey("permissions.id"), primary_key=True),
)

role_authority_grants = sa.Table(
    "role_authority_grants",
    metadata,
    sa.Column("role_id", sa.String(36), sa.ForeignKey("roles.id"), primary_key=True),
    sa.Column("authority_kind", sa.String(64), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "authority_kind IN ('organization_all_permissions', 'organization_branch_workspaces')",
        name="ck_role_authority_grants_kind",
    ),
)

branch_selection_commands = sa.Table(
    "branch_selection_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("source_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("target_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("authorization_version", sa.Integer(), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "actor_user_id", "idempotency_key",
        name="uq_branch_selection_commands_actor_key",
    ),
    sa.CheckConstraint("trim(idempotency_key) != ''", name="ck_branch_selection_commands_key"),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_branch_selection_commands_hash"),
    sa.CheckConstraint("authorization_version >= 1", name="ck_branch_selection_commands_version"),
)

branch_workspace_sessions = sa.Table(
    "branch_workspace_sessions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("authorization_version", sa.Integer(), nullable=False),
    sa.Column("token_hash", sa.String(64), nullable=False),
    sa.Column("secret_version", sa.Integer(), nullable=False),
    sa.Column("state", sa.String(32), nullable=False),
    sa.Column("selection_command_id", sa.String(36), sa.ForeignKey("branch_selection_commands.id")),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("authorization_version >= 1", name="ck_branch_workspace_authority_version"),
    sa.CheckConstraint("secret_version >= 1", name="ck_branch_workspace_secret_version"),
    sa.CheckConstraint("length(token_hash) = 64", name="ck_branch_workspace_token_hash"),
    sa.CheckConstraint(
        "state IN ('active', 'recovery_only', 'superseded', 'revoked', 'expired')",
        name="ck_branch_workspace_state",
    ),
    sa.Index(
        "uq_branch_workspace_operational_actor",
        "organization_id",
        "actor_user_id",
        unique=True,
        sqlite_where=sa.text("state IN ('active', 'recovery_only')"),
        postgresql_where=sa.text("state IN ('active', 'recovery_only')"),
    ),
)

branch_context_reissue_commands = sa.Table(
    "branch_context_reissue_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column(
        "context_id", sa.String(36), sa.ForeignKey("branch_workspace_sessions.id"), nullable=False
    ),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("authorization_version", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "actor_user_id",
        "idempotency_key",
        name="uq_branch_context_reissue_actor_key",
    ),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_branch_context_reissue_hash"),
    sa.CheckConstraint("trim(idempotency_key) != ''", name="ck_branch_context_reissue_key"),
    sa.CheckConstraint("authorization_version >= 1", name="ck_branch_context_reissue_version"),
)


profile_transition_mappings = sa.Table(
    "profile_transition_mappings",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("legacy_role_id", sa.String(36), sa.ForeignKey("roles.id"), nullable=False),
    sa.Column("target_role_id", sa.String(36), sa.ForeignKey("roles.id"), nullable=False),
    sa.Column("target_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("mapped_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("role_snapshot", sa.JSON(), nullable=True),
    sa.Column("provenance", sa.String(160), nullable=True),
    sa.Column("create_idempotency_key", sa.String(128), nullable=True),
    sa.Column("apply_idempotency_key", sa.String(128), nullable=True),
    sa.Column("reverse_idempotency_key", sa.String(128), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "status IN ('pending', 'mapped', 'reversed')",
        name="ck_profile_transition_mappings_status",
    ),
    sa.Index(
        "uq_profile_transition_mappings_open_target",
        "user_id",
        "target_role_id",
        unique=True,
        sqlite_where=sa.text("status IN ('pending', 'mapped')"),
        postgresql_where=sa.text("status IN ('pending', 'mapped')"),
    ),
    sa.UniqueConstraint(
        "organization_id",
        "create_idempotency_key",
        name="uq_profile_transition_mappings_create_key",
    ),
)

user_roles = sa.Table(
    "user_roles",
    metadata,
    sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
    sa.Column("role_id", sa.String(36), sa.ForeignKey("roles.id"), primary_key=True),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
)

audit_events = sa.Table(
    "audit_events",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column(
        "actor_agent_identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        nullable=True,
    ),
    sa.Column("action", sa.String(120), nullable=False),
    sa.Column("entity_type", sa.String(120), nullable=False),
    sa.Column("entity_id", sa.String(36), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("correlation_id", sa.String(36), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

# Admin AI stores a reviewed, redacted configuration proposal; it never stores a
# provider transcript, credentials, or an instruction executable by the provider.
admin_ai_proposals = sa.Table(
    "admin_ai_proposals",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column(
        "actor_agent_identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        nullable=True,
    ),
    sa.Column("origin", sa.String(24), nullable=False, server_default="HUMAN"),
    sa.Column("status", sa.String(32), nullable=False, server_default="DRAFT"),
    sa.Column("base_fingerprint", sa.String(64), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("reviewed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("apply_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("result", sa.JSON(), nullable=True),
    sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "status IN ('DRAFT', 'READY_FOR_REVIEW', 'APPLIED', 'REJECTED', 'EXPIRED')",
        name="ck_admin_ai_proposals_status",
    ),
    sa.CheckConstraint(
        "(actor_user_id IS NOT NULL AND actor_agent_identity_id IS NULL AND origin = 'HUMAN') "
        "OR (actor_user_id IS NULL AND actor_agent_identity_id IS NOT NULL "
        "AND origin = 'GROKBOT')",
        name="ck_admin_ai_proposals_actor_origin",
    ),
    sa.Index("ix_admin_ai_proposals_org_status", "organization_id", "status"),
)

attendance_checks = sa.Table(
    "attendance_checks",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("subject_type", sa.String(16), nullable=False),
    sa.Column("subject_id", sa.String(36), nullable=False),
    sa.Column("employee_code_snapshot", sa.String(6), nullable=False),
    sa.Column("employee_name_snapshot", sa.String(160), nullable=False),
    sa.Column("local_date", sa.Date(), nullable=False),
    sa.Column("daily_sequence", sa.Integer(), nullable=False),
    sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.CheckConstraint(
        "subject_type IN ('user', 'driver')", name="ck_attendance_checks_subject_type"
    ),
    sa.CheckConstraint("daily_sequence IN (1, 2)", name="ck_attendance_checks_daily_sequence"),
    sa.UniqueConstraint(
        "organization_id",
        "subject_type",
        "subject_id",
        "local_date",
        "daily_sequence",
        name="uq_attendance_checks_daily_sequence",
    ),
)

product_categories = sa.Table(
    "product_categories",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "name", name="uq_product_categories_org_name"),
    sa.Column("classification_code", sa.String(16), nullable=True),
    sa.Column("configuration_version", sa.Integer(), nullable=False, server_default="1"),
    sa.CheckConstraint(
        "classification_code IN ('food', 'drinks', 'other')", name="ck_category_classification"
    ),
    sa.CheckConstraint("configuration_version > 0", name="ck_category_configuration_version"),
)

category_configuration_commands = sa.Table(
    "category_configuration_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("operation", sa.String(64), nullable=False),
    sa.Column("idempotency_key", sa.String(200), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "actor_user_id",
        "operation",
        "idempotency_key",
        name="uq_category_configuration_command",
    ),
)

# ADMIN-RETRO-001 stores administrative ordering independently from the POS
# commercial ``display_order``.  The two complete sequences are validated in
# the domain service against the active corporate category set.
admin_category_priority_configs = sa.Table(
    "admin_category_priority_configs",
    metadata,
    sa.Column(
        "organization_id", sa.String(36), sa.ForeignKey("organizations.id"), primary_key=True
    ),
    sa.Column("view_category_ids", sa.JSON(), nullable=False),
    sa.Column("print_category_ids", sa.JSON(), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("version > 0", name="ck_admin_category_priority_configs_version"),
)

category_option_groups = sa.Table(
    "category_option_groups",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("category_id", sa.String(36), sa.ForeignKey("product_categories.id"), nullable=False),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("selection_mode", sa.String(16), nullable=False, server_default="single"),
    sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="inactive"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "selection_mode = 'single'", name="ck_category_option_groups_selection_mode"
    ),
    sa.CheckConstraint("is_required", name="ck_category_option_groups_required"),
    sa.CheckConstraint(
        "status IN ('active', 'inactive', 'archived')", name="ck_category_option_groups_status"
    ),
    sa.UniqueConstraint(
        "organization_id", "category_id", name="uq_category_option_groups_organization_category"
    ),
)

category_option_values = sa.Table(
    "category_option_values",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "group_id", sa.String(36), sa.ForeignKey("category_option_groups.id"), nullable=False
    ),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "status IN ('active', 'inactive', 'archived')", name="ck_category_option_values_status"
    ),
    sa.UniqueConstraint("group_id", "code", name="uq_category_option_values_group_code"),
)

product_option_value_assignments = sa.Table(
    "product_option_value_assignments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column(
        "group_id", sa.String(36), sa.ForeignKey("category_option_groups.id"), nullable=False
    ),
    sa.Column(
        "option_value_id",
        sa.String(36),
        sa.ForeignKey("category_option_values.id"),
        nullable=False,
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "product_id", "group_id", name="uq_product_option_value_assignments_product_group"
    ),
)

products = sa.Table(
    "products",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("category_id", sa.String(36), sa.ForeignKey("product_categories.id"), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("sku", sa.String(64), nullable=False),
    sa.Column("description", sa.String(360), nullable=True),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("image_url", sa.String(512), nullable=True),
    sa.Column("catalog_scope", sa.String(24), nullable=False, server_default="organization"),
    sa.Column("source_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
)

catalog_product_configuration_commands = sa.Table(
    "catalog_product_configuration_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("command_type", sa.String(16), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("status", sa.String(24), nullable=False),
    sa.Column("result", sa.JSON(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "idempotency_key",
        name="uq_catalog_product_configuration_commands_org_key",
    ),
    sa.CheckConstraint(
        "command_type IN ('create', 'update')",
        name="ck_catalog_product_configuration_commands_type",
    ),
    sa.CheckConstraint(
        "status IN ('processing', 'completed')",
        name="ck_catalog_product_configuration_commands_status",
    ),
)

modifier_sets = sa.Table(
    "modifier_sets",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "name", name="uq_modifier_sets_org_name"),
    sa.CheckConstraint("version >= 0", name="ck_modifier_sets_version"),
    sa.CheckConstraint("status IN ('active', 'archived')", name="ck_modifier_sets_status"),
)

modifier_set_products = sa.Table(
    "modifier_set_products",
    metadata,
    sa.Column(
        "modifier_set_id", sa.String(36), sa.ForeignKey("modifier_sets.id"), primary_key=True
    ),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('active', 'archived')", name="ck_modifier_set_products_status"),
    sa.Index("ix_modifier_set_products_product_status", "product_id", "status"),
)

modifier_set_configuration_commands = sa.Table(
    "modifier_set_configuration_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("modifier_set_id", sa.String(36), sa.ForeignKey("modifier_sets.id"), nullable=True),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_modifier_set_commands_org_key"
    ),
)

modifier_groups = sa.Table(
    "modifier_groups",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
    sa.Column(
        "modifier_set_id", sa.String(36), sa.ForeignKey("modifier_sets.id"), nullable=True
    ),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("minimum_selections", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("maximum_selections", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("included_selections", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("station", sa.String(32), nullable=True),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("product_id", "name", name="uq_modifier_group_product_name"),
    sa.UniqueConstraint("modifier_set_id", "name", name="uq_modifier_group_set_name"),
    sa.CheckConstraint(
        "(product_id IS NOT NULL AND modifier_set_id IS NULL) OR "
        "(product_id IS NULL AND modifier_set_id IS NOT NULL)",
        name="ck_modifier_groups_single_owner",
    ),
    sa.CheckConstraint(
        "included_selections >= 0 AND included_selections <= maximum_selections",
        name="ck_modifier_groups_included_range",
    ),
)

modifier_options = sa.Table(
    "modifier_options",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("group_id", sa.String(36), sa.ForeignKey("modifier_groups.id"), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("effect_type", sa.String(24), nullable=False),
    sa.Column("price_delta_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("component_product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
    sa.Column("component_quantity", sa.Numeric(18, 6), nullable=True),
    sa.Column(
        "affected_item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=True
    ),
    sa.Column(
        "replacement_item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=True
    ),
    sa.Column("remove_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("add_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("inventory_effect", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("kitchen_text", sa.String(240), nullable=False),
    sa.Column("station", sa.String(32), nullable=True),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("group_id", "name", name="uq_modifier_option_group_name"),
    sa.Index("ix_modifier_options_component_product_id", "component_product_id"),
    sa.CheckConstraint(
        "price_delta_cents BETWEEN 0 AND 2147483647",
        name="ck_modifier_options_price_nonnegative",
    ),
    sa.CheckConstraint(
        "component_quantity IS NULL OR component_quantity > 0",
        name="ck_modifier_options_component_quantity_positive",
    ),
    sa.CheckConstraint(
        "(effect_type = 'product_component' AND component_product_id IS NOT NULL "
        "AND component_quantity IS NOT NULL AND affected_item_id IS NULL "
        "AND replacement_item_id IS NULL) OR "
        "(effect_type <> 'product_component' AND component_product_id IS NULL "
        "AND component_quantity IS NULL)",
        name="ck_modifier_options_component_authority",
    ),
)

product_modifier_configurations = sa.Table(
    "product_modifier_configurations",
    metadata,
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("version >= 0", name="ck_product_modifier_configurations_version"),
)

modifier_configuration_commands = sa.Table(
    "modifier_configuration_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "idempotency_key",
        name="uq_modifier_configuration_commands_org_key",
    ),
)

branch_modifier_options = sa.Table(
    "branch_modifier_options",
    metadata,
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("option_id", sa.String(36), sa.ForeignKey("modifier_options.id"), primary_key=True),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("price_delta_cents", sa.Integer(), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "price_delta_cents IS NULL OR price_delta_cents BETWEEN 0 AND 2147483647",
        name="ck_branch_modifier_options_price_nonnegative",
    ),
)

ingredient_variations = sa.Table(
    "ingredient_variations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column(
        "inventory_item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False
    ),
    sa.Column("add_label", sa.String(120), nullable=False),
    sa.Column("remove_label", sa.String(120), nullable=False),
    sa.Column("portion_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("sale_price_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("station", sa.String(32), nullable=True),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "inventory_item_id", name="uq_ingredient_variation_org_item"
    ),
)

order_comment_presets = sa.Table(
    "order_comment_presets",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("text", sa.String(120), nullable=False),
    sa.Column("text_normalized", sa.String(120), nullable=False),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "text_normalized", name="uq_order_comment_preset_org_normalized"
    ),
)

order_comment_products = sa.Table(
    "order_comment_products",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "comment_preset_id",
        sa.String(36),
        sa.ForeignKey("order_comment_presets.id"),
        nullable=False,
    ),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("comment_preset_id", "product_id", name="uq_order_comment_product_pair"),
)

ingredient_variation_products = sa.Table(
    "ingredient_variation_products",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "variation_id", sa.String(36), sa.ForeignKey("ingredient_variations.id"), nullable=False
    ),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("allow_add", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("allow_remove", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("add_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("remove_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("charge_additional", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("add_price_delta_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column(
        "add_option_id",
        sa.String(36),
        sa.ForeignKey("modifier_options.id"),
        nullable=True,
        unique=True,
    ),
    sa.Column(
        "remove_option_id",
        sa.String(36),
        sa.ForeignKey("modifier_options.id"),
        nullable=True,
        unique=True,
    ),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("variation_id", "product_id", name="uq_ingredient_variation_product"),
    sa.CheckConstraint("allow_add OR allow_remove", name="ck_ingredient_variation_actions"),
    sa.CheckConstraint(
        "NOT allow_add OR add_quantity > 0", name="ck_ingredient_variation_add_quantity"
    ),
    sa.CheckConstraint("remove_quantity >= 0", name="ck_ingredient_variation_remove_quantity"),
    sa.CheckConstraint(
        "NOT charge_additional OR (allow_add AND add_price_delta_cents > 0)",
        name="ck_ingredient_variation_charge",
    ),
    sa.CheckConstraint(
        "charge_additional OR add_price_delta_cents = 0",
        name="ck_ingredient_variation_free_price",
    ),
)

ingredient_variation_commands = sa.Table(
    "ingredient_variation_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column(
        "variation_id", sa.String(36), sa.ForeignKey("ingredient_variations.id"), nullable=False
    ),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False, unique=True),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=True),
    sa.Column("status", sa.String(24), nullable=False, server_default="processing"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

price_versions = sa.Table(
    "price_versions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("price_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
    sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

branch_product_availability = sa.Table(
    "branch_product_availability",
    metadata,
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

branch_product_digital_visibility = sa.Table(
    "branch_product_digital_visibility",
    metadata,
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("is_visible", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "is_visible = false",
        name="ck_branch_product_digital_visibility_exclusion",
    ),
)

inventory_units = sa.Table(
    "inventory_units",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("code", sa.String(24), nullable=False),
    sa.Column("name", sa.String(80), nullable=False),
    sa.Column("dimension", sa.String(24), nullable=False, server_default="discrete"),
    sa.Column("precision_scale", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_inventory_units_org_code"),
)

suppliers = sa.Table(
    "suppliers",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("code", sa.String(32), nullable=False),
    sa.Column("commercial_name", sa.String(180), nullable=False),
    sa.Column("legal_name", sa.String(180), nullable=True),
    sa.Column("tax_id", sa.String(16), nullable=True),
    sa.Column("tax_regime", sa.String(12), nullable=True),
    sa.Column("fiscal_address", sa.String(500), nullable=True),
    sa.Column("fiscal_postal_code", sa.String(12), nullable=True),
    sa.Column("municipality", sa.String(100), nullable=True),
    sa.Column("state", sa.String(100), nullable=True),
    sa.Column("country", sa.String(2), nullable=False, server_default="MX"),
    sa.Column("billing_email", sa.String(180), nullable=True),
    sa.Column("phone", sa.String(32), nullable=True),
    sa.Column("supplier_type", sa.String(64), nullable=False, server_default="insumos"),
    sa.Column("credit_days", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("credit_limit", sa.Numeric(18, 2), nullable=True),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("minimum_amount", sa.Numeric(18, 2), nullable=True),
    sa.Column("usual_lead_time_days", sa.Integer(), nullable=True),
    sa.Column("delivery_days", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("payment_methods", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("accounting_reference", sa.String(120), nullable=True),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_suppliers_organization_code"),
)

supplier_contacts = sa.Table(
    "supplier_contacts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("position_area", sa.String(120), nullable=True),
    sa.Column("phone", sa.String(32), nullable=True),
    sa.Column("whatsapp", sa.String(32), nullable=True),
    sa.Column("email", sa.String(180), nullable=True),
    sa.Column("contact_type", sa.String(32), nullable=False),
    sa.Column("schedule", sa.String(160), nullable=True),
    sa.Column("primary_for_orders", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("primary_for_billing", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("primary_for_collection", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("notes", sa.String(400), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

supplier_branch_terms = sa.Table(
    "supplier_branch_terms",
    metadata,
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), primary_key=True),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("lead_time_days", sa.Integer(), nullable=True),
    sa.Column("minimum_amount", sa.Numeric(18, 2), nullable=True),
    sa.Column("notes", sa.String(400), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

purchase_presentations = sa.Table(
    "purchase_presentations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=False),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("name", sa.String(180), nullable=False),
    sa.Column("package_type", sa.String(40), nullable=False),
    sa.Column("commercial_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column(
        "commercial_unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False
    ),
    sa.Column("base_unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("base_unit_yield", sa.Numeric(18, 6), nullable=False),
    sa.Column("gross_content", sa.Numeric(18, 6), nullable=True),
    sa.Column("net_content", sa.Numeric(18, 6), nullable=True),
    sa.Column("usable_content", sa.Numeric(18, 6), nullable=False),
    sa.Column("yield_percent", sa.Numeric(9, 6), nullable=False),
    sa.Column("barcode", sa.String(64), nullable=True),
    sa.Column("tax_rate", sa.Numeric(9, 6), nullable=False, server_default="0"),
    sa.Column("last_net_price", sa.Numeric(18, 6), nullable=False),
    sa.Column("cost_per_base_unit", sa.Numeric(18, 6), nullable=False),
    sa.Column("is_preferred", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_purchase_presentations_org_code"),
)

supplier_price_history = sa.Table(
    "supplier_price_history",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "presentation_id", sa.String(36), sa.ForeignKey("purchase_presentations.id"), nullable=False
    ),
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=False),
    sa.Column("net_price", sa.Numeric(18, 6), nullable=False),
    sa.Column("cost_per_base_unit", sa.Numeric(18, 6), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column(
        "effective_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=True),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=True),
    sa.Column("source_type", sa.String(48), nullable=True),
    sa.Column("source_id", sa.String(36), nullable=True),
    sa.Column("source_line_id", sa.String(36), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

inventory_items = sa.Table(
    "inventory_items",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("sku", sa.String(64), nullable=False),
    sa.Column("base_unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("item_type", sa.String(32), nullable=False, server_default="ingredient"),
    sa.Column("category_name", sa.String(120), nullable=True),
    sa.Column("catalog_scope", sa.String(24), nullable=False, server_default="organization"),
    sa.Column("source_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "sku", name="uq_inventory_items_org_sku"),
)

inventory_stock_thresholds = sa.Table(
    "inventory_stock_thresholds",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("minimum_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("maximum_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("minimum_quantity >= 0", name="ck_inventory_stock_thresholds_minimum"),
    sa.CheckConstraint(
        "maximum_quantity >= minimum_quantity", name="ck_inventory_stock_thresholds_range"
    ),
    sa.CheckConstraint("version > 0", name="ck_inventory_stock_thresholds_version"),
    sa.UniqueConstraint(
        "organization_id",
        "branch_id",
        "warehouse_id",
        "item_id",
        name="uq_inventory_stock_thresholds_scope_item",
    ),
)

recipes = sa.Table(
    "recipes",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
    sa.Column("output_item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=True),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("recipe_type", sa.String(24), nullable=False, server_default="sale"),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("yield_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("yield_unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
    sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("product_id", "version", name="uq_recipes_product_version"),
    sa.UniqueConstraint("output_item_id", "version", name="uq_recipes_output_item_version"),
)

recipe_components = sa.Table(
    "recipe_components",
    metadata,
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), primary_key=True),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), primary_key=True),
    sa.Column("quantity_base_units", sa.Numeric(18, 6), nullable=False),
    sa.Column("unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("net_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("waste_rate", sa.Numeric(9, 6), nullable=False, server_default="0"),
    sa.Column("gross_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("notes", sa.String(400), nullable=True),
)

# PRD-FR-242: a fixed combo is versioned separately from each component's recipe.
product_compositions = sa.Table(
    "product_compositions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("combo_product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="active"),
    sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
    sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("version > 0", name="ck_product_compositions_version"),
    sa.CheckConstraint("status IN ('active', 'superseded')", name="ck_product_compositions_status"),
    sa.UniqueConstraint(
        "combo_product_id", "branch_id", "version", name="uq_product_compositions_scope_version"
    ),
)

product_composition_components = sa.Table(
    "product_composition_components",
    metadata,
    sa.Column(
        "composition_id", sa.String(36), sa.ForeignKey("product_compositions.id"), primary_key=True
    ),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), primary_key=True),
    sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("sort_order", sa.Integer(), nullable=False),
    sa.CheckConstraint("quantity > 0", name="ck_product_composition_components_quantity"),
)

product_composition_commands = sa.Table(
    "product_composition_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_product_composition_commands_key"
    ),
)

order_line_component_snapshots = sa.Table(
    "order_line_component_snapshots",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("order_line_id", sa.String(36), sa.ForeignKey("order_lines.id"), nullable=False),
    sa.Column(
        "production_task_id", sa.String(36), sa.ForeignKey("production_tasks.id"), nullable=False
    ),
    sa.Column(
        "composition_id", sa.String(36), sa.ForeignKey("product_compositions.id"), nullable=False
    ),
    sa.Column("composition_version", sa.Integer(), nullable=False),
    sa.Column("component_product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("component_product_name", sa.String(160), nullable=False),
    sa.Column("component_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), nullable=True),
    sa.Column("recipe_version", sa.Integer(), nullable=True),
    sa.Column("recipe_components", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "order_line_id", "component_product_id", name="uq_order_line_component_snapshots_component"
    ),
    sa.UniqueConstraint("production_task_id", name="uq_order_line_component_snapshots_task"),
)

# PCO-007: the command is retained independently of the immutable recipe
# history so a replay can return the original redacted response safely.
recipe_version_commands = sa.Table(
    "recipe_version_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_recipe_version_commands_key"
    ),
    sa.CheckConstraint("trim(idempotency_key) != ''", name="ck_recipe_version_commands_key"),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_recipe_version_commands_hash"),
)

admin_recipe_bulk_commands = sa.Table(
    "admin_recipe_bulk_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("preview_fingerprint", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("trim(idempotency_key) != ''", name="ck_admin_recipe_bulk_commands_key"),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_admin_recipe_bulk_commands_hash"),
    sa.CheckConstraint(
        "length(preview_fingerprint) = 64", name="ck_admin_recipe_bulk_commands_preview_hash"
    ),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_admin_recipe_bulk_commands_key"
    ),
)

recipe_cost_calculations = sa.Table(
    "recipe_cost_calculations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("cost_before_waste", sa.Numeric(18, 6), nullable=False),
    sa.Column("waste_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("total_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("cost_per_yield_unit", sa.Numeric(18, 6), nullable=False),
    sa.Column("breakdown", sa.JSON(), nullable=False),
    sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("calculated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
)


production_batches = sa.Table(
    "production_batches",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), nullable=False),
    sa.Column("output_item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("lot_code", sa.String(80), nullable=False),
    sa.Column("planned_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("actual_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("actual_waste_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("total_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("confirmed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint("branch_id", "lot_code", name="uq_production_batch_branch_lot"),
)

order_line_consumption_snapshots = sa.Table(
    "order_line_consumption_snapshots",
    metadata,
    sa.Column("order_line_id", sa.String(36), sa.ForeignKey("order_lines.id"), primary_key=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("recipe_id", sa.String(36), sa.ForeignKey("recipes.id"), nullable=False),
    sa.Column("recipe_version", sa.Integer(), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("components", sa.JSON(), nullable=False),
    sa.Column("modifiers", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("total_theoretical_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

waste_reasons = sa.Table(
    "waste_reasons",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("code", sa.String(40), nullable=False),
    sa.Column("name", sa.String(120), nullable=False),
    sa.Column("classification", sa.String(40), nullable=False),
    sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "code", name="uq_waste_reason_organization_code"),
)

waste_records = sa.Table(
    "waste_records",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("reason_id", sa.String(36), sa.ForeignKey("waste_reasons.id"), nullable=False),
    sa.Column("stage", sa.String(48), nullable=False),
    sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("total_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("confirmed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("reversed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("movement_id", sa.String(36), sa.ForeignKey("inventory_movements.id"), nullable=True),
    sa.Column(
        "reversal_movement_id",
        sa.String(36),
        sa.ForeignKey("inventory_movements.id"),
        nullable=True,
    ),
    sa.Column("confirmation_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("reversal_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("reversal_reason", sa.String(400), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
)

inventory_transfers = sa.Table(
    "inventory_transfers",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("source_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("source_warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("destination_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column(
        "destination_warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False
    ),
    sa.Column("folio", sa.String(64), nullable=False),
    sa.Column("status", sa.String(40), nullable=False, server_default="draft"),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("cancellation_reason", sa.String(400), nullable=True),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("sent_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("received_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("cancelled_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("send_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("receive_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint("source_branch_id", "folio", name="uq_inventory_transfer_source_folio"),
)

inventory_transfer_lines = sa.Table(
    "inventory_transfer_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "transfer_id", sa.String(36), sa.ForeignKey("inventory_transfers.id"), nullable=False
    ),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("requested_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("sent_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("received_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("difference_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("sent_total_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("received_total_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("difference_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("difference_reason", sa.String(400), nullable=True),
    sa.Column("condition", sa.String(40), nullable=True),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column(
        "out_movement_id", sa.String(36), sa.ForeignKey("inventory_movements.id"), nullable=True
    ),
    sa.Column(
        "in_movement_id", sa.String(36), sa.ForeignKey("inventory_movements.id"), nullable=True
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("transfer_id", "item_id", name="uq_inventory_transfer_line_item"),
)

physical_count_sessions = sa.Table(
    "physical_count_sessions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("folio", sa.String(64), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="counting"),
    sa.Column("scope", sa.String(32), nullable=False, server_default="all_active"),
    sa.Column("scope_definition", sa.JSON(), nullable=False, server_default="{}"),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("cancellation_reason", sa.String(400), nullable=True),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("submitted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("approved_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("closed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("cancelled_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("approval_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint("branch_id", "folio", name="uq_physical_count_branch_folio"),
)
sa.Index(
    "uq_physical_count_active_branch",
    physical_count_sessions.c.branch_id,
    unique=True,
    postgresql_where=physical_count_sessions.c.status.in_(
        ["counting", "submitted", "approved"]
    ),
    sqlite_where=physical_count_sessions.c.status.in_(
        ["counting", "submitted", "approved"]
    ),
)

physical_count_lines = sa.Table(
    "physical_count_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "session_id", sa.String(36), sa.ForeignKey("physical_count_sessions.id"), nullable=False
    ),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("theoretical_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("snapshot_unit_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("snapshot_value", sa.Numeric(18, 6), nullable=False),
    sa.Column("counted_quantity", sa.Numeric(18, 6), nullable=True),
    sa.Column("snapshot_difference", sa.Numeric(18, 6), nullable=True),
    sa.Column("approval_ledger_quantity", sa.Numeric(18, 6), nullable=True),
    sa.Column("adjustment_quantity", sa.Numeric(18, 6), nullable=True),
    sa.Column("adjustment_unit_cost", sa.Numeric(18, 6), nullable=True),
    sa.Column("adjustment_cost", sa.Numeric(18, 6), nullable=True),
    sa.Column(
        "adjustment_movement_id",
        sa.String(36),
        sa.ForeignKey("inventory_movements.id"),
        nullable=True,
    ),
    sa.Column("captured_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("capture_version", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.UniqueConstraint("session_id", "item_id", name="uq_physical_count_line_item"),
)

physical_count_line_entries = sa.Table(
    "physical_count_line_entries",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "line_id",
        sa.String(36),
        sa.ForeignKey("physical_count_lines.id", ondelete="CASCADE"),
        nullable=False,
    ),
    sa.Column(
        "presentation_id",
        sa.String(36),
        sa.ForeignKey("purchase_presentations.id"),
        nullable=True,
    ),
    sa.Column("presentation_code_snapshot", sa.String(64), nullable=True),
    sa.Column("presentation_name_snapshot", sa.String(180), nullable=True),
    sa.Column("commercial_unit_code_snapshot", sa.String(24), nullable=True),
    sa.Column("base_unit_yield_snapshot", sa.Numeric(18, 6), nullable=False),
    sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("converted_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("captured_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("sort_order", sa.Integer(), nullable=False),
    sa.UniqueConstraint("line_id", "sort_order", name="uq_physical_count_entry_order"),
)

inventory_movements = sa.Table(
    "inventory_movements",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("movement_type", sa.String(48), nullable=False),
    sa.Column("quantity_delta", sa.Numeric(18, 6), nullable=False),
    sa.Column("unit_id", sa.String(36), sa.ForeignKey("inventory_units.id"), nullable=False),
    sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("total_cost", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column(
        "effective_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("document_type", sa.String(48), nullable=True),
    sa.Column("document_id", sa.String(36), nullable=True),
    sa.Column("reference", sa.String(120), nullable=True),
    sa.Column("reason", sa.String(240), nullable=False),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="confirmed"),
    sa.Column(
        "reversal_of_id", sa.String(36), sa.ForeignKey("inventory_movements.id"), nullable=True
    ),
    sa.Column("source_type", sa.String(80), nullable=True),
    sa.Column("source_id", sa.String(36), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Index(
        "ix_inventory_movements_org_branch_effective_id",
        "organization_id",
        "branch_id",
        "effective_at",
        "id",
    ),
)

cash_movement_concepts = sa.Table(
    "cash_movement_concepts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="active"),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active', 'archived')", name="ck_cash_concepts_status"),
    sa.UniqueConstraint("organization_id", "code", name="uq_cash_concepts_org_code"),
)

cash_movement_concept_versions = sa.Table(
    "cash_movement_concept_versions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "concept_id",
        sa.String(36),
        sa.ForeignKey("cash_movement_concepts.id"),
        nullable=False,
    ),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("allowed_movement_type", sa.String(16), nullable=False),
    sa.Column("requires_reference", sa.Boolean(), nullable=False),
    sa.Column("requires_evidence", sa.Boolean(), nullable=False),
    sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("version > 0", name="ck_cash_concept_versions_positive"),
    sa.CheckConstraint(
        "allowed_movement_type IN ('deposit', 'withdrawal', 'both')",
        name="ck_cash_concept_versions_type",
    ),
    sa.CheckConstraint("requires_reference", name="ck_cash_concept_versions_reference"),
    sa.CheckConstraint("requires_evidence", name="ck_cash_concept_versions_evidence"),
    sa.UniqueConstraint("concept_id", "version", name="uq_cash_concept_versions_number"),
)

cash_concept_commands = sa.Table(
    "cash_concept_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column(
        "target_concept_id",
        sa.String(36),
        sa.ForeignKey("cash_movement_concepts.id"),
        nullable=False,
    ),
    sa.Column("command_type", sa.String(24), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "command_type IN ('create', 'version', 'archive')",
        name="ck_cash_concept_commands_type",
    ),
    sa.CheckConstraint("status = 'completed'", name="ck_cash_concept_commands_status"),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_cash_concept_commands_org_key"
    ),
)

cash_movements = sa.Table(
    "cash_movements",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False),
    sa.Column("movement_type", sa.String(32), nullable=False),
    sa.Column("amount_cents", sa.Integer(), nullable=False),
    sa.Column("reason_code", sa.String(48), nullable=False),
    sa.Column("reason", sa.String(240), nullable=False),
    sa.Column("source_type", sa.String(48), nullable=True),
    sa.Column("source_id", sa.String(36), nullable=True),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False, unique=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="confirmed"),
    sa.Column("reversal_of_id", sa.String(36), sa.ForeignKey("cash_movements.id"), nullable=True),
    sa.Column(
        "concept_id", sa.String(36), sa.ForeignKey("cash_movement_concepts.id"), nullable=True
    ),
    sa.Column(
        "concept_version_id",
        sa.String(36),
        sa.ForeignKey("cash_movement_concept_versions.id"),
        nullable=True,
    ),
    sa.Column("concept_snapshot", sa.JSON(), nullable=True),
    sa.Column("reference", sa.String(600), nullable=True),
    sa.Column("evidence_refs", sa.JSON(), nullable=True),
    sa.Column(
        "compensates_movement_id",
        sa.String(36),
        sa.ForeignKey("cash_movements.id"),
        nullable=True,
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

sa.Index(
    "uq_cash_movements_compensates_movement",
    cash_movements.c.compensates_movement_id,
    unique=True,
    sqlite_where=cash_movements.c.compensates_movement_id.is_not(None),
    postgresql_where=cash_movements.c.compensates_movement_id.is_not(None),
)

sa.Index(
    "ix_cash_movements_branch_shift_created",
    cash_movements.c.branch_id,
    cash_movements.c.cash_shift_id,
    cash_movements.c.created_at,
)

cash_movement_commands = sa.Table(
    "cash_movement_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column(
        "target_movement_id", sa.String(36), sa.ForeignKey("cash_movements.id"), nullable=True
    ),
    sa.Column("command_type", sa.String(24), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "command_type IN ('create', 'compensate')", name="ck_cash_movement_commands_type"
    ),
    sa.CheckConstraint("status = 'completed'", name="ck_cash_movement_commands_status"),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_cash_movement_commands_org_key"
    ),
)

purchase_documents = sa.Table(
    "purchase_documents",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=False),
    sa.Column("document_type", sa.String(32), nullable=False),
    sa.Column("folio", sa.String(80), nullable=False),
    sa.Column("document_date", sa.DateTime(timezone=True), nullable=False),
    sa.Column("delivered_by_name", sa.String(160), nullable=True),
    sa.Column("subtotal", sa.Numeric(18, 6), nullable=False),
    sa.Column("general_discount_percent", sa.Numeric(9, 6), nullable=False, server_default="0"),
    sa.Column("discount_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("tax_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("freight_total", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("total", sa.Numeric(18, 6), nullable=False),
    sa.Column("payment_method", sa.String(32), nullable=False),
    sa.Column("paid_from_cash", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("cash_movement_id", sa.String(36), sa.ForeignKey("cash_movements.id"), nullable=True),
    sa.Column("evidence_url", sa.String(600), nullable=True),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column(
        "created_by_agent_identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        nullable=True,
    ),
    sa.Column("origin", sa.String(24), nullable=False, server_default="HUMAN"),
    sa.Column("confirmed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("cancelled_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("confirmation_idempotency_key", sa.String(180), nullable=True, unique=True),
    sa.Column("cancellation_reason", sa.String(400), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint(
        "branch_id", "supplier_id", "document_type", "folio", name="uq_purchase_document_identity"
    ),
    sa.CheckConstraint(
        "(created_by IS NOT NULL AND created_by_agent_identity_id IS NULL AND origin = 'HUMAN') "
        "OR (created_by IS NULL AND created_by_agent_identity_id IS NOT NULL "
        "AND origin = 'GROKBOT')",
        name="ck_purchase_documents_creator_origin",
    ),
    sa.CheckConstraint("version >= 1", name="ck_purchase_documents_version"),
    sa.CheckConstraint(
        "general_discount_percent >= 0 AND general_discount_percent <= 100",
        name="ck_purchase_documents_general_discount_percent",
    ),
)

corporate_purchase_orders = sa.Table(
    "corporate_purchase_orders",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("legal_entity_id", sa.String(36), sa.ForeignKey("legal_entities.id"), nullable=False),
    sa.Column("supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=False),
    sa.Column("folio", sa.String(80), nullable=False),
    sa.Column("order_date", sa.DateTime(timezone=True), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("subtotal", sa.Numeric(18, 6), nullable=False),
    sa.Column("discount_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("tax_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("total", sa.Numeric(18, 6), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("allocation_policy_version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("approved_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("cancelled_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("cancellation_reason", sa.String(400), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "legal_entity_id", "supplier_id", "folio",
        name="uq_corporate_purchase_order_identity",
    ),
    sa.CheckConstraint(
        "status IN ('DRAFT', 'APPROVED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')",
        name="ck_corporate_purchase_orders_status",
    ),
    sa.CheckConstraint("version >= 1", name="ck_corporate_purchase_orders_version"),
    sa.CheckConstraint(
        "allocation_policy_version IN (1, 2)", name="ck_corporate_allocation_policy"
    ),
)

corporate_purchase_order_lines = sa.Table(
    "corporate_purchase_order_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "order_id", sa.String(36), sa.ForeignKey("corporate_purchase_orders.id"), nullable=False
    ),
    sa.Column(
        "presentation_id", sa.String(36), sa.ForeignKey("purchase_presentations.id"), nullable=False
    ),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("presentation_snapshot", sa.JSON(), nullable=False),
    sa.Column("presentation_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("base_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("unit_price", sa.Numeric(18, 6), nullable=False),
    sa.Column("discount", sa.Numeric(18, 6), nullable=False),
    sa.Column("tax", sa.Numeric(18, 6), nullable=False),
    sa.Column("line_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("inventory_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("cost_per_base_unit", sa.Numeric(18, 6), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

corporate_purchase_allocations = sa.Table(
    "corporate_purchase_allocations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "order_line_id", sa.String(36), sa.ForeignKey("corporate_purchase_order_lines.id"),
        nullable=False,
    ),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("presentation_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("base_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("allocation_sequence", sa.Integer(), nullable=True),
    sa.Column("inventory_cost_target", sa.Numeric(18, 6), nullable=True),
    sa.Column(
        "received_presentation_quantity",
        sa.Numeric(18, 6),
        nullable=False,
        server_default="0",
    ),
    sa.Column("received_base_quantity", sa.Numeric(18, 6), nullable=False, server_default="0"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "order_line_id", "branch_id", "warehouse_id", name="uq_corporate_purchase_allocation"
    ),
    sa.CheckConstraint("presentation_quantity > 0", name="ck_corporate_allocation_quantity"),
    sa.UniqueConstraint(
        "order_line_id", "allocation_sequence", name="uq_corporate_allocation_sequence"
    ),
    sa.CheckConstraint(
        "(allocation_sequence IS NULL AND inventory_cost_target IS NULL) OR "
        "(allocation_sequence >= 0 AND inventory_cost_target >= 0 AND "
        "allocation_sequence IS NOT NULL AND inventory_cost_target IS NOT NULL)",
        name="ck_corporate_allocation_targets",
    ),
    sa.CheckConstraint(
        "received_presentation_quantity >= 0 AND "
        "received_presentation_quantity <= presentation_quantity",
        name="ck_corporate_allocation_received",
    ),
)

corporate_purchase_receipts = sa.Table(
    "corporate_purchase_receipts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "order_id", sa.String(36), sa.ForeignKey("corporate_purchase_orders.id"), nullable=False
    ),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), nullable=False),
    sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("received_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

corporate_purchase_receipt_lines = sa.Table(
    "corporate_purchase_receipt_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "receipt_id", sa.String(36), sa.ForeignKey("corporate_purchase_receipts.id"), nullable=False
    ),
    sa.Column(
        "allocation_id", sa.String(36), sa.ForeignKey("corporate_purchase_allocations.id"),
        nullable=False,
    ),
    sa.Column("presentation_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("base_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("inventory_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column(
        "inventory_movement_id", sa.String(36), sa.ForeignKey("inventory_movements.id"),
        nullable=False,
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("receipt_id", "allocation_id", name="uq_corporate_receipt_allocation"),
)

corporate_purchase_commands = sa.Table(
    "corporate_purchase_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("command_type", sa.String(24), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column(
        "order_id",
        sa.String(36),
        sa.ForeignKey("corporate_purchase_orders.id"),
        nullable=True,
    ),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_corporate_purchase_command_org_key"
    ),
    sa.CheckConstraint(
        "command_type IN ('create', 'approve', 'receive', 'cancel')",
        name="ck_corporate_purchase_commands_type",
    ),
)

sa.Index(
    "ix_corporate_purchase_orders_org_status_updated",
    corporate_purchase_orders.c.organization_id,
    corporate_purchase_orders.c.status,
    corporate_purchase_orders.c.updated_at,
)
sa.Index(
    "ix_corporate_purchase_receipts_order_created",
    corporate_purchase_receipts.c.order_id,
    corporate_purchase_receipts.c.created_at,
)

# PCO-007 reporting indexes mirror migration 0042 for isolated metadata schemas.
sa.Index(
    "ix_pco007_purchase_report",
    purchase_documents.c.organization_id,
    purchase_documents.c.branch_id,
    purchase_documents.c.confirmed_at,
)
sa.Index(
    "ix_agent_purchase_history_org_branch_confirmed_id",
    purchase_documents.c.organization_id,
    purchase_documents.c.branch_id,
    purchase_documents.c.confirmed_at,
    purchase_documents.c.id,
)
sa.Index(
    "ix_pco007_purchase_cancelled_report",
    purchase_documents.c.organization_id,
    purchase_documents.c.branch_id,
    purchase_documents.c.cancelled_at,
)
sa.Index(
    "ix_pco007_cash_report",
    cash_movements.c.organization_id,
    cash_movements.c.branch_id,
    cash_movements.c.created_at,
)
sa.Index(
    "ix_pco007_recipe_snapshot",
    order_line_consumption_snapshots.c.order_id,
    order_line_consumption_snapshots.c.recipe_id,
)


purchase_create_commands = sa.Table(
    "purchase_create_commands", metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("purchase_id", sa.String(36), sa.ForeignKey("purchase_documents.id"), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_purchase_create_org_key"),
)

purchase_update_commands = sa.Table(
    "purchase_update_commands", metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("purchase_id", sa.String(36), sa.ForeignKey("purchase_documents.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("expected_version", sa.Integer(), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_purchase_update_org_key"),
)

purchase_document_lines = sa.Table(
    "purchase_document_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "purchase_document_id",
        sa.String(36),
        sa.ForeignKey("purchase_documents.id"),
        nullable=False,
    ),
    sa.Column(
        "presentation_id", sa.String(36), sa.ForeignKey("purchase_presentations.id"), nullable=False
    ),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), nullable=False),
    sa.Column("presentation_snapshot", sa.JSON(), nullable=False),
    sa.Column("presentation_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("base_quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("unit_price", sa.Numeric(18, 6), nullable=False),
    sa.Column("discount", sa.Numeric(18, 6), nullable=False),
    sa.Column("tax", sa.Numeric(18, 6), nullable=False),
    sa.Column("line_total", sa.Numeric(18, 6), nullable=False),
    sa.Column("inventory_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("cost_per_base_unit", sa.Numeric(18, 6), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)
sa.Index(
    "ix_agent_purchase_lines_document_id",
    purchase_document_lines.c.purchase_document_id,
    purchase_document_lines.c.id,
)

inventory_cost_states = sa.Table(
    "inventory_cost_states",
    metadata,
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("warehouse_id", sa.String(36), sa.ForeignKey("warehouses.id"), primary_key=True),
    sa.Column("item_id", sa.String(36), sa.ForeignKey("inventory_items.id"), primary_key=True),
    sa.Column("quantity_on_hand", sa.Numeric(18, 6), nullable=False),
    sa.Column("average_unit_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("last_unit_cost", sa.Numeric(18, 6), nullable=False),
    sa.Column("last_supplier_id", sa.String(36), sa.ForeignKey("suppliers.id"), nullable=True),
    sa.Column("last_cost_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

cash_shifts = sa.Table(
    "cash_shifts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("register_code", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("opening_cash_cents", sa.Integer(), nullable=False),
    # Nullable only while historical shifts await the one-authoritative-source backfill.
    sa.Column("cashier_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

sa.Index(
    "uq_cash_shifts_open_register",
    cash_shifts.c.branch_id,
    cash_shifts.c.register_code,
    unique=True,
    sqlite_where=sa.func.upper(cash_shifts.c.status).in_(("OPEN", "CLOSING")),
    postgresql_where=sa.func.upper(cash_shifts.c.status).in_(("OPEN", "CLOSING")),
)
sa.Index("ix_cash_shifts_cashier", cash_shifts.c.cashier_user_id)

customers = sa.Table(
    "customers",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("email", sa.String(180), nullable=True),
    sa.Column("birthday_day", sa.Integer(), nullable=True),
    sa.Column("birthday_month", sa.Integer(), nullable=True),
    sa.Column("birthday_year", sa.Integer(), nullable=True),
    sa.Column("customer_type", sa.String(24), nullable=False, server_default="person"),
    sa.Column("customer_segment", sa.String(48), nullable=True),
    sa.Column("notes", sa.String(600), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("origin_branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("marketing_opt_in_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("privacy_notice_accepted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

customer_phones = sa.Table(
    "customer_phones",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
    sa.Column("captured_number", sa.String(32), nullable=False),
    sa.Column("normalized_number", sa.String(20), nullable=False),
    sa.Column("phone_type", sa.String(24), nullable=False, server_default="mobile"),
    sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

customer_addresses = sa.Table(
    "customer_addresses",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
    sa.Column("alias", sa.String(60), nullable=False),
    sa.Column("street", sa.String(180), nullable=False),
    sa.Column("exterior_number", sa.String(32), nullable=False),
    sa.Column("interior_number", sa.String(32), nullable=True),
    sa.Column("neighborhood", sa.String(120), nullable=False),
    sa.Column("postal_code", sa.String(12), nullable=False),
    sa.Column("city", sa.String(100), nullable=False),
    sa.Column("municipality", sa.String(100), nullable=False),
    sa.Column("state", sa.String(100), nullable=False),
    sa.Column("country", sa.String(2), nullable=False, server_default="MX"),
    sa.Column("cross_streets", sa.String(240), nullable=True),
    sa.Column("references", sa.String(600), nullable=True),
    sa.Column("delivery_instructions", sa.String(600), nullable=True),
    sa.Column("latitude", sa.Numeric(10, 7), nullable=True),
    sa.Column("longitude", sa.Numeric(10, 7), nullable=True),
    sa.Column("delivery_zone_id", sa.String(36), nullable=True),
    sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

legacy_import_batches = sa.Table(
    "legacy_import_batches",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("source_system", sa.String(80), nullable=False),
    sa.Column("manifest_checksum", sa.String(64), nullable=False),
    sa.Column("manifest", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="loading"),
    sa.Column("summary", sa.JSON(), nullable=False, server_default="{}"),
    sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "branch_id",
        "source_system",
        "manifest_checksum",
        name="uq_legacy_import_batch_manifest",
    ),
)

legacy_import_records = sa.Table(
    "legacy_import_records",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("batch_id", sa.String(36), sa.ForeignKey("legacy_import_batches.id"), nullable=False),
    sa.Column("entity_type", sa.String(32), nullable=False),
    sa.Column("source_key", sa.String(160), nullable=False),
    sa.Column("source_row", sa.Integer(), nullable=False),
    sa.Column("raw_payload", sa.JSON(), nullable=False),
    sa.Column("normalized_payload", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("reason_code", sa.String(80), nullable=True),
    sa.Column("target_entity_type", sa.String(80), nullable=True),
    sa.Column("target_entity_id", sa.String(36), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "batch_id", "entity_type", "source_key", name="uq_legacy_import_record_source"
    ),
)

catalog_cleanup_runs = sa.Table(
    "catalog_cleanup_runs",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("revision", sa.String(80), nullable=False, unique=True),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("summary", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

catalog_cleanup_records = sa.Table(
    "catalog_cleanup_records",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("revision", sa.String(80), nullable=False),
    sa.Column("entity_type", sa.String(64), nullable=False),
    sa.Column("entity_id", sa.String(120), nullable=False),
    sa.Column("action", sa.String(32), nullable=False),
    sa.Column("original_payload", sa.JSON(), nullable=False),
    sa.Column("applied_payload", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "revision",
        "entity_type",
        "entity_id",
        name="uq_catalog_cleanup_record_entity",
    ),
)

customer_tax_profiles = sa.Table(
    "customer_tax_profiles",
    metadata,
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), primary_key=True),
    sa.Column("legal_name", sa.String(180), nullable=False),
    sa.Column("tax_id", sa.String(16), nullable=False),
    sa.Column("tax_regime", sa.String(12), nullable=False),
    sa.Column("fiscal_postal_code", sa.String(12), nullable=False),
    sa.Column("cfdi_use", sa.String(12), nullable=True),
    sa.Column("billing_email", sa.String(180), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

orders = sa.Table(
    "orders",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    # Only the authenticated public-intent acceptance path may create the
    # explicitly marked, no-cash-shift operational order.
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=True),
    sa.Column(
        "public_order_intent_id",
        sa.String(36),
        sa.ForeignKey("public_order_intents.id"),
        nullable=True,
        unique=True,
    ),
    sa.Column("public_order_intent_status", sa.String(24), nullable=True),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=True),
    sa.Column("customer_snapshot", sa.JSON(), nullable=True),
    sa.Column("delivery_address_snapshot", sa.JSON(), nullable=True),
    sa.Column("folio", sa.String(64), nullable=False),
    sa.Column("channel", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("total_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("owner_name", sa.String(160), nullable=True),
    sa.Column("order_type", sa.String(32), nullable=False, server_default="dine-in"),
    sa.Column("payment_method_intent", sa.String(32), nullable=True),
    sa.Column("delivery_cash_tender_cents", sa.Integer(), nullable=True),
    sa.Column("estimated_pickup_time", sa.String(5), nullable=True),
    sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
    sa.Column("scheduled_released_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column(
        "scheduled_released_by_user_id",
        sa.String(36),
        sa.ForeignKey("users.id"),
        nullable=True,
    ),
    sa.UniqueConstraint("branch_id", "folio", name="uq_orders_branch_folio"),
    sa.Index("ix_orders_branch_status_scheduled_for", "branch_id", "status", "scheduled_for"),
    sa.CheckConstraint(
        "delivery_cash_tender_cents IS NULL OR delivery_cash_tender_cents >= 0",
        name="ck_orders_delivery_cash_tender_non_negative",
    ),
    sa.CheckConstraint(
        "estimated_pickup_time IS NULL OR length(estimated_pickup_time) = 5",
        name="ck_orders_estimated_pickup_time_len",
    ),
    sa.CheckConstraint(
        "cash_shift_id IS NOT NULL "
        "OR status = 'SCHEDULED' "
        "OR (status = 'CANCELLED' AND scheduled_for IS NOT NULL) "
        "OR channel IN ('UBER_EATS', 'DIDI_FOOD', 'RAPPI', 'WHATSAPP') "
        "OR (channel = 'PUBLIC_INTENT' "
        "AND public_order_intent_id IS NOT NULL "
        "AND public_order_intent_status = 'ACCEPTED')",
        name="ck_orders_cash_shift_required_except_public_intent",
    ),
)

public_order_keys = sa.Table(
    "public_order_keys",
    metadata,
    sa.Column("public_key", sa.String(160), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active', 'retired')", name="ck_public_order_keys_status"),
)
sa.Index(
    "uq_public_order_keys_one_active_branch",
    public_order_keys.c.branch_id,
    unique=True,
    sqlite_where=public_order_keys.c.status == "active",
    postgresql_where=public_order_keys.c.status == "active",
)

public_order_intents = sa.Table(
    "public_order_intents",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column(
        "public_key", sa.String(160), sa.ForeignKey("public_order_keys.public_key"), nullable=False
    ),
    sa.Column("public_reference", sa.String(64), nullable=False, unique=True),
    sa.Column("correlation_id", sa.String(64), nullable=False, unique=True),
    sa.Column("status", sa.String(24), nullable=False, server_default="PENDING_REVIEW"),
    sa.Column("customer_snapshot", sa.JSON(), nullable=False),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=True),
    sa.Column("delivery_address_snapshot", sa.JSON(), nullable=True),
    sa.Column("order_type", sa.String(32), nullable=False),
    sa.Column("order_notes", sa.String(500), nullable=True),
    sa.Column("total_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column(
        "accepted_order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=True, unique=True
    ),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
    sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("decision_reason", sa.String(500), nullable=True),
    sa.Column("decided_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.CheckConstraint(
        "status IN ('PENDING_REVIEW', 'ACCEPTED', 'REJECTED', 'EXPIRED')",
        name="ck_public_order_intents_status",
    ),
    sa.CheckConstraint(
        "total_cents >= 0 AND version > 0", name="ck_public_order_intents_amount_version"
    ),
)
sa.UniqueConstraint(
    public_order_intents.c.id,
    public_order_intents.c.status,
    name="uq_public_order_intent_id_status",
)
orders.append_constraint(
    sa.ForeignKeyConstraint(
        ["public_order_intent_id", "public_order_intent_status"],
        ["public_order_intents.id", "public_order_intents.status"],
        name="fk_orders_public_order_intent_accepted",
    )
)
sa.Index(
    "ix_public_order_intents_branch_status",
    public_order_intents.c.branch_id,
    public_order_intents.c.status,
)

public_order_intent_lines = sa.Table(
    "public_order_intent_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("intent_id", sa.String(36), sa.ForeignKey("public_order_intents.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("product_name", sa.String(160), nullable=False),
    sa.Column("quantity", sa.Integer(), nullable=False),
    sa.Column("unit_price_cents", sa.Integer(), nullable=False),
    sa.Column("line_total_cents", sa.Integer(), nullable=False),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("selected_modifiers", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("modifier_total_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("line_notes", sa.String(500), nullable=True),
    sa.Column("family_id_snapshot", sa.String(36), nullable=False),
    sa.Column("family_name_snapshot", sa.String(160), nullable=False),
    sa.Column("consumption_snapshot", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "quantity > 0 AND unit_price_cents >= 0 AND line_total_cents >= 0",
        name="ck_public_order_intent_lines_amounts",
    ),
)

public_order_intent_commands = sa.Table(
    "public_order_intent_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("intent_id", sa.String(36), sa.ForeignKey("public_order_intents.id"), nullable=True),
    sa.Column("command_type", sa.String(16), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "command_type IN ('create', 'accept', 'reject')",
        name="ck_public_order_intent_commands_type",
    ),
    sa.UniqueConstraint(
        "organization_id",
        "command_type",
        "idempotency_key",
        name="uq_public_order_intent_commands_key",
    ),
)

order_outbox_events = sa.Table(
    "order_outbox_events",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("event_type", sa.String(80), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
)
sa.Index(
    "ix_order_outbox_events_unpublished",
    order_outbox_events.c.branch_id,
    order_outbox_events.c.published_at,
)

delivery_assignments = sa.Table(
    "delivery_assignments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False, unique=True),
    sa.Column("driver_id", sa.String(36), sa.ForeignKey("drivers.id"), nullable=False),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=True),
    sa.Column("driver_name_snapshot", sa.String(160), nullable=False),
    sa.Column("customer_name_snapshot", sa.String(160), nullable=False),
    sa.Column("delivery_address_snapshot", sa.JSON(), nullable=False),
    sa.Column("order_total_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("line_count", sa.Integer(), nullable=False),
    sa.Column("item_quantity", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="ASSIGNED"),
    sa.Column("assigned_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
)

order_lines = sa.Table(
    "order_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("product_name", sa.String(160), nullable=False),
    sa.Column("quantity", sa.Integer(), nullable=False),
    sa.Column("unit_price_cents", sa.Integer(), nullable=False),
    sa.Column("line_total_cents", sa.Integer(), nullable=False),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("selected_modifiers", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("modifier_total_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("line_notes", sa.String(500), nullable=True),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("supersedes_line_id", sa.String(36), sa.ForeignKey("order_lines.id"), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("family_id_snapshot", sa.String(36), nullable=False),
    sa.Column("family_name_snapshot", sa.String(160), nullable=False),
    sa.Column("family_snapshot_source", sa.String(32), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "family_snapshot_source IN ('captured', 'legacy_catalog_backfill')",
        name="ck_order_lines_family_snapshot_source",
    ),
    sa.CheckConstraint(
        "trim(family_id_snapshot) != '' AND trim(family_name_snapshot) != ''",
        name="ck_order_lines_family_snapshot_complete",
    ),
)

order_amendments = sa.Table(
    "order_amendments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("sequence", sa.Integer(), nullable=False),
    sa.Column("expected_version", sa.Integer(), nullable=False),
    sa.Column("resulting_version", sa.Integer(), nullable=False),
    sa.Column("before_snapshot", sa.JSON(), nullable=False),
    sa.Column("after_snapshot", sa.JSON(), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("order_id", "sequence", name="uq_order_amendment_sequence"),
    sa.UniqueConstraint("order_id", "idempotency_key", name="uq_order_amendment_idempotency"),
)

order_events = sa.Table(
    "order_events",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("event_type", sa.String(80), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

sa.Index(
    "ix_order_events_tracking", order_events.c.order_id,
    order_events.c.created_at, order_events.c.id,
)

production_tasks = sa.Table(
    "production_tasks",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("order_line_id", sa.String(36), sa.ForeignKey("order_lines.id"), nullable=False),
    sa.Column("station", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("product_name", sa.String(160), nullable=False),
    sa.Column("quantity", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
)

payments = sa.Table(
    "payments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False),
    sa.Column("settlement_group_id", sa.String(36), nullable=True),
    sa.Column("leg_index", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("method", sa.String(32), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("amount_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("leg_index >= 0", name="ck_payments_leg_index_nonnegative"),
    sa.CheckConstraint(
        "leg_index = 0 OR settlement_group_id IS NOT NULL",
        name="ck_payments_mixed_leg_group",
    ),
)

sa.Index(
    "uq_payments_confirmed_order_primary",
    payments.c.order_id,
    unique=True,
    sqlite_where=sa.and_(payments.c.status == "CONFIRMED", payments.c.leg_index == 0),
    postgresql_where=sa.and_(payments.c.status == "CONFIRMED", payments.c.leg_index == 0),
)
sa.Index(
    "uq_payments_confirmed_order_leg",
    payments.c.order_id,
    payments.c.leg_index,
    unique=True,
    sqlite_where=payments.c.status == "CONFIRMED",
    postgresql_where=payments.c.status == "CONFIRMED",
)
sa.Index("ix_payments_settlement_group", payments.c.settlement_group_id)

payment_commands = sa.Table(
    "payment_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("response_snapshot", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_payment_command_org_key"),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_payment_command_hash"),
)

sa.Index(
    "ix_payment_commands_scope_created",
    payment_commands.c.organization_id,
    payment_commands.c.branch_id,
    payment_commands.c.created_at,
)

driver_cash_settlements = sa.Table(
    "driver_cash_settlements",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("driver_id", sa.String(36), sa.ForeignKey("drivers.id"), nullable=False),
    sa.Column("driver_name_snapshot", sa.String(160), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False),
    sa.Column("register_code_snapshot", sa.String(32), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("order_count", sa.Integer(), nullable=False),
    sa.Column("total_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status = 'CONFIRMED'", name="ck_driver_cash_settlements_status"),
    sa.CheckConstraint(
        "order_count BETWEEN 1 AND 100 AND total_cents > 0",
        name="ck_driver_cash_settlements_amounts",
    ),
)

sa.Index(
    "ix_driver_cash_settlements_scope_confirmed",
    driver_cash_settlements.c.organization_id,
    driver_cash_settlements.c.branch_id,
    driver_cash_settlements.c.driver_id,
    driver_cash_settlements.c.confirmed_at,
)

driver_cash_settlement_items = sa.Table(
    "driver_cash_settlement_items",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "settlement_id",
        sa.String(36),
        sa.ForeignKey("driver_cash_settlements.id"),
        nullable=False,
    ),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False, unique=True),
    sa.Column(
        "payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=False, unique=True
    ),
    sa.Column("folio_snapshot", sa.String(64), nullable=False),
    sa.Column("amount_cents", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("amount_cents > 0", name="ck_driver_cash_settlement_items_amount"),
)

sa.Index(
    "ix_driver_cash_settlement_items_settlement",
    driver_cash_settlement_items.c.settlement_id,
    driver_cash_settlement_items.c.order_id,
)

driver_cash_settlement_commands = sa.Table(
    "driver_cash_settlement_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("driver_id", sa.String(36), sa.ForeignKey("drivers.id"), nullable=False),
    sa.Column(
        "settlement_id",
        sa.String(36),
        sa.ForeignKey("driver_cash_settlements.id"),
        nullable=False,
    ),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("response_snapshot", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_driver_cash_settlement_command_org_key"
    ),
    sa.CheckConstraint(
        "length(request_hash) = 64", name="ck_driver_cash_settlement_command_hash"
    ),
)

sa.Index(
    "ix_driver_cash_settlement_commands_scope_created",
    driver_cash_settlement_commands.c.organization_id,
    driver_cash_settlement_commands.c.branch_id,
    driver_cash_settlement_commands.c.created_at,
)

cash_shift_closures = sa.Table(
    "cash_shift_closures",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column(
        "cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False, unique=True
    ),
    sa.Column("register_code_snapshot", sa.String(32), nullable=False),
    sa.Column("closed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("summary_snapshot", sa.JSON(), nullable=False),
    sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "trim(register_code_snapshot) != ''", name="ck_cash_shift_closures_register"
    ),
)

cash_shift_commands = sa.Table(
    "cash_shift_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=True),
    sa.Column("command_type", sa.String(16), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("command_type IN ('open', 'close')", name="ck_cash_shift_commands_type"),
    sa.CheckConstraint("status = 'completed'", name="ck_cash_shift_commands_status"),
    sa.CheckConstraint(
        "trim(idempotency_key) != ''", name="ck_cash_shift_commands_idempotency_key"
    ),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_cash_shift_commands_request_hash"),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_cash_shift_commands_org_key"
    ),
)

# PCO-006 is intentionally separate from the legacy cash_shift_cuts report.  These rows are
# append-only snapshots; corrections are represented by a linked compensation instead of updates.
user_cash_cuts = sa.Table(
    "user_cash_cuts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False),
    sa.Column("register_code_snapshot", sa.String(32), nullable=False),
    sa.Column("cashier_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("timezone", sa.String(64), nullable=False),
    sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
    sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("opening_cash_cents", sa.Integer(), nullable=False),
    sa.Column("cash_payment_cents", sa.Integer(), nullable=True),
    sa.Column("deposit_cents", sa.Integer(), nullable=True),
    sa.Column("withdrawal_cents", sa.Integer(), nullable=True),
    sa.Column("expected_cash_cents", sa.Integer(), nullable=True),
    sa.Column("counted_cash_cents", sa.Integer(), nullable=True),
    sa.Column("retained_fund_cents", sa.Integer(), nullable=True),
    sa.Column("difference_cents", sa.Integer(), nullable=True),
    sa.Column("tolerance_cents", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("finalized_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("counted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "status IN ('DRAFT','COUNTED','FINALIZED')",
        name="ck_user_cash_cuts_status",
    ),
    sa.CheckConstraint("period_start < period_end", name="ck_user_cash_cuts_period"),
    sa.CheckConstraint("tolerance_cents = 0", name="ck_user_cash_cuts_tolerance"),
    sa.CheckConstraint(
        "opening_cash_cents >= 0 AND "
        "(cash_payment_cents IS NULL OR cash_payment_cents >= 0) AND "
        "(deposit_cents IS NULL OR deposit_cents >= 0) AND "
        "(withdrawal_cents IS NULL OR withdrawal_cents >= 0) AND "
        "(counted_cash_cents IS NULL OR counted_cash_cents >= 0) AND version > 0",
        name="ck_user_cash_cuts_amounts",
    ),
    sa.CheckConstraint(
        "retained_fund_cents IS NULL OR (retained_fund_cents >= 0 AND "
        "(counted_cash_cents IS NULL OR retained_fund_cents <= counted_cash_cents))",
        name="ck_user_cash_cuts_retained_fund",
    ),
    sa.UniqueConstraint("cash_shift_id", name="uq_user_cash_cuts_shift"),
)
sa.Index(
    "ix_user_cash_cuts_org_branch_period",
    user_cash_cuts.c.organization_id,
    user_cash_cuts.c.branch_id,
    user_cash_cuts.c.period_start,
)

user_cash_cut_operations = sa.Table(
    "user_cash_cut_operations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("cash_cut_id", sa.String(36), sa.ForeignKey("user_cash_cuts.id"), nullable=False),
    sa.Column("operation_type", sa.String(16), nullable=False),
    sa.Column("operation_id", sa.String(36), nullable=False),
    sa.Column("signed_amount_cents", sa.Integer(), nullable=False),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "operation_type IN ('PAYMENT','MOVEMENT')",
        name="ck_user_cash_cut_operations_type",
    ),
    sa.UniqueConstraint(
        "organization_id",
        "operation_type",
        "operation_id",
        name="uq_user_cash_cut_operation_global",
    ),
)

user_cash_cut_commands = sa.Table(
    "user_cash_cut_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("cash_cut_id", sa.String(36), sa.ForeignKey("user_cash_cuts.id"), nullable=True),
    sa.Column("command_type", sa.String(24), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_user_cash_cut_commands_key"),
    sa.CheckConstraint(
        "command_type IN ('create','count','finalize','reopen_request',"
        "'reopen_approved','reopen_rejected','reopen_compensate')",
        name="ck_user_cash_cut_commands_type",
    ),
    sa.CheckConstraint("trim(idempotency_key) != ''", name="ck_user_cash_cut_commands_key"),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_user_cash_cut_commands_hash"),
)

user_cash_cut_reopen_requests = sa.Table(
    "user_cash_cut_reopen_requests",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("cash_cut_id", sa.String(36), sa.ForeignKey("user_cash_cuts.id"), nullable=False),
    sa.Column("proposed_counted_cash_cents", sa.Integer(), nullable=False),
    sa.Column("reason", sa.String(600), nullable=False),
    sa.Column("evidence_refs", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("decided_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "status IN ('REQUESTED','APPROVED','REJECTED','COMPENSATED')",
        name="ck_user_cash_cut_reopen_status",
    ),
    sa.CheckConstraint("proposed_counted_cash_cents >= 0", name="ck_user_cash_cut_reopen_amount"),
)
sa.Index(
    "uq_user_cash_cut_reopen_active",
    user_cash_cut_reopen_requests.c.cash_cut_id,
    unique=True,
    sqlite_where=user_cash_cut_reopen_requests.c.status.in_(("REQUESTED", "APPROVED")),
    postgresql_where=user_cash_cut_reopen_requests.c.status.in_(("REQUESTED", "APPROVED")),
)

user_cash_cut_compensations = sa.Table(
    "user_cash_cut_compensations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("cash_cut_id", sa.String(36), sa.ForeignKey("user_cash_cuts.id"), nullable=False),
    sa.Column(
        "reopen_request_id",
        sa.String(36),
        sa.ForeignKey("user_cash_cut_reopen_requests.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("corrected_counted_cash_cents", sa.Integer(), nullable=False),
    sa.Column("expected_cash_cents", sa.Integer(), nullable=False),
    sa.Column("tolerance_cents", sa.Integer(), nullable=False),
    sa.Column("corrected_difference_cents", sa.Integer(), nullable=False),
    sa.Column("difference_delta_cents", sa.Integer(), nullable=False),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "corrected_counted_cash_cents >= 0 AND tolerance_cents >= 0",
        name="ck_user_cash_cut_compensation_amounts",
    ),
)
sa.Index(
    "ix_agent_cash_cut_compensations_org_cut_created_id",
    user_cash_cut_compensations.c.organization_id,
    user_cash_cut_compensations.c.cash_cut_id,
    user_cash_cut_compensations.c.created_at,
    user_cash_cut_compensations.c.id,
)

sales_operation_snapshots = sa.Table(
    "sales_operation_snapshots",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column(
        "payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=False, unique=True
    ),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id"), nullable=False),
    sa.Column("register_code_snapshot", sa.String(32), nullable=False),
    sa.Column("folio_snapshot", sa.String(64), nullable=False),
    sa.Column("service_type_snapshot", sa.String(32), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("gross_cents", sa.Integer(), nullable=False),
    sa.Column("net_cents", sa.Integer(), nullable=False),
    sa.Column("discount_cents", sa.Integer(), nullable=True),
    sa.Column("courtesy_cents", sa.Integer(), nullable=True),
    sa.Column("tax_cents", sa.Integer(), nullable=True),
    sa.Column("quality_status", sa.String(32), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "quality_status IN ('captured', 'legacy_backfill', 'incomplete')",
        name="ck_sales_snapshot_quality",
    ),
    sa.CheckConstraint(
        "service_type_snapshot IN ('dine-in', 'takeout', 'delivery')",
        name="ck_sales_snapshot_service_type",
    ),
    sa.CheckConstraint("length(trim(currency)) = 3", name="ck_sales_snapshot_currency"),
    sa.CheckConstraint(
        "trim(register_code_snapshot) != '' AND trim(folio_snapshot) != ''",
        name="ck_sales_snapshot_identifiers",
    ),
    sa.CheckConstraint(
        "gross_cents >= 0 AND net_cents >= 0",
        name="ck_sales_snapshot_known_cents_nonnegative",
    ),
    sa.CheckConstraint(
        "(discount_cents IS NULL OR discount_cents >= 0) "
        "AND (courtesy_cents IS NULL OR courtesy_cents >= 0) "
        "AND (tax_cents IS NULL OR tax_cents >= 0)",
        name="ck_sales_snapshot_optional_cents_nonnegative",
    ),
)

sales_operation_line_snapshots = sa.Table(
    "sales_operation_line_snapshots",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "sales_operation_snapshot_id",
        sa.String(36),
        sa.ForeignKey("sales_operation_snapshots.id"),
        nullable=False,
    ),
    sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=False),
    sa.Column("order_line_id", sa.String(36), sa.ForeignKey("order_lines.id"), nullable=False),
    sa.Column("product_id", sa.String(36), nullable=False),
    sa.Column("product_name_snapshot", sa.String(160), nullable=False),
    sa.Column("family_id_snapshot", sa.String(36), nullable=False),
    sa.Column("family_name_snapshot", sa.String(160), nullable=False),
    sa.Column("family_snapshot_source", sa.String(32), nullable=False),
    sa.Column("quantity", sa.Integer(), nullable=False),
    sa.Column("gross_cents", sa.Integer(), nullable=False),
    sa.Column("net_cents", sa.Integer(), nullable=True),
    sa.Column("discount_cents", sa.Integer(), nullable=True),
    sa.Column("courtesy_cents", sa.Integer(), nullable=True),
    sa.Column("tax_cents", sa.Integer(), nullable=True),
    sa.UniqueConstraint(
        "sales_operation_snapshot_id", "order_line_id", name="uq_sales_snapshot_line"
    ),
    sa.CheckConstraint(
        "family_snapshot_source IN ('captured', 'legacy_catalog_backfill')",
        name="ck_sales_line_family_source",
    ),
    sa.CheckConstraint(
        "trim(product_name_snapshot) != '' AND trim(family_name_snapshot) != ''",
        name="ck_sales_line_names",
    ),
    sa.CheckConstraint("quantity > 0 AND gross_cents >= 0", name="ck_sales_line_quantity_gross"),
    sa.CheckConstraint(
        "(net_cents IS NULL OR net_cents >= 0) "
        "AND (discount_cents IS NULL OR discount_cents >= 0) "
        "AND (courtesy_cents IS NULL OR courtesy_cents >= 0) "
        "AND (tax_cents IS NULL OR tax_cents >= 0)",
        name="ck_sales_line_optional_cents_nonnegative",
    ),
)

# PCO-005A stores a governed request separately from immutable order history.
order_reopen_requests = sa.Table(
    "order_reopen_requests",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("order_version_snapshot", sa.Integer(), nullable=False),
    sa.Column("order_status_snapshot", sa.String(32), nullable=False),
    sa.Column("before_snapshot", sa.JSON(), nullable=False),
    sa.Column("reason", sa.String(500), nullable=False),
    sa.Column("evidence_refs", sa.JSON(), nullable=False),
    sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("decided_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
    sa.Column("decided_at", sa.DateTime(timezone=True)),
    sa.Column("decision_reason", sa.String(500)),
    sa.Column("applied_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
    sa.Column("applied_at", sa.DateTime(timezone=True)),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "status IN ('REQUESTED','APPROVED','REJECTED','EXPIRED','APPLIED')",
        name="ck_order_reopen_status",
    ),
    sa.CheckConstraint("order_version_snapshot > 0", name="ck_order_reopen_version"),
    sa.CheckConstraint("trim(reason) != ''", name="ck_order_reopen_reason"),
    sa.CheckConstraint(
        "length(trim(CAST(evidence_refs AS TEXT))) > 2",
        name="ck_order_reopen_evidence_nonempty",
    ),
    sa.CheckConstraint(
        "(status = 'REQUESTED' AND decided_by_user_id IS NULL AND decided_at IS NULL "
        "AND decision_reason IS NULL AND applied_by_user_id IS NULL AND applied_at IS NULL) "
        "OR (status IN ('APPROVED','REJECTED') AND decided_by_user_id IS NOT NULL "
        "AND decided_at IS NOT NULL AND trim(decision_reason) != '' "
        "AND applied_by_user_id IS NULL AND applied_at IS NULL) "
        "OR (status = 'EXPIRED' AND decided_by_user_id IS NULL AND decided_at IS NULL "
        "AND decision_reason IS NULL AND applied_by_user_id IS NULL AND applied_at IS NULL) "
        "OR (status = 'APPLIED' AND decided_by_user_id IS NOT NULL AND decided_at IS NOT NULL "
        "AND trim(decision_reason) != '' AND applied_by_user_id IS NOT NULL "
        "AND applied_at IS NOT NULL)",
        name="ck_order_reopen_state_coherence",
    ),
)
sa.Index(
    "uq_order_reopen_active",
    order_reopen_requests.c.order_id,
    unique=True,
    sqlite_where=order_reopen_requests.c.status.in_(("REQUESTED", "APPROVED")),
    postgresql_where=order_reopen_requests.c.status.in_(("REQUESTED", "APPROVED")),
)
sa.Index(
    "ix_order_reopen_org_branch_requested",
    order_reopen_requests.c.organization_id,
    order_reopen_requests.c.branch_id,
    order_reopen_requests.c.requested_at,
    order_reopen_requests.c.id,
)
sa.Index(
    "ix_order_reopen_order_created",
    order_reopen_requests.c.order_id,
    order_reopen_requests.c.created_at,
)

order_reopen_commands = sa.Table(
    "order_reopen_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("request_id", sa.String(36), sa.ForeignKey("order_reopen_requests.id")),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("command_type", sa.String(16), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="completed"),
    sa.Column("response_snapshot", sa.JSON(), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "command_type IN ('request','approve','reject','apply')",
        name="ck_order_reopen_command_type",
    ),
    sa.CheckConstraint("status = 'completed'", name="ck_order_reopen_command_status"),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_order_reopen_command_org_key"
    ),
)

# PCO-005B: corrections are new append-only facts; protected sale rows are never updated.
order_corrections = sa.Table(
    "order_corrections",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column(
        "request_id",
        sa.String(36),
        sa.ForeignKey("order_reopen_requests.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("folio", sa.String(80), nullable=False, unique=True),
    sa.Column("captured_order_version", sa.Integer(), nullable=False),
    sa.Column("resulting_order_version", sa.Integer(), nullable=False),
    sa.Column("before_snapshot", sa.JSON(), nullable=False),
    sa.Column("after_snapshot", sa.JSON(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("corrected_total_cents", sa.Integer(), nullable=False),
    sa.Column("settlement_delta_cents", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="APPLIED"),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "captured_order_version > 0 AND resulting_order_version >= captured_order_version",
        name="ck_order_corrections_versions",
    ),
    sa.CheckConstraint(
        "length(trim(currency)) = 3 AND currency = upper(currency)",
        name="ck_order_corrections_currency",
    ),
    sa.CheckConstraint("corrected_total_cents >= 0", name="ck_order_corrections_total"),
    sa.CheckConstraint("status = 'APPLIED'", name="ck_order_corrections_status"),
)
order_correction_lines = sa.Table(
    "order_correction_lines",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "correction_id", sa.String(36), sa.ForeignKey("order_corrections.id"), nullable=False
    ),
    sa.Column("source_line_id", sa.String(36), sa.ForeignKey("order_lines.id")),
    sa.Column("operational_order_line_id", sa.String(36), sa.ForeignKey("order_lines.id")),
    sa.Column("product_id", sa.String(36), nullable=False),
    sa.Column("product_name_snapshot", sa.String(160), nullable=False),
    sa.Column("family_name_snapshot", sa.String(160), nullable=False),
    sa.Column("unit_price_cents", sa.Integer(), nullable=False),
    sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("modifiers_snapshot", sa.JSON(), nullable=False),
    sa.Column("line_total_cents", sa.Integer(), nullable=False),
    sa.Column("classification", sa.String(16), nullable=False),
    sa.CheckConstraint(
        "quantity > 0 AND unit_price_cents >= 0 AND line_total_cents >= 0",
        name="ck_order_correction_lines_amounts",
    ),
    sa.CheckConstraint(
        "classification IN ('RETAINED','ADDITION')", name="ck_order_correction_lines_classification"
    ),
    sa.CheckConstraint(
        "(classification = 'RETAINED' AND source_line_id IS NOT NULL) OR "
        "(classification = 'ADDITION' AND source_line_id IS NULL)",
        name="ck_order_correction_lines_source",
    ),
)
sa.Index("ix_order_correction_lines_correction", order_correction_lines.c.correction_id)
sa.Index(
    "ix_order_correction_lines_operational",
    order_correction_lines.c.operational_order_line_id,
)
order_payment_adjustments = sa.Table(
    "order_payment_adjustments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "correction_id",
        sa.String(36),
        sa.ForeignKey("order_corrections.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("original_payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=False),
    sa.Column("adjustment_type", sa.String(12), nullable=False),
    sa.Column("amount_cents", sa.Integer(), nullable=False),
    sa.Column("method", sa.String(32), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("cash_shift_id", sa.String(36), sa.ForeignKey("cash_shifts.id")),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("evidence_refs", sa.JSON(), nullable=False),
    sa.Column("cash_movement_id", sa.String(36), sa.ForeignKey("cash_movements.id")),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "adjustment_type IN ('CHARGE','REFUND') AND amount_cents > 0",
        name="ck_order_payment_adjustments_amount",
    ),
    sa.CheckConstraint("status = 'CONFIRMED'", name="ck_order_payment_adjustments_status"),
    sa.CheckConstraint(
        "method IN ('cash','debit_card','credit_card','transfer')",
        name="ck_order_payment_adjustments_method",
    ),
    sa.CheckConstraint(
        "length(trim(currency)) = 3 AND currency = upper(currency)",
        name="ck_order_payment_adjustments_currency",
    ),
    sa.CheckConstraint(
        "(method = 'cash' AND cash_shift_id IS NOT NULL AND cash_movement_id IS NOT NULL) "
        "OR (method != 'cash' AND cash_shift_id IS NULL AND cash_movement_id IS NULL)",
        name="ck_order_payment_adjustments_cash_link",
    ),
)
sa.Index("ix_order_payment_adjustments_correction", order_payment_adjustments.c.correction_id)
order_production_adjustments = sa.Table(
    "order_production_adjustments",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "correction_id", sa.String(36), sa.ForeignKey("order_corrections.id"), nullable=False
    ),
    sa.Column("source_line_id", sa.String(36), sa.ForeignKey("order_lines.id")),
    sa.Column("source_task_id", sa.String(36), sa.ForeignKey("production_tasks.id")),
    sa.Column("correction_line_id", sa.String(36), sa.ForeignKey("order_correction_lines.id")),
    sa.Column("adjustment_type", sa.String(16), nullable=False),
    sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
    sa.Column("inventory_movement_id", sa.String(36), sa.ForeignKey("inventory_movements.id")),
    sa.Column("production_task_id", sa.String(36), sa.ForeignKey("production_tasks.id")),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "adjustment_type IN ('RELEASE','WASTE','RECOVERY','ADDITION') AND quantity > 0",
        name="ck_order_production_adjustments_value",
    ),
    sa.CheckConstraint(
        "(adjustment_type = 'ADDITION' AND source_line_id IS NULL AND source_task_id IS NULL "
        "AND correction_line_id IS NOT NULL) OR (adjustment_type != 'ADDITION' "
        "AND source_line_id IS NOT NULL AND source_task_id IS NOT NULL)",
        name="ck_order_production_adjustments_links",
    ),
)
sa.Index("ix_order_production_adjustments_correction", order_production_adjustments.c.correction_id)
sa.Index(
    "ix_order_corrections_org_branch_applied",
    order_corrections.c.organization_id,
    order_corrections.c.branch_id,
    order_corrections.c.applied_at,
)

sa.Index(
    "ix_cash_shift_closures_org_branch_closed",
    cash_shift_closures.c.organization_id,
    cash_shift_closures.c.branch_id,
    cash_shift_closures.c.closed_at,
)
sa.Index(
    "ix_sales_snapshots_org_period_branch",
    sales_operation_snapshots.c.organization_id,
    sales_operation_snapshots.c.confirmed_at,
    sales_operation_snapshots.c.branch_id,
)
sa.Index(
    "ix_sales_snapshots_org_shift_register_service",
    sales_operation_snapshots.c.organization_id,
    sales_operation_snapshots.c.cash_shift_id,
    sales_operation_snapshots.c.register_code_snapshot,
    sales_operation_snapshots.c.service_type_snapshot,
)
sa.Index(
    "ix_sales_line_snapshots_family",
    sales_operation_line_snapshots.c.family_id_snapshot,
    sales_operation_line_snapshots.c.sales_operation_snapshot_id,
)
sa.Index("ix_sales_line_snapshots_payment", sales_operation_line_snapshots.c.payment_id)

cash_shift_cuts = sa.Table(
    "cash_shift_cuts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column(
        "cash_shift_id",
        sa.String(36),
        sa.ForeignKey("cash_shifts.id"),
        nullable=False,
        unique=True,
    ),
    sa.Column("sales_total_cents", sa.Integer(), nullable=False),
    sa.Column("payment_total_cents", sa.Integer(), nullable=False),
    sa.Column("cash_payment_total_cents", sa.Integer(), nullable=False),
    sa.Column("opening_cash_cents", sa.Integer(), nullable=False),
    sa.Column("expected_cash_cents", sa.Integer(), nullable=False),
    sa.Column("counted_cash_cents", sa.Integer(), nullable=False),
    sa.Column("difference_cents", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

print_jobs = sa.Table(
    "print_jobs",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("job_type", sa.String(32), nullable=False),
    sa.Column("target", sa.String(64), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("last_error", sa.String(240), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("printed_at", sa.DateTime(timezone=True), nullable=True),
)

device_credentials = sa.Table(
    "device_credentials",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), nullable=False),
    sa.Column("capability", sa.String(64), nullable=False),
    sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
    sa.Column("key_version", sa.String(32), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("revoked_at", sa.DateTime(timezone=True)),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "capability IN ('kds.operate', 'gateway.sync', 'print.agent')",
        name="ck_device_credential_capability",
    ),
    sa.CheckConstraint("length(token_hash) = 64", name="ck_device_credential_token_hash"),
    sa.ForeignKeyConstraint(
        ["organization_id", "branch_id"],
        ["branches.organization_id", "branches.id"],
        name="fk_device_credentials_organization_branch",
    ),
)

# Short-lived, single-use browser handoffs contain only a SHA-256 digest. They
# transfer an already authenticated human session between the Admin and POS
# origins without placing the bearer token in a URL.
pos_session_handoffs = sa.Table(
    "pos_session_handoffs",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("target_app", sa.String(16), nullable=False),
    sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("consumed_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("target_app = 'pos'", name="ck_pos_session_handoff_target"),
    sa.CheckConstraint("length(code_hash) = 64", name="ck_pos_session_handoff_hash"),
)

sa.Index(
    "ix_pos_session_handoffs_user_expires",
    pos_session_handoffs.c.organization_id,
    pos_session_handoffs.c.user_id,
    pos_session_handoffs.c.expires_at,
)

print_attempts = sa.Table(
    "print_attempts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("print_job_id", sa.String(36), sa.ForeignKey("print_jobs.id"), nullable=False),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("claimed_by_device_id", sa.String(36)),
    sa.Column("claimed_at", sa.DateTime(timezone=True)),
    sa.Column("ack_hash", sa.String(64)),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("acked_at", sa.DateTime(timezone=True)),
    sa.Column("failed_at", sa.DateTime(timezone=True)),
    sa.Column("error_code", sa.String(64)),
    sa.UniqueConstraint("print_job_id", "idempotency_key", name="uq_print_attempt_key"),
    sa.CheckConstraint(
        "status IN ('QUEUED', 'CLAIMED', 'PRINTED', 'FAILED')", name="ck_print_attempt_status"
    ),
    sa.CheckConstraint(
        "(status = 'QUEUED' AND claimed_by_device_id IS NULL AND claimed_at IS NULL "
        "AND ack_hash IS NULL AND acked_at IS NULL "
        "AND failed_at IS NULL AND error_code IS NULL) OR "
        "(status = 'CLAIMED' AND claimed_by_device_id IS NOT NULL AND claimed_at IS NOT NULL "
        "AND ack_hash IS NULL AND acked_at IS NULL "
        "AND failed_at IS NULL AND error_code IS NULL) OR "
        "(status = 'PRINTED' AND claimed_by_device_id IS NOT NULL AND claimed_at IS NOT NULL "
        "AND ack_hash IS NOT NULL AND acked_at IS NOT NULL "
        "AND failed_at IS NULL AND error_code IS NULL) OR "
        "(status = 'FAILED' AND claimed_by_device_id IS NOT NULL AND claimed_at IS NOT NULL "
        "AND failed_at IS NOT NULL AND error_code IS NOT NULL "
        "AND ack_hash IS NULL AND acked_at IS NULL)",
        name="ck_print_attempt_state_fields",
    ),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_print_attempt_request_hash"),
    sa.CheckConstraint(
        "ack_hash IS NULL OR length(ack_hash) = 64", name="ck_print_attempt_ack_hash"
    ),
    sa.CheckConstraint(
        "error_code IS NULL OR (length(error_code) BETWEEN 1 AND 64)",
        name="ck_print_attempt_error_code",
    ),
    sa.Index(
        "ix_print_attempts_pull_scope",
        "organization_id",
        "branch_id",
        "status",
        "created_at",
        "id",
    ),
)

order_create_commands = sa.Table(
    "order_create_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("response_snapshot", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "idempotency_key", name="uq_order_create_command_org_key"
    ),
    sa.CheckConstraint("length(request_hash) = 64", name="ck_order_create_command_hash"),
)

sa.Index(
    "ix_order_create_commands_scope_created",
    order_create_commands.c.organization_id,
    order_create_commands.c.branch_id,
    order_create_commands.c.created_at,
)

order_fulfillment_commands = sa.Table(
    "order_fulfillment_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("command", sa.String(32), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("response_snapshot", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("order_id", "idempotency_key", name="uq_order_fulfillment_command_key"),
    sa.CheckConstraint(
        "command IN ('start_delivery', 'deliver', 'close')",
        name="ck_order_fulfillment_command",
    ),
    sa.Index(
        "ix_order_fulfillment_commands_scope_created",
        "organization_id",
        "branch_id",
        "created_at",
    ),
)

order_adjustment_authorizations = sa.Table(
    "order_adjustment_authorizations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("requesting_actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("supervisor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("cart_hash", sa.String(64), nullable=False),
    sa.Column("adjustment_type", sa.String(16), nullable=False),
    sa.Column("adjustment_value", sa.String(40), nullable=False),
    sa.Column("subtotal_cents", sa.Integer(), nullable=False),
    sa.Column("adjustment_cents", sa.Integer(), nullable=False),
    sa.Column("resulting_total_cents", sa.Integer(), nullable=False),
    sa.Column("reason", sa.String(240), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("consumed_order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=True),
    sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint(
        "adjustment_type IN ('percent', 'fixed', 'courtesy')",
        name="ck_order_adjustment_authorization_type",
    ),
    sa.CheckConstraint(
        "status IN ('AUTHORIZED', 'CONSUMED')",
        name="ck_order_adjustment_authorization_status",
    ),
    sa.CheckConstraint(
        "adjustment_cents >= 0",
        name="ck_order_adjustment_authorization_cents",
    ),
    sa.CheckConstraint(
        "subtotal_cents >= adjustment_cents AND "
        "resulting_total_cents = subtotal_cents - adjustment_cents",
        name="ck_order_adjustment_authorization_totals",
    ),
    sa.Index(
        "ix_order_adjustment_authorizations_scope_status",
        "organization_id",
        "branch_id",
        "status",
        "expires_at",
    ),
)

sync_commands = sa.Table(
    "sync_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("source_device_id", sa.String(36), nullable=False),
    sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("command_id", sa.String(36), nullable=False),
    sa.Column("idempotency_key", sa.String(160), nullable=False),
    sa.Column("command_type", sa.String(120), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=True),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("checkpoint", sa.Integer(), nullable=False),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_sync_commands_org_key"),
    sa.UniqueConstraint("organization_id", "command_id", name="uq_sync_commands_org_command"),
)

sa.Index(
    "ix_sync_commands_org_branch_checkpoint",
    sync_commands.c.organization_id,
    sync_commands.c.branch_id,
    sync_commands.c.checkpoint,
)

sync_branch_checkpoints = sa.Table(
    "sync_branch_checkpoints",
    metadata,
    sa.Column(
        "organization_id",
        sa.String(36),
        sa.ForeignKey("organizations.id"),
        primary_key=True,
    ),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("last_checkpoint", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("last_checkpoint >= 0", name="ck_sync_branch_checkpoints_positive"),
)

sync_events = sa.Table(
    "sync_events",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("sync_command_id", sa.String(36), sa.ForeignKey("sync_commands.id"), nullable=False),
    sa.Column("event_type", sa.String(120), nullable=False),
    sa.Column("checkpoint", sa.Integer(), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
)

reconciliation_audit_logs = sa.Table(
    "reconciliation_audit_logs",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("date", sa.String(10), nullable=False),
    sa.Column("reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("audited_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("notes", sa.Text(), nullable=True),
    sa.Column("audited_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("branch_id", "date", name="uq_reconciliation_audit_logs_branch_date"),
)

# GROKBOT-001 uses one external connector and four independent technical identities.
# Credentials are versioned separately so rotation never rewrites command history.
external_agent_integrations = sa.Table(
    "external_agent_integrations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("provider", sa.String(32), nullable=False, server_default="GROKBOT"),
    sa.Column("display_name", sa.String(120), nullable=False, server_default="Administrador Kiwi"),
    sa.Column("base_url", sa.String(600), nullable=True),
    sa.Column("callback_url", sa.String(600), nullable=True),
    sa.Column("callback_key_id", sa.String(64), nullable=True),
    sa.Column("callback_secret_ref", sa.String(240), nullable=True),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("state", sa.String(24), nullable=False, server_default="DISCONNECTED"),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "provider", name="uq_external_agent_integrations_org_provider"
    ),
    sa.CheckConstraint(
        "state IN ('DISCONNECTED','CONNECTED','DEGRADED','DRAINING','PAUSED')",
        name="ck_external_agent_integrations_state",
    ),
)

external_agent_identities = sa.Table(
    "external_agent_identities",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column(
        "integration_id",
        sa.String(36),
        sa.ForeignKey("external_agent_integrations.id"),
        nullable=False,
    ),
    sa.Column("profile", sa.String(24), nullable=False),
    sa.Column("client_id", sa.String(128), nullable=True, unique=True),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("corporate_scope", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("authorization_version", sa.Integer(), nullable=False, server_default="1"),
    sa.Column("capabilities", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("last_rotated_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint("integration_id", "profile", name="uq_external_agent_identities_profile"),
    sa.CheckConstraint(
        "profile IN ('administrator','kitchen','inventory','purchasing')",
        name="ck_external_agent_identities_profile",
    ),
    sa.CheckConstraint(
        "authorization_version > 0", name="ck_external_agent_identities_auth_version"
    ),
)

external_agent_oauth_bindings = sa.Table(
    "external_agent_oauth_bindings",
    metadata,
    sa.Column(
        "identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        primary_key=True,
    ),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("issuer", sa.String(600), nullable=False),
    sa.Column("subject", sa.String(255), nullable=False),
    sa.Column("oauth_client_id", sa.String(255), nullable=False),
    sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "issuer",
        "subject",
        "oauth_client_id",
        name="uq_external_agent_oauth_bindings_tuple",
    ),
)

external_agent_identity_branches = sa.Table(
    "external_agent_identity_branches",
    metadata,
    sa.Column(
        "identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        primary_key=True,
    ),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

external_agent_credentials = sa.Table(
    "external_agent_credentials",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        nullable=False,
    ),
    sa.Column("version", sa.Integer(), nullable=False),
    sa.Column("secret_salt", sa.String(64), nullable=False),
    sa.Column("secret_hash", sa.String(128), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint(
        "identity_id", "version", name="uq_external_agent_credentials_identity_version"
    ),
)

external_agent_commands = sa.Table(
    "external_agent_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column(
        "integration_id",
        sa.String(36),
        sa.ForeignKey("external_agent_integrations.id"),
        nullable=False,
    ),
    sa.Column(
        "identity_id",
        sa.String(36),
        sa.ForeignKey("external_agent_identities.id"),
        nullable=False,
    ),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
    sa.Column("operation_type", sa.String(40), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("resource_id", sa.String(36), nullable=True),
    sa.Column("reason_code", sa.String(64), nullable=True),
    sa.Column("correlation_id", sa.String(100), nullable=True),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "identity_id",
        "idempotency_key",
        name="uq_external_agent_commands_identity_key",
    ),
    sa.CheckConstraint(
        "operation_type IN ('catalog_proposal','inventory_item_proposal',"
        "'recipe_proposal','purchase_draft')",
        name="ck_external_agent_commands_type",
    ),
    sa.CheckConstraint(
        "status IN ('RECEIVED','VALIDATED','READY_FOR_REVIEW','DRAFT_CREATED','REJECTED',"
        "'APPLIED','EXPIRED','CONFIRMED_BY_HUMAN','CANCELLED_BY_HUMAN')",
        name="ck_external_agent_commands_status",
    ),
)

external_agent_callback_outbox = sa.Table(
    "external_agent_callback_outbox",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column(
        "operation_id",
        sa.String(36),
        sa.ForeignKey("external_agent_commands.id"),
        nullable=False,
    ),
    sa.Column("event_id", sa.String(36), nullable=False, unique=True),
    sa.Column("destination", sa.String(600), nullable=False),
    sa.Column("key_id", sa.String(64), nullable=True),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
    sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("leased_until", sa.DateTime(timezone=True), nullable=True),
    sa.Column("last_error_code", sa.String(64), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "status IN ('PENDING','DELIVERING','DELIVERED','EXHAUSTED')",
        name="ck_external_agent_callback_outbox_status",
    ),
)

channel_integrations = sa.Table(
    "channel_integrations",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("provider", sa.String(32), nullable=False),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("environment", sa.String(24), nullable=False, server_default="sandbox"),
    sa.Column("client_id", sa.String(128), nullable=True),
    sa.Column("client_secret", sa.String(256), nullable=True),
    sa.Column("webhook_secret", sa.String(256), nullable=True),
    sa.Column("auto_accept", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("default_prep_time_minutes", sa.Integer(), nullable=False, server_default="20"),
    sa.Column("return_url", sa.String(500), nullable=True),
    sa.Column("master_prompt", sa.Text(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", "provider", name="uq_channel_integrations_org_provider"),
)

channel_store_mappings = sa.Table(
    "channel_store_mappings",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("provider", sa.String(32), nullable=False),
    sa.Column("external_store_id", sa.String(128), nullable=False),
    sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "provider",
        "external_store_id",
        name="uq_channel_store_mappings_org_provider_store",
    ),
    sa.UniqueConstraint("branch_id", "provider", name="uq_channel_store_mappings_branch_provider"),
)

channel_product_mappings = sa.Table(
    "channel_product_mappings",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=False),
    sa.Column("provider", sa.String(32), nullable=False),
    sa.Column("external_item_id", sa.String(128), nullable=False),
    sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "provider",
        "external_item_id",
        name="uq_channel_product_mappings_org_provider_item",
    ),
)

integration_webhook_logs = sa.Table(
    "integration_webhook_logs",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("provider", sa.String(32), nullable=False),
    sa.Column("event_type", sa.String(64), nullable=False),
    sa.Column("event_id", sa.String(128), nullable=True),
    sa.Column("signature", sa.String(256), nullable=True),
    sa.Column("payload_raw", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="received"),
    sa.Column("error_message", sa.String(500), nullable=True),
    sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

channel_orders_meta = sa.Table(
    "channel_orders_meta",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False, unique=True),
    sa.Column("provider", sa.String(32), nullable=False),
    sa.Column("external_order_id", sa.String(128), nullable=False),
    sa.Column("display_code", sa.String(32), nullable=False),
    sa.Column("customer_name", sa.String(160), nullable=True),
    sa.Column("driver_name", sa.String(160), nullable=True),
    sa.Column("driver_phone", sa.String(32), nullable=True),
    sa.Column("external_status", sa.String(48), nullable=False, server_default="CREATED"),
    sa.Column("estimated_ready_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("raw_payload", sa.JSON(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

facturapi_config = sa.Table(
    "facturapi_config",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("environment", sa.String(24), nullable=False, server_default="sandbox"),
    sa.Column("api_key", sa.String(256), nullable=True),
    sa.Column("organization_legal_name", sa.String(200), nullable=True),
    sa.Column("organization_rfc", sa.String(13), nullable=True),
    sa.Column("organization_tax_system", sa.String(10), nullable=True),
    sa.Column("organization_zip", sa.String(10), nullable=True),
    sa.Column("default_product_sat_key", sa.String(16), nullable=False, server_default="90101501"),
    sa.Column("default_unit_sat_key", sa.String(16), nullable=False, server_default="E48"),
    sa.Column("series", sa.String(10), nullable=False, server_default="F"),
    sa.Column("enable_self_invoicing", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("self_invoicing_domain", sa.String(120), nullable=True, server_default="demo"),
    sa.Column("self_invoicing_days_valid", sa.Integer(), nullable=False, server_default="30"),
    sa.Column("print_qr_on_ticket", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("organization_id", name="uq_facturapi_config_org"),
)

fiscal_emitter_configurations, fiscal_emitter_configuration_versions = fiscal_emitter_tables(
    metadata
)

cfdi_invoices = sa.Table(
    "cfdi_invoices",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("emitter_configuration_id", sa.String(36), nullable=True),
    sa.Column("emitter_configuration_version", sa.Integer(), nullable=True),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=True),
    sa.Column("facturapi_invoice_id", sa.String(128), nullable=True, unique=True),
    sa.Column("facturapi_receipt_id", sa.String(128), nullable=True),
    sa.Column("uuid_sat", sa.String(64), nullable=True),
    sa.Column("folio_number", sa.String(64), nullable=False),
    sa.Column("rfc_emisor", sa.String(13), nullable=False),
    sa.Column("rfc_receptor", sa.String(13), nullable=False),
    sa.Column("nombre_receptor", sa.String(200), nullable=False),
    sa.Column("codigo_postal_receptor", sa.String(10), nullable=False),
    sa.Column("regimen_fiscal_receptor", sa.String(10), nullable=False),
    sa.Column("uso_cfdi", sa.String(10), nullable=False, server_default="G03"),
    sa.Column("forma_pago_sat", sa.String(10), nullable=False, server_default="01"),
    sa.Column("metodo_pago_sat", sa.String(10), nullable=False, server_default="PUE"),
    sa.Column("total_cents", sa.Integer(), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False, server_default="MXN"),
    sa.Column("status", sa.String(32), nullable=False, server_default="issued"),
    sa.Column("verification_url", sa.String(500), nullable=True),
    sa.Column("self_invoice_url", sa.String(500), nullable=True),
    sa.Column("pdf_url", sa.String(500), nullable=True),
    sa.Column("xml_url", sa.String(500), nullable=True),
    sa.Column("cancellation_reason", sa.String(10), nullable=True),
    sa.Column("raw_sat_response", sa.JSON(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(
        ["emitter_configuration_id", "emitter_configuration_version"],
        [
            "fiscal_emitter_configuration_versions.configuration_id",
            "fiscal_emitter_configuration_versions.version",
        ],
        name="fk_cfdi_emitter_configuration_revision",
    ),
    sa.CheckConstraint(
        "(emitter_configuration_id IS NULL AND emitter_configuration_version IS NULL) OR "
        "(emitter_configuration_id IS NOT NULL AND emitter_configuration_version IS NOT NULL)",
        name="ck_cfdi_emitter_reference_complete",
    ),
)

sa.Index(ORDER_SCOPE_INDEX, orders.c.id, orders.c.organization_id, orders.c.branch_id, unique=True)
fiscal_commands, fiscal_command_orders, fiscal_order_reservations, fiscal_command_outbox = (
    fiscal_command_tables(metadata)
)

customer_feedbacks = sa.Table(
    "customer_feedbacks",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("order_folio", sa.String(64), nullable=True),
    sa.Column("rating", sa.Integer(), nullable=False),
    sa.Column("customer_name", sa.String(160), nullable=True),
    sa.Column("comment", sa.Text(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Index("ix_customer_feedbacks_branch_created", "branch_id", "created_at"),
)

offline_order_bundles = sa.Table(
    "offline_order_bundles",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("branch_id", sa.String(36), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("bundle_hash", sa.String(64), nullable=False),
    sa.Column("manifest", sa.JSON(), nullable=False),
    sa.Column("catalog", sa.JSON(), nullable=False),
    sa.Column("operational_seed", sa.JSON(), nullable=False),
    sa.Column("kid", sa.String(128), nullable=False),
    sa.Column("signature", sa.Text(), nullable=False),
    sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("id", "bundle_hash", name="uq_offline_order_bundle_identity"),
)
offline_order_gateway_leases = sa.Table(
    "offline_order_gateway_leases",
    metadata,
    sa.Column("branch_id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("actor_id", sa.String(36), nullable=False),
    sa.Column("public_key", sa.Text(), nullable=False),
    sa.Column("lease_epoch", sa.Integer(), nullable=False),
    sa.Column("fencing_token", sa.String(64), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
)
offline_order_handoffs = sa.Table(
    "offline_order_handoffs",
    metadata,
    sa.Column("handoff_id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("branch_id", sa.String(36), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("public_key", sa.Text(), nullable=False),
    sa.Column("lease_epoch", sa.Integer(), nullable=False),
    sa.Column("watermark", sa.Integer(), nullable=False),
    sa.Column("manifest_hash", sa.String(64), nullable=False),
    sa.Column("manifest", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("released_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id",
        "branch_id",
        "device_id",
        "lease_epoch",
        "manifest_hash",
        name="uq_offline_order_handoff_manifest",
    ),
    sa.CheckConstraint("lease_epoch > 0", name="ck_offline_order_handoff_epoch"),
    sa.CheckConstraint("watermark >= 0", name="ck_offline_order_handoff_watermark"),
    sa.CheckConstraint("status = 'RELEASED'", name="ck_offline_order_handoff_status"),
)
offline_order_grants = sa.Table(
    "offline_order_grants",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("branch_id", sa.String(36), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("actor_id", sa.String(36), nullable=False),
    sa.Column("bundle_id", sa.String(36), nullable=False),
    sa.Column("bundle_hash", sa.String(64), nullable=False),
    sa.Column("lease_epoch", sa.Integer(), nullable=False),
    sa.Column("capabilities", sa.JSON(), nullable=False),
    sa.Column("token", sa.Text(), nullable=False),
    sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
)
offline_order_inbox = sa.Table(
    "offline_order_inbox",
    metadata,
    sa.Column("command_id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("branch_id", sa.String(36), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("actor_id", sa.String(36), nullable=False),
    sa.Column("bundle_id", sa.String(36), nullable=False),
    sa.Column("lease_epoch", sa.Integer(), nullable=False),
    sa.Column("checkpoint", sa.Integer(), nullable=False),
    sa.Column("aggregate_id", sa.String(36), nullable=False),
    sa.Column("sequence", sa.Integer(), nullable=False),
    sa.Column("command_hash", sa.String(64), nullable=False),
    sa.Column("intention_hash", sa.String(64), nullable=False),
    sa.Column("envelope", sa.JSON(), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("aggregate_id", "sequence", name="uq_offline_order_inbox_sequence"),
    sa.UniqueConstraint("checkpoint", name="uq_offline_order_inbox_checkpoint"),
    sa.CheckConstraint("checkpoint > 0", name="ck_offline_order_inbox_checkpoint"),
    sa.CheckConstraint("sequence > 0", name="ck_offline_order_inbox_sequence"),
    sa.CheckConstraint("lease_epoch > 0", name="ck_offline_order_inbox_epoch"),
    sa.CheckConstraint("status IN ('CONFIRMED', 'CONFLICT')", name="ck_offline_order_inbox_status"),
)


# CAT-CLASS-001 rollout state is central authority, never derived from a client flag.
catalog_classification_rollouts = sa.Table(
    "catalog_classification_rollouts",
    metadata,
    sa.Column(
        "organization_id", sa.String(36), sa.ForeignKey("organizations.id"), primary_key=True
    ),
    sa.Column("state", sa.String(16), nullable=False, server_default="legacy"),
    sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("prepared_fingerprint", sa.String(64), nullable=True),
    sa.Column("online_readiness", sa.JSON(), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "state IN ('legacy','preparing','adopting','explicit','reverting')",
        name="ck_class_rollout_state",
    ),
    sa.CheckConstraint("version >= 0", name="ck_class_rollout_version"),
)

catalog_classification_branches = sa.Table(
    "catalog_classification_branches",
    metadata,
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("device_id", sa.String(36), nullable=False),
    sa.Column("lease_epoch", sa.Integer(), nullable=False),
    sa.Column("rollout_version", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("generation", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("issued_hash", sa.String(64), nullable=True),
    sa.Column("issued_mode", sa.String(16), nullable=False, server_default="legacy"),
    sa.Column("confirmed_generation", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("confirmed_hash", sa.String(64), nullable=True),
    sa.Column("confirmed_mode", sa.String(16), nullable=False, server_default="legacy"),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "generation >= 0 AND confirmed_generation >= 0", name="ck_class_branch_generation"
    ),
    sa.CheckConstraint(
        "issued_mode IN ('legacy','explicit') AND confirmed_mode IN ('legacy','explicit')",
        name="ck_class_branch_mode",
    ),
)

catalog_classification_rollout_commands = sa.Table(
    "catalog_classification_rollout_commands",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("idempotency_key", sa.String(180), nullable=False),
    sa.Column("payload_hash", sa.String(64), nullable=False),
    sa.Column("result", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "organization_id", "actor_id", "idempotency_key", name="uq_class_rollout_command"
    ),
)

offline_authorization_rollouts, offline_authorization_leases = offline_authorization_tables(
    metadata
)
offline_authorization_cutovers = offline_cutover_table(metadata)
sa.Index(WORKSPACE_SCOPE_INDEX, branch_workspace_sessions.c.organization_id,
         branch_workspace_sessions.c.actor_user_id, branch_workspace_sessions.c.branch_id,
         branch_workspace_sessions.c.id, unique=True)
operational_command_intents = operational_intent_table(metadata, cash_lifecycle=True)



(mobile_customer_identities, mobile_access_challenges, mobile_customer_sessions) = (
    _mobile_tables(metadata)
)

mobile_customer_credentials, mobile_auth_attempts = _mobile_password_tables(metadata)
(
    blind_cash_denominations,
    user_cash_cut_declarations,
    user_cash_cut_method_reconciliations,
    user_cash_cut_error_reports,
    owner_alerts,
    owner_alert_recipients,
    operational_control_events,
) = blind_cash_phase2_tables(metadata)

organization_birthday_policies = sa.Table(
    "organization_birthday_policies",
    metadata,
    sa.Column(
        "organization_id",
        sa.String(36),
        sa.ForeignKey("organizations.id"),
        primary_key=True,
    ),
    sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("window_mode", sa.String(16), nullable=False, server_default="month"),
    sa.Column("benefit_type", sa.String(16), nullable=False, server_default="percent"),
    sa.Column("benefit_value", sa.Numeric(12, 2), nullable=False, server_default="100.00"),
    sa.Column("benefit_product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
    sa.Column(
        "benefit_description",
        sa.String(200),
        nullable=False,
        server_default="Cortesía de cumpleaños",
    ),
    sa.Column("requires_supervisor", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("updated_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint(
        "window_mode IN ('day', 'week', 'month')",
        name="ck_org_birthday_policies_window_mode",
    ),
    sa.CheckConstraint(
        "benefit_type IN ('percent', 'fixed', 'courtesy', 'product')",
        name="ck_org_birthday_policies_benefit_type",
    ),
    sa.CheckConstraint(
        "benefit_value >= 0",
        name="ck_org_birthday_policies_benefit_value",
    ),
)

customer_birthday_redemptions = sa.Table(
    "customer_birthday_redemptions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
    sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
    sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
    sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False, unique=True),
    sa.Column("redemption_year", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="REDEEMED"),
    sa.Column("discount_cents", sa.Integer(), nullable=False),
    sa.Column("policy_snapshot", sa.JSON(), nullable=False),
    sa.Column("redeemed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
    sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("reversed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    sa.Column("reversal_reason", sa.String(240), nullable=True),
    sa.CheckConstraint(
        "redemption_year >= 2020 AND redemption_year <= 2100",
        name="ck_birthday_redemptions_year_range",
    ),
    sa.CheckConstraint(
        "status IN ('REDEEMED', 'REVERSED')",
        name="ck_birthday_redemptions_status",
    ),
    sa.CheckConstraint(
        "discount_cents >= 0",
        name="ck_birthday_redemptions_discount_non_negative",
    ),
)
sa.Index(
    "uq_birthday_redemption_active_customer_year",
    customer_birthday_redemptions.c.organization_id,
    customer_birthday_redemptions.c.customer_id,
    customer_birthday_redemptions.c.redemption_year,
    unique=True,
    sqlite_where=sa.text("status = 'REDEEMED'"),
    postgresql_where=sa.text("status = 'REDEEMED'"),
)
sa.Index(
    "ix_birthday_redemptions_customer_year",
    customer_birthday_redemptions.c.customer_id,
    customer_birthday_redemptions.c.redemption_year,
)

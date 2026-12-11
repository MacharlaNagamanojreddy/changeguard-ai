"""accounts, pull requests, analyses, evidence and audit

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def fk(table: str, column: str, target: str, ondelete: str = "CASCADE") -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete=ondelete
    )


def pk(table: str, *columns: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint(*(columns or ("id",)), name=f"pk_{table}")


def upgrade() -> None:
    op.add_column(
        "repositories", sa.Column("critical_paths", sa.JSON, nullable=False, server_default="[]")
    )
    op.alter_column("repositories", "critical_paths", server_default=None)
    op.alter_column("repositories", "github_id", nullable=True)
    op.drop_constraint("uq_repositories_organization_id_github_id", "repositories")
    op.create_unique_constraint(
        "uq_repositories_organization_id_full_name",
        "repositories",
        ["organization_id", "full_name"],
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(300), nullable=False),
        created_at(),
        pk("users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "memberships",
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        created_at(),
        pk("memberships", "organization_id", "user_id"),
        fk("memberships", "organization_id", "organizations"),
        fk("memberships", "user_id", "users"),
    )
    op.create_table(
        "login_sessions",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        created_at(),
        pk("login_sessions", "token_hash"),
        fk("login_sessions", "user_id", "users"),
    )
    op.create_table(
        "pull_requests",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("repository_id", sa.Integer, nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("author", sa.String(100), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("head_sha", sa.String(64), nullable=False),
        created_at(),
        pk("pull_requests"),
        fk("pull_requests", "repository_id", "repositories"),
        sa.UniqueConstraint(
            "repository_id", "number", name="uq_pull_requests_repository_id_number"
        ),
    )
    op.create_table(
        "analyses",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("pull_request_id", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("report", sa.JSON),
        sa.Column("explanation", sa.JSON),
        sa.Column("score", sa.Float),
        sa.Column("category", sa.String(20)),
        sa.Column("readiness", sa.String(30)),
        sa.Column("outcome", sa.String(20)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        created_at(),
        pk("analyses"),
        fk("analyses", "pull_request_id", "pull_requests"),
    )
    op.create_table(
        "evidence_uploads",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("repository_id", sa.Integer, nullable=False),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        created_at(),
        pk("evidence_uploads"),
        fk("evidence_uploads", "repository_id", "repositories"),
    )
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("repository_id", sa.Integer, nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("occurred_on", sa.Date, nullable=False),
        sa.Column("files", sa.JSON, nullable=False),
        created_at(),
        pk("incidents"),
        fk("incidents", "repository_id", "repositories"),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer, nullable=False),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("user_id", sa.Integer),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("detail", sa.JSON, nullable=False),
        created_at(),
        pk("audit_logs"),
        fk("audit_logs", "organization_id", "organizations"),
        fk("audit_logs", "user_id", "users", "SET NULL"),
    )
    for table, column in (
        ("pull_requests", "repository_id"),
        ("analyses", "pull_request_id"),
        ("evidence_uploads", "repository_id"),
        ("incidents", "repository_id"),
        ("audit_logs", "organization_id"),
    ):
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in (
        "audit_logs", "incidents", "evidence_uploads", "analyses", "pull_requests",
        "login_sessions", "memberships", "users",
    ):  # fmt: skip
        op.drop_table(table)
    op.drop_constraint("uq_repositories_organization_id_full_name", "repositories")
    # Demo rows have no GitHub id and cannot exist under the earlier schema.
    op.execute("DELETE FROM repositories WHERE github_id IS NULL")
    op.alter_column("repositories", "github_id", nullable=False)
    op.create_unique_constraint(
        "uq_repositories_organization_id_github_id",
        "repositories",
        ["organization_id", "github_id"],
    )
    op.drop_column("repositories", "critical_paths")

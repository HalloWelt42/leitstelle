"""Index über das Ende der Aufträge: die Tageskennzahlen lesen nur noch die Aufträge von heute, nicht alle (HELF-542)

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_auftraege_ende", "auftraege", ["zustand", "ende_s", "start_s", "eingang_s", "erstes_stueck_s"])


def downgrade() -> None:
    op.drop_index("ix_auftraege_ende", table_name="auftraege")

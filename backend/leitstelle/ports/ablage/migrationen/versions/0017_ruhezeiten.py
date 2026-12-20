"""Ruhezeit je Modellfamilie (HELF-521)

Neue Tabelle ruhezeiten: von Hand gesetzte Ruhezeit einer Modellfamilie, die statt "Entladen nach" aus dem Regelwerk gilt
(etwa für den Vektorspeicher). Leer für alle bestehenden Modelle: dort gilt weiter die Vorgabe.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-20 03:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('ruhezeiten',
                    sa.Column('familie', sa.String(length=255), primary_key=True),
                    sa.Column('sekunden', sa.Float(), nullable=False))


def downgrade() -> None:
    op.drop_table('ruhezeiten')

"""Schleifenwächter je Anwendung: Antwortströme auf Satzschleifen prüfen und abbrechen (HELF-496)

Neue Spalte anwendungen.schleifenwaechter, aus für alle bestehenden Anwendungen: Wiederholung kann richtig sein
(Übersetzen von Daten), deshalb schaltet jede Anwendung ihn selbst ein.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-13 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('anwendungen') as t:
        t.add_column(sa.Column('schleifenwaechter', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('anwendungen') as t:
        t.drop_column('schleifenwaechter')

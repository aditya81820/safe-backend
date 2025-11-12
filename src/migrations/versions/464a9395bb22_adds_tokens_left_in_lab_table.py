"""adds tokens_left in Lab Table

Revision ID: 464a9395bb22
Revises: a642d7b3eda6
Create Date: 2025-06-30 13:32:52.011473

"""
import enum
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '464a9395bb22'
down_revision: Union[str, None] = 'a642d7b3eda6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

class LabTokenTransactionType(enum.Enum):
    CONTRIBUTION = "contribution"
    USAGE = "usage"
    CREATION = "creation"



def upgrade() -> None:
    op.add_column('labs', sa.Column('token_left', sa.Integer(), nullable=False))
    op.add_column('labs', sa.Column('total_tokens', sa.Integer(), nullable=False))
    # Create new enum type
    lab_token_enum = sa.Enum('CONTRIBUTION', 'USAGE', 'CREATION', name='labtokentransactiontype')
    lab_token_enum.create(op.get_bind(), checkfirst=True)
    # Use raw SQL for enum cast
    op.execute(
        "ALTER TABLE lab_token_transactions ALTER COLUMN transaction_type TYPE labtokentransactiontype USING transaction_type::labtokentransactiontype"
    )

    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_column('labs', 'token_left')
    op.drop_column('labs', 'total_tokens')
    op.execute(
        "ALTER TABLE lab_token_transactions ALTER COLUMN transaction_type TYPE VARCHAR(50)"
    )
    sa.Enum(name='labtokentransactiontype').drop(op.get_bind(), checkfirst=True)
    # ### end Alembic commands ###

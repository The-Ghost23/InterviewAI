"""Optional practice focus in private interview history."""
from alembic import op
import sqlalchemy as sa
revision = '0005_practice_focus'
down_revision = '0004_interview_context'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('interviews', sa.Column('practice_focus', sa.Text(), nullable=False, server_default=''), schema='interviewai')
    op.create_check_constraint('practice_focus_length', 'interviews', 'char_length(practice_focus) <= 240', schema='interviewai')


def downgrade():
    op.drop_constraint('practice_focus_length', 'interviews', schema='interviewai', type_='check')
    op.drop_column('interviews', 'practice_focus', schema='interviewai')

"""Optional reviewed resume and job description, private to the interview owner."""
from alembic import op
import sqlalchemy as sa
revision = '0004_interview_context'
down_revision = '0003_usage_budgets'
branch_labels = None
depends_on = None


def upgrade():
    for name, limit in [('resume_text', 4000), ('job_description', 3000)]:
        op.add_column('interviews', sa.Column(name, sa.Text(), nullable=False, server_default=''), schema='interviewai')
        op.create_check_constraint(name + '_length', 'interviews', f'char_length({name}) <= {limit}', schema='interviewai')


def downgrade():
    for name in ['job_description', 'resume_text']:
        op.drop_constraint(name + '_length', 'interviews', schema='interviewai', type_='check')
        op.drop_column('interviews', name, schema='interviewai')

"""Durable inference request budgets for each user and the shared demo."""
from alembic import op
import sqlalchemy as sa
revision='0003_usage_budgets'
down_revision='0002_interview_owners'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('usage_buckets',
        sa.Column('subject',sa.String(64),primary_key=True),
        sa.Column('period',sa.String(10),primary_key=True),
        sa.Column('window_start',sa.DateTime(timezone=True),primary_key=True),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('count',sa.Integer(),nullable=False,server_default='0'),
        sa.CheckConstraint('count >= 0',name='usage_nonnegative'),schema='interviewai')
    op.create_index('ix_interviewai_usage_buckets_expires_at','usage_buckets',['expires_at'],schema='interviewai')
    op.execute('ALTER TABLE interviewai.usage_buckets ENABLE ROW LEVEL SECURITY')
    op.execute('REVOKE ALL ON TABLE interviewai.usage_buckets FROM PUBLIC, anon, authenticated')

def downgrade():
    op.drop_table('usage_buckets',schema='interviewai')

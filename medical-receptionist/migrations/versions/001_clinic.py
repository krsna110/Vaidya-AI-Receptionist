from alembic import op
from database import Base
from upgrade_schema import upgrade as migrate_register

revision = "001_clinic"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    Base.metadata.create_all(connection)
    migrate_register(connection)


def downgrade():
    raise RuntimeError("Restore a database backup to roll back this encrypted register")

from alembic import context

import app.auth.models
import app.business.models
import app.images.models
import app.posters.models
import app.workflow.models  # noqa: F401
from app.core.config import Settings
from app.core.database import Base, build_engine

settings = Settings()


# These tables use the pinned LangGraph PostgresSaver schema in revision 0005.
def managed(name, kind, parents):
    return kind != "table" or name not in {
        "checkpoint_migrations",
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
    }


def migrate(connection):
    context.configure(
        connection=connection, target_metadata=Base.metadata, include_name=managed
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=settings.sqlalchemy_url, target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
elif context.config.attributes.get("connection") is not None:
    migrate(context.config.attributes["connection"])
else:
    engine = build_engine(settings)
    with engine.connect() as connection:
        migrate(connection)
    engine.dispose()

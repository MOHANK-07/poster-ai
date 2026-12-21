from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateSchema


def test_reversible_workflow_migration(client):
    # The fixture rolls back the disposable schema along with its contents.
    conn = client.db
    schema = "phase5_" + uuid4().hex
    conn.execute(CreateSchema(schema))
    conn.execute(
        text("SELECT set_config('search_path', :schema, true)"), {"schema": schema}
    )
    assert conn.scalar(text("SELECT current_schema()")) == schema
    config = Config("alembic.ini")
    config.attributes["connection"] = conn
    added = {
        "poster_workflows",
        "checkpoints",
        "checkpoint_writes",
        "checkpoint_blobs",
        "checkpoint_migrations",
    }
    command.upgrade(config, "0004")
    before = set(inspect(conn).get_table_names(schema=schema))
    assert "users" in before
    command.upgrade(config, "0005")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added
    command.downgrade(config, "0004")
    assert set(inspect(conn).get_table_names(schema=schema)) == before
    command.upgrade(config, "0005")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added
    command.upgrade(config, "0006")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added | {
        "poster_renders"
    }
    command.upgrade(config, "0007")
    assert (
        "ready"
        in inspect(conn).get_check_constraints("poster_workflows", schema=schema)[0][
            "sqltext"
        ]
    )
    command.downgrade(config, "0005")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added

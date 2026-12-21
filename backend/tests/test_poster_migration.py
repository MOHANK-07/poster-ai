from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateSchema


def test_reversible_poster_migration(client):
    # The fixture rolls back the disposable schema along with its contents.
    conn = client.db
    schema = "phase4_" + uuid4().hex
    conn.execute(CreateSchema(schema))
    conn.execute(
        text("SELECT set_config('search_path', :schema, true)"), {"schema": schema}
    )
    assert conn.scalar(text("SELECT current_schema()")) == schema
    config = Config("alembic.ini")
    config.attributes["connection"] = conn
    added = {"poster_projects"}
    command.upgrade(config, "0003")
    before = set(inspect(conn).get_table_names(schema=schema))
    assert "users" in before
    command.upgrade(config, "0004")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added
    command.downgrade(config, "0003")
    assert set(inspect(conn).get_table_names(schema=schema)) == before
    command.upgrade(config, "0004")
    assert set(inspect(conn).get_table_names(schema=schema)) == before | added

import os
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.base import Base

@pytest.fixture(scope="session")
def test_engine():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    from sqlalchemy.engine import make_url

    parsed_url = make_url(database_url)

    if parsed_url.database != "careerflow_test":
        raise RuntimeError(
            "Integration tests must run only against careerflow_test."
        )

    engine = create_engine(database_url)

    yield engine

    engine.dispose()

@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    TestingSessionLocal = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )
    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()

"""Pytest fixtures backed by a real PostgreSQL test database (milkcast_test)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Ensure test environment BEFORE importing app modules
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
os.environ["ENVIRONMENT"] = "test"
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-chars-long")
os.environ["DEV_OUTBOX_DIR"] = str(Path(__file__).resolve().parents[1] / ".outbox_test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import CollectionCentre, Organization, OrganizationSettings, Role, User  # noqa: E402
from app.security.crypto import hash_password  # noqa: E402
from app.security.ratelimit import limiter  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def clean_db():
    limiter.reset()
    with engine.begin() as conn:
        tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        if tables:
            conn.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login_as(client: TestClient, email: str, password: str, remember: bool = False) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password, "remember": remember})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def seeded_org(db):
    org = Organization(name="Kaveri Union", code="KAVERI", is_demo=False)
    db.add(org)
    db.flush()
    settings = OrganizationSettings(organization_id=org.id, timezone="UTC")
    db.add(settings)
    c1 = CollectionCentre(
        organization_id=org.id,
        centre_code="C1",
        name="Centre One",
        district="Mandya",
        state="Karnataka",
        installed_capacity_l=2000.0,
    )
    c2 = CollectionCentre(
        organization_id=org.id,
        centre_code="C2",
        name="Centre Two",
        district="Hassan",
        state="Karnataka",
        installed_capacity_l=1500.0,
    )
    db.add_all([c1, c2])
    db.flush()

    admin = User(
        organization_id=org.id,
        name="Union Admin",
        email="admin@kaveri.org",
        password_hash=hash_password("AdminPass123!"),
        role=Role.ADMIN.value,
        is_active=True,
        must_change_password=False,
    )
    op1 = User(
        organization_id=org.id,
        name="Op One",
        email="op1@kaveri.org",
        password_hash=hash_password("OperPass123!"),
        role=Role.OPERATOR.value,
        centre_id=c1.id,
        is_active=True,
        must_change_password=False,
    )
    op2 = User(
        organization_id=org.id,
        name="Op Two",
        email="op2@kaveri.org",
        password_hash=hash_password("OperPass123!"),
        role=Role.OPERATOR.value,
        centre_id=c2.id,
        is_active=True,
        must_change_password=False,
    )
    db.add_all([admin, op1, op2])
    db.commit()
    return {"org": org, "c1": c1, "c2": c2, "admin": admin, "op1": op1, "op2": op2}

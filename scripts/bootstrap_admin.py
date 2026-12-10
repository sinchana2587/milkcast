"""Secure CLI bootstrap for creating an organization and its initial Union Administrator.

Usage (PowerShell):
  .\.venv\Scripts\python.exe ..\scripts\bootstrap_admin.py ^
      --org-name "Kaveri Milk Union" ^
      --org-code "KAVERI" ^
      --admin-name "Union Admin" ^
      --admin-email "admin@kaveridairy.org"

Or supply password via MILKCAST_BOOTSTRAP_PASSWORD environment variable or interactive prompt.
No production credentials are hardcoded.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.database.session import SessionLocal  # noqa: E402
from app.models import Organization, OrganizationSettings, Role, User  # noqa: E402
from app.security.crypto import hash_password, password_policy_errors  # noqa: E402
from app.services.audit import record_audit  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap a MILKCAST organization and first administrator.")
    parser.add_argument("--org-name", required=True, help="Organization display name")
    parser.add_argument("--org-code", required=True, help="Unique organization code (e.g. KAVERI)")
    parser.add_argument("--admin-name", required=True, help="Administrator full name")
    parser.add_argument("--admin-email", required=True, help="Administrator login email")
    parser.add_argument("--password", help="Administrator password (prefer MILKCAST_BOOTSTRAP_PASSWORD or prompt)")
    parser.add_argument("--timezone", default="Asia/Kolkata", help="Default IANA timezone")
    args = parser.parse_args()

    password = args.password or os.environ.get("MILKCAST_BOOTSTRAP_PASSWORD")
    if not password:
        password = getpass.getpass("Enter administrator password: ")
        confirm = getpass.getpass("Confirm administrator password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 1

    errs = password_policy_errors(password)
    if errs:
        print("Error: password " + ", ".join(errs), file=sys.stderr)
        return 1

    org_code = args.org_code.strip().upper()
    email = args.admin_email.strip().lower()

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            print(f"Error: user with email '{email}' already exists.", file=sys.stderr)
            return 1

        org = db.scalar(select(Organization).where(Organization.code == org_code))
        if org is None:
            org = Organization(name=args.org_name.strip(), code=org_code, is_demo=False)
            db.add(org)
            db.flush()
            db.add(OrganizationSettings(organization_id=org.id, timezone=args.timezone))
            db.flush()

        admin = User(
            organization_id=org.id,
            name=args.admin_name.strip(),
            email=email,
            password_hash=hash_password(password),
            role=Role.ADMIN.value,
            centre_id=None,
            is_active=True,
            must_change_password=False,
        )
        db.add(admin)
        db.flush()
        record_audit(
            db,
            action="BOOTSTRAP_ADMIN_CREATED",
            organization_id=org.id,
            user_id=admin.id,
            entity_type="user",
            entity_id=admin.id,
            metadata={"org_code": org_code},
        )
        db.commit()
        print(f"Created administrator '{email}' (id={admin.id}) for organization '{org.name}' [{org.code}].")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

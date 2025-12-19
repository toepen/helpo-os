"""
Bootstrap helper for local dev: create DB user/database using a superuser URL,
so Alembic can run cleanly against a local Postgres (docker-compose defaults).

Usage:
  BOOTSTRAP_DB_URL=postgresql://postgres:password@localhost:5432/postgres \\
  DB_NAME=gastro DB_USER=user DB_PASSWORD=password \\
  python -m scripts.init_db
"""

import os
import sys

from sqlalchemy import create_engine, text


def main():
    admin_url = os.getenv("BOOTSTRAP_DB_URL")
    db_name = os.getenv("DB_NAME", "gastro")
    db_user = os.getenv("DB_USER", "user")
    db_password = os.getenv("DB_PASSWORD", "password")

    if not admin_url:
        print("Set BOOTSTRAP_DB_URL to a superuser connection string (e.g., postgres://postgres:pass@localhost:5432/postgres)")
        sys.exit(1)

    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(
            text(
                f"DO $$BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{db_user}') THEN CREATE ROLE {db_user} LOGIN PASSWORD :pwd; END IF; END$$"
            ),
            {"pwd": db_password},
        )
        conn.execute(
            text(
                f"DO $$BEGIN IF NOT EXISTS (SELECT FROM pg_database WHERE datname = '{db_name}') THEN CREATE DATABASE {db_name} OWNER {db_user}; END IF; END$$"
            )
        )
        conn.execute(text(f"GRANT ALL PRIVILEGES ON DATABASE {db_name} TO {db_user}"))
    print(f"✅ Ensured role '{db_user}' and database '{db_name}' exist.")


if __name__ == "__main__":
    main()

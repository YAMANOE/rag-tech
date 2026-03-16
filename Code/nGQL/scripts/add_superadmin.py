"""Add or update a superadmin user in the authz database.

This script inserts a user with the given email and password (scrypt-hashed)
and ensures they have the "super_admin" role.

Usage:
  python scripts/add_superadmin.py --email <email> --password <password>

The script is idempotent: it updates the user if the email already exists.
"""

from __future__ import annotations

import argparse
import uuid
import os
import hashlib

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


def make_scrypt_hash(password: str) -> str:
    salt = os.urandom(16).hex()
    hashed = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=64,
    ).hex()
    return f"scrypt${salt}${hashed}"


async def main(email: str, password: str) -> None:
    pw_hash = make_scrypt_hash(password)
    async with AsyncSessionLocal() as session:
        # Insert or update user
        await session.execute(
            text(
                """
                INSERT INTO authz.users (user_id, email, password_hash, full_name, email_verified_at)
                VALUES (:user_id, :email, :pw_hash, :full_name, NOW())
                ON CONFLICT (email) DO UPDATE
                SET password_hash = EXCLUDED.password_hash,
                    full_name = EXCLUDED.full_name,
                    email_verified_at = NOW();
                """
            ),
            {
                "user_id": str(uuid.uuid4()),
                "email": email,
                "pw_hash": pw_hash,
                "full_name": email,
            },
        )

        # Ensure super_admin role exists and assign it
        await session.execute(
            text(
                """
                WITH role_cte AS (
                  SELECT role_id FROM authz.roles WHERE role_code = 'super_admin' LIMIT 1
                ),
                user_cte AS (
                  SELECT user_id FROM authz.users WHERE email = :email LIMIT 1
                )
                INSERT INTO authz.user_roles (user_id, role_id, assigned_at, assignment_reason)
                SELECT u.user_id, r.role_id, NOW(), 'Injected superadmin'
                FROM user_cte u, role_cte r
                ON CONFLICT (user_id, role_id) DO NOTHING;
                """
            ),
            {"email": email},
        )

        await session.execute(
            text(
                """
                INSERT INTO authz.role_permissions (role_id, permission_id)
                SELECT r.role_id, p.permission_id
                FROM authz.roles r
                CROSS JOIN authz.permissions p
                WHERE r.role_code = 'super_admin'
                ON CONFLICT (role_id, permission_id) DO NOTHING;
                """
            )
        )

        await session.commit()

    print(f"Super admin user ensured: {email}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create or update a superadmin user")
    parser.add_argument("--email", required=True, help="Email of the superadmin user")
    parser.add_argument("--password", required=True, help="Password for the superadmin user")
    args = parser.parse_args()

    import asyncio

    asyncio.run(main(args.email, args.password))

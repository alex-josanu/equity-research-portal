"""One-off script to initialize database tables (e.g., against Neon Postgres).

Usage:
    DATABASE_URL="postgresql://..." python init_db.py
"""

from database import describe_database_target, init_db


if __name__ == "__main__":
    target = describe_database_target()
    print(f"Initializing tables on target={target} ...")
    init_db()
    print("Database tables verified/created successfully.")

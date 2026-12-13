"""Command-line tools.

    python manage.py init-db            create tables + load the 511 records (once)
    python manage.py init-db --reset    drop everything and reload from scratch
    python manage.py create-user LOGIN "Display name" PASSWORD admin|lecteur

Default accounts are created from the ADMIN_PASSWORD and DEMO_PASSWORD
environment variables when they are set.
"""
import argparse
import os
import sys

from gameflow.db import connect
from gameflow.seed import create_user, init_database

DEFAULT_URL = "postgresql://postgres@localhost:5432/gameflow"


def main():
    parser = argparse.ArgumentParser(description="GAMEFLOW management commands")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init-db", help="create the schema and load the Access dataset")
    init.add_argument("--reset", action="store_true", help="drop all tables first")
    user = sub.add_parser("create-user", help="create or update an account")
    user.add_argument("login")
    user.add_argument("name")
    user.add_argument("password")
    user.add_argument("role", choices=["admin", "lecteur"])
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL", DEFAULT_URL)
    if args.command == "init-db":
        loaded = init_database(url, os.environ.get("ADMIN_PASSWORD"), os.environ.get("DEMO_PASSWORD"),
                               reset=args.reset)
        print(f"Schema ready. Records loaded: {loaded} (0 means the data was already there).")
    elif args.command == "create-user":
        conn = connect(url)
        create_user(conn, args.login, args.name, args.password, args.role)
        conn.close()
        print(f"Account '{args.login}' ready ({args.role}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

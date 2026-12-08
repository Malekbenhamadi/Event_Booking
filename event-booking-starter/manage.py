"""Explicit database commands. Nothing here runs automatically at app start-up.

    python manage.py init-db   create missing tables (safe to repeat, never drops)
    python manage.py seed      add sample events that are missing (safe to repeat)
    python manage.py check-db  test the database connection and tables
"""

import argparse
import os
import sys

from app import db


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["init-db", "seed", "check-db"])
    args = parser.parse_args(argv)

    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("DATABASE_URL is not set (see .env.example).", file=sys.stderr)
        return 2
    engine = db.create_db_engine(url)

    if args.command == "init-db":
        db.init_db(engine)
        print("OK: tables are present (existing data was not touched).")
    elif args.command == "seed":
        n = db.seed_db(engine)
        print(f"OK: {n} sample event(s) added.")
    else:
        try:
            db.check_ready(engine)
        except Exception as exc:
            print(f"NOT READY: {type(exc).__name__}", file=sys.stderr)
            return 1
        print("OK: database reachable and tables exist.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

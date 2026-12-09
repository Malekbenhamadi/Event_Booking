"""Database layer (SQLAlchemy Core, parameterized statements only).

Overbooking protection
----------------------
reserve_tickets() runs ONE conditional UPDATE inside a transaction:

    UPDATE events SET reserved = reserved + :q
    WHERE id = :id AND reserved + :q <= capacity

PostgreSQL locks the row while it is updated, so two buyers racing for the last
seats are handled one after the other; the loser updates 0 rows and is told
there is not enough capacity. A CHECK constraint (reserved <= capacity) is a
second safety net inside the database itself. The reservation row is inserted in
the same transaction, so either both changes are saved or neither is.
"""

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

from .seed_data import SEED_EVENTS

metadata = MetaData()

events = Table(
    "events",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("slug", String(80), nullable=False, unique=True),
    Column("title", String(120), nullable=False),
    Column("description", Text, nullable=False),
    Column("venue", String(120), nullable=False),
    Column("starts_at", DateTime(timezone=True), nullable=False),
    Column("capacity", Integer, nullable=False),
    Column("reserved", Integer, nullable=False, server_default="0"),
    CheckConstraint("capacity > 0", name="ck_events_capacity_positive"),
    CheckConstraint("reserved >= 0", name="ck_events_reserved_nonnegative"),
    CheckConstraint("reserved <= capacity", name="ck_events_not_overbooked"),
)

reservations = Table(
    "reservations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(32), nullable=False, unique=True),
    Column("event_id", Integer, ForeignKey("events.id"), nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("alias", String(30), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("quantity > 0", name="ck_reservations_quantity_positive"),
)


class EventNotFound(Exception):
    pass


class NotEnoughCapacity(Exception):
    def __init__(self, remaining):
        super().__init__(f"only {remaining} left")
        self.remaining = remaining


def create_db_engine(url):
    # pool_pre_ping drops dead connections (useful after a DB restart/failover).
    return create_engine(url, pool_pre_ping=True)


def init_db(engine):
    """Create missing tables. Safe to run many times; never drops anything."""
    metadata.create_all(engine, checkfirst=True)


def seed_db(engine, now=None):
    """Insert catalog events that do not exist yet (matched by slug).

    Returns how many were inserted. Existing rows (and their reservations) are
    left untouched, so running this twice is harmless.
    """
    now = now or datetime.now(timezone.utc)
    inserted = 0
    for item in SEED_EVENTS:
        row = {
            "slug": item["slug"],
            "title": item["title"],
            "description": item["description"],
            "venue": item["venue"],
            "starts_at": now + timedelta(days=item["days_from_now"]),
            "capacity": item["capacity"],
        }
        try:
            with engine.begin() as conn:
                exists = conn.execute(select(events.c.id).where(events.c.slug == row["slug"])).first()
                if exists is None:
                    conn.execute(insert(events).values(**row))
                    inserted += 1
        except IntegrityError:
            pass  # another process inserted the same slug first: fine
    return inserted


_EVENT_COLUMNS = (
    events.c.id,
    events.c.slug,
    events.c.title,
    events.c.description,
    events.c.venue,
    events.c.starts_at,
    events.c.capacity,
    (events.c.capacity - events.c.reserved).label("remaining"),
)


def list_events(conn):
    rows = conn.execute(select(*_EVENT_COLUMNS).order_by(events.c.starts_at, events.c.id))
    return [dict(r) for r in rows.mappings()]


def get_event(conn, slug):
    row = conn.execute(select(*_EVENT_COLUMNS).where(events.c.slug == slug)).mappings().first()
    return dict(row) if row else None


def new_reservation_code():
    return "EVT-" + secrets.token_hex(5).upper()  # e.g. EVT-3F9A0C12BE


def reserve_tickets(engine, slug, quantity, alias=None):
    """Reserve tickets atomically. Returns the reservation code.

    Raises EventNotFound or NotEnoughCapacity (nothing is saved in that case).
    """
    with engine.begin() as conn:  # one transaction: commit on success, rollback on error
        event_id = conn.execute(select(events.c.id).where(events.c.slug == slug)).scalar()
        if event_id is None:
            raise EventNotFound(slug)

        result = conn.execute(
            update(events)
            .where(events.c.id == event_id, events.c.reserved + quantity <= events.c.capacity)
            .values(reserved=events.c.reserved + quantity)
        )
        if result.rowcount != 1:
            remaining = conn.execute(
                select(events.c.capacity - events.c.reserved).where(events.c.id == event_id)
            ).scalar()
            raise NotEnoughCapacity(max(int(remaining or 0), 0))

        code = new_reservation_code()
        conn.execute(
            insert(reservations).values(code=code, event_id=event_id, quantity=quantity, alias=alias)
        )
        return code


def get_reservation(conn, code):
    row = (
        conn.execute(
            select(
                reservations.c.code,
                reservations.c.quantity,
                reservations.c.alias,
                reservations.c.created_at,
                events.c.title,
                events.c.slug,
                events.c.venue,
                events.c.starts_at,
            )
            .select_from(reservations.join(events, events.c.id == reservations.c.event_id))
            .where(reservations.c.code == code)
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def check_ready(engine):
    """Raises if the database is unreachable or EITHER table is missing."""
    with engine.connect() as conn:
        for table in (events, reservations):
            conn.execute(select(table.c.id).limit(1))

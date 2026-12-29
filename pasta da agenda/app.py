import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator, Optional
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field


bearer_scheme = HTTPBearer()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    yield


app = FastAPI(title="Minha Agenda", version="1.0.0", lifespan=lifespan)


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start_at: datetime
    end_at: datetime
    description: Optional[str] = Field(default=None, max_length=4000)
    location: Optional[str] = Field(default=None, max_length=500)


class EventUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None
    description: Optional[str] = Field(default=None, max_length=4000)
    location: Optional[str] = Field(default=None, max_length=500)


class EventOut(BaseModel):
    id: str
    title: str
    start_at: datetime
    end_at: datetime
    description: Optional[str]
    location: Optional[str]


def get_connection() -> sqlite3.Connection:
    database_path = os.environ.get("SCHEDULE_DB_PATH", "agenda.db")
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                description TEXT,
                location TEXT
            )
            """
        )


def require_api_token(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> None:
    expected_token = os.environ.get("SCHEDULE_API_TOKEN")
    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="SCHEDULE_API_TOKEN is not configured on the server.",
        )
    if not secrets.compare_digest(credentials.credentials, expected_token):
        raise HTTPException(status_code=401, detail="Invalid API token.")


def normalize_datetime(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=422,
            detail="Dates must include a timezone offset, for example -03:00 or Z.",
        )
    return value.astimezone(timezone.utc).isoformat()


def validate_event_times(start_at: datetime, end_at: datetime) -> tuple[str, str]:
    normalized_start = normalize_datetime(start_at)
    normalized_end = normalize_datetime(end_at)
    if end_at <= start_at:
        raise HTTPException(
            status_code=422,
            detail="end_at must be later than start_at.",
        )
    return normalized_start, normalized_end


def event_from_row(row: sqlite3.Row) -> EventOut:
    return EventOut(
        id=row["id"],
        title=row["title"],
        start_at=row["start_at"],
        end_at=row["end_at"],
        description=row["description"],
        location=row["location"],
    )


@app.post(
    "/events",
    response_model=EventOut,
    status_code=201,
    dependencies=[Depends(require_api_token)],
)
def create_event(event: EventCreate) -> EventOut:
    title = event.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title cannot be blank.")
    start_at, end_at = validate_event_times(event.start_at, event.end_at)
    event_id = str(uuid4())
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO events (id, title, start_at, end_at, description, location)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                title,
                start_at,
                end_at,
                event.description,
                event.location,
            ),
        )
        row = connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    return event_from_row(row)


@app.get(
    "/events",
    response_model=list[EventOut],
    dependencies=[Depends(require_api_token)],
)
def list_events(
    from_at: Optional[datetime] = Query(default=None, alias="from"),
    until: Optional[datetime] = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[EventOut]:
    conditions = []
    parameters = []
    if from_at is not None:
        conditions.append("start_at >= ?")
        parameters.append(normalize_datetime(from_at))
    if until is not None:
        conditions.append("start_at <= ?")
        parameters.append(normalize_datetime(until))
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with get_connection() as connection:
        rows = connection.execute(
            f"SELECT * FROM events {where_clause} ORDER BY start_at LIMIT ?",
            (*parameters, limit),
        ).fetchall()
    return [event_from_row(row) for row in rows]


@app.get(
    "/events/{event_id}",
    response_model=EventOut,
    dependencies=[Depends(require_api_token)],
)
def get_event(event_id: str) -> EventOut:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    return event_from_row(row)


@app.patch(
    "/events/{event_id}",
    response_model=EventOut,
    dependencies=[Depends(require_api_token)],
)
def update_event(event_id: str, changes: EventUpdate) -> EventOut:
    updates = changes.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one field.")
    if "title" in updates:
        if updates["title"] is None or not updates["title"].strip():
            raise HTTPException(status_code=422, detail="title cannot be blank.")
        updates["title"] = updates["title"].strip()
    if any(
        field in updates and updates[field] is None
        for field in ("start_at", "end_at")
    ):
        raise HTTPException(
            status_code=422,
            detail="start_at and end_at cannot be null.",
        )

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Event not found.")

        start_at = updates.get("start_at", row["start_at"])
        end_at = updates.get("end_at", row["end_at"])
        if isinstance(start_at, str):
            start_at = datetime.fromisoformat(start_at)
        if isinstance(end_at, str):
            end_at = datetime.fromisoformat(end_at)
        normalized_start, normalized_end = validate_event_times(start_at, end_at)
        if "start_at" in updates:
            updates["start_at"] = normalized_start
        if "end_at" in updates:
            updates["end_at"] = normalized_end

        assignments = ", ".join(f"{field} = ?" for field in updates)
        connection.execute(
            f"UPDATE events SET {assignments} WHERE id = ?",
            (*updates.values(), event_id),
        )
        updated_row = connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    return event_from_row(updated_row)


@app.delete(
    "/events/{event_id}",
    status_code=204,
    dependencies=[Depends(require_api_token)],
)
def delete_event(event_id: str) -> Response:
    with get_connection() as connection:
        result = connection.execute(
            "DELETE FROM events WHERE id = ?", (event_id,)
        )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Event not found.")
    return Response(status_code=204)

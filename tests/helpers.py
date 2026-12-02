import json
from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text

from ai_agent.db.database import Database

PASSWORD = "correct horse battery"


async def create_account(
    client: AsyncClient, email: str = "asha@example.com"
) -> dict[str, Any]:
    """Registers and signs in; returns the token pair from /v1/auth/login."""
    registered = await client.post(
        "/v1/auth/register", json={"email": email, "password": PASSWORD}
    )
    assert registered.status_code == 201, registered.text
    login = await client.post(
        "/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    tokens: dict[str, Any] = login.json()
    return tokens


def bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def run_sql(app: FastAPI, sql: str) -> None:
    """Runs one write statement (UPDATE, DELETE) on the test database."""
    database: Database = app.state.database
    async with database.session() as session:
        await session.execute(text(sql))
        await session.commit()


async def query_value(app: FastAPI, sql: str) -> Any:
    """SELECT on the test database; returns the first column of the first row."""
    database: Database = app.state.database
    async with database.session() as session:
        return await session.scalar(text(sql))


async def query_row(app: FastAPI, sql: str) -> tuple[Any, ...]:
    """SELECT on the test database; returns the first row as a tuple."""
    database: Database = app.state.database
    async with database.session() as session:
        row = (await session.execute(text(sql))).one()
        return tuple(row)


def parse_events(body: str) -> list[tuple[str, Any]]:
    """'event: token\\ndata: {"text": "Hi"}\\n\\n' -> [("token", {"text": "Hi"})]"""
    events: list[tuple[str, Any]] = []
    for block in body.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if ": " in line
        )
        if "event" in fields:  # skips keep-alive comments
            events.append((fields["event"], json.loads(fields["data"])))
    return events

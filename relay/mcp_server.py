"""Private stdio MCP server. Employee identity comes from the trusted parent."""
import os
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel
from psycopg import AsyncConnection

from relay.security import DEMO_EMPLOYEES, redact

mcp = FastMCP("Relay PostgreSQL")


class LeaveBalance(BaseModel):
    remaining_days: int | None


class Ticket(BaseModel):
    reference: str
    queue: Literal["HR", "IT"]


@asynccontextmanager
async def employee_database():
    employee = os.environ["RELAY_EMPLOYEE"]
    if employee not in DEMO_EMPLOYEES:
        raise ValueError("Invalid authenticated demo identity")
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], connect_timeout=4) as conn:
        await conn.execute("SELECT set_config('relay.employee_id', %s, true)", (employee,))
        yield conn, employee


@mcp.tool()
async def get_my_leave_balance() -> LeaveBalance:
    """Return only the signed-in employee's remaining annual leave."""
    async with employee_database() as (conn, employee):
        cursor = await conn.execute(
            "SELECT remaining_days FROM leave_balances WHERE employee_id = %s", (employee,)
        )
        row = await cursor.fetchone()
    return LeaveBalance(remaining_days=row[0] if row else None)


@mcp.tool()
async def create_ticket(request_id: UUID, queue: Literal["HR", "IT"], summary: str) -> Ticket:
    """Create a synthetic support ticket with an idempotency key."""
    summary = redact(summary).strip()
    if not 1 <= len(summary) <= 420:
        raise ValueError("Invalid ticket summary")
    async with employee_database() as (conn, employee):
        await conn.execute(
            """INSERT INTO tickets (request_id, employee_id, queue, summary)
               VALUES (%s, %s, %s, %s) ON CONFLICT (request_id) DO NOTHING""",
            (request_id, employee, queue, summary),
        )
        cursor = await conn.execute(
            "SELECT id, queue FROM tickets WHERE request_id = %s", (request_id,)
        )
        row = await cursor.fetchone()
        if row is None:
            raise ValueError("Ticket was not available for this identity")
    return Ticket(reference=f"REL-{row[0]:05d}", queue=row[1])


if __name__ == "__main__":
    mcp.run(transport="stdio")

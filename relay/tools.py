"""Typed application adapter for the private MCP process."""
from datetime import timedelta
import os
import sys
from typing import Literal

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field


class ToolFailure(Exception):
    pass


class LeaveBalance(BaseModel):
    remaining_days: int | None = Field(ge=0, le=60)


class TicketReceipt(BaseModel):
    reference: str = Field(pattern=r"^REL-[0-9]{5,20}$")
    queue: Literal["HR", "IT"]


async def call_tool(employee: str, name: Literal["get_my_leave_balance", "create_ticket"], arguments: dict):
    config = StdioServerParameters(
        command=sys.executable,
        args=["-m", "relay.mcp_server"],
        env={
            "RELAY_EMPLOYEE": employee,
            "DATABASE_URL": os.getenv("DATABASE_URL",
                                       "postgresql://relay_app:relay_demo_pass@localhost:5432/relay"),
        },
    )
    try:
        async with stdio_client(config) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=8)) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                if result.isError or result.structuredContent is None:
                    raise ToolFailure("Tool result unavailable")
                schema = LeaveBalance if name == "get_my_leave_balance" else TicketReceipt
                return schema.model_validate(result.structuredContent)
    except Exception as error:
        raise ToolFailure("MCP service unavailable") from error

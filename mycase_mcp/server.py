#!/usr/bin/env python3
"""MyCase MCP Server — full MyCase API coverage via the MCP Python SDK."""

import asyncio
import json
import logging
import os
from typing import Annotated

import requests
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import (
    ResourceError,
    ResourceNotFoundError,
    ToolError,
    UnexpectedResourceError,
    UnexpectedToolError,
)
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolResult, TextContent
from pydantic import BeforeValidator, Field, ValidationError
from starlette.applications import Starlette

from . import __version__
from .client import (
    AccessDeniedError,
    ArgumentValidationError,
    MissingCredentialsError,
    MyCaseClient,
    PathValidationError,
    RateLimitedError,
    ReauthorizationRequiredError,
    TransportOutcomeUnknownError,
    VendorHTTPError,
)

from .url_validation import document_path, validate_destinations

logger = logging.getLogger(__name__)


def _reject_boolean_path_id(value):
    """Reject booleans before integer coercion; preserve all other SDK inputs."""
    if isinstance(value, bool):
        raise ValueError("Use an integer identifier, not a boolean.")
    return value


# A before-validator preserves the existing integer JSON schema and coercions.
PathId = Annotated[int, BeforeValidator(_reject_boolean_path_id)]


def _expected_shape(prop):
    if "anyOf" in prop:
        return " or ".join(_expected_shape(option) for option in prop["anyOf"])
    shape = prop.get("type", "a value matching the documented schema")
    if "minimum" in prop and "maximum" in prop:
        shape += f" between {prop['minimum']} and {prop['maximum']}"
    elif "minimum" in prop:
        shape += f" >= {prop['minimum']}"
    elif "maximum" in prop:
        shape += f" <= {prop['maximum']}"
    return shape


def _validation_message(tool, error):
    properties = tool.parameters.get("properties", {}) if tool else {}
    fields = {
        issue["loc"][0]
        for issue in error.errors()
        if issue.get("loc") and issue["loc"][0] in properties
    }
    if not fields:
        return "Invalid arguments: use the tool's documented input names and types."
    return " ".join(
        f"Invalid argument '{field}': expected {_expected_shape(properties[field])}."
        for field in sorted(fields)
    )


class SafeMCPServer(MCPServer):
    """Expose classified errors without logging exception text or caller input."""

    async def call_tool(self, name, arguments, context=None):
        tool = None
        try:
            tool = self._tool_manager.get_tool(name)
            if tool:
                try:
                    validate_destinations(arguments)
                    if name in {
                        "upload_document",
                        "upload_case_document",
                    } and "path" in (arguments or {}):
                        document_path(arguments["path"])
                except ValueError as exc:
                    raise ArgumentValidationError(str(exc)) from None
            return await super().call_tool(name, arguments, context)
        except MCPError:
            logger.error("tool_call_failed reason=unexpected")
            return _result(f"Error executing tool {name if tool else 'unknown'}")
        except Exception as exc:
            cause = (
                exc.__cause__ if isinstance(exc, ToolError) and exc.__cause__ else exc
            )
            if (
                isinstance(exc, ToolError)
                and not isinstance(exc, UnexpectedToolError)
                and isinstance(cause, ValidationError)
            ):
                message = _validation_message(tool, cause)
            elif isinstance(
                cause,
                (
                    PathValidationError,
                    MissingCredentialsError,
                    ReauthorizationRequiredError,
                    AccessDeniedError,
                    ArgumentValidationError,
                    VendorHTTPError,
                    RateLimitedError,
                    TransportOutcomeUnknownError,
                ),
            ):
                message = str(cause)
            elif isinstance(cause, requests.Timeout):
                message = "MyCase request timed out. Retry shortly."
            elif isinstance(cause, requests.ConnectionError):
                message = "Could not connect to MyCase. Check connectivity and retry."
            else:
                logger.error("tool_call_failed reason=unexpected")
                return _result(f"Error executing tool {name if tool else 'unknown'}")
            logger.info("tool_call_failed reason=anticipated")
            return _result(message)

    async def read_resource(self, uri, context=None):
        try:
            return await super().read_resource(uri, context)
        except ResourceNotFoundError:
            raise ResourceNotFoundError("Resource not found") from None
        except UnexpectedResourceError:
            logger.error("resource_read_failed reason=unexpected")
            raise ResourceError("Error reading resource") from None
        except ResourceError:
            logger.error("resource_read_failed reason=resource_error")
            raise ResourceError("Error reading resource") from None
        except MCPError:
            logger.error("resource_read_failed reason=mcp_error")
            raise ResourceError("Error reading resource") from None
        except Exception:
            logger.error("resource_read_failed reason=unexpected")
            raise ResourceError("Error reading resource") from None


def _result(message: str) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=message)], is_error=True
    )


mcp = SafeMCPServer(
    "mycase-mcp",
    title="MyCase Practice Management",
    version=__version__,
    instructions="Full access to MyCase practice management: cases, clients, companies, tasks, calendar, time entries, invoices, notes, documents, leads, messaging, and more.",
)

ListLimit = Annotated[
    int,
    Field(
        ge=1,
        le=200,
        description="Maximum number of records returned.",
    ),
]


# ── Identity ──────────────────────────────────────────────────────────────────


@mcp.tool()
def who_am_i() -> str:
    """Get the currently authenticated staff member's profile."""
    return json.dumps(MyCaseClient().get_me(), indent=2)


@mcp.tool()
def get_firm() -> str:
    """Get this firm's profile and settings."""
    return json.dumps(MyCaseClient().get_firm(), indent=2)


@mcp.tool()
def list_staff(limit: ListLimit = 50) -> str:
    """List all staff members in this firm."""
    return json.dumps(MyCaseClient().list_staff(page_size=limit), indent=2)


@mcp.tool()
def get_staff_member(staff_id: PathId) -> str:
    """Get a staff member by ID."""
    return json.dumps(MyCaseClient().get_staff(staff_id), indent=2)


# ── Cases ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def list_cases(status: str = "", limit: ListLimit = 25) -> str:
    """List cases. status: open | closed."""
    return json.dumps(
        MyCaseClient().list_cases(status=status or None, page_size=limit), indent=2
    )


@mcp.tool()
def get_case(case_id: PathId) -> str:
    """Get a case by ID."""
    return json.dumps(MyCaseClient().get_case(case_id), indent=2)


@mcp.tool()
def create_case(
    name: str,
    description: str = "",
    status: str = "open",
    case_stage: str = "",
    practice_area: str = "",
) -> str:
    """Create a case. case_stage: must match an existing stage name. status: open | closed."""
    return json.dumps(
        MyCaseClient().create_case(
            name=name,
            description=description or None,
            status=status,
            case_stage=case_stage or None,
            practice_area=practice_area or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_case(
    case_id: PathId,
    name: str = "",
    status: str = "",
    description: str = "",
    case_stage: str = "",
) -> str:
    """Update a case's name, status, description, or stage."""
    fields = {}
    if name:
        fields["name"] = name
    if status:
        fields["status"] = status
    if description:
        fields["description"] = description
    if case_stage:
        fields["case_stage"] = case_stage
    return json.dumps(MyCaseClient().update_case(case_id, **fields), indent=2)


@mcp.tool()
def delete_case(case_id: PathId) -> str:
    """Delete a case by ID."""
    return json.dumps(MyCaseClient().delete_case(case_id), indent=2)


@mcp.tool()
def list_cases_for_client(client_id: PathId, limit: ListLimit = 25) -> str:
    """List all cases associated with a client."""
    return json.dumps(
        MyCaseClient().list_cases_for_client(client_id, page_size=limit), indent=2
    )


@mcp.tool()
def add_client_to_case(case_id: PathId, client_id: int, role: str = "") -> str:
    """Add a client to a case with an optional role."""
    return json.dumps(
        MyCaseClient().add_client_to_case(case_id, client_id, role=role or None),
        indent=2,
    )


@mcp.tool()
def add_company_to_case(case_id: PathId, company_id: int, role: str = "") -> str:
    """Add a company to a case with an optional role."""
    return json.dumps(
        MyCaseClient().add_company_to_case(case_id, company_id, role=role or None),
        indent=2,
    )


@mcp.tool()
def add_staff_to_case(case_id: PathId, staff_id: int) -> str:
    """Associate a staff member with a case."""
    return json.dumps(MyCaseClient().add_staff_to_case(case_id, staff_id), indent=2)


# ── Clients ───────────────────────────────────────────────────────────────────


@mcp.tool()
def list_clients(
    email: str = "",
    first_name: str = "",
    last_name: str = "",
    cell_phone_number: str = "",
    updated_after: str = "",
    limit: ListLimit = 25,
) -> str:
    """List clients. Filter by email, first_name, last_name, cell_phone_number, or updated_after (ISO 8601)."""
    return json.dumps(
        MyCaseClient().list_clients(
            email=email or None,
            first_name=first_name or None,
            last_name=last_name or None,
            cell_phone_number=cell_phone_number or None,
            updated_after=updated_after or None,
            page_size=limit,
        ),
        indent=2,
    )


@mcp.tool()
def get_client(client_id: PathId) -> str:
    """Get a client by ID."""
    return json.dumps(MyCaseClient().get_client(client_id), indent=2)


@mcp.tool()
def create_client(
    first_name: str, last_name: str, email: str = "", cell_phone_number: str = ""
) -> str:
    """Create a new client."""
    return json.dumps(
        MyCaseClient().create_client(
            first_name=first_name,
            last_name=last_name,
            email=email or None,
            cell_phone_number=cell_phone_number or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_client(
    client_id: PathId,
    first_name: str = "",
    last_name: str = "",
    email: str = "",
    cell_phone_number: str = "",
) -> str:
    """Update a client's details."""
    fields = {}
    if first_name:
        fields["first_name"] = first_name
    if last_name:
        fields["last_name"] = last_name
    if email:
        fields["email"] = email
    if cell_phone_number:
        fields["cell_phone_number"] = cell_phone_number
    return json.dumps(MyCaseClient().update_client(client_id, **fields), indent=2)


@mcp.tool()
def delete_client(client_id: PathId) -> str:
    """Delete a client by ID."""
    return json.dumps(MyCaseClient().delete_client(client_id), indent=2)


@mcp.tool()
def list_client_notes(client_id: PathId, limit: ListLimit = 25) -> str:
    """List all notes for a client."""
    return json.dumps(
        MyCaseClient().list_client_notes(client_id, page_size=limit), indent=2
    )


@mcp.tool()
def list_client_message_threads(client_id: PathId, limit: ListLimit = 25) -> str:
    """List all message threads for a client."""
    return json.dumps(
        MyCaseClient().list_client_message_threads(client_id, page_size=limit),
        indent=2,
    )


# ── Companies ─────────────────────────────────────────────────────────────────


@mcp.tool()
def list_companies(
    name: str = "", email: str = "", updated_after: str = "", limit: ListLimit = 25
) -> str:
    """List companies. Filter by name, email, or updated_after (ISO 8601)."""
    return json.dumps(
        MyCaseClient().list_companies(
            name=name or None,
            email=email or None,
            updated_after=updated_after or None,
            page_size=limit,
        ),
        indent=2,
    )


@mcp.tool()
def get_company(company_id: PathId) -> str:
    """Get a company by ID."""
    return json.dumps(MyCaseClient().get_company(company_id), indent=2)


@mcp.tool()
def create_company(
    name: str, email: str = "", main_phone_number: str = "", website: str = ""
) -> str:
    """Create a new company."""
    return json.dumps(
        MyCaseClient().create_company(
            name=name,
            email=email or None,
            main_phone_number=main_phone_number or None,
            website=website or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_company(
    company_id: PathId,
    name: str = "",
    email: str = "",
    main_phone_number: str = "",
    website: str = "",
) -> str:
    """Update a company's details."""
    fields = {}
    if name:
        fields["name"] = name
    if email:
        fields["email"] = email
    if main_phone_number:
        fields["main_phone_number"] = main_phone_number
    if website:
        fields["website"] = website
    return json.dumps(MyCaseClient().update_company(company_id, **fields), indent=2)


@mcp.tool()
def delete_company(company_id: PathId) -> str:
    """Delete a company by ID."""
    return json.dumps(MyCaseClient().delete_company(company_id), indent=2)


@mcp.tool()
def add_client_to_company(company_id: PathId, client_id: int) -> str:
    """Associate a client with a company."""
    return json.dumps(
        MyCaseClient().add_client_to_company(company_id, client_id), indent=2
    )


# ── Tasks ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def list_tasks(updated_after: str = "", limit: ListLimit = 25) -> str:
    """List tasks. updated_after: ISO 8601 datetime to filter recently changed tasks."""
    return json.dumps(
        MyCaseClient().list_tasks(updated_after=updated_after or None, page_size=limit),
        indent=2,
    )


@mcp.tool()
def create_task(
    name: str,
    priority: str,
    due_date: str,
    staff_id: int,
    case_id: int = 0,
    description: str = "",
) -> str:
    """Create a task. priority: Low | Medium | High. due_date: YYYY-MM-DD. staff_id is required."""
    return json.dumps(
        MyCaseClient().create_task(
            name=name,
            priority=priority,
            due_date=due_date,
            staff_id=staff_id,
            case_id=case_id or None,
            description=description or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_task(
    task_id: PathId,
    name: str = "",
    due_date: str = "",
    completed: str = "",
    priority: str = "",
) -> str:
    """Update a task. completed: 'true' or 'false' to set completion status. priority: Low | Medium | High."""
    fields = {}
    if name:
        fields["name"] = name
    if due_date:
        fields["due_date"] = due_date
    if completed.lower() in ("true", "false"):
        fields["completed"] = completed.lower() == "true"
    if priority:
        fields["priority"] = priority
    return json.dumps(MyCaseClient().update_task(task_id, **fields), indent=2)


@mcp.tool()
def delete_task(task_id: PathId) -> str:
    """Delete a task by ID."""
    return json.dumps(MyCaseClient().delete_task(task_id), indent=2)


@mcp.tool()
def assign_task_to_staff(task_id: PathId, staff_id: int) -> str:
    """Assign a task to a staff member."""
    return json.dumps(MyCaseClient().assign_task_to_staff(task_id, staff_id), indent=2)


# ── Events / Calendar ─────────────────────────────────────────────────────────


@mcp.tool()
def list_events(
    case_id: int = 0,
    start_date: str = "",
    end_date: str = "",
    limit: ListLimit = 25,
) -> str:
    """List calendar events. start_date/end_date: YYYY-MM-DD."""
    return json.dumps(
        MyCaseClient().list_events(
            case_id=case_id or None,
            start_date=start_date or None,
            end_date=end_date or None,
            page_size=limit,
        ),
        indent=2,
    )


@mcp.tool()
def create_event(
    name: str,
    start: str,
    end: str,
    staff_id: int,
    case_id: int = 0,
    location_id: int = 0,
    description: str = "",
) -> str:
    """Create a calendar event. start/end: ISO 8601. staff_id is required. location_id: ID of a Location record."""
    return json.dumps(
        MyCaseClient().create_event(
            name=name,
            start=start,
            end=end,
            staff_id=staff_id,
            case_id=case_id or None,
            location_id=location_id or None,
            description=description or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_event(
    event_id: PathId, name: str = "", start: str = "", end: str = "", location: str = ""
) -> str:
    """Update a calendar event."""
    fields = {}
    if name:
        fields["name"] = name
    if start:
        fields["start"] = start
    if end:
        fields["end"] = end
    if location:
        fields["location"] = location
    return json.dumps(MyCaseClient().update_event(event_id, **fields), indent=2)


@mcp.tool()
def delete_event(event_id: PathId) -> str:
    """Delete a calendar event by ID."""
    return json.dumps(MyCaseClient().delete_event(event_id), indent=2)


@mcp.tool()
def add_staff_to_event(event_id: PathId, staff_id: int) -> str:
    """Add a staff member to a calendar event."""
    return json.dumps(MyCaseClient().add_staff_to_event(event_id, staff_id), indent=2)


# ── Time Entries ──────────────────────────────────────────────────────────────


@mcp.tool()
def list_time_entries(updated_after: str = "", limit: ListLimit = 25) -> str:
    """List time entries. updated_after: ISO 8601 datetime to filter by last update."""
    return json.dumps(
        MyCaseClient().list_time_entries(
            updated_after=updated_after or None, page_size=limit
        ),
        indent=2,
    )


@mcp.tool()
def get_time_entry(entry_id: PathId) -> str:
    """Get a specific time entry by ID."""
    return json.dumps(MyCaseClient().get_time_entry(entry_id), indent=2)


@mcp.tool()
def create_time_entry(
    case_id: int,
    staff_id: int,
    activity_name: str,
    entry_date: str,
    rate: float,
    hours: float,
    billable: bool = True,
    description: str = "",
) -> str:
    """Create a time entry. entry_date: YYYY-MM-DD. rate: dollars/hr. hours: decimal hours worked."""
    return json.dumps(
        MyCaseClient().create_time_entry(
            case_id=case_id,
            staff_id=staff_id,
            activity_name=activity_name,
            entry_date=entry_date,
            rate=rate,
            hours=hours,
            billable=billable,
            description=description or None,
        ),
        indent=2,
    )


@mcp.tool()
def delete_time_entry(entry_id: PathId) -> str:
    """Delete a time entry by ID."""
    return json.dumps(MyCaseClient().delete_time_entry(entry_id), indent=2)


# ── Invoices ──────────────────────────────────────────────────────────────────


@mcp.tool()
def list_invoices(case_id: int = 0, status: str = "", limit: ListLimit = 25) -> str:
    """List invoices. status: draft | sent | paid | overdue."""
    return json.dumps(
        MyCaseClient().list_invoices(
            case_id=case_id or None, status=status or None, page_size=limit
        ),
        indent=2,
    )


@mcp.tool()
def record_invoice_payment(
    invoice_id: PathId, amount: float, date: str, notes: str = ""
) -> str:
    """Record a payment against an invoice. date: YYYY-MM-DD (required)."""
    return json.dumps(
        MyCaseClient().record_invoice_payment(
            invoice_id=invoice_id, amount=amount, date=date, notes=notes or None
        ),
        indent=2,
    )


@mcp.tool()
def list_invoice_payments(
    limit: ListLimit = 25, status: str = "", payable_id: str = ""
) -> str:
    """List invoice payments. status: pending|success|failure|error|timeout. payable_id: filter by invoice ID."""
    return json.dumps(
        MyCaseClient().list_invoice_payments(
            page_size=limit, status=status or None, payable_id=payable_id or None
        ),
        indent=2,
    )


# ── Notes ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def get_note(note_id: PathId) -> str:
    """Get a note by ID."""
    return json.dumps(MyCaseClient().get_note(note_id), indent=2)


@mcp.tool()
def update_note(
    note_id: PathId, note: str = "", subject: str = "", date: str = ""
) -> str:
    """Update a note's body text, subject, or date. date: ISO 8601."""
    return json.dumps(
        MyCaseClient().update_note(
            note_id, note=note or None, subject=subject or None, date=date or None
        ),
        indent=2,
    )


@mcp.tool()
def delete_note(note_id: PathId) -> str:
    """Delete a note by ID."""
    return json.dumps(MyCaseClient().delete_note(note_id), indent=2)


@mcp.tool()
def list_case_notes(case_id: PathId, limit: ListLimit = 25) -> str:
    """List all notes for a case."""
    return json.dumps(
        MyCaseClient().list_case_notes(case_id, page_size=limit), indent=2
    )


@mcp.tool()
def create_case_note(case_id: PathId, note: str, subject: str, date: str) -> str:
    """Create a note on a case. All three fields (note body, subject, date ISO 8601) are required."""
    return json.dumps(
        MyCaseClient().create_case_note(case_id, note=note, subject=subject, date=date),
        indent=2,
    )


@mcp.tool()
def create_client_note(client_id: PathId, note: str, subject: str, date: str) -> str:
    """Create a note on a client. All three fields (note body, subject, date ISO 8601) are required."""
    return json.dumps(
        MyCaseClient().create_client_note(
            client_id, note=note, subject=subject, date=date
        ),
        indent=2,
    )


@mcp.tool()
def create_company_note(company_id: PathId, note: str, subject: str, date: str) -> str:
    """Create a note on a company. All three fields (note body, subject, date ISO 8601) are required."""
    return json.dumps(
        MyCaseClient().create_company_note(
            company_id, note=note, subject=subject, date=date
        ),
        indent=2,
    )


# ── Documents ─────────────────────────────────────────────────────────────────


@mcp.tool()
def list_documents(case_id: int = 0, limit: ListLimit = 25) -> str:
    """List documents, optionally filtered by case."""
    return json.dumps(
        MyCaseClient().list_documents(case_id=case_id or None, page_size=limit),
        indent=2,
    )


@mcp.tool()
def get_document(doc_id: PathId) -> str:
    """Get document metadata by ID."""
    return json.dumps(MyCaseClient().get_document(doc_id), indent=2)


@mcp.tool()
def update_document(doc_id: PathId, name: str = "", description: str = "") -> str:
    """Update a document's filename or description."""
    return json.dumps(
        MyCaseClient().update_document(
            doc_id, name=name or None, description=description or None
        ),
        indent=2,
    )


@mcp.tool()
def delete_document(doc_id: PathId) -> str:
    """Delete a document by ID."""
    return json.dumps(MyCaseClient().delete_document(doc_id), indent=2)


@mcp.tool()
def list_case_documents(case_id: PathId, limit: ListLimit = 25) -> str:
    """List all documents for a case."""
    return json.dumps(
        MyCaseClient().list_case_documents(case_id, page_size=limit), indent=2
    )


@mcp.tool()
def list_document_versions(doc_id: PathId, limit: ListLimit = 25) -> str:
    """List all versions of a document."""
    return json.dumps(
        MyCaseClient().list_document_versions(doc_id, page_size=limit), indent=2
    )


@mcp.tool()
def get_case_folder(case_id: PathId) -> str:
    """Get the root document folder for a case."""
    return json.dumps(MyCaseClient().get_case_folder(case_id), indent=2)


@mcp.tool()
def upload_document(
    filename: str,
    path: str,
    description: str = "",
    assigned_date: str = "",
    staff_id: int = 0,
) -> str:
    """Upload a new document. path must be a relative MyCase folder/name including the document name; URLs are not accepted."""
    return json.dumps(
        MyCaseClient().upload_document(
            filename=filename,
            path=path,
            description=description or None,
            assigned_date=assigned_date or None,
            staff_id=staff_id or None,
        ),
        indent=2,
    )


@mcp.tool()
def upload_case_document(
    case_id: PathId,
    filename: str,
    path: str,
    description: str = "",
    assigned_date: str = "",
) -> str:
    """Upload a document directly to a case."""
    return json.dumps(
        MyCaseClient().upload_case_document(
            case_id=case_id,
            filename=filename,
            path=path,
            description=description or None,
            assigned_date=assigned_date or None,
        ),
        indent=2,
    )


@mcp.tool()
def list_all_document_versions(limit: ListLimit = 25) -> str:
    """List all document versions across the firm."""
    return json.dumps(
        MyCaseClient().list_all_document_versions(page_size=limit), indent=2
    )


@mcp.tool()
def upload_document_version(doc_id: PathId) -> str:
    """Initiate a new version upload for an existing document. Returns upload instructions."""
    return json.dumps(MyCaseClient().upload_document_version(doc_id), indent=2)


@mcp.tool()
def get_document_data(doc_id: PathId) -> str:
    """Get the download URL or data for a document's latest version."""
    return json.dumps(MyCaseClient().get_document_data(doc_id), indent=2)


@mcp.tool()
def get_document_version_data(doc_id: PathId, version_number: PathId) -> str:
    """Get the download URL or data for a specific document version."""
    return json.dumps(
        MyCaseClient().get_document_version_data(doc_id, version_number), indent=2
    )


@mcp.tool()
def delete_document_version(doc_id: PathId, version_number: PathId) -> str:
    """Delete a specific version of a document."""
    return json.dumps(
        MyCaseClient().delete_document_version(doc_id, version_number), indent=2
    )


# ── Leads ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def list_leads(status: str = "", limit: ListLimit = 25) -> str:
    """List leads. status: new | contacted | qualified | converted | closed."""
    return json.dumps(
        MyCaseClient().list_leads(status=status or None, page_size=limit), indent=2
    )


@mcp.tool()
def get_lead(lead_id: PathId) -> str:
    """Get a lead by ID."""
    return json.dumps(MyCaseClient().get_lead(lead_id), indent=2)


@mcp.tool()
def create_lead(
    first_name: str,
    last_name: str,
    email: str = "",
    cell_phone_number: str = "",
    referral_source_id: int = 0,
) -> str:
    """Create a new lead."""
    return json.dumps(
        MyCaseClient().create_lead(
            first_name=first_name,
            last_name=last_name,
            email=email or None,
            cell_phone_number=cell_phone_number or None,
            referral_source_id=referral_source_id or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_lead(
    lead_id: PathId,
    status: str = "",
    first_name: str = "",
    last_name: str = "",
    email: str = "",
) -> str:
    """Update a lead. status: new | contacted | qualified | converted | closed."""
    fields = {}
    if status:
        fields["status"] = status
    if first_name:
        fields["first_name"] = first_name
    if last_name:
        fields["last_name"] = last_name
    if email:
        fields["email"] = email
    return json.dumps(MyCaseClient().update_lead(lead_id, **fields), indent=2)


# ── Messaging ─────────────────────────────────────────────────────────────────


@mcp.tool()
def create_message_thread(
    subject: str,
    first_message_body: str,
    sender_id: int = 0,
    client_ids: str = "",
    staff_ids: str = "",
) -> str:
    """Create a message thread. client_ids/staff_ids: comma-separated IDs."""
    cids = (
        [int(x.strip()) for x in client_ids.split(",") if x.strip()]
        if client_ids
        else None
    )
    sids = (
        [int(x.strip()) for x in staff_ids.split(",") if x.strip()]
        if staff_ids
        else None
    )
    return json.dumps(
        MyCaseClient().create_message_thread(
            subject=subject,
            first_message_body=first_message_body,
            sender_id=sender_id or None,
            client_ids=cids,
            staff_ids=sids,
        ),
        indent=2,
    )


@mcp.tool()
def create_case_message_thread(
    case_id: PathId,
    subject: str,
    first_message_body: str,
    sender_id: int = 0,
    client_ids: str = "",
    staff_ids: str = "",
) -> str:
    """Create a message thread on a case. client_ids/staff_ids: comma-separated IDs."""
    cids = (
        [int(x.strip()) for x in client_ids.split(",") if x.strip()]
        if client_ids
        else None
    )
    sids = (
        [int(x.strip()) for x in staff_ids.split(",") if x.strip()]
        if staff_ids
        else None
    )
    return json.dumps(
        MyCaseClient().create_case_message_thread(
            case_id=case_id,
            subject=subject,
            first_message_body=first_message_body,
            sender_id=sender_id or None,
            client_ids=cids,
            staff_ids=sids,
        ),
        indent=2,
    )


@mcp.tool()
def post_message(thread_id: PathId, body: str, sender_id: int = 0) -> str:
    """Post a message to an existing message thread."""
    return json.dumps(
        MyCaseClient().post_message(
            thread_id, body_text=body, sender_id=sender_id or None
        ),
        indent=2,
    )


# ── Reference Data ────────────────────────────────────────────────────────────


@mcp.tool()
def list_case_stages(limit: ListLimit = 50) -> str:
    """List all case stages configured in this firm."""
    return json.dumps(MyCaseClient().list_case_stages(page_size=limit), indent=2)


@mcp.tool()
def create_case_stage(name: str) -> str:
    """Create a new case stage."""
    return json.dumps(MyCaseClient().create_case_stage(name), indent=2)


@mcp.tool()
def update_case_stage(stage_id: PathId, name: str) -> str:
    """Rename a case stage."""
    return json.dumps(MyCaseClient().update_case_stage(stage_id, name), indent=2)


@mcp.tool()
def delete_case_stage(stage_id: PathId) -> str:
    """Delete a case stage by ID."""
    return json.dumps(MyCaseClient().delete_case_stage(stage_id), indent=2)


@mcp.tool()
def list_case_roles(limit: ListLimit = 50) -> str:
    """List all case roles (e.g. plaintiff, defendant, attorney)."""
    return json.dumps(MyCaseClient().list_case_roles(page_size=limit), indent=2)


@mcp.tool()
def list_referral_sources(limit: ListLimit = 50) -> str:
    """List all referral sources configured in this firm."""
    return json.dumps(MyCaseClient().list_referral_sources(page_size=limit), indent=2)


@mcp.tool()
def create_referral_source(name: str) -> str:
    """Create a new referral source."""
    return json.dumps(MyCaseClient().create_referral_source(name), indent=2)


@mcp.tool()
def list_locations(limit: ListLimit = 50) -> str:
    """List all locations (courthouses, offices, etc.) in this firm."""
    return json.dumps(MyCaseClient().list_locations(page_size=limit), indent=2)


@mcp.tool()
def create_location(
    name: str,
    address1: str = "",
    city: str = "",
    state: str = "",
    zip_code: str = "",
    country: str = "",
) -> str:
    """Create a new location."""
    return json.dumps(
        MyCaseClient().create_location(
            name=name,
            address1=address1 or None,
            city=city or None,
            state=state or None,
            zip_code=zip_code or None,
            country=country or None,
        ),
        indent=2,
    )


@mcp.tool()
def update_location(location_id: PathId, name: str = "") -> str:
    """Update a location's name."""
    fields = {}
    if name:
        fields["name"] = name
    return json.dumps(MyCaseClient().update_location(location_id, **fields), indent=2)


@mcp.tool()
def delete_location(location_id: PathId) -> str:
    """Delete a location by ID."""
    return json.dumps(MyCaseClient().delete_location(location_id), indent=2)


@mcp.tool()
def list_people_groups(limit: ListLimit = 50) -> str:
    """List all people groups (contact categories) in this firm."""
    return json.dumps(MyCaseClient().list_people_groups(page_size=limit), indent=2)


@mcp.tool()
def create_people_group(name: str) -> str:
    """Create a new people group."""
    return json.dumps(MyCaseClient().create_people_group(name), indent=2)


@mcp.tool()
def update_people_group(group_id: PathId, name: str) -> str:
    """Rename a people group."""
    return json.dumps(MyCaseClient().update_people_group(group_id, name), indent=2)


@mcp.tool()
def delete_people_group(group_id: PathId) -> str:
    """Delete a people group by ID."""
    return json.dumps(MyCaseClient().delete_people_group(group_id), indent=2)


@mcp.tool()
def list_practice_areas(limit: ListLimit = 50) -> str:
    """List all practice areas defined in this firm."""
    return json.dumps(MyCaseClient().list_practice_areas(page_size=limit), indent=2)


@mcp.tool()
def create_practice_area(name: str) -> str:
    """Create a new practice area."""
    return json.dumps(MyCaseClient().create_practice_area(name), indent=2)


@mcp.tool()
def update_practice_area(area_id: PathId, name: str) -> str:
    """Rename a practice area."""
    return json.dumps(MyCaseClient().update_practice_area(area_id, name), indent=2)


@mcp.tool()
def delete_practice_area(area_id: PathId) -> str:
    """Delete a practice area by ID."""
    return json.dumps(MyCaseClient().delete_practice_area(area_id), indent=2)


@mcp.tool()
def list_custom_fields(limit: ListLimit = 50) -> str:
    """List all custom fields configured in this firm."""
    return json.dumps(MyCaseClient().list_custom_fields(page_size=limit), indent=2)


@mcp.tool()
def create_custom_field(
    name: str, parent_type: str, field_type: str, list_options: str = ""
) -> str:
    """Create a custom field. parent_type: Case|Client|Lead. field_type: text|date|list|checkbox|number. list_options: comma-separated option values for list type fields (e.g. 'Option A,Option B,Option C')."""
    opts = (
        [v.strip() for v in list_options.split(",") if v.strip()]
        if list_options
        else None
    )
    return json.dumps(
        MyCaseClient().create_custom_field(name, parent_type, field_type, opts),
        indent=2,
    )


@mcp.tool()
def get_custom_field(field_id: PathId) -> str:
    """Get a custom field by ID."""
    return json.dumps(MyCaseClient().get_custom_field(field_id), indent=2)


@mcp.tool()
def delete_custom_field(field_id: PathId) -> str:
    """Delete a custom field by ID."""
    return json.dumps(MyCaseClient().delete_custom_field(field_id), indent=2)


@mcp.tool()
def list_custom_field_options(field_id: PathId, limit: ListLimit = 25) -> str:
    """List all options for a list-type custom field."""
    return json.dumps(
        MyCaseClient().list_custom_field_options(field_id, page_size=limit), indent=2
    )


@mcp.tool()
def create_custom_field_option(field_id: PathId, option_value: str) -> str:
    """Add an option to a list-type custom field."""
    return json.dumps(
        MyCaseClient().create_custom_field_option(field_id, option_value), indent=2
    )


@mcp.tool()
def update_custom_field_option(field_id: PathId, key: str, option_value: str) -> str:
    """Update an existing option on a list-type custom field."""
    return json.dumps(
        MyCaseClient().update_custom_field_option(field_id, key, option_value), indent=2
    )


@mcp.tool()
def delete_custom_field_option(field_id: PathId, key: str) -> str:
    """Delete an option from a list-type custom field."""
    return json.dumps(
        MyCaseClient().delete_custom_field_option(field_id, key), indent=2
    )


# ── Expenses ──────────────────────────────────────────────────────────────────


@mcp.tool()
def list_expenses(updated_after: str = "", limit: ListLimit = 25) -> str:
    """List expense entries. updated_after: ISO 8601 datetime to filter by last update."""
    return json.dumps(
        MyCaseClient().list_expenses(
            updated_after=updated_after or None, page_size=limit
        ),
        indent=2,
    )


@mcp.tool()
def get_expense(expense_id: PathId) -> str:
    """Get a specific expense entry by ID."""
    return json.dumps(MyCaseClient().get_expense(expense_id), indent=2)


@mcp.tool()
def create_expense(
    activity_name: str,
    cost: float,
    units: float = 1,
    case_id: int = 0,
    staff_id: int = 0,
    description: str = "",
    billable: bool = True,
    entry_date: str = "",
) -> str:
    """Create an expense entry. cost is per-unit cost. entry_date: YYYY-MM-DD."""
    return json.dumps(
        MyCaseClient().create_expense(
            activity_name=activity_name,
            cost=cost,
            units=units,
            case_id=case_id or None,
            staff_id=staff_id or None,
            description=description or None,
            billable=billable,
            entry_date=entry_date or None,
        ),
        indent=2,
    )


@mcp.tool()
def delete_expense(expense_id: PathId) -> str:
    """Delete an expense entry by ID."""
    return json.dumps(MyCaseClient().delete_expense(expense_id), indent=2)


# ── Calls ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def list_calls(limit: ListLimit = 25, updated_after: str = "") -> str:
    """List calls in the firm's call log. updated_after: ISO 8601."""
    return json.dumps(
        MyCaseClient().list_calls(page_size=limit, updated_after=updated_after or None),
        indent=2,
    )


@mcp.tool()
def create_call(
    called_at: str,
    caller_name: str = "",
    caller_phone_number: str = "",
    call_for_staff_id: int = 0,
    message: str = "",
    client_id: int = 0,
    lead_id: int = 0,
    call_type: str = "",
    resolved: bool = False,
) -> str:
    """Log a call. called_at: ISO 8601. call_type: inbound | outbound. call_for_staff_id: staff member the call is for."""
    return json.dumps(
        MyCaseClient().create_call(
            called_at=called_at,
            caller_name=caller_name or None,
            caller_phone_number=caller_phone_number or None,
            call_for_staff_id=call_for_staff_id or None,
            message=message or None,
            client_id=client_id or None,
            lead_id=lead_id or None,
            call_type=call_type or None,
            resolved=resolved,
        ),
        indent=2,
    )


@mcp.tool()
def update_call(
    call_id: PathId,
    caller_name: str = "",
    caller_phone_number: str = "",
    call_for: str = "",
    message: str = "",
    call_type: str = "",
    resolved: str = "",
) -> str:
    """Update a call log entry. resolved: 'true' or 'false' to set resolved status."""
    resolved_val = None
    if resolved.lower() in ("true", "false"):
        resolved_val = resolved.lower() == "true"
    return json.dumps(
        MyCaseClient().update_call(
            call_id,
            caller_name=caller_name or None,
            caller_phone_number=caller_phone_number or None,
            call_for=call_for or None,
            message=message or None,
            call_type=call_type or None,
            resolved=resolved_val,
        ),
        indent=2,
    )


@mcp.tool()
def delete_call(call_id: PathId) -> str:
    """Delete a call log entry by ID."""
    return json.dumps(MyCaseClient().delete_call(call_id), indent=2)


# ── Folders ───────────────────────────────────────────────────────────────────


@mcp.tool()
def list_folder_documents(folder_id: PathId, limit: ListLimit = 25) -> str:
    """List documents inside a specific folder."""
    return json.dumps(
        MyCaseClient().list_folder_documents(folder_id, page_size=limit), indent=2
    )


@mcp.tool()
def list_folder_subfolders(folder_id: PathId, limit: ListLimit = 25) -> str:
    """List subfolders inside a specific folder."""
    return json.dumps(
        MyCaseClient().list_folder_subfolders(folder_id, page_size=limit), indent=2
    )


@mcp.tool()
def create_case_subfolder(case_id: PathId, path: str) -> str:
    """Create a subfolder within a case. path: relative path, e.g. 'Contracts/2026'."""
    return json.dumps(MyCaseClient().create_case_subfolder(case_id, path), indent=2)


# ── Webhooks ──────────────────────────────────────────────────────────────────


@mcp.tool()
def list_webhook_subscriptions(limit: ListLimit = 25) -> str:
    """List all active webhook subscriptions for this firm."""
    return json.dumps(
        MyCaseClient().list_webhook_subscriptions(page_size=limit), indent=2
    )


@mcp.tool()
def create_webhook_subscription(model: str, url: str, actions: str) -> str:
    """Create a webhook. model: resource type (case|client|company|event|lead|message). actions: comma-separated list of created|updated|deleted (e.g. 'created,updated')."""
    action_list = [a.strip() for a in actions.split(",") if a.strip()]
    return json.dumps(
        MyCaseClient().create_webhook_subscription(model, url, action_list), indent=2
    )


@mcp.tool()
def delete_webhook_subscription(subscription_id: PathId) -> str:
    """Delete a webhook subscription by ID."""
    return json.dumps(
        MyCaseClient().delete_webhook_subscription(subscription_id), indent=2
    )


# ── Resources ─────────────────────────────────────────────────────────────────


@mcp.resource("mycase://practice_areas", mime_type="application/json")
def practice_areas_resource() -> str:
    """All practice areas configured in this MyCase firm — read-only reference data."""
    return json.dumps(MyCaseClient().list_practice_areas(), indent=2)


@mcp.resource("mycase://case_stages", mime_type="application/json")
def case_stages_resource() -> str:
    """All case stages configured in this MyCase firm — read-only reference data."""
    return json.dumps(MyCaseClient().list_case_stages(), indent=2)


@mcp.resource("mycase://security-notes", mime_type="text/markdown")
def security_notes_resource() -> str:
    """Security posture for mycase-mcp.

    ## Credentials
    - **MYCASE_CLIENT_ID** and **MYCASE_CLIENT_SECRET**: MyCase OAuth client credentials.
      They come from the server's own configuration, never from the client or a request.
    - Read order: process environment, then the OS keyring (macOS Keychain, Windows
      Credential Manager, Linux Secret Service), then `~/.mycase-mcp/.env`.
    - `mycase-mcp-setup` stores them in the OS keyring. The `.env` file (mode 0600) is
      used only when no keyring is available or `MYCASE_MCP_USE_KEYRING=0`.
    - OAuth tokens are stored separately at `~/.mycase-mcp/tokens.json` (mode 600) and
      refreshed automatically.

    ## Transport
    - stdio is the default.
    - Opt-in stateless Streamable HTTP (`MYCASE_MCP_TRANSPORT=streamable-http`, endpoint
      `/mcp`) has no authentication and no TLS. Anyone who can reach the port can run
      every tool, including write and delete tools, with this server's MyCase credentials.
    - Keep the default loopback bind (`127.0.0.1`), or put the server behind an
      authenticating TLS proxy on a private network.
    - `MYCASE_MCP_ALLOWED_HOSTS` and `MYCASE_MCP_ALLOWED_ORIGINS` protect against browser
      DNS rebinding, not against direct callers. A non-loopback `MYCASE_MCP_HOST` requires
      `MYCASE_MCP_ALLOWED_HOSTS`.

    ## Webhook destinations
    - Tools that submit a URL accept only hosts listed in `MYCASE_ALLOWED_DESTINATION_HOSTS`.
      With it unset, webhook registration is refused.

    ## Tool classification
    - **Read-only (safe):** who_am_i, get_firm, list_staff, get_staff_member, list_cases,
      get_case, list_cases_for_client, list_clients, get_client, list_client_notes,
      list_client_message_threads, list_companies, get_company, list_tasks, list_events,
      list_time_entries, get_time_entry, list_invoices, list_invoice_payments, get_note,
      list_case_notes, list_documents, get_document, list_case_documents,
      list_document_versions, get_case_folder, list_all_document_versions,
      get_document_data, get_document_version_data, list_leads, get_lead,
      list_case_stages, list_case_roles, list_referral_sources, list_locations,
      list_people_groups, list_practice_areas, list_custom_fields, get_custom_field,
      list_custom_field_options, list_expenses, get_expense, list_calls,
      list_folder_documents, list_folder_subfolders, list_webhook_subscriptions.
    - **Write / side-effect:** create_case, update_case, delete_case, add_client_to_case,
      add_company_to_case, add_staff_to_case, create_client, update_client, delete_client,
      create_company, update_company, delete_company, add_client_to_company, create_task,
      update_task, delete_task, assign_task_to_staff, create_event, update_event,
      delete_event, add_staff_to_event, create_time_entry, delete_time_entry,
      record_invoice_payment, update_note, delete_note, create_case_note,
      create_client_note, create_company_note, upload_document, upload_case_document,
      update_document, delete_document, upload_document_version, delete_document_version,
      create_lead, update_lead, create_message_thread, create_case_message_thread,
      post_message, create_case_stage, update_case_stage, delete_case_stage,
      create_referral_source, create_location, update_location, delete_location,
      create_people_group, update_people_group, delete_people_group, create_practice_area,
      update_practice_area, delete_practice_area, create_custom_field, delete_custom_field,
      create_custom_field_option, update_custom_field_option, delete_custom_field_option,
      create_expense, delete_expense, create_call, update_call, delete_call,
      create_case_subfolder, create_webhook_subscription, delete_webhook_subscription.

    ## Data sensitivity
    Cases, notes, documents, and messages contain attorney-client privileged material.
    Apply legal-privilege standards to all data access and handling.
    """
    return security_notes_resource.__doc__ or ""


# ── Prompts ───────────────────────────────────────────────────────────────────


_OPEN_CASES = """Call `list_cases(status='open', limit=200)` for one page (default 25, maximum 200).
   This tool has no next-page control. If the count is at least the requested limit
   or the response indicates more records, label the report "partial coverage".
   Give the count as a lower bound (for example, "at least 200 open cases").
   For a complete review, request the remaining pages or a MyCase export from the user.
   Reconcile cases by ID across pages before reporting a complete total."""


@mcp.prompt()
def case_status_briefing() -> str:
    """Morning briefing: open cases, overdue tasks, and pending invoices."""
    return f"""You are a legal assistant. Generate a morning status briefing:

1. {_OPEN_CASES}
2. Check `list_tasks()` for unfinished tasks due before today.
   Flag each with the case name and assigned staff.
3. Use `list_events(start_date=today, end_date=today)` for today's calendar (YYYY-MM-DD).
4. Review `list_invoices(status='overdue')` for overdue invoices and amounts.
5. Summarize the cases, tasks, events and amounts reviewed. Flag any capped totals as partial.
6. Rank the top 3 most urgent items across tasks, events, and invoices.

Be specific — include case names, due dates, and dollar amounts."""


@mcp.prompt()
def intake_new_client(case_description: str) -> str:
    """Intake workflow for a new client: create client record, case, and first task."""
    return f"""Intake a new legal client for the following matter: {case_description}

Walk through this intake sequence using the client's details and returned IDs:
1. Call `list_practice_areas()` to identify the matching practice area.
2. Call `list_case_stages()` to find the opening stage (e.g. 'Intake' or 'New').
3. Call `list_referral_sources()` and ask for the referral source if needed.
4. Use `create_client(first_name=first, last_name=last, email=email, cell_phone_number=phone)`.
5. Use `create_case(name=title, practice_area=area, case_stage=stage)`.
6. Link them with `add_client_to_case(case_id=case, client_id=client)`.
7. Schedule the first task within three business days for the intake staff member:
   `create_task(name='Initial consultation scheduled', priority='High', due_date=date, staff_id=staff, case_id=case)`.
8. Record the matter description with `create_case_note(case_id=case, note=description, subject=title, date=today)`.
9. Confirm the client, case, task and note IDs."""


@mcp.prompt()
def billing_cycle_review() -> str:
    """Review unbilled time and outstanding invoices for billing cycle close."""
    return f"""Run a billing cycle review for open matters:

1. {_OPEN_CASES}
2. Call `list_time_entries()` and select billable entries without invoices locally.
   Group by case and total the hours and estimated value per case.
3. Call `list_invoices(status='draft')` for drafts awaiting approval.
4. Call `list_invoices(status='sent')` to identify unpaid invoices over 30 days.
5. Call `list_invoice_payments()` to check recent payment activity.
6. Report the records reviewed and flag any capped totals as partial.
   - Unbilled time: Case | Hours | Est. Amount
   - Draft invoices pending approval: Invoice | Case | Amount
   - Outstanding invoices 30+ days: Invoice | Client | Days Outstanding | Amount
7. Flag any matter with > 10 unbilled hours as a billing priority."""


# ── Entry points ──────────────────────────────────────────────────────────────


# ── HTTP serving ──────────────────────────────────────────────────────────────


STREAMABLE_HTTP_TRANSPORT = "streamable-http"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _requested_transport() -> str:
    return os.environ.get("MYCASE_MCP_TRANSPORT", "stdio").strip().lower() or "stdio"


def _host() -> str:
    return os.environ.get("MYCASE_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"


def _port() -> int:
    raw = os.environ.get("PORT", "8080").strip()
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"PORT must be an integer, got {raw!r}.") from exc


def _transport_security() -> TransportSecuritySettings | None:
    host = _host()
    if host in _LOOPBACK_HOSTS:
        # The SDK enables Host/Origin validation itself on loopback hosts.
        return None
    raw_hosts = os.environ.get("MYCASE_MCP_ALLOWED_HOSTS", "")
    allowed_hosts = [item.strip() for item in raw_hosts.split(",") if item.strip()]
    if not allowed_hosts:
        raise SystemExit(
            f"MYCASE_MCP_TRANSPORT=streamable-http on host {host!r} requires "
            "MYCASE_MCP_ALLOWED_HOSTS with the comma-separated Host header "
            "values this server may be reached on."
        )
    raw_origins = os.environ.get("MYCASE_MCP_ALLOWED_ORIGINS", "").strip()
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[
            item.strip() for item in raw_origins.split(",") if item.strip()
        ],
    )


def create_serve_app() -> Starlette:
    """Build the stateless Streamable HTTP app; uvicorn owns the process."""
    return mcp.streamable_http_app(
        streamable_http_path="/mcp",
        host=_host(),
        stateless_http=True,
        transport_security=_transport_security(),
    )


async def _serve_streamable_http() -> None:
    import uvicorn

    config = uvicorn.Config(
        create_serve_app(),
        host=_host(),
        port=_port(),
        access_log=False,
    )
    await uvicorn.Server(config).serve()


def main():
    transport = _requested_transport()
    if transport == "stdio":
        mcp.run()
        return
    if transport == STREAMABLE_HTTP_TRANSPORT:
        asyncio.run(_serve_streamable_http())
        return
    raise SystemExit(
        f"Unsupported MYCASE_MCP_TRANSPORT {transport!r}; "
        f"expected 'stdio' or '{STREAMABLE_HTTP_TRANSPORT}'."
    )

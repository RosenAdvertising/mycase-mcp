"""Shared input types for MyCase tool schemas."""

from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

DEFAULT_LIMIT = 25
REFERENCE_LIMIT = 50
MAX_LIMIT = 200


def _reject_boolean_id(value):
    if isinstance(value, bool):
        raise ValueError("Use an integer identifier.")
    return value


Identifier = Annotated[int, BeforeValidator(_reject_boolean_id)]
CaseId = Annotated[Identifier, Field(description="Case ID from list_cases.")]
ClientId = Annotated[Identifier, Field(description="Client ID from list_clients.")]
CompanyId = Annotated[Identifier, Field(description="Company ID from list_companies.")]
StaffId = Annotated[Identifier, Field(description="Staff ID from list_staff.")]
TaskId = Annotated[Identifier, Field(description="Task ID from list_tasks.")]
EventId = Annotated[Identifier, Field(description="Event ID from list_events.")]
EntryId = Annotated[Identifier, Field(description="Entry ID from list_time_entries.")]
InvoiceId = Annotated[Identifier, Field(description="Invoice ID from list_invoices.")]
NoteId = Annotated[
    Identifier, Field(description="Note ID from list_case_notes or list_client_notes.")
]
DocId = Annotated[Identifier, Field(description="Document ID from list_documents.")]
FolderId = Annotated[
    Identifier,
    Field(description="Folder ID from get_case_folder or list_folder_subfolders."),
]
VersionNumber = Annotated[
    Identifier, Field(description="Version number from list_document_versions.")
]
LeadId = Annotated[Identifier, Field(description="Lead ID from list_leads.")]
ThreadId = Annotated[
    Identifier, Field(description="Thread ID from list_client_message_threads.")
]
StageId = Annotated[Identifier, Field(description="Stage ID from list_case_stages.")]
LocationId = Annotated[
    Identifier, Field(description="Location ID from list_locations.")
]
GroupId = Annotated[Identifier, Field(description="Group ID from list_people_groups.")]
AreaId = Annotated[Identifier, Field(description="Area ID from list_practice_areas.")]
FieldId = Annotated[Identifier, Field(description="Field ID from list_custom_fields.")]
OptionKey = Annotated[
    str, Field(description="Plain option key from list_custom_field_options.")
]
ExpenseId = Annotated[Identifier, Field(description="Expense ID from list_expenses.")]
CallId = Annotated[Identifier, Field(description="Call log ID from list_calls.")]
SubscriptionId = Annotated[
    Identifier, Field(description="Subscription ID from list_webhook_subscriptions.")
]


def _limit_field(default: int):
    return Field(
        ge=1,
        le=MAX_LIMIT,
        description=f"Records to request in a single batch. Default {default}, maximum {MAX_LIMIT}. No next page.",
    )


ListLimit = Annotated[int, _limit_field(DEFAULT_LIMIT)]
ReferenceLimit = Annotated[int, _limit_field(REFERENCE_LIMIT)]
UpdatedAfter = Annotated[
    str,
    Field(
        description="Filter by last update after this ISO 8601 timestamp including offset."
    ),
]
CaseStatus = Annotated[
    Literal["", "open", "closed"],
    Field(description="Case status. Omit to leave unspecified."),
]
LeadStatus = Annotated[
    Literal["", "new", "contacted", "qualified", "converted", "closed"],
    Field(description="Lead status. Omit to leave unspecified."),
]
CaseStage = Annotated[
    str, Field(description="Existing stage name from list_case_stages.")
]
Description = Annotated[str, Field(description="Description of the record.")]
FirstName = Annotated[str, Field(description="Given name.")]
LastName = Annotated[str, Field(description="Family name.")]
Email = Annotated[str, Field(description="Contact email address.")]
CellPhoneNumber = Annotated[
    str, Field(description="Mobile phone number including area code.")
]
MainPhoneNumber = Annotated[
    str, Field(description="Company phone number including area code.")
]
Website = Annotated[str, Field(description="Company website for the contact record.")]
Role = Annotated[str, Field(description="Role on this case from list_case_roles.")]
DueDate = Annotated[str, Field(description="Task due date in YYYY-MM-DD format.")]
Start = Annotated[
    str, Field(description="Event start as an ISO 8601 timestamp with offset.")
]
End = Annotated[
    str, Field(description="Event end as an ISO 8601 timestamp with offset.")
]
ActivityName = Annotated[str, Field(description="Name of the billing activity.")]
EntryDate = Annotated[str, Field(description="Date of the entry in YYYY-MM-DD format.")]
Billable = Annotated[
    bool, Field(description="Whether the firm can bill the client for this entry.")
]
Note = Annotated[str, Field(description="Body of the note.")]
Subject = Annotated[str, Field(description="Subject line.")]
Date = Annotated[str, Field(description="Record date in YYYY-MM-DD format.")]
Filename = Annotated[str, Field(description="Document filename including extension.")]
DocumentPath = Annotated[
    str,
    Field(
        description="Relative MyCase folder/name including the filename, for example Intake/form.pdf."
    ),
]
AssignedDate = Annotated[
    str, Field(description="Document assignment date in YYYY-MM-DD format.")
]
FirstMessageBody = Annotated[
    str, Field(description="Text sent to the recipients when the thread opens.")
]
SenderId = Annotated[Identifier, Field(description="Sender ID from list_staff.")]
ClientIds = Annotated[
    str,
    Field(
        description="Comma-separated recipient IDs from list_clients.",
        pattern=r"^(?:\s*\d+\s*(?:,\s*\d+\s*)*)?$",
    ),
]
StaffIds = Annotated[
    str,
    Field(
        description="Comma-separated recipient IDs from list_staff.",
        pattern=r"^(?:\s*\d+\s*(?:,\s*\d+\s*)*)?$",
    ),
]
OptionValue = Annotated[
    str, Field(description="Display text for the custom field option.")
]
CallerName = Annotated[str, Field(description="Name of the caller.")]
CallerPhoneNumber = Annotated[
    str, Field(description="Caller phone number including area code.")
]
Message = Annotated[str, Field(description="Message to record in the call log.")]
CallType = Annotated[
    Literal["", "inbound", "outbound"],
    Field(description="Direction of the logged call."),
]

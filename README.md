<p align="center"><a href="https://rosenadvertising.com/datalink/?utm_source=github&utm_medium=readme-banner&utm_campaign=mycase-mcp"><img src="https://image.rosenadvertising.com/datalink/readme-banner-v2.png" alt="DataLink by Rosen Advertising — Ask about hosting" width="100%"></a></p>

# MyCase MCP server

**Which open cases can I review this morning?**

```python
list_cases(status="open", limit=25)
```

A synthetic MyCase response shows one returned case. The source gave no indication whether more records exist.

```json
{
  "data": [{ "id": 101, "name": "Example matter", "status": "open" }],
  "meta": { "returned": 1, "requested_limit": 25, "has_more": null }
}
```

## What it does

This [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server connects law firm staff to [MyCase](https://www.mycase.com/) through an MCP client.

- Prepare a morning briefing from cases, tasks, calendar events and invoices.
- Check for duplicate clients, open a case and assign the first task.
- Review billable hours and invoice payments for a billing cycle.
- Work with case documents, write notes and send messages to selected recipients.

## Scope and limits

<!-- BEGIN scope -->

**112 live tools** (46 read · 48 write · 18 delete · 0 unavailable) · 3 prompts · 6 fixed resources · 1 schema template

<!-- END scope -->

The connected MyCase account and app permissions determine what you can see and change. You can record payments and log calls. Issuing invoices and placing calls are outside this server's scope. Ask your MyCase administrator about API access for your plan.

Each list returns a single batch. The `limit` default is 25 for cases and most lists, or 50 for staff and firm reference lists. The maximum is 200. There is no next-page argument. A bare array from MyCase appears under `data`. Existing envelopes retain their collection keys. Inspect `meta.returned`, `meta.requested_limit` and `meta.has_more` for coverage. A null value means unknown.

**At 200 distinct open cases, report “at least 200 open cases” and mark coverage partial.** Compare the returned IDs with an export for the same firm and cutoff. Deduplicate and check remaining cases by ID. Reconcile any capped task, event, time, invoice and payment lists before giving totals. A short batch alone cannot prove completeness.

The server targets MCP 2026-07-28 with the Python SDK `mcp>=2.3,<3`. It also supports legacy negotiation. MyCase can rate-limit requests. The client retries up to three times within a cumulative 60-second wait. The [PyPI](https://pypi.org/project/mycase-mcp/) 0.2.0 release predates HTTP mode. Use the locked source installation below for these features.

## Install

You need Python 3.11 or later, [uv](https://docs.astral.sh/uv/), Git and a MyCase developer app. Register `http://127.0.0.1:8766/callback` as a redirect URI in the app settings. Run these commands in a terminal.

```bash
git clone https://github.com/RosenAdvertising/mycase-mcp.git
cd mycase-mcp
uv sync --locked
uv run --locked mycase-mcp-setup
```

Enter the OAuth client ID and secret from the app. Authorize the intended account in your browser. Keep the terminal open until setup receives the callback and saves the tokens. The server can then use stored credentials without copying secrets into client configuration.

Use the following settings in the server process environment. [`.env.example`](.env.example) lists the names and defaults.

| Variable                           | Required              | Purpose and source                                                                                                                  |
| ---------------------------------- | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `MYCASE_CLIENT_ID`                 | Stored or supplied    | OAuth client ID from your MyCase app.                                                                                               |
| `MYCASE_CLIENT_SECRET`             | Stored or supplied    | OAuth secret from your MyCase app.                                                                                                  |
| `MYCASE_MCP_USE_KEYRING`           | No                    | Defaults to 1. Set to 0 to use file storage.                                                                                        |
| `MYCASE_ALLOWED_DESTINATION_HOSTS` | For webhooks          | Comma-separated HTTPS destination hosts approved by your administrator.                                                             |
| `MYCASE_MCP_TRANSPORT`             | No                    | Choose `stdio` (default) or `streamable-http`.                                                                                      |
| `MYCASE_MCP_HOST`                  | No                    | HTTP bind address, default `127.0.0.1`.                                                                                             |
| `PORT`                             | No                    | Integer HTTP port, default 8080.                                                                                                    |
| `MYCASE_MCP_ALLOWED_HOSTS`         | For non-loopback HTTP | Comma-separated Host values such as `mcp.example.com:8080` from your proxy configuration.                                           |
| `MYCASE_MCP_ALLOWED_ORIGINS`       | No                    | Comma-separated browser origins from your deployment. On non-loopback, leaving it empty rejects requests carrying an Origin header. |

## Connect a client

Replace `/absolute/path/to/mycase-mcp` with your clone's absolute path. Use an absolute path to `uv` too if your app cannot find it. Restart the client after saving.

### Claude Desktop

Add this entry to `claude_desktop_config.json` in the application's configuration directory.

```json
{
  "mcpServers": {
    "mycase": {
      "command": "uv",
      "args": [
        "run",
        "--locked",
        "--directory",
        "/absolute/path/to/mycase-mcp",
        "mycase-mcp"
      ]
    }
  }
}
```

### Claude Code

Run in the project that needs MyCase.

```bash
claude mcp add mycase -- uv run --locked --directory "/absolute/path/to/mycase-mcp" mycase-mcp
```

### Cursor

Add this entry to `.cursor/mcp.json`.

```json
{
  "mcpServers": {
    "mycase": {
      "command": "uv",
      "args": [
        "run",
        "--locked",
        "--directory",
        "/absolute/path/to/mycase-mcp",
        "mycase-mcp"
      ]
    }
  }
}
```

### Codex

Add this section to `~/.codex/config.toml`.

```toml
[mcp_servers.mycase]
command = "uv"
args = ["run", "--locked", "--directory", "/absolute/path/to/mycase-mcp", "mycase-mcp"]
```

## Verify

From your clone, run the following command. It contacts MyCase to check your profile and read up to five cases. Success ends with `All checks passed. mycase-mcp is ready.` Check the account in your client with `who_am_i()` before changing any records.

```bash
uv run --locked mycase-mcp-verify
```

## Tools

Lists use the single-batch limits above. Writes include creating and changing records, sending messages and recording payments.

<!-- BEGIN tools -->

| Tool                          | Group          | Effect | Purpose                                                                               |
| ----------------------------- | -------------- | ------ | ------------------------------------------------------------------------------------- |
| `who_am_i`                    | Identity       | Read   | Get the currently authenticated staff member's profile.                               |
| `get_firm`                    | Identity       | Read   | Get this firm's profile and settings.                                                 |
| `list_staff`                  | Identity       | Read   | List up to 200 staff members in this firm in one batch.                               |
| `get_staff_member`            | Identity       | Read   | Get a staff member by ID.                                                             |
| `list_cases`                  | Cases          | Read   | List up to 200 cases in one batch.                                                    |
| `get_case`                    | Cases          | Read   | Get a case by ID.                                                                     |
| `create_case`                 | Cases          | Write  | Create a case with an optional existing stage and practice area.                      |
| `update_case`                 | Cases          | Write  | Update a case's name, status, description, or stage.                                  |
| `delete_case`                 | Cases          | Delete | Delete a case by ID.                                                                  |
| `list_cases_for_client`       | Cases          | Read   | List up to 200 cases associated with a client in one batch.                           |
| `add_client_to_case`          | Cases          | Write  | Add a client to a case with an optional role.                                         |
| `add_company_to_case`         | Cases          | Write  | Add a company to a case with an optional role.                                        |
| `add_staff_to_case`           | Cases          | Write  | Associate a staff member with a case.                                                 |
| `list_clients`                | Clients        | Read   | List up to 200 clients in one batch.                                                  |
| `get_client`                  | Clients        | Read   | Get a client by ID.                                                                   |
| `create_client`               | Clients        | Write  | Create a new client.                                                                  |
| `update_client`               | Clients        | Write  | Update a client's details.                                                            |
| `delete_client`               | Clients        | Delete | Delete a client by ID.                                                                |
| `list_client_notes`           | Clients        | Read   | List up to 200 notes for a client in one batch.                                       |
| `list_client_message_threads` | Clients        | Read   | List up to 200 message threads for a client in one batch.                             |
| `list_companies`              | Companies      | Read   | List up to 200 companies in one batch.                                                |
| `get_company`                 | Companies      | Read   | Get a company by ID.                                                                  |
| `create_company`              | Companies      | Write  | Create a new company.                                                                 |
| `update_company`              | Companies      | Write  | Update a company's details.                                                           |
| `delete_company`              | Companies      | Delete | Delete a company by ID.                                                               |
| `add_client_to_company`       | Companies      | Write  | Associate a client with a company.                                                    |
| `list_tasks`                  | Tasks          | Read   | List up to 200 tasks in one batch.                                                    |
| `create_task`                 | Tasks          | Write  | Create a task for a staff member with a priority and due date.                        |
| `update_task`                 | Tasks          | Write  | Update the name, due date, completion or priority of a task.                          |
| `delete_task`                 | Tasks          | Delete | Delete a task by ID.                                                                  |
| `assign_task_to_staff`        | Tasks          | Write  | Assign a task to a staff member.                                                      |
| `list_events`                 | Events         | Read   | List up to 200 calendar events in one batch.                                          |
| `create_event`                | Events         | Write  | Create a calendar event for a staff member.                                           |
| `update_event`                | Events         | Write  | Update a calendar event.                                                              |
| `delete_event`                | Events         | Delete | Delete a calendar event by ID.                                                        |
| `add_staff_to_event`          | Events         | Write  | Add a staff member to a calendar event.                                               |
| `list_time_entries`           | Time entries   | Read   | List up to 200 time entries in one batch.                                             |
| `get_time_entry`              | Time entries   | Read   | Get a specific time entry by ID.                                                      |
| `create_time_entry`           | Time entries   | Write  | Log hours, rate and billing details for work on a case.                               |
| `delete_time_entry`           | Time entries   | Delete | Delete a time entry by ID.                                                            |
| `list_invoices`               | Invoices       | Read   | List up to 200 invoices in one batch.                                                 |
| `record_invoice_payment`      | Invoices       | Write  | Post a payment to an invoice. Check for an existing payment before retrying.          |
| `list_invoice_payments`       | Invoices       | Read   | List up to 200 invoice payments in one batch.                                         |
| `get_note`                    | Notes          | Read   | Get a note by ID.                                                                     |
| `update_note`                 | Notes          | Write  | Update the text, subject or date of a note.                                           |
| `delete_note`                 | Notes          | Delete | Delete a note by ID.                                                                  |
| `list_case_notes`             | Notes          | Read   | List up to 200 notes for a case in one batch.                                         |
| `create_case_note`            | Notes          | Write  | Add a dated note to a case.                                                           |
| `create_client_note`          | Notes          | Write  | Add a dated note to a client.                                                         |
| `create_company_note`         | Notes          | Write  | Add a dated note to a company.                                                        |
| `list_documents`              | Documents      | Read   | List up to 200 documents, optionally filtered by case in one batch.                   |
| `get_document`                | Documents      | Read   | Get document metadata by ID.                                                          |
| `update_document`             | Documents      | Write  | Update a document's filename or description.                                          |
| `delete_document`             | Documents      | Delete | Delete a document by ID.                                                              |
| `list_case_documents`         | Documents      | Read   | List up to 200 documents for a case in one batch.                                     |
| `list_document_versions`      | Documents      | Read   | List up to 200 versions of a document in one batch.                                   |
| `get_case_folder`             | Documents      | Read   | Get the root document folder for a case.                                              |
| `upload_document`             | Documents      | Write  | Start a firm document upload. Keep the short-lived upload URL private.                |
| `upload_case_document`        | Documents      | Write  | Start a case document upload. Keep the short-lived upload URL private.                |
| `list_all_document_versions`  | Documents      | Read   | List up to 200 document versions across the firm in one batch.                        |
| `upload_document_version`     | Documents      | Write  | Start a new version upload. Keep the short-lived upload URL private.                  |
| `get_document_data`           | Documents      | Read   | Get the latest document data or download link. Keep short-lived links private.        |
| `get_document_version_data`   | Documents      | Read   | Get document data or a download link for one version. Keep short-lived links private. |
| `delete_document_version`     | Documents      | Delete | Delete a specific version of a document.                                              |
| `list_leads`                  | Leads          | Read   | List up to 200 leads in one batch.                                                    |
| `get_lead`                    | Leads          | Read   | Get a lead by ID.                                                                     |
| `create_lead`                 | Leads          | Write  | Create a new lead.                                                                    |
| `update_lead`                 | Leads          | Write  | Update the status or contact details of a lead.                                       |
| `create_message_thread`       | Messaging      | Write  | Start a message thread and send the first message to its recipients.                  |
| `create_case_message_thread`  | Messaging      | Write  | Start a case message thread and send the first message to its recipients.             |
| `post_message`                | Messaging      | Write  | Send a message to the participants in a thread.                                       |
| `list_case_stages`            | Reference data | Read   | List up to 200 case stages configured in this firm in one batch.                      |
| `create_case_stage`           | Reference data | Write  | Create a new case stage.                                                              |
| `update_case_stage`           | Reference data | Write  | Rename a case stage.                                                                  |
| `delete_case_stage`           | Reference data | Delete | Delete a case stage by ID.                                                            |
| `list_case_roles`             | Reference data | Read   | List up to 200 case roles in one batch.                                               |
| `list_referral_sources`       | Reference data | Read   | List up to 200 referral sources configured in this firm in one batch.                 |
| `create_referral_source`      | Reference data | Write  | Create a new referral source.                                                         |
| `list_locations`              | Reference data | Read   | List up to 200 locations in one batch.                                                |
| `create_location`             | Reference data | Write  | Create a new location.                                                                |
| `update_location`             | Reference data | Write  | Update a location's name.                                                             |
| `delete_location`             | Reference data | Delete | Delete a location by ID.                                                              |
| `list_people_groups`          | Reference data | Read   | List up to 200 people groups in one batch.                                            |
| `create_people_group`         | Reference data | Write  | Create a new people group.                                                            |
| `update_people_group`         | Reference data | Write  | Rename a people group.                                                                |
| `delete_people_group`         | Reference data | Delete | Delete a people group by ID.                                                          |
| `list_practice_areas`         | Reference data | Read   | List up to 200 practice areas defined in this firm in one batch.                      |
| `create_practice_area`        | Reference data | Write  | Create a new practice area.                                                           |
| `update_practice_area`        | Reference data | Write  | Rename a practice area.                                                               |
| `delete_practice_area`        | Reference data | Delete | Delete a practice area by ID.                                                         |
| `list_custom_fields`          | Reference data | Read   | List up to 200 custom fields configured in this firm in one batch.                    |
| `create_custom_field`         | Reference data | Write  | Create a custom field on cases, clients or leads.                                     |
| `get_custom_field`            | Reference data | Read   | Get a custom field by ID.                                                             |
| `delete_custom_field`         | Reference data | Delete | Delete a custom field by ID.                                                          |
| `list_custom_field_options`   | Reference data | Read   | List up to 200 options for a list-type custom field in one batch.                     |
| `create_custom_field_option`  | Reference data | Write  | Add an option to a list-type custom field.                                            |
| `update_custom_field_option`  | Reference data | Write  | Update an existing option on a list-type custom field.                                |
| `delete_custom_field_option`  | Reference data | Delete | Delete an option from a list-type custom field.                                       |
| `list_expenses`               | Expenses       | Read   | List up to 200 expense entries in one batch.                                          |
| `get_expense`                 | Expenses       | Read   | Get a specific expense entry by ID.                                                   |
| `create_expense`              | Expenses       | Write  | Record a cost and quantity as an expense.                                             |
| `delete_expense`              | Expenses       | Delete | Delete an expense entry by ID.                                                        |
| `list_calls`                  | Calls          | Read   | List up to 200 calls in the firm's call log in one batch.                             |
| `create_call`                 | Calls          | Write  | Log a call in MyCase without placing a phone call.                                    |
| `update_call`                 | Calls          | Write  | Edit a call log entry.                                                                |
| `delete_call`                 | Calls          | Delete | Delete a call log entry by ID.                                                        |
| `list_folder_documents`       | Folders        | Read   | List up to 200 documents inside a specific folder in one batch.                       |
| `list_folder_subfolders`      | Folders        | Read   | List up to 200 subfolders inside a specific folder in one batch.                      |
| `create_case_subfolder`       | Folders        | Write  | Create a subfolder in the case document folder.                                       |
| `list_webhook_subscriptions`  | Webhooks       | Read   | List up to 200 active webhook subscriptions for this firm in one batch.               |
| `create_webhook_subscription` | Webhooks       | Write  | Subscribe an approved HTTPS destination to future MyCase events.                      |
| `delete_webhook_subscription` | Webhooks       | Delete | Delete a webhook subscription by ID.                                                  |

<!-- END tools -->

## Prompts

<!-- BEGIN prompts -->

| Prompt                 | Arguments          | Outcome                                                                      |
| ---------------------- | ------------------ | ---------------------------------------------------------------------------- |
| `case_status_briefing` | None               | Prioritize overdue work, today's events and overdue invoices for open cases. |
| `billing_cycle_review` | None               | Identify unbilled time, draft invoices and unpaid amounts for open cases.    |
| `intake_new_client`    | `case_description` | Check for duplicates and set up a client, case, first task and intake note.  |

<!-- END prompts -->

## Resources

Only practice areas and case stages read live firm data. The schema template uses entity names from the guide, for example `mycase://schema/case`.

<!-- BEGIN resources -->

| Resource URI                | Format           | Contents                                                                                   |
| --------------------------- | ---------------- | ------------------------------------------------------------------------------------------ |
| `mycase://capabilities`     | application/json | Discover live tools, effects, list limits, prompt arguments and fixed resource URIs.       |
| `mycase://guide/workflows`  | text/markdown    | Resolve IDs, choose filters and distinguish a capped batch from a complete review.         |
| `mycase://reference/safety` | text/markdown    | Review permissions, tool effects, transport risks and error recovery.                      |
| `mycase://security-notes`   | text/markdown    | Compatibility alias for the MyCase safety reference.                                       |
| `mycase://practice_areas`   | application/json | First batch of up to 50 practice areas configured for the firm.                            |
| `mycase://case_stages`      | application/json | First batch of up to 50 case stages configured for the firm.                               |
| `mycase://schema/{entity}`  | application/json | Read input schemas for an entity listed in the workflow guide, such as case or time-entry. |

<!-- END resources -->

## Safety

The four MCP annotation hints describe whether a tool reads only, can destroy or overwrite data, is idempotent and interacts with outside systems. MyCase permissions and your client's approval settings control execution. Check the recipient, amount and target ID before a write or delete. After a timeout, check whether a payment, message or other change went through before trying again.

### HTTP mode

The default transport is stdio. For stateless Streamable HTTP on loopback, run the following command and connect to `http://127.0.0.1:8080/mcp`.

```bash
MYCASE_MCP_TRANSPORT=streamable-http PORT=8080 uv run --locked mycase-mcp
```

> **HTTP has no authentication and no TLS. Anyone who can reach the port can write and delete records using your MyCase credentials.** Keep the loopback bind or require authentication and TLS at a proxy on a private network. Host and Origin checks mitigate browser DNS rebinding. Direct callers can still reach the server. Configure proxy timeouts for clients that hold a stream open.

## Security and privacy

The local server reads OAuth app credentials from the process environment first, then the OS keyring under `mycase-mcp`, then `~/.mycase-mcp/.env`. Setup uses the file if the keyring is unavailable or disabled. OAuth tokens live separately in `~/.mycase-mcp/tokens.json`. Files use mode 0600 on POSIX and profile permissions on Windows. The API client attempts one token refresh on HTTP 401.

MyCase receives the requests and record data you submit. Your MCP client receives the results and may forward them to a model. Treat privileged records and short-lived upload or download links as sensitive. The server logs failure categories and omits credentials, response bodies and record contents from error messages. See [security reporting](SECURITY.md) for private disclosure.

### Document paths

Use a relative MyCase folder and filename such as `Intake/form.pdf` for uploads. MyCase returns upload instructions. Use relative folder names for subfolders. Paths accept ASCII letters, digits, spaces, underscores, hyphens, periods and parentheses with slashes between segments. The limit is 1,024 characters overall and 255 per segment. URLs, traversal, empty segments, backslashes, encodings and leading or trailing spaces or periods are rejected.

### Webhook destinations

Registration requires a public HTTPS URL and an entry in `MYCASE_ALLOWED_DESTINATION_HOSTS`. For example, `hooks.example.com,.callbacks.example.com` allows the first host exactly and the second domain with its subdomains. An empty list refuses registration. Matching ignores case and a trailing dot. The server checks the supplied URL without fetching it or resolving DNS. MyCase handles delivery. Only allow destinations whose DNS and redirect behavior you control.

## Troubleshooting

| Symptom                                                  | Next step                                                                                                              |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Authorization fails or setup never receives the callback | Check the app credentials, exact redirect URI and availability of port 8766. Run setup again.                          |
| Access denied or record missing                          | Check the active staff account, case permissions and record ID.                                                        |
| Server missing in the client                             | Verify the absolute paths and configuration syntax, then restart the client.                                           |
| Rate limit reached                                       | Wait the interval in the error before retrying. Requests use a 30-second timeout and do not follow redirects.          |
| Unexpected token or invalid JSON on startup              | Run the server entry point over stdio. Keep setup, verification and shell output out of the protocol stream.           |
| HTTP startup fails or requests are refused               | Check the transport name, integer port and allowed hosts and origins. Keep the default loopback address for local use. |
| Write outcome unknown                                    | Check MyCase for the change before resubmitting. Expected failures carry a code and a recovery step.                   |

## Development

The tests run offline with synthetic data. To refresh the inventory after a registration change, run `uv run --locked python -m scripts.inventory`.

```bash
uv run --locked pytest -q
uv run --locked pytest -q tests/test_gold_standard_contract.py
uv run --locked ruff check .
```

Contributions are welcome. Please include the steps to reproduce a problem with synthetic data and a test for the expected result.

## License

[MIT](LICENSE)

Built and maintained by [Rosen Advertising](https://rosenadvertising.com/).<br>
Ask about hosting with [DataLink](https://rosenadvertising.com/datalink/?utm_source=github&utm_medium=readme-footer&utm_campaign=mycase-mcp).

# Changelog

## 0.3.0 (unreleased)

- Added four standard MCP tool hints, titles, field descriptions and enumerated choices. The existing 112 tool names and argument names are unchanged. Unsupported enum values now fail validation.
- Added discovery, workflow and safety references and a writable schema template. Kept the practice area, case stage and security notes URIs.
- Changed list results to structured JSON with coverage metadata. Consumers of bare arrays should read `data` and `meta`. Existing collection envelopes retain their collection keys.
- Added coded, redacted errors for expected failures. Subfolder creation now enforces relative document paths.
- Updated the status and billing workflows to report lower bounds at the case limit and reconcile IDs before totals. Intake now checks for duplicate clients.

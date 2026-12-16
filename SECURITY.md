# Reporting a security concern

Please use [GitHub private vulnerability reporting](https://github.com/RosenAdvertising/mycase-mcp/security/advisories/new) for this repository. If private reporting is unavailable, use the [maintainer's contact page](https://rosenadvertising.com/) to request a private channel.

Include the version, transport, expected behavior and a minimal example with synthetic records. Keep credentials, OAuth callback values, document links and client data out of reports and public issues.

## Deployment

Use a limited MyCase account and keep the local stdio transport where possible. Anyone with access to the HTTP endpoint can write and delete records. Keep HTTP on loopback or restrict network access and require authentication and TLS at a proxy. Restrict webhook destinations to hosts you control.

If credentials or signed links are exposed, restrict access, revoke them in MyCase and review affected activity with your administrator.

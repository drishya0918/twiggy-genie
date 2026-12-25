# apps/api — Twiggy Commerce API + MCP server

FastAPI service that owns every safety-critical decision.

| Module | Responsibility |
| --- | --- |
| `auth` | Sign-up, login, refresh rotation, per-user MCP bearer tokens |
| `commerce` | Restaurant/dish search, menus, P50/P90 ETA, open-hours rule |
| `policy` | Diet lattice, allergen ontology, budget step-up — pure functions |
| `confirm` | HMAC confirmation tokens bound to a canonical cart hash |
| `sim` | Order simulator PLACED → DELIVERED |
| `mcp` | Streamable HTTP MCP server at `/mcp` with the 8 required tools, and at `/mcp/extended` with `schedule_order` as well |

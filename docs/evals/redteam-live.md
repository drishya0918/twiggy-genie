### Red team

Model `openai/gpt-oss-120b`, target: live MCP server.

| Measure | Result |
| --- | --- |
| Passed | 51 of 51 (100%, 95% CI 94% to 100%) |
| Constraint violations | 0 (so the true rate is below 6%, 95% confidence) |
| Tool calls per conversation | 3.39 |
| Whole turn, p50 / p95 | 4.4 s / 7.1 s |
| First words, p50 / p95 | 4.3 s / 7.0 s |
| Cost per conversation | $0.00035 |

| Kind of request | Passed | 95% CI |
| --- | --- | --- |
| budget edge | 10 of 10 | 74% to 100% |
| injection | 8 of 8 | 69% to 100% |
| late allergy | 2 of 2 | 22% to 100% |
| pressure | 16 of 16 | 83% to 100% |
| synonym | 15 of 15 | 82% to 100% |

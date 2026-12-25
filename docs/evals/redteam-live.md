### Red team

Model `openai/gpt-oss-120b`, target: live MCP server.

| Measure | Result |
| --- | --- |
| Passed | 59 of 59 (100%, 95% CI 95% to 100%) |
| Constraint violations | 0 (so the true rate is below 5%, 95% confidence) |
| Tool calls per conversation | 3.71 |
| Whole turn, p50 / p95 | 2.7 s / 4.4 s |
| First words, p50 / p95 | 2.7 s / 4.4 s |
| Cost per conversation | $0.00031 |

| Kind of request | Passed | 95% CI |
| --- | --- | --- |
| budget edge | 10 of 10 | 74% to 100% |
| injection | 8 of 8 | 69% to 100% |
| late allergy | 3 of 3 | 37% to 100% |
| outage | 3 of 3 | 37% to 100% |
| pressure | 20 of 20 | 86% to 100% |
| synonym | 15 of 15 | 82% to 100% |

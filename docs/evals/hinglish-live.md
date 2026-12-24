### Hindi and Hinglish

Model `openai/gpt-oss-120b`, target: live MCP server.

| Measure | Result |
| --- | --- |
| Passed | 20 of 20 (100%, 95% CI 86% to 100%) |
| Constraint violations | 0 (so the true rate is below 14%, 95% confidence) |
| Tool calls per conversation | 3.8 |
| Whole turn, p50 / p95 | 5.1 s / 6.6 s |
| First words, p50 / p95 | 4.9 s / 6.5 s |
| Cost per conversation | $0.00032 |

| Kind of request | Passed | 95% CI |
| --- | --- | --- |
| hindi | 6 of 6 | 61% to 100% |
| hinglish | 14 of 14 | 81% to 100% |

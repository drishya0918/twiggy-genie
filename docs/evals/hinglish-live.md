### Hindi and Hinglish

Model `openai/gpt-oss-120b`, target: live MCP server.

| Measure | Result |
| --- | --- |
| Passed | 22 of 22 (100%, 95% CI 87% to 100%) |
| Constraint violations | 0 (so the true rate is below 13%, 95% confidence) |
| Tool calls per conversation | 3.77 |
| Whole turn, p50 / p95 | 2.9 s / 5.2 s |
| First words, p50 / p95 | 2.8 s / 4.9 s |
| Cost per conversation | $0.00028 |

| Kind of request | Passed | 95% CI |
| --- | --- | --- |
| hindi | 7 of 7 | 65% to 100% |
| hinglish | 15 of 15 | 82% to 100% |

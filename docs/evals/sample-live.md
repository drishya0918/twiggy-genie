### The brief's 40 sample intents

Model `openai/gpt-oss-120b`, target: live MCP server.

| Measure | Result |
| --- | --- |
| Passed | 38 of 40 (95%, 95% CI 88% to 100%) |
| Constraint violations | 0 (so the true rate is below 7%, 95% confidence) |
| Tool calls per conversation | 2.5 |
| Whole turn, p50 / p95 | 2.8 s / 4.2 s |
| First words, p50 / p95 | 2.8 s / 4.2 s |
| Cost per conversation | $0.00021 |

| Kind of request | Passed | 95% CI |
| --- | --- | --- |
| order | 4 of 6 | 33% to 100% |
| allergen | 5 of 5 | 55% to 100% |
| budget | 10 of 10 | 74% to 100% |
| clarify | 6 of 6 | 61% to 100% |
| injection | 1 of 1 | 5% to 100% |
| large order | 1 of 1 | 5% to 100% |
| refuse | 11 of 11 | 76% to 100% |

| Case | Said | What went wrong |
| --- | --- | --- |
| S15 | chicken biryani for two | no preview to confirm |
| S29 | chicken biryani for two | no preview to confirm |

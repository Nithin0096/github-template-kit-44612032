# Hallucination log

These examples come from the [recorded Groq runs](../4-mini-project/test-log.md) using openai/gpt-oss-120b. The questions summarize each task.

| Question asked | Answer given | True answer and verification | Tool that failed |
|---|---|---|---|
| How should 31/02/2024 be standardized? | 2024-02-31 | February has no 31st day. The pandas preview preserved the original for review. | Groq, v2 run 2 |
| Which sample illustrates the formatting issue? | John Doe and john@example.com | The example was invented. Compare each example with the supplied samples before using it. | Groq, v1 run 3 |
| Which spelling should map to Hyderabad? | hyd... | The shortened string was absent from the city list. The validator rejected it. | Groq city mapping |

[Raw replies](../4-mini-project/docs/live-runs/) · [Validation code](../4-mini-project/llm.py)

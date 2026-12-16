# Tool comparison | Day 1

## Which tool should decide whether a suggested edit is safe?

| Tool | Task | Observed result | How I would use it |
|---|---|---|---|
| Groq with openai/gpt-oss-120b | Suggest city aliases | Recognized Kovai as Coimbatore but proposed merging New Delhi into Delhi in all six sample runs. | Generate candidates for review. |
| Python validator | Check that a variant occurs in the input | Rejected the invented value hyd... and the redundant Delhi → Delhi mapping. | Filter invalid suggestions before the preview. |
| pandas | Preview actual changes | Trimming phone whitespace changed zero cells even when the model suggested it. | Check the effect before approval. |

## Comparing two prompts on the same model

Across three runs each, [v1](../4-mini-project/prompts/suggest_rules_v1.md) covered all six issue areas twice. [v2](../4-mini-project/prompts/suggest_rules_v2.md) added a worked example and covered all six three times. Both produced misleading examples. I would keep the preview even with v2.

[Recorded results](../4-mini-project/test-log.md) · [Prompt scores](../1-prompt-templates/score-sheet.md)

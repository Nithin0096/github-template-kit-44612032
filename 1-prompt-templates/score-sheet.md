# Prompt score sheet

[Five templates](prompt-template.md) scored by inspection. Award one point each for a clear task, explicit input variable, output format, constraint and checkable acceptance rule. Each short draft states only the task.

| Template | Before /5 | After /5 | Acceptance rule |
|---|---:|---:|---|
| Cleaning rules | 1 | 5 | Fix is in the catalog for that column |
| City names | 1 | 5 | Variant matches an input string exactly |
| Quality summary | 1 | 5 | 4–7 bullets, fewer than 180 words |
| Contact search | 1 | 5 | Month is between 1 and 12 |
| Fix review | 1 | 5 | Zero changed cells means reject |

## Observed performance

The scores measure prompt design. Actual output can still fail. The [recorded experiment](../4-mini-project/test-log.md) compared [v1](../4-mini-project/prompts/suggest_rules_v1.md) with [v2](../4-mini-project/prompts/suggest_rules_v2.md), which added a worked phone example. Full coverage rose from 2/3 to 3/3 runs. Both versions had zero rejected rule codes. Three runs each give limited evidence, and v2 still proposed an impossible date.

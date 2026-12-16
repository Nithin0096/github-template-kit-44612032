# Productivity | Messy Data Cleaning Assistant

## Summary

The app helps a reviewer clean a contacts spreadsheet without accepting every AI suggestion. In the recorded demo, pandas profiled 130 synthetic rows. After review, 120 rows remained and the quality score rose from 74.4 to 98.3 out of 100. The log recorded 461 changed cells. A reviewer can inspect the edits and keep uncertain values for follow-up.

## Email draft

**Subject:** AI-60 demo and cleaning results for review

Dear Trainer,

My Messy Data Cleaning Assistant is ready for review. The demo shows how I checked the proposed changes and reduced the sample from 130 to 120 rows. Please see the city review step in particular. Merging New Delhi into Delhi could erase a useful distinction, so I kept those values separate.

The [portfolio](https://github.com/Nithin0096/github-template-kit-44612032) includes the recording, tests and presentation. Could you please recheck the six portfolio criteria?

Thank you,  
Nithin S.

## Slide outline

1. **Problem** — Show how duplicate contacts and mixed formats complicate a search.
2. **Dataset** — Introduce the six fields and 130 synthetic rows.
3. **Baseline** — Highlight missing values, duplicate rows and the initial score.
4. **AI suggestions** — Show how a profile becomes a proposed rule.
5. **Human review** — Compare a spelling correction with a risky city merge.
6. **Results** — Show 120 remaining rows, the final score and change log.
7. **Limitations** — Explain why impossible dates still need review.

[Open the presentation](Messy%20Data%20Cleaning%20Assistant%20-%20Nithin.pptx)

## What was verified

The [test log](../4-mini-project/test-log.md) records six exact duplicates and four case-only duplicates. Removing those ten rows reconciles the [demo figures](../4-mini-project/README.md#demo) because 130 − 6 − 4 = 120. The score and changed-cell count come from the recorded demo. The score measures data quality, and cannot establish whether a city mapping is geographically correct.

# Mini Project: Messy Data Cleaning Assistant

## Problem
Contact lists often contain inconsistent names, phone numbers, emails, city spellings, dates, and duplicate records. Cleaning by hand is slow, while letting an AI rewrite rows directly makes changes difficult to control.

## What I built
A Streamlit app that profiles a contacts CSV, asks a Groq-hosted language model to suggest cleaning rules, previews each suggestion, and applies only the rules a person approves. pandas performs the calculations and all data changes.

## Project structure
- `app.py` handles uploads, reports, review decisions, apply actions, downloads, and search.
- `cleaner.py` validates and profiles data, calculates quality scores, previews fixes, applies approved rules, and records logs.
- `llm.py` calls Groq, loads prompts, parses JSON, and validates model output.
- `prompts/` contains the system, rule, city mapping, explanation, and search prompts.
- `data/` contains a reproducible 130-row synthetic dataset and edge-case CSVs.

## AI boundaries
- The model may suggest fixes from a fixed list; it never edits or returns dataset rows.
- pandas computes counts, scores, previews, searches, and every change.
- Suggestions are validated and previewed before a person approves or rejects them.
- Names, phones, and emails are masked by default. The full CSV is not sent to the model.
- The sample data is synthetic and uses reserved example email domains.

## Results
The project README documents automated tests, live Groq checks, and a recorded end-to-end demo. The demo shows the sample changing from 130 to 120 rows with the score improving from 74.4 to 98.3; every approved change is logged.

## Links
- [Source repository](https://github.com/Nithin0096/messy-data-cleaning-project)
- [Live app](https://nithin0096-messy-data-cleaning-project-app-ahpkfr.streamlit.app/)
- [Project README](../README.md)
- [Project presentation](../productivity/Messy%20Data%20Cleaning%20Assistant%20-%20Nithin.pptx)

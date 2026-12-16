# Messy Data Cleaning Assistant (AI-60)

A Streamlit app that reviews messy contact data, gets AI suggestions for cleaning rules, lets you approve or reject each rule, and applies approved changes with pandas. The app records every change so the cleaned CSV can be checked.

## Problem statement

A person maintaining a contacts sheet can miss signups when the same city appears as Kovai and Coimbatore. Automatic cleanup can also merge distinct places or erase incomplete contact details. The goal is to find these issues, let the reviewer choose each change and make every edit traceable.

## My individual contribution

I combined a [Streamlit review workflow](../app.py), [pandas cleaning functions](../cleaner.py) and [Groq response validation](../llm.py). The outputs are a cleaned CSV and a change log. The [sample generator](../scripts/generate_data.py) creates synthetic contacts for repeatable checks.

## Responsible AI checks

| Risk | Check and decision |
|---|---|
| Privacy | Use synthetic contacts for the demo. Mask samples for rule suggestions. Review search text and city names before sending them to Groq. |
| Invented values | Reject unlisted variants such as `hyd...` and check every proposed change against the pandas preview. |
| Local names | Check that searches include Kovai. Keep New Delhi separate from Delhi when the distinction matters. |
| Data loss | Review the 12 emails that a blanking rule would erase. Keep the originals for manual correction. |
| Invalid dates | Leave 31/02/2024 unresolved. Reformatting it cannot make it a real date. |

[Recorded test cases and live results](../test-log.md) · [Demo outcome](../README.md#demo)

## Demo

[![Watch the project demo](../docs/demo.gif)](../docs/demo.mp4)

[Open the full demo video](../docs/demo.mp4)

## Presentation

[Messy Data Cleaning Assistant presentation](../productivity/Messy%20Data%20Cleaning%20Assistant%20-%20Nithin.pptx)

## Architecture

The Streamlit interface records your decisions, pandas validates and changes the data, and the Groq API suggests possible rules. No change is applied until you approve it.

[View the architecture and request flow](../README.md#system-design-and-architecture)

## Project README

The [main README](../README.md) includes the full project details, demo, presentation, architecture diagrams, data design, AI workflow, and test results.

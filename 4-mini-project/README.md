# Messy Data Cleaning Assistant (AI-60)

A Streamlit app that reviews messy contact data, gets AI suggestions for cleaning rules, lets you approve or reject each rule, and applies approved changes with pandas. The app records every change so the cleaned CSV can be checked.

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

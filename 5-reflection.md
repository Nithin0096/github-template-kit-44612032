# Reflection | Messy Data Cleaning Assistant

## What AI did well

The most useful suggestion was to group different spellings of the same city. A search for Coimbatore can miss people who entered Kovai. Seeing the proposed mapping beside the original values made it easier for me to decide which names belonged together.

## Where it failed

In all six recorded sample runs, the model suggested merging New Delhi into Delhi. Repeating the answer made it look reliable, even though the distinction could matter to the person using the sheet. Another response rewrote 31/02/2024 as 2024-02-31. The format looked right, but February still had no 31st day.

## What I learned

I learned to check three things separately. Can Python read the response? Will the rule change any cells? Does the change preserve the meaning of the data? The phone whitespace rule passed the first check and changed zero cells. The city merge could pass the first two and still lose information.

## What I would improve

I would build a small set of reviewed city pairs, including both aliases and places that must stay separate. I would count incorrect merges and missed aliases independently before changing the default prompt. The [six recorded runs](4-mini-project/test-log.md) give me a starting point for that comparison.

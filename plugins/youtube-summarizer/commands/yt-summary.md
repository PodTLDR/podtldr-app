---
description: Summarize a YouTube video into highlights and key takeaways
argument-hint: <youtube-url>
allowed-tools: Bash(python3:*), Bash(pip install:*), Bash(pip3 install:*), Read
---

Summarize this YouTube video: $ARGUMENTS

Use the `youtube-summary` skill: fetch the transcript with its script, then write the summary in the format the skill describes. If no URL was given, ask for one.

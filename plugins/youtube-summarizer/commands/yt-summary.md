---
description: Summarize a YouTube video into highlights and key takeaways
argument-hint: <youtube-url>
allowed-tools: Bash(python3:*), Bash(pip install:*), Bash(pip3 install:*), Bash(date:*), Read, ToolSearch, ArtifactData
---

Summarize this YouTube video: $ARGUMENTS

Use the `youtube-summary` skill: fetch the transcript with its script, write the summary in the format the skill describes, then save it to the summary page (the skill's step 3). If no URL was given, ask for one.

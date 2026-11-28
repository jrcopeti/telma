# Telma's brain skills

The four skills Telma runs on the brain, copied from the brain repo's `skills/` folder, which she
reads at `/home/agent/brain/skills` (read-only in her sandbox).

| Skill | What it does | Used by |
|---|---|---|
| [capture](capture/SKILL.md) | "save this" → one file in `inbox/` | her chats |
| [ask-brain](ask-brain/SKILL.md) | answers from the notes, with a link to each one | her chats |
| [triage](triage/SKILL.md) | files each inbox item in one home and empties the inbox | the brain-triage job |
| [lint](lint/SKILL.md) | fixes index drift and dead links, reports contradictions | the brain-triage job, right after triage |

Skill adapted from [brain template](https://github.com/dmoka/brain-template), under its
MIT license ([LICENSE](LICENSE)). 

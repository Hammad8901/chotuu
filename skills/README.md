# Skills

A skill is a Markdown file that teaches Chotuu how to do one kind of task (build a Word report, review code, write a post...).
Chotuu picks skills by their `description`, loads their instructions into the prompt, and can run helper scripts they ship.

Put your skill files in this folder. Format (see `example-skill.md`):

```
---
name: my-skill
description: One sentence that says WHEN this skill should be used (the router reads this).
---
# Instructions
Step-by-step instructions for the model...
```

No skills are shipped in this repository. Many skills you may have (for example Anthropic's document skills) carry their own
licenses; check them before copying them into a public repository.

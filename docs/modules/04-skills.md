# Module 4: Skills

## What it does
A **skill** is a page of written instructions that teaches Chotuu a specific job: making a PDF, a Word document, a
PowerPoint, an Excel sheet, a LinkedIn post, and so on. When your message needs one, Chotuu reads that skill first.

## How to use it
- **Automatic:** just ask ("make me a PDF about…"). The router picks up to **2** matching skills.
- **By name:** start your message with `/` and the skill name, for example `/pdf summarise this` or `/docx write a cover letter`.
  Typing `/` in the message box shows the list.
- Two special commands aren't skills: `/imagine …` (draw a picture) and `/edit …` (edit a picture). See Module 6.

## Files
| File / folder | What it does |
|---|---|
| `skills\name.md` | **One file per skill.** This is the skill itself |
| `skills\name\` _(optional)_ | A folder with the **same name** holds extra helper files/scripts for that skill (e.g. `skills\pdf\`) |
| `skills\INDEX.md` | A list of the skills (for you to read; Chotuu doesn't need it) |
| `backend\services\skills_manager.py` | Loads skills, picks them per message (the "router") |

## Safe to change

### Add a skill
1. Create a new file in `F:\local_ai_system\skills\`, for example `recipe-writer.md`.
2. Start it with this header (copy exactly, change the words):
   ```
   ---
   name: recipe-writer
   description: Writes recipes with ingredients and numbered steps. Use when the user asks for a recipe or how to cook something.
   ---
   ```
3. Below the header, write the instructions in plain English: what to do, the format, examples.
4. Save. **Restart Chotuu.** Skills are read once, when the backend starts. Then use `/recipe-writer`.
   If the skill doesn't show up, the header is probably wrong: check the three dashes `---` above and below it.

The **description** matters most: the router reads it to decide when the skill fits. Say *what it does* and *when to use it*.

### Remove a skill
Delete its `.md` file (and its folder, if it has one) from `skills\`. Or, to keep it but hide it, move them into a
new folder `F:\local_ai_system\skills_disabled\`. Restart Chotuu.

### Change a skill
Open its `.md` file and edit the text. Keep the header block at the top. Restart Chotuu.

## Limits (in `skills_manager.py`)
| Setting | Now | Meaning |
|---|---|---|
| `MAX_SKILLS_PER_MESSAGE` | `2` | At most this many skills are used per message |
| `MAX_SKILL_CHARS` | `14000` | Total skill text added per message. More = slower replies |

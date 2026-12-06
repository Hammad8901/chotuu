"""Skills Manager - load Claude-format skill markdown, route messages to skills, build prompt context"""

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent.parent.parent / "skills"
MAX_SKILLS_PER_MESSAGE = 2
MAX_SKILL_CHARS = 14000  # total budget for injected skill bodies (~3.5k tokens)
ROUTER_DESC_CHARS = 300
DOC_SKILL_BODY_CHARS = 5000

# Need Claude's cloud tools/connectors (browser panes, Drive, artifacts) — never auto-routed; still usable via /name
NOT_AUTO_ROUTED = {
    "built-in-browser", "chrome-browser", "computer-use", "docs", "google-workspace", "morning",
    "product-self-knowledge", "import-memory", "file-reading", "pdf-reading", "web-artifacts-builder",
}

ROUTER_PROMPT = """You route a user's message to the skills that should guide the answer.
Pick at most 2 skills from the CATALOG whose description clearly matches what the user is asking for.
Most messages (chat, questions, coding help) need NO skill — return an empty list then.
ATTACHED FILES are already read and given to the assistant: questions about them ("what is this file about",
"summarize the attachment", "list things from the document") need NO skill and NO web action.
Pick a file skill only when the user asks to CREATE a new file (e.g. "turn this PDF into a Word report").
Any request to make/create/write a document, report, notes, essay or assignment file:
  - PDF mentioned -> "pdf"; slides/presentation -> "pptx"; spreadsheet/sheet/excel -> "xlsx";
  - otherwise (Word, or no format named) -> "docx".
If the message continues or answers a question about the task of the PREVIOUSLY ACTIVE SKILLS
(e.g. "you decide", "make it longer", "add a table", "yes do it"), return those same skills.

Also decide the ACTION (the assistant has live internet tools and a local image generator):
  - "image_generate": the user wants a NEW image CREATED/drawn/designed/generated (art, poster, logo idea,
    illustration, "imagine", "draw", "make a picture of", "generate an image", wallpaper "for me").
  - "image_search": the user wants to FIND existing pictures/photos of something real on the web
    ("find/show me pics of", "search images of").
  - "web_search": the answer needs the internet: current events, news, prices, latest versions/releases,
    "search/google/look up/browse/find online", or facts about specific real products, people or places.
  - "none": everything else (chat, coding help, writing, general knowledge), and ALWAYS for questions
    about the assistant itself (its speed, tokens/s, model, GPU, CUDA, setup) — it knows those facts.
The user often writes Roman Urdu: "karo / karoo / kro / kar do" = "do", "check karo" = "check it", "dhoondo" = "find",
"batao" = "tell me", "hui hai / ho gayi" = "has happened", "kya" = "what". These are verbs, never names or products.
TODAY is given below. For anything time-sensitive (released yet? latest? price? news? "is X out?") put the
current year in the query, e.g. "GTA 6 launch November 2026 reviews", and never older years unless asked.
For a search, write "query" as clean search-engine terms: fix typos, expand nicknames
(e.g. "mustang yellow like bumblee" -> "yellow Ford Mustang Bumblebee"). A file request that needs facts
(e.g. "research X and make a report") gets BOTH the file skill and "web_search".
  - "image_edit": only when EDITABLE PICTURE is set — the user wants THAT picture changed while keeping the rest
    ("make it red", "add rain", "same but at night", "remove the car", "put him in a suit", "turn this into anime",
    "change the background to a beach", "fix his hands"). If a picture was JUST ATTACHED and the user asks for
    any change or restyle, it is "image_edit". Write "query" as one clear ENGLISH edit instruction in the
    imperative ("Change the sky to a stormy night, keep everything else the same"); keep every detail asked for.
  - "butler": the user wants the assistant to DO something on the PC or in a web browser itself, as actions:
    apply to jobs on LinkedIn/Indeed/a website, make clips / Shorts / Reels from a video or stream (with subtitles), fill a web form, click/log/browse a site for them, organise /
    rename / move / delete / find files or folders, run a command or program, git (commit, push, branches, status
    of a repo), "go to X and do Y", "open Chrome and…". Write "query" as the full task in clear English with
    every detail (numbers, sites, folders, filters). NOT for: questions, explanations, writing code for the user
    to run, making a document file (that's a skill), or simply searching the web for information.
    If the PREVIOUS turn was a butler task and the user says "continue", "carry on", "yes", "go on", it is "butler".
If the user wants a fresh picture ("another one", "a different one", "new version") use "image_generate"
with PREVIOUS IMAGE PROMPT edited accordingly. Questions about an attached picture ("what is this?") are "none".
For "image_generate", write "query" as a rich ENGLISH image prompt (subject, setting, style, lighting,
camera/art style, colours) — translate Roman Urdu, keep every detail the user asked for, and do NOT tone
down, censor or "clean up" the request (a separate safety check handles the hard limits) — and set
"aspect" to square, portrait, landscape, wide or tall (posters/phone wallpapers = tall, banners = wide).
Return JSON: {"skills": [...], "action": "none|image_generate|image_edit|image_search|web_search|butler", "query": "...", "aspect": "square"}"""

WEB_ACTIONS = {"image_search", "web_search", "image_generate", "image_edit", "butler"}

# Words that mean "this might need a skill, a picture, the web or the Butler" (English + Roman Urdu). A message with
# none of them is plain chat and skips the router. False positives only cost the old 1.5 s; misses are the risk,
# so this list is deliberately broad.
ROUTER_TRIGGERS = re.compile(
    r"(https?://|www\.|\.com\b|\.pk\b|\b("
    # pictures
    r"draw|paint|sketch|imagine|image|images|img|pic|pics|picture|pictures|photo|photos|poster|logo|wallpaper|"
    r"illustration|artwork|render|anime|cartoon|tasveer|tasweer|tasvir|photu|"
    # web / fresh facts
    r"search|google|look ?up|browse|online|internet|web|website|site|latest|newest|recent|recently|current|currently|"
    r"today|tonight|yesterday|tomorrow|this (week|month|year)|news|update|updates|release|released|launch|launched|"
    r"price|prices|cost|rate|weather|score|match|stock|stocks|psx|bitcoin|who (is|was|are|won)|when (is|was|did)|"
    r"20(2[4-9]|3\d)|dhoond\w*|khabar|khabrein|out yet|out now|come out|came out|coming out|is it out|launch\w*|"
    r"releas\w*|available|hui hai|ho gayi|ho gya|aa gayi|aa gaya|aagaya|nikli|"
    # files / documents / skills
    r"pdf|docx?|word|excel|xlsx?|sheet|spreadsheet|csv|ppt|pptx|slides?|presentation|deck|report|document|"
    r"essay|assignment|resume|cv|cover letter|linkedin|post|email|letter|notes|table|chart|graph|file|files|"
    r"attach\w*|upload\w*|download\w*|"
    # actions / butler
    r"clip|clips|clipping|clipper|shorts|reels|tiktok|youtube|youtuber|youtubers|twitch|stream|streams|streamer|vod|video|videos|subtitles?|captions?|"
    r"apply|applying|application|jobs?|indeed|rozee|form|folder|folders|directory|rename|move|delete|organi[sz]e|"
    r"clean ?up|git|commit|push|branch|repo|run|execute|install|open|chrome|click|login|log in|autopilot|overnight|"
    r"banao|bana do|kar do|karo|chalao|bhejo|"
    # editing a picture / continuing a task
    r"edit|change|make it|add|remove|replace|background|colou?r|version|another|again|more|continue|yes|haan|ok|okay"
    r")\b)", re.I)
IMAGE_ASPECTS = {"square", "portrait", "landscape", "wide", "tall"}

LOCAL_ENV_NOTE = """## How to apply skills in THIS environment (read first)
If the active skill is docx, pdf, xlsx or pptx, the user wants an actual FILE. Your reply MUST be one short
line plus ONE complete Python code block that builds the file with all the real content inside it.
NEVER paste the document's content as chat text, and don't ask clarifying questions — pick sensible
content yourself and build it (he can ask for changes after).

The skill instructions below were written for a cloud assistant with a shell, npm, image viewing and
connectors. You run locally and have NONE of those. Adapt them:
- You can only reply with text. To produce a file, write ONE complete Python code block (```python).
  It is executed automatically on his machine with the output folder as the working directory, and he
  gets a download button. Save files with a plain relative filename (e.g. "report.docx").
- The code must be fully self-contained: NEVER open or insert files that don't exist (no placeholder
  images, logos or templates). If a visual is needed, draw it with the library itself or leave it out.
  Write the real, complete content into the document — no "add your text here" placeholders.
- Available Python libraries: python-docx (docx), openpyxl, python-pptx (pptx), reportlab, pypdf, PyYAML.
  Use these instead of docx-js / npm / LibreOffice / pdftoppm / shell commands.
- The skill's helper scripts folder (if any) is on sys.path, but only import from it if the code is pure Python.
- Ignore steps about connectors, artifacts, browsers, viewing rendered images, or tools you do not have.
- Keep the skill's quality rules (formatting, structure, writing style) — those still apply."""


# Pitfalls a 14B model reliably hits with these libraries; injected only for the matching skill
LIBRARY_NOTES = {
    "docx": """## How to build the Word file (follow exactly)
Write the whole document as a Markdown string and pass it to the helper. The helper turns **bold**, *italic*,
# headings, - bullets (indent sub-items 2 spaces), 1. numbered lists, | tables | and ``` code into real Word
formatting. Do NOT call python-docx yourself and never put Markdown symbols into python-docx text.
```python
from mandy_docs import markdown_to_docx

content = '''# Document Title

Intro paragraph with **key terms in bold**.

## Section
- Point one
  - Sub point
1. Step one

| Column A | Column B |
|---|---|
| value | value |
'''

markdown_to_docx(content, "document_name.docx")
```""",
    "xlsx": """## openpyxl rules (follow exactly)
- from openpyxl import Workbook; from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
- ws = wb.active; ws.title = "Sheet"; ws.append([...]) for rows; ws["A1"].font = Font(bold=True)
- Fill: PatternFill(start_color="FFDDEEFF", end_color="FFDDEEFF", fill_type="solid")
- Column width: ws.column_dimensions["A"].width = 20. Formulas are strings: ws["C2"] = "=A2*B2"
- Freeze header: ws.freeze_panes = "A2". Save: wb.save("name.xlsx")""",
    "pptx": """## python-pptx rules (follow exactly)
- from pptx import Presentation; from pptx.util import Inches, Pt; from pptx.dml.color import RGBColor
- prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
- Layouts: prs.slide_layouts[0] title, [1] title+content, [6] blank. slide = prs.slides.add_slide(layout)
- slide.shapes.title.text = "..."; body = slide.placeholders[1].text_frame; body.text = "first"; p = body.add_paragraph(); p.text = "next"; p.level = 1
- Free text: tb = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1)); tb.text_frame.text = "..."
- Font: run.font.size = Pt(20); run.font.color.rgb = RGBColor(0x22, 0x33, 0x44). Save: prs.save("name.pptx")""",
    "pdf": """## How to build the PDF (follow exactly)
Write the whole document as a Markdown string and pass it to the helper. The helper turns **bold**, *italic*,
# headings, - bullets (indent sub-items 2 spaces), 1. numbered lists, | tables | and ``` code into real PDF
formatting. Do NOT call reportlab yourself.
```python
from mandy_docs import markdown_to_pdf

content = '''# Document Title

Intro paragraph with **key terms in bold**.

## Section
- Point one
'''

markdown_to_pdf(content, "document_name.pdf")
```
To READ or merge existing PDFs: from pypdf import PdfReader, PdfWriter; PdfReader(path).pages[i].extract_text()""",
}


def _parse_skill_file(path: Path) -> Optional[Dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not match:
        return None
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as e:
        logger.warning(f"⚠️  Bad frontmatter in {path.name}: {e}")
        return None
    name = str(meta.get("name") or path.stem).strip()
    skill_dir = SKILLS_DIR / name
    return {
        "name": name,
        "description": " ".join(str(meta.get("description", "")).split()),
        "body": match.group(2).strip(),
        "dir": str(skill_dir) if skill_dir.is_dir() else None,
    }


class SkillsManager:
    """Registry + router for markdown skills"""

    def __init__(self, llm_service):
        self.llm_service = llm_service
        self.skills: Dict[str, Dict] = {}
        self.load_skills()

    def load_skills(self):
        self.skills.clear()
        if not SKILLS_DIR.exists():
            logger.warning(f"⚠️  Skills directory not found: {SKILLS_DIR}")
            return
        for path in sorted(SKILLS_DIR.glob("*.md")):
            if path.name.upper() == "INDEX.MD":
                continue
            skill = _parse_skill_file(path)
            if skill:
                self.skills[skill["name"]] = skill
        logger.info(f"🎯 Loaded {len(self.skills)} skills: {', '.join(self.skills)}")

    def list_skills(self) -> List[Dict]:
        return [
            {"name": s["name"], "description": s["description"], "has_scripts": bool(s["dir"])}
            for s in self.skills.values()
        ]

    def parse_slash_command(self, message: str):
        """'/docx make a report' -> (['docx'], 'make a report'); unknown commands are left untouched"""
        match = re.match(r"^/([\w-]+)\s*(.*)$", message.strip(), re.DOTALL)
        if match and match.group(1) in self.skills:
            return [match.group(1)], match.group(2).strip() or message
        return [], message

    def router_system(self) -> str:
        """Router instructions + skill catalog: identical for every message (cache-friendly), built once"""
        if getattr(self, "_router_system", None) is None:
            routable = [s for s in self.skills.values() if s["name"] not in NOT_AUTO_ROUTED]
            catalog = "\n".join(f"- {s['name']}: {s['description'][:ROUTER_DESC_CHARS]}" for s in routable)
            self._router_system = f"{ROUTER_PROMPT}\n\nCATALOG:\n{catalog}"
        return self._router_system

    @staticmethod
    def needs_router(message: str) -> bool:
        """Cheap pre-check: plain chat ("explain X", "how do I…") never needs skills or tools, so it skips the
        routing call (~1.5 s). Anything that smells like files, pictures, web, jobs or actions still goes through."""
        return bool(ROUTER_TRIGGERS.search(message))

    def route(self, message: str, previous_skills: List[str], attached: List[str] = None,
              last_image_prompt: str = "", llm=None, editable: str = "") -> Dict:
        """Ask the LLM which skills apply and whether a web action is needed.
        Returns {"skills": [...], "action": "none|image_search|web_search", "query": str}"""
        previous_skills = [p for p in previous_skills if p not in NOT_AUTO_ROUTED]
        # Everything that never changes (instructions + catalog) goes in the system prompt, so the brain keeps it
        # cached between messages; only the short part below is new each time
        import datetime
        prompt = (
            f"TODAY: {datetime.date.today().strftime('%d %B %Y')}\n"
            f"PREVIOUSLY ACTIVE SKILLS: {', '.join(previous_skills) or 'none'}\n"
            f"FILES ATTACHED IN THIS CHAT: {', '.join(attached or []) or 'none'}\n"
            f"PREVIOUS IMAGE PROMPT: {last_image_prompt or 'none'}\n"
            f"EDITABLE PICTURE: {editable or 'none'}\n\n"
            f"USER MESSAGE:\n{message}"
        )
        result = (llm or self.llm_service).generate_json(self.router_system(), prompt)
        if not isinstance(result, dict):
            result = {}
        picked = result.get("skills", []) or []
        valid = [p for p in picked if isinstance(p, str) and p in self.skills and p not in NOT_AUTO_ROUTED]
        action = result.get("action") if result.get("action") in WEB_ACTIONS else "none"
        if action == "image_edit" and not editable:
            action = "image_generate"
        query = str(result.get("query") or "").strip() or message
        aspect = result.get("aspect") if result.get("aspect") in IMAGE_ASPECTS else "square"
        limit = 900 if action in ("image_generate", "image_edit", "butler") else 200
        return {"skills": valid[:MAX_SKILLS_PER_MESSAGE], "action": action, "query": query[:limit], "aspect": aspect}

    def build_context(self, skill_names: List[str]) -> str:
        """Skill instructions for the system prompt, within the character budget"""
        if not skill_names:
            return ""
        budget = MAX_SKILL_CHARS // len(skill_names)
        parts = [LOCAL_ENV_NOTE]
        for name in skill_names:
            body = self.skills[name]["body"]
            # Document skills describe cloud tooling (npm, soffice); keep their quality rules short
            limit = min(budget, DOC_SKILL_BODY_CHARS) if name in LIBRARY_NOTES else budget
            if len(body) > limit:
                body = body[:limit].rsplit("\n", 1)[0] + "\n\n[...skill truncated to fit context...]"
            parts.append(f"## Active skill: {name}\n{body}")
        # Last = most salient to the model
        parts.extend(LIBRARY_NOTES[n] for n in skill_names if n in LIBRARY_NOTES)
        return "\n\n".join(parts)

    def script_paths(self, skill_names: List[str]) -> List[str]:
        return [self.skills[n]["dir"] for n in skill_names if n in self.skills and self.skills[n]["dir"]]

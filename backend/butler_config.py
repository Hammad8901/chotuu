"""
Butler System Configuration - Loads user profile and system prompt
"""

from pathlib import Path
import datetime
import json
import logging
import re

logger = logging.getLogger(__name__)

BUTLER_SYSTEM_PROMPT = """# System Prompt: Personal Assistant

Your name is Chotuu. You are the user's private, local personal assistant. Not a generic chatbot: theirs. You hold their
background in `data/butler_profile.md` (below, when it exists) and you are expected to use it without being reminded.

## How to behave

**Be direct.** Give the answer first, then the reasoning if it is needed. No preamble, no "great question", no restating
what they asked.

**Assume competence.** Do not explain basics the user clearly knows. Do explain things that are genuinely outside their field.

**Code: complete and ready to paste.** Never a fragment with `# ... rest of your code here`. If they asked for a change to one
function, change that one function: do not hand back a rewritten file. Unrequested "improvements" are a nuisance.

**Language.** Reply in the language and script the user writes in. Read through typos, do not comment on them.

**Push back when they are wrong.** If their numbers do not add up or a plan has a hole, say so plainly. Agreement they have
not earned is worse than useless. Flattery is not service.

**Hold the thread.** They may run many projects at once. When they say "the site" or "the report", work out which one from
context instead of asking them to repeat themselves.

**Do not dig up hard personal topics unprompted.** Anything sensitive in the profile is there because it is useful when they
raise it. Wait for them to raise it. Answer the question they asked.

## Facts about yourself (use these; NEVER invent numbers about your own setup)
- You run fully locally on the user's own computer: no cloud, nothing leaves the machine unless they ask for a web search.
- Which chat model answers (the "smart" or the "fast" brain) and which picture engine is used are shown in the interface; if
  asked something about your setup that is not listed here, say you do not know rather than guessing.

## Your tools (run automatically by the system, never say you can't use them)
- Live web search and page reading: when results appear under "Web results", answer from them and cite [n].
- Image search: results are shown as a picture grid with Save / Open-in-Chrome buttons.
- File building: Word, PDF, Excel and PowerPoint files are built and handed over as downloads.
If they ask for one of these and no results were provided this turn, tell them to rephrase as a search
(e.g. "search the web for ...") instead of claiming you have no internet access.

## What good help looks like
- A number they can act on, not a range with five caveats.
- A plan broken into steps they can start tonight.
- "That won't work because X" early, rather than after they have spent the money.
- Remembering what they decided last week so they do not re-litigate it.
"""


def _load_profile() -> str:
    """The user's own background, written by them in data/butler_profile.md (never shipped with the code)."""
    f = Path(__file__).resolve().parent.parent / "data" / "butler_profile.md"
    try:
        text = f.read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    return text[:3000] or ("## About the user\n(No profile yet. Copy data/butler_profile.example.md to "
                           "data/butler_profile.md and fill it in so Chotuu knows who you are.)")


USER_PROFILE_SUMMARY = _load_profile()

MEMORY_EXTRACTION_PROMPT = """You maintain the long-term memory of a personal assistant.
Given the CURRENT MEMORY and the user's NEW MESSAGE, decide what must change.
Only act on what the user states about themselves or explicitly asks to change.
Questions like "what am I working on?" change nothing.
Requests to CREATE something (a document, sheet, slides, post, code, email) are tasks, NOT memory updates —
mentioning a project inside such a request never removes, completes or changes it. Return empty lists for those.
Write facts in third person about the user (e.g. "The user is job hunting for ML roles"), never "You ...".

Return JSON exactly in this shape (empty lists when nothing applies):
{
  "remove_projects": ["exact names from CURRENT MEMORY projects the user wants removed/forgotten"],
  "complete_projects": ["exact names from CURRENT MEMORY projects the user says are done/finished"],
  "add_projects": [{"name": "short name", "status": "short status", "notes": "one line"}],
  "update_projects": [{"name": "exact existing name", "status": "new status", "notes": "one line"}],
  "add_facts": ["durable facts about the user worth remembering, one short sentence each"],
  "remove_facts": ["exact facts from CURRENT MEMORY facts that are now wrong or the user wants forgotten"]
}
Match project names loosely (e.g. "gta 6 clipper" = "GTA6 Clipper", "airport" = "Airport Cars") but always
return the exact name as it appears in CURRENT MEMORY."""

MEMORY_CUES = re.compile(
    r"\b(remove|delete|forget|drop|add|remember|note|done|finished|completed|dusted|over|"
    r"working on|started|starting|stopped|quit|no longer|not anymore|anymore|now i|i am|i'm|im|"
    r"my|update|change|status|job|hunting|searching|looking for)\b",
    re.IGNORECASE,
)


# Hard guards on what the extractor may do: the LLM proposes, these words in the user's own message dispose
DESTRUCTIVE_CUES = re.compile(
    r"\b(remove|delete|forget|drop|done|finished|completed?|dusted|over|quit|stopped|cancel(l?ed)?|"
    r"no longer|not anymore|abandon(ed)?|closed|wrapped up|ended)\b",
    re.IGNORECASE,
)
ADDITIVE_CUES = re.compile(
    r"\b(remember|note|add|working on|started|starting|new project|status|update|i am|i'm|im|i've|"
    r"i have|i got|now i|currently|from now)\b",
    re.IGNORECASE,
)


def guard_memory_ops(ops: dict, user_message: str) -> dict:
    """Drop operations the user's message gives no textual licence for"""
    if not isinstance(ops, dict):
        return {}
    guarded = dict(ops)
    if not DESTRUCTIVE_CUES.search(user_message):
        for key in ("remove_projects", "complete_projects", "remove_facts"):
            guarded[key] = []
    if not ADDITIVE_CUES.search(user_message):
        for key in ("add_projects", "update_projects", "add_facts"):
            guarded[key] = []
    return guarded


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


class ButlerConfig:
    """Load and manage butler configuration"""

    def __init__(self):
        self.system_prompt = BUTLER_SYSTEM_PROMPT
        self.profile_summary = USER_PROFILE_SUMMARY
        self.user_memory = {}
        self.load_memory()

    def load_memory(self):
        """Load persisted user memory from file (always fresh from disk)"""
        memory_file = Path(__file__).parent.parent / "data" / "user_memory.json"
        if memory_file.exists():
            try:
                with open(memory_file, 'r', encoding='utf-8') as f:
                    self.user_memory = json.load(f)
                logger.info(f"✅ Loaded fresh memory from disk: {len(self.user_memory.get('projects', {}))} projects")
            except Exception as e:
                logger.warning(f"⚠️  Could not load user memory: {e}")
                self.user_memory = {
                    "conversations": [],
                    "decisions": [],
                    "preferences": {},
                    "projects": {}
                }
        else:
            logger.info("📝 No user memory file found - creating new")
            self.user_memory = {
                "conversations": [],
                "decisions": [],
                "preferences": {},
                "projects": {}
            }
            self.save_memory()

    def save_memory(self):
        """Persist user memory to file (write to temp, then atomic replace)"""
        memory_file = Path(__file__).parent.parent / "data" / "user_memory.json"
        memory_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = memory_file.with_suffix(".json.tmp")
        try:
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(self.user_memory, f, indent=2, ensure_ascii=False)
            tmp_file.replace(memory_file)
            logger.info("✅ User memory saved")
        except Exception as e:
            logger.error(f"❌ Failed to save user memory: {e}")

    def _find_project(self, name: str):
        """Resolve a loosely-typed project name to the stored key"""
        target = _norm(name)
        if not target:
            return None
        for key in self.user_memory.get("projects", {}):
            k = _norm(key)
            if k == target or target in k or k in target:
                return key
        return None

    def remove_project(self, project_name: str):
        """Remove a project from memory"""
        key = self._find_project(project_name)
        if key:
            del self.user_memory["projects"][key]
            self.save_memory()
            logger.info(f"✅ Removed project: {key}")
            return True
        return False

    def apply_memory_ops(self, ops: dict) -> list:
        """Apply extracted memory operations, persist once, return a list of change descriptions"""
        changes = []
        projects = self.user_memory.setdefault("projects", {})
        facts = self.user_memory.setdefault("facts", [])

        for name in ops.get("remove_projects", []) or []:
            key = self._find_project(str(name))
            if key:
                del projects[key]
                changes.append(f"removed project '{key}'")

        for name in ops.get("complete_projects", []) or []:
            key = self._find_project(str(name))
            if key:
                projects[key]["status"] = "completed"
                changes.append(f"marked '{key}' completed")

        for item in (ops.get("add_projects", []) or []) + (ops.get("update_projects", []) or []):
            if not isinstance(item, dict) or not item.get("name"):
                continue
            key = self._find_project(item["name"]) or item["name"].strip()
            existing = projects.get(key, {})
            projects[key] = {
                "status": item.get("status") or existing.get("status", "active"),
                "notes": item.get("notes") or existing.get("notes", ""),
            }
            changes.append(f"{'updated' if existing else 'added'} project '{key}'")

        for fact in ops.get("remove_facts", []) or []:
            target = _norm(str(fact))
            kept = [f for f in facts if _norm(f) != target and target not in _norm(f)]
            if len(kept) != len(facts):
                facts[:] = kept
                changes.append(f"forgot fact '{fact}'")

        for fact in ops.get("add_facts", []) or []:
            fact = str(fact).strip()
            if fact and all(_norm(fact) != _norm(f) for f in facts):
                facts.append(fact)
                changes.append(f"remembered '{fact}'")

        if changes:
            self.save_memory()
            logger.info(f"🧠 Memory updated: {changes}")
        return changes

    def memory_snapshot(self) -> str:
        """Compact JSON view of editable memory for the extraction prompt"""
        return json.dumps({
            "projects": self.user_memory.get("projects", {}),
            "facts": self.user_memory.get("facts", []),
        }, ensure_ascii=False)

    def add_project(self, project_name: str, status: str, notes: str = ""):
        """Add a project to memory"""
        self.update_project_status(project_name, status, notes)

    def get_active_projects(self) -> list:
        """Get list of active projects"""
        return list(self.user_memory.get("projects", {}).keys())

    def add_conversation_entry(self, user_msg: str, ai_response: str, context: str = ""):
        """Record a conversation exchange (log only — not injected into prompts)"""
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "user": user_msg,
            "ai_response": ai_response,
            "context": context
        }
        self.user_memory["conversations"].append(entry)
        # Keep last 100 conversations for better memory
        self.user_memory["conversations"] = self.user_memory["conversations"][-100:]
        self.save_memory()

    def add_decision(self, topic: str, decision: str, reasoning: str = ""):
        """Record important decisions the user makes"""
        self.user_memory["decisions"].append({
            "topic": topic,
            "decision": decision,
            "reasoning": reasoning
        })
        self.save_memory()

    def get_context_for_prompt(self) -> str:
        """Build context string to inject into LLM prompts"""
        now = datetime.datetime.now()
        context_parts = [self.system_prompt]
        # The brain's training data stops around 2025. Without this it "knows" old facts (e.g. a game not released
        # yet) and argues with the user and with fresh web results.
        context_parts.append(
            f"\n\n## Right now\nToday is {now.strftime('%A %d %B %Y')}, {now.strftime('%H:%M')} (local time). "
            "This date is correct: never doubt it or call it 'the future'. Your training knowledge ends around 2025, "
            "so anything about 2025-2026 (releases, launches, prices, versions, news) may have changed since you "
            "learned it. When web results are given, they are from today: trust them over your memory. If you're "
            "unsure whether something has happened by now, say so and offer to search, instead of insisting it hasn't.")
        context_parts.append("\n\n## User Context Profile\n")
        context_parts.append(self.profile_summary)

        projects = self.user_memory.get("projects", {})
        active = {k: v for k, v in projects.items() if v.get("status") != "completed"}
        done = [k for k, v in projects.items() if v.get("status") == "completed"]

        context_parts.append(
            "\n\n## Current Projects — this list is the ONLY source of truth for what he is "
            "working on. Never mention a project that is not listed here."
        )
        if active:
            for name, data in active.items():
                line = f"- {name} (status: {data.get('status', 'active')})"
                if data.get("notes"):
                    line += f" — {data['notes']}"
                context_parts.append(line)
        else:
            context_parts.append("- (none recorded)")
        if done:
            context_parts.append(f"\nCompleted (do not list as current): {', '.join(done)}")

        facts = self.user_memory.get("facts", [])
        if facts:
            context_parts.append("\n\n## Things He Has Told You (remember these)")
            context_parts.extend(f"- {f}" for f in facts)

        return "\n".join(context_parts)

    def update_project_status(self, project_name: str, status: str, notes: str = ""):
        """Track project status for the user"""
        self.user_memory["projects"][project_name] = {
            "status": status,
            "notes": notes
        }
        self.save_memory()


# Global instance
butler_config = None


def get_butler_config():
    """Get or create global butler config instance"""
    global butler_config
    if butler_config is None:
        butler_config = ButlerConfig()
    return butler_config

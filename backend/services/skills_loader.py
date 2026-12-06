"""
Skills Loader - Load and manage Claude skills and scripts for local AI
Supports:
- JSON skill definitions
- Python scripts (.py files)
- Markdown documentation (for reference)
"""

import os
import json
import logging
import sys
import importlib.util
from pathlib import Path
from typing import Dict, List, Any

# Import markdown parser
try:
    from markdown_skills_parser import MarkdownSkillsParser
except ImportError:
    MarkdownSkillsParser = None

logger = logging.getLogger(__name__)


class SkillsLoader:
    """Load and manage available skills and scripts for the AI"""

    def __init__(self, skills_dir: str = None):
        r"""Initialize skills loader

        Args:
            skills_dir: Path to skills directory (default: F:\local_ai_system\skills)
        """
        self.skills_dir = Path(skills_dir) if skills_dir else Path(__file__).parent.parent.parent / "skills"
        self.skills = {}
        self.scripts = {}
        self.load_skills()

    def load_skills(self):
        """Load all available skills and scripts from directory"""
        if not self.skills_dir.exists():
            logger.info(f"Skills directory not found at {self.skills_dir}")
            logger.info("   Skills can be added as:")
            logger.info("   - .json files (skill definitions)")
            logger.info("   - .py files (Python scripts)")
            logger.info("   - .md files (documentation)")
            return

        # Load JSON skills
        json_files = list(self.skills_dir.glob("*.json"))
        for skill_file in json_files:
            try:
                with open(skill_file, 'r', encoding='utf-8') as f:
                    skill_data = json.load(f)
                    skill_name = skill_data.get("name", skill_file.stem)
                    self.skills[skill_name] = skill_data
                    logger.info(f"Loaded JSON skill: {skill_name}")
            except Exception as e:
                logger.error(f"Failed to load skill {skill_file.name}: {e}")

        # Load markdown skills (if parser available)
        if MarkdownSkillsParser:
            md_files = list(self.skills_dir.glob("*.md"))
            for md_file in md_files:
                try:
                    skill_data = MarkdownSkillsParser.parse_skill_md(str(md_file))
                    if skill_data and skill_data.get("name"):
                        # Only add if not already loaded from JSON
                        if skill_data["name"] not in self.skills:
                            self.skills[skill_data["name"]] = skill_data
                            logger.info(f"Loaded markdown skill: {skill_data['name']}")
                except Exception as e:
                    logger.error(f"Failed to load markdown skill {md_file.name}: {e}")

        # Load Python scripts
        py_files = list(self.skills_dir.glob("*.py"))
        for script_file in py_files:
            try:
                script_name = script_file.stem
                # Dynamically import the script
                spec = importlib.util.spec_from_file_location(script_name, script_file)
                module = importlib.util.module_from_spec(spec)
                sys.modules[script_name] = module
                spec.loader.exec_module(module)

                # Get available functions
                functions = [attr for attr in dir(module) if not attr.startswith("_") and callable(getattr(module, attr))]

                # Store script metadata
                self.scripts[script_name] = {
                    "type": "python_script",
                    "name": script_name,
                    "path": str(script_file),
                    "module": module,
                    "description": getattr(module, "__doc__", f"Python script: {script_name}"),
                    "functions": functions
                }
                logger.info(f"Loaded Python script: {script_name} ({len(functions)} functions)")
            except Exception as e:
                logger.error(f"Failed to load script {script_file.name}: {e}")

        if not json_files and not py_files:
            logger.info(f"No skills or scripts found in {self.skills_dir}")
        else:
            logger.info(f"Skills loaded: {len(self.skills)} JSON + {len(self.scripts)} Python scripts")

    def get_skill(self, name: str) -> Dict[str, Any]:
        """Get a specific skill by name

        Args:
            name: Skill name

        Returns:
            Skill data dictionary or None
        """
        return self.skills.get(name)

    def get_script(self, name: str) -> Dict[str, Any]:
        """Get a specific script by name

        Args:
            name: Script name

        Returns:
            Script data dictionary or None
        """
        return self.scripts.get(name)

    def call_script_function(self, script_name: str, function_name: str, *args, **kwargs):
        """Call a function from a loaded script

        Args:
            script_name: Name of the script
            function_name: Name of the function in that script
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Function result or None if not found
        """
        script = self.scripts.get(script_name)
        if not script:
            logger.error(f"Script not found: {script_name}")
            return None

        try:
            module = script["module"]
            func = getattr(module, function_name, None)
            if not func or not callable(func):
                logger.error(f"Function {function_name} not found in {script_name}")
                return None

            return func(*args, **kwargs)
        except Exception as e:
            logger.error(f"Error calling {script_name}.{function_name}: {e}")
            return None

    def list_skills(self) -> List[str]:
        """List all available skills

        Returns:
            List of skill names
        """
        return list(self.skills.keys())

    def list_scripts(self) -> List[str]:
        """List all available scripts

        Returns:
            List of script names
        """
        return list(self.scripts.keys())

    def list_all(self) -> Dict[str, List[str]]:
        """List all skills and scripts

        Returns:
            Dictionary with 'skills' and 'scripts' lists
        """
        return {
            "skills": self.list_skills(),
            "scripts": self.list_scripts()
        }

    def get_skills_context(self) -> str:
        """Get formatted context string with all available skills and scripts

        Returns:
            Formatted string describing available items
        """
        if not self.skills and not self.scripts:
            return "No skills or scripts available yet. Add them to F:\\local_ai_system\\skills\\ folder."

        context_parts = []

        if self.skills:
            context_parts.append("Available Skills:")
            for name, skill_data in self.skills.items():
                description = skill_data.get("description", "No description")
                context_parts.append(f"  - {name}: {description}")

        if self.scripts:
            context_parts.append("\nAvailable Scripts:")
            for name, script_data in self.scripts.items():
                desc = script_data.get("description", "")
                funcs = ", ".join(script_data.get("functions", []))
                context_parts.append(f"  - {name}: {desc}")
                if funcs:
                    context_parts.append(f"    Functions: {funcs}")

        return "\n".join(context_parts)

    def add_skill_from_zip(self, zip_path: str) -> bool:
        """Extract and load skills/scripts from a zip file

        Args:
            zip_path: Path to zip file containing skills

        Returns:
            True if successful, False otherwise
        """
        try:
            import zipfile

            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(self.skills_dir)

            logger.info(f"Extracted skills from {zip_path}")
            self.skills.clear()
            self.scripts.clear()
            self.load_skills()
            return True

        except Exception as e:
            logger.error(f"Failed to extract skills from zip: {e}")
            return False


# Global skills loader instance
_skills_loader = None


def get_skills_loader():
    """Get or create global skills loader instance"""
    global _skills_loader
    if _skills_loader is None:
        _skills_loader = SkillsLoader()
    return _skills_loader

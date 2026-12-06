"""
Markdown Skills Parser - Convert markdown skill files to JSON format
Parses .md files from your skills collection into Mandy-compatible skills
"""

import logging
import json
import re
from pathlib import Path
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


class MarkdownSkillsParser:
    """Parse markdown files containing skill definitions"""

    @staticmethod
    def parse_skill_md(md_file_path: str) -> Dict[str, Any]:
        """Parse a markdown skill file

        Expected markdown format:
        # Skill Name

        **Description:** One-line description

        **Category:** code|research|business|other

        **Instructions:**
        Detailed instructions for the LLM...
        Multi-line text explaining how to use this skill.

        **Examples:**
        - Input: "example query"
          Output: "example response"

        Args:
            md_file_path: Path to markdown file

        Returns:
            Dictionary with skill data
        """
        try:
            with open(md_file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            skill_data = {
                "name": "",
                "description": "",
                "category": "code",
                "version": "1.0",
                "instructions": "",
                "examples": []
            }

            # Extract title
            title_match = re.search(r'^#\s+(.+?)$', content, re.MULTILINE)
            if title_match:
                title = title_match.group(1).strip()
                skill_data["name"] = title.lower().replace(' ', '-')

            # Extract description
            desc_match = re.search(r'\*\*Description:\*\*\s+(.+?)(?=\n|$)', content, re.DOTALL)
            if desc_match:
                skill_data["description"] = desc_match.group(1).strip().split('\n')[0]

            # Extract category
            cat_match = re.search(r'\*\*Category:\*\*\s+(.+?)(?=\n|$)', content)
            if cat_match:
                skill_data["category"] = cat_match.group(1).strip().lower()

            # Extract instructions
            instr_match = re.search(
                r'\*\*Instructions:\*\*\s*\n\n(.*?)(?=\n\*\*|$)',
                content,
                re.DOTALL
            )
            if instr_match:
                skill_data["instructions"] = instr_match.group(1).strip()

            # Extract examples
            examples_match = re.search(
                r'\*\*Examples:\*\*\s*\n(.*?)(?=\n\*\*|$)',
                content,
                re.DOTALL
            )
            if examples_match:
                examples_text = examples_match.group(1)
                # Parse example pairs
                example_pairs = re.findall(
                    r'-\s*Input:\s*["\']?(.+?)["\']?\s*\n\s*Output:\s*["\']?(.+?)["\']?(?=\n|$)',
                    examples_text
                )
                skill_data["examples"] = [
                    {"input": inp.strip(), "output": out.strip()}
                    for inp, out in example_pairs
                ]

            logger.info(f"Parsed markdown skill: {skill_data['name']}")
            return skill_data

        except Exception as e:
            logger.error(f"Failed to parse markdown skill {md_file_path}: {e}")
            return None

    @staticmethod
    def parse_all_md_skills(md_directory: str) -> Dict[str, Dict[str, Any]]:
        """Parse all markdown files in a directory

        Args:
            md_directory: Path to directory containing .md skill files

        Returns:
            Dictionary of skill_name -> skill_data
        """
        md_dir = Path(md_directory)
        skills = {}

        if not md_dir.exists():
            logger.warning(f"Directory not found: {md_directory}")
            return skills

        md_files = list(md_dir.glob("*.md"))
        logger.info(f"Found {len(md_files)} markdown files in {md_directory}")

        for md_file in md_files:
            skill_data = MarkdownSkillsParser.parse_skill_md(str(md_file))
            if skill_data and skill_data.get("name"):
                skills[skill_data["name"]] = skill_data

        return skills

    @staticmethod
    def save_as_json(skill_data: Dict[str, Any], output_path: str) -> bool:
        """Save parsed skill as JSON file

        Args:
            skill_data: Skill dictionary
            output_path: Path to save JSON file

        Returns:
            True if successful
        """
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(skill_data, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved skill to {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save skill: {e}")
            return False

    @staticmethod
    def convert_md_to_json(md_file: str, output_dir: str = None) -> str:
        """Convert markdown skill file to JSON

        Args:
            md_file: Path to markdown skill file
            output_dir: Output directory (default: same as input)

        Returns:
            Path to saved JSON file or None
        """
        md_path = Path(md_file)
        skill_data = MarkdownSkillsParser.parse_skill_md(md_file)

        if not skill_data:
            return None

        # Determine output path
        if output_dir is None:
            output_dir = md_path.parent

        output_path = Path(output_dir) / f"{skill_data['name']}.json"

        if MarkdownSkillsParser.save_as_json(skill_data, str(output_path)):
            return str(output_path)

        return None

    @staticmethod
    def batch_convert_md_to_json(md_directory: str, output_directory: str = None) -> List[str]:
        """Convert all markdown skills to JSON

        Args:
            md_directory: Input directory with .md files
            output_directory: Output directory (default: input directory)

        Returns:
            List of created JSON file paths
        """
        output_dir = output_directory or md_directory
        created_files = []

        skills = MarkdownSkillsParser.parse_all_md_skills(md_directory)

        for skill_name, skill_data in skills.items():
            output_path = Path(output_dir) / f"{skill_name}.json"
            if MarkdownSkillsParser.save_as_json(skill_data, str(output_path)):
                created_files.append(str(output_path))

        logger.info(f"Converted {len(created_files)} markdown skills to JSON")
        return created_files


def parse_skills_from_md(md_folder: str) -> Dict[str, Dict[str, Any]]:
    """Convenience function - parse all skills from markdown folder

    Args:
        md_folder: Path to folder containing .md skill files

    Returns:
        Dictionary of parsed skills
    """
    return MarkdownSkillsParser.parse_all_md_skills(md_folder)

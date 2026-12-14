#!/usr/bin/env python3
"""Diagnostic check for Mandy backend"""

import sys
import traceback

print("=" * 60)
print("BACKEND DIAGNOSTIC CHECK")
print("=" * 60)
print()

# Test imports
print("TEST 1: Checking core imports...")
try:
    from fastapi import FastAPI
    print("✅ FastAPI imported")
except Exception as e:
    print(f"❌ FastAPI import failed: {e}")
    traceback.print_exc()

try:
    import uvicorn
    print("✅ Uvicorn imported")
except Exception as e:
    print(f"❌ Uvicorn import failed: {e}")

print()
print("TEST 2: Checking service imports...")
sys.path.insert(0, ".")

try:
    from services import code_index
    print("✅ Code index (semantic search) imported")
except Exception as e:
    print(f"❌ Code index import failed: {e}")
    traceback.print_exc()

try:
    from services.llm_service import LLMService
    print("✅ LLM Service imported")
except Exception as e:
    print(f"❌ LLM Service import failed: {e}")
    traceback.print_exc()

try:
    from butler_config import get_butler_config
    print("✅ Butler Config imported")
except Exception as e:
    print(f"❌ Butler Config import failed: {e}")
    traceback.print_exc()

try:
    from services.skills_loader import get_skills_loader
    print("✅ Skills Loader imported")
except Exception as e:
    print(f"❌ Skills Loader import failed: {e}")
    traceback.print_exc()

print()
print("TEST 3: Loading skills...")
try:
    loader = get_skills_loader()
    skills = loader.list_all()
    print(f"✅ Skills loaded: {len(skills['skills'])} skills, {len(skills['scripts'])} scripts")
except Exception as e:
    print(f"❌ Skills loading failed: {e}")
    traceback.print_exc()

print()
print("TEST 4: Loading butler config...")
try:
    butler = get_butler_config()
    print(f"✅ Butler config loaded")
    print(f"   Profile length: {len(butler.profile_summary)} chars")
    print(f"   System prompt length: {len(butler.system_prompt)} chars")
except Exception as e:
    print(f"❌ Butler config failed: {e}")
    traceback.print_exc()

print()
print("=" * 60)
print("All diagnostic checks complete!")
print("=" * 60)

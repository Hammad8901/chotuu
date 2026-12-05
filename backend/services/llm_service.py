"""LLM Service - Qwen 14B inference via Ollama"""

import asyncio
import requests
import json
import logging
import threading
from typing import AsyncGenerator, List, Dict

logger = logging.getLogger(__name__)

class LLMService:
    """Manage Qwen 14B inference via Ollama"""

    def __init__(self, ollama_url: str = "http://localhost:11434"):
        self.ollama_url = ollama_url
        self.model = "qwen2.5-coder:14b"
        logger.info(f"🤖 LLM Service initialized - Model: {self.model}")

    def test_connection(self):
        """Test connection to Ollama"""
        try:
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get('models', [])
                model_names = [m.get('name', '') for m in models]
                logger.info(f"✅ Ollama connected! Available models: {model_names}")

                # Check if Qwen is available
                if any('qwen' in m.lower() for m in model_names):
                    logger.info("✅ Qwen model found!")
                else:
                    logger.warning("⚠️ Qwen model not found. Available:", model_names)
            else:
                raise Exception(f"Ollama returned {response.status_code}")
        except Exception as e:
            raise Exception(f"Failed to connect to Ollama at {self.ollama_url}: {e}")

    async def generate_streaming(
        self,
        message: str,
        context: List[Dict],
        temperature: float = 0.7
    ) -> AsyncGenerator[str, None]:
        """Generate response with streaming"""

        # Format context
        context_str = self._format_context(context)

        # Build prompt
        system_prompt = """You are an expert code analysis AI assistant.
Answer questions about code clearly and concisely.
When referencing code, explain it step-by-step."""

        full_prompt = f"""{system_prompt}

Code Context:
{context_str}

User Question: {message}

Answer:"""

        try:
            # Request to Ollama
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": full_prompt,
                    "stream": True,
                    "temperature": 0.6,
                    "top_p": 0.85,
                    "num_predict": 500,  # Limit output to 500 tokens (prevent repetition loops)
                },
                stream=True,
                timeout=300
            )

            response.raise_for_status()

            # Stream tokens directly - let backend handle deduplication
            for line in response.iter_lines():
                if line:
                    try:
                        chunk = json.loads(line)
                        token = chunk.get('response', '')
                        if token:
                            yield token
                    except json.JSONDecodeError:
                        continue

        except requests.exceptions.ConnectionError:
            logger.error("❌ Cannot connect to Ollama. Make sure it's running: ollama serve")
            yield "\n❌ **Error:** Ollama is not running. Start it with: `ollama serve`\n"
        except Exception as e:
            logger.error(f"❌ LLM generation error: {e}")
            yield f"\n❌ **Error:** {str(e)}\n"

    async def chat_streaming(
        self,
        system_prompt: str,
        history: List[Dict],
        message: str,
        temperature: float = 0.6,
    ) -> AsyncGenerator[str, None]:
        """Stream a reply via /api/chat. The HTTP stream is read in a worker thread so the event loop stays
        free; closing this generator (aclose) cancels the request, which makes Ollama stop generating."""
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": message})

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        finished = object()
        cancelled = threading.Event()

        def emit(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        def worker():
            try:
                with requests.post(
                    f"{self.ollama_url}/api/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "stream": True,
                        # Sampling params are only honoured inside "options"
                        "options": {"temperature": temperature, "top_p": 0.9, "repeat_penalty": 1.1, "num_ctx": 8192},
                    },
                    stream=True,
                    timeout=300,
                ) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if cancelled.is_set():
                            return
                        if not line:
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        token = chunk.get("message", {}).get("content", "")
                        if token:
                            emit(token)
                        if chunk.get("done"):
                            return
            except requests.exceptions.ConnectionError:
                logger.error("❌ Cannot connect to Ollama. Make sure it's running: ollama serve")
                emit("\n❌ **Error:** Ollama is not running. Start it with: `ollama serve`\n")
            except Exception as e:
                logger.error(f"❌ LLM chat error: {e}")
                emit(f"\n❌ **Error:** {str(e)}\n")
            finally:
                emit(finished)

        threading.Thread(target=worker, daemon=True).start()
        try:
            while True:
                item = await queue.get()
                if item is finished:
                    return
                yield item
        finally:
            cancelled.set()

    def generate_json(self, system_prompt: str, user_prompt: str) -> Dict:
        """Non-streamed call constrained to JSON output; returns {} on any failure"""
        try:
            response = requests.post(
                f"{self.ollama_url}/api/chat",
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
                },
                timeout=120,
            )
            response.raise_for_status()
            content = response.json().get("message", {}).get("content", "")
            return json.loads(content) if content else {}
        except Exception as e:
            logger.warning(f"⚠️  JSON generation failed: {e}")
            return {}

    def _format_context(self, context: List[Dict]) -> str:
        """Format code context for prompt"""
        if not context:
            return "(No specific code context found)"

        formatted = "Related code snippets found:\n"
        for i, item in enumerate(context[:5], 1):  # Top 5
            formatted += f"\n{i}. **{item.get('name', 'Unknown')}** (from {item.get('file', 'unknown')})\n"
            formatted += f"   Type: {item.get('type', 'unknown')}\n"

        return formatted

    def cleanup(self):
        """Cleanup when shutting down"""
        logger.info("🛑 LLM Service shutting down")

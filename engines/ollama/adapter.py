"""Ollama local LLM adapter for lyrics, scripts, song blueprints, prompt enhancement, and translation."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional


class OllamaAdapter:
    """Client for local Ollama API with automatic service start and explicit VRAM unload."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")
        self._managed_proc: Optional[subprocess.Popen] = None

    @staticmethod
    def find_ollama_binary() -> Optional[str]:
        found = shutil.which("ollama")
        if found:
            return found
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        return str(candidate) if candidate.is_file() else None

    def is_running(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/api/tags", timeout=2.0) as resp:
                return resp.status == 200
        except Exception:
            return False

    def ensure_running(self, timeout_sec: float = 15.0) -> bool:
        if self.is_running():
            return True
        bin_path = self.find_ollama_binary()
        if not bin_path:
            return False
        env = os.environ.copy()
        env.setdefault("OLLAMA_VULKAN", "0")
        kwargs: Dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": env}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        self._managed_proc = subprocess.Popen([bin_path, "serve"], **kwargs)
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if self.is_running():
                return True
            time.sleep(0.5)
        return False

    def list_models(self) -> List[Dict[str, Any]]:
        if not self.ensure_running():
            return []
        for _ in range(3):
            try:
                with urllib.request.urlopen(f"{self.base_url}/api/tags", timeout=5.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    models = data.get("models") or []
                    if models:
                        return models
            except Exception:
                pass
            time.sleep(0.5)
        return []

    def select_default_model(self, preferred: Optional[str] = None) -> Optional[str]:
        models = self.list_models()
        names = [m.get("name") for m in models if m.get("name")]
        if preferred and preferred in names:
            return preferred
        for candidate in ("qwen2.5:3b", "qwen2.5:7b", "llama3.2:3b", "qwen3:4b"):
            if candidate in names:
                return candidate
        return names[0] if names else None

    def unload_all(self) -> List[str]:
        unloaded: List[str] = []
        if not self.is_running():
            return unloaded
        try:
            with urllib.request.urlopen(f"{self.base_url}/api/ps", timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("models") or []:
                name = m.get("name") or m.get("model")
                if not name:
                    continue
                req = urllib.request.Request(
                    f"{self.base_url}/api/generate",
                    data=json.dumps({"model": name, "keep_alive": 0}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5.0):
                    unloaded.append(name)
        except Exception:
            pass
        return unloaded

    def generate_text(
        self,
        prompt: str,
        system_prompt: str = "",
        model: Optional[str] = None,
        temperature: float = 0.75,
        unload_after: bool = True,
    ) -> Dict[str, Any]:
        if not self.ensure_running():
            raise RuntimeError("Ollama service is unavailable. Ensure Ollama is installed and running.")
        chosen = self.select_default_model(model)
        if not chosen:
            raise RuntimeError("No Ollama models installed. Pull a model like 'ollama pull qwen2.5:3b'.")

        body: Dict[str, Any] = {
            "model": chosen,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if system_prompt:
            body["system"] = system_prompt
        if unload_after:
            body["keep_alive"] = 0

        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {"model": chosen, "text": (data.get("response") or "").strip(), "done": bool(data.get("done", True))}

    def generate_song_blueprint(
        self,
        description: str,
        language: str = "hi",
        genre: str = "romantic",
        mood: str = "emotional",
        structure: Optional[List[str]] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        sections = structure or ["intro", "verse", "pre-chorus", "chorus", "verse", "bridge", "chorus", "outro"]
        sec_str = ", ".join(f"[{s}]" for s in sections)
        sys_msg = (
            "You are a professional bilingual music producer and lyricist for Hindi, Punjabi, Hinglish, and English songs. "
            "Always respond with valid JSON ONLY containing keys: title, style_prompt, bpm, key_scale, instruments, lyrics. "
            "In lyrics, include structural tags like [verse], [chorus], [bridge], [outro] and original poetic lines."
        )
        user_msg = (
            f"Create an original song blueprint for: {description}\n"
            f"Target language: {language}\nGenre: {genre}\nMood: {mood}\n"
            f"Required song structure tags: {sec_str}\n"
            "Return JSON only without markdown fences."
        )
        res = self.generate_text(user_msg, system_prompt=sys_msg, model=model, unload_after=True)
        raw = res["text"]
        # Strip optional markdown fence
        if "```" in raw:
            raw = raw.split("```", 2)[1]
            if raw.lstrip().startswith("json"):
                raw = raw.lstrip()[4:]
            raw = raw.rsplit("```", 1)[0].strip()
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {
                "title": description[:60].strip().title(),
                "style_prompt": f"{mood} {genre} song, rich instrumentation, expressive {language} vocals",
                "bpm": 92,
                "key_scale": "C Minor",
                "instruments": ["piano", "acoustic guitar", "strings", "drums"],
                "lyrics": res["text"],
            }
        parsed["llm_model"] = res["model"]
        return parsed

    def translate_text(
        self,
        text: str,
        source_language: str,
        target_language: str,
        model: Optional[str] = None,
    ) -> str:
        sys_msg = (
            f"Translate accurately from {source_language} to {target_language} preserving natural rhythm, "
            "emotional tone, and concise spoken timing for dubbing/voiceover. Return ONLY the translated text."
        )
        res = self.generate_text(text, system_prompt=sys_msg, model=model, temperature=0.3, unload_after=True)
        return res["text"]

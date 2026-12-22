"""Claude Haiku 5.5 for the pricing step's AI reads (dry-run branch pricing/dryrun-round2, 19 Dec 2026 - never merged
without Rai's go).

PRICING_AI_PROVIDER=haiku points the pricing step's two AI uses at Haiku: the text reader (pricing_step._ai_call) and
the fee-picture reader (pricing_step._vision_read -> vision.extract_pricing_from_images). Nothing else in the scraper
changes model. The adapter takes the production OpenAI-style request (text, or text + data-URL pictures) and returns an
OpenAI-shaped reply, so the code that reads the answer (prompt, JSON parsing, on-page checks) is unchanged. Tested
read-only against NVIDIA on 18-19 Dec (tools/ai_model_compare.py on the test branch claude/project-thread-wp7t5b).

Key: ANTHROPIC_API_KEY (the workflow passes secrets.ANTHROPIC_API_KEY or secrets.CLAUDE_API_KEY under that name)."""
from __future__ import annotations

import os
import re
import threading
from contextlib import contextmanager
from typing import Any, Optional

HAIKU = "claude-haiku-5-5"
_LOCK = threading.RLock()


def enabled() -> bool:
    return (os.environ.get("PRICING_AI_PROVIDER") or "").strip().lower() == "haiku"


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class HaikuAsOpenAI:
    """client.chat.completions.create(...) in, OpenAI-shaped reply out, answered by Claude Haiku 5.5."""

    def __init__(self, client: Any = None):
        if client is None:
            import anthropic
            client = anthropic.Anthropic(max_retries=2)
        self._client = client
        self.chat = self
        self.completions = self

    @staticmethod
    def _content(content):
        if isinstance(content, str):
            return content
        out = []
        for part in content:
            if part.get("type") == "text":
                out.append({"type": "text", "text": part["text"]})
            elif part.get("type") == "image_url":
                url = part["image_url"]["url"]
                m = re.match(r"data:([^;]+);base64,(.*)", url, re.S)
                if m:
                    out.append({"type": "image", "source": {"type": "base64", "media_type": m.group(1),
                                                            "data": m.group(2)}})
                else:
                    out.append({"type": "image", "source": {"type": "url", "url": url}})
        return out

    def create(self, *, model: Optional[str] = None, messages, max_tokens: int = 3000, timeout: Optional[float] = None,
               **_ignored):
        # temperature / extra_body (NVIDIA's thinking switch) are not sent: Haiku 5.5 refuses a non-default
        # temperature; low effort = least thinking, cheapest (as in the 18-19 Dec comparison)
        msgs = [{"role": m["role"], "content": self._content(m["content"])} for m in messages]
        client = self._client.with_options(timeout=timeout or 120.0)
        r = client.messages.create(model=HAIKU, max_tokens=max(int(max_tokens or 0), 8000), messages=msgs,
                                   output_config={"effort": "low"})
        text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        return _Obj(choices=[_Obj(message=_Obj(content=text), finish_reason=r.stop_reason)])


_ADAPTER: list = [None]


def adapter() -> HaikuAsOpenAI:
    with _LOCK:
        if _ADAPTER[0] is None:
            _ADAPTER[0] = HaikuAsOpenAI()
        return _ADAPTER[0]


@contextmanager
def vision_on_haiku():
    """Inside: vision.extract_pricing_from_images (and anything else using vision's client + the 'vision' chain) is
    answered by Haiku. Restored on exit; one at a time."""
    import llm_client
    import vision
    with _LOCK:
        old_client, old_chain = vision._client, list(llm_client._CHAINS["vision"])
        old_idx = llm_client._current_index["vision"]
        vision._client = adapter()
        llm_client._CHAINS["vision"] = [HAIKU]
        llm_client._current_index["vision"] = 0
        try:
            yield
        finally:
            vision._client = old_client
            llm_client._CHAINS["vision"] = old_chain
            llm_client._current_index["vision"] = old_idx

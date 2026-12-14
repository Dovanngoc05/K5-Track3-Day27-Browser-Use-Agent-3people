"""Mô-đun [5] — Nén & tổ chức ngữ cảnh gửi cho LLM ở mỗi bước (`harness/agent/compress_context.py`)."""
from __future__ import annotations

from typing import Any, Mapping
import json
import re

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    """Compact JSON formatting while preserving delegation, evidence, current refs and context."""
    def compact(match):
        try:
            value = json.loads(match.group(0))
        except ValueError:
            return match.group(0)
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    prompt = re.sub(r"(?m)^\{\n.*?^\}|^\[\n.*?^\]", compact, default_prompt, flags=re.S)
    prompt = "\n".join(line.rstrip() for line in prompt.splitlines())
    return prompt if prompt.strip() and len(prompt) <= 60_000 else default_prompt

"""Mô-đun [6] — Vòng suy luận 1 bước gọi LLM thật có đo lường (`harness/agent/agent_loop.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping
import json

from harness.runtime.types import Snapshot, StepContext
from harness.agent.cashier_policy import cashier_action
from harness.agent.library_policy import library_action


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    """Request one metered action, retry malformed JSON once, and hand OTP to the owner."""
    otp = next((r for r in snapshot.get("refs", []) if r.get("autocomplete") == "one-time-code"), None)
    if otp:
        return {"type": "request_handoff", "ref": otp["ref"], "reason": "Chủ thẻ nhập và gửi OTP"}
    if route.get("context_id") == "thu_ngan":
        proposed = cashier_action(snapshot, ctx)
        if proposed is not None:
            return proposed
    if route.get("context_id") == "muc_luc":
        proposed = library_action(snapshot, ctx)
        if proposed is not None:
            return proposed
    sys_p = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    send_img = bool(route.get("send_image", False) and not route.get("use_visual_decision", False))
    allowed = {"click_ref", "fill_ref", "select_ref", "check_ref", "navigate", "visual_triage_shelf",
               "set_lock_wheels", "request_handoff", "handoff", "read_orders", "upgrade_model", "wait", "done"}
    for attempt in range(2):
        resp = llm_tools["call_chat"](
            system_prompt=sys_p, user_text=user_text,
            model=str(route.get("model") or ""),
            reasoning_effort=str(route.get("reasoning_effort") or "default"),
            max_output_tokens=route.get("max_output_tokens"),
            temperature=route.get("temperature"), send_image=send_img,
        )
        parsed = resp.get("parsed") if isinstance(resp, Mapping) else None
        if not isinstance(parsed, Mapping) and isinstance(resp, Mapping):
            raw = str(resp.get("text") or "").strip()
            if raw.startswith("```"):
                raw = "\n".join(raw.splitlines()[1:-1])
            try:
                parsed = json.loads(raw)
            except (ValueError, TypeError):
                parsed = None
        if isinstance(parsed, Mapping) and parsed.get("type") in allowed:
            if parsed.get("type") == "done" and snapshot.get("refs"):
                return {"type": "upgrade_model", "reason": "Giao diện còn công việc; chưa có bằng chứng hoàn thành"}
            return {k: v for k, v in parsed.items() if not str(k).startswith("_")}
        user_text += "\nPhản hồi trước sai định dạng. Chỉ trả một đối tượng JSON hành động theo giao thức, dùng ref hiện tại."
    return {"type": "wait", "reason": "Hai phản hồi không hợp lệ; quan sát lại trước khi thao tác"}

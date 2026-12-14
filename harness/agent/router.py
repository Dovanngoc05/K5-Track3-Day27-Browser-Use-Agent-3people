"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Route by semantic UI context and risk; enable visual triage for image shelves."""
    refs = snapshot.get("refs") or []
    img_refs = [r for r in refs if r.get("role") == "img"]
    has_alert = bool(snapshot.get("alerts"))
    has_otp_input = any(r.get("autocomplete") == "one-time-code" for r in refs)
    failures = int(ctx.get("consecutive_failures") or 0)
    upgrade_requested = bool(ctx.get("weak_requested_upgrade"))

    visual = len(img_refs) >= 1
    # Door labels mention the next room; they do not identify the current task.
    heading = str(snapshot.get("text") or "").splitlines()
    names = [str(r.get("name", "")) for r in refs
             if not str(r.get("name", "")).casefold().startswith(("cửa", "cổng"))]
    text = ((heading[0] if heading else "") + " " + " ".join(names)).casefold()
    if any(k in text for k in ("thu ngân", "nhận cọc", "khay ví", "nguồn ví")) or has_otp_input:
        context = "thu_ngan"
    elif any(k in text for k in ("khí áp", "quy chế", "bao gói", "hồ sơ vật phẩm")):
        context = "khi_ap"
    elif visual or any(k in text for k in ("kệ", "hộp khóa", "ngăn thẻ", "ấn bản", "mục lục")):
        context = "muc_luc"
    elif any(k in text for k in ("thành viên", "kiểm thẻ", "mật khẩu")):
        context = "tien_sanh"
    else:
        context = None
    high_risk = has_alert or failures >= 2 or upgrade_requested or context in ("khi_ap", "muc_luc")
    model = "gemini-2.5-flash" if visual else ("gemini-3.5-flash-lite" if high_risk else cheapest_chat_model())

    return {
        "model": model,
        "reasoning_effort": "low",
        "max_output_tokens": 2048,
        "temperature": None,
        "send_image": visual,
        "use_visual_decision": visual,
        "context_id": context,
        "subgoal": "",
        "reason": "Định tuyến theo cấu trúc giao diện và rủi ro hiện tại",
    }

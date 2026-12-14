"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract evidenced durable facts and invalidate transient form state after page events."""
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)



    receiver = re.search(r"Tài khoản nhận cọc[^\n:]*[:\n]\s*(TK-[\w-]+?)(?=Copy\b|\s|$)", text, re.I)
    amount = re.search(r"Mức cọc quy định\s*:?\s*([\d][\d.,\s]*)(?:đ|VND)", text, re.I)
    digit = re.search(r"Ngăn kệ số\s*:?\s*(\d)", text, re.I)
    for key, match in (("wallet_receiver", receiver), ("deposit_amount", amount), ("drawer_digit", digit)):
        if match:
            value = match.group(1).strip()
            _put_verified(memory, key, value, durability="durable", channel="dom_text", step=step, exact_text=match.group(0))
            memory[key] = value

    stamps = re.findall(r"\bLC-\d+\b", text, re.I)
    unlocked = re.search(r"(?:hộp khóa đồng|ổ khóa đồng|khóa đồng)[^\n.]*?(?:đã mở|mở khóa thành công)",
                         text + "\n" + "\n".join(statuses), re.I)
    locked = re.search(r"(?:đang khóa|chưa mở khóa)", text, re.I)
    carried = re.search(r"Ấn bản đang cầm\s*:?\s*(LC-\d+)", text, re.I)
    if stamps:
        stamp = carried.group(1) if carried else stamps[-1]
        # Payment options and unrelated page prose never authenticate a stamp.
        if carried or (unlocked and not locked):
            _put_verified(memory, "selected_stamp", stamp, durability="durable", channel="dom_text", step=step, exact_text=stamp)
            memory["selected_stamp"] = stamp
            memory["unverified_hypotheses"][:] = [e for e in memory["unverified_hypotheses"]
                                                   if not isinstance(e, dict) or e.get("value") != stamp]
        elif re.search(r"(?:gáy sách|mã tem:|cận cảnh ấn bản)", text, re.I):
            _put_unverified(memory, "selected_stamp", stamp, step=step, exact_text=stamp)
            memory["unverified_hypotheses"][-1]["evidence"]["room"] = text.splitlines()[0]

    # A successful unlock can navigate immediately, before another DOM capture.
    # The immutable progress log supplies confirmation of that candidate's room.
    completed = (memory.get("progress_log") or {}).get("rooms_completed") or []
    for candidate in list(memory["unverified_hypotheses"]):
        if not isinstance(candidate, dict) or candidate.get("key") != "selected_stamp":
            continue
        source_room = (candidate.get("evidence") or {}).get("room")
        if source_room and source_room in completed:
            stamp = str(candidate["value"])
            _put_verified(memory, "selected_stamp", stamp, durability="durable", channel="action_result", step=step)
            memory["verified_facts"]["selected_stamp"]["evidence"]["room"] = source_room
            memory["selected_stamp"] = stamp
            memory["unverified_hypotheses"].remove(candidate)

    if events["room_changed"]:
        memory["_form_dirty"] = False
    if events["alert_appeared"] or events["form_rebuilt"] or any(r.get("aria_invalid") for r in refs):
        for entry in memory["verified_facts"].values():
            if isinstance(entry, dict) and entry.get("durability") == "ephemeral":
                entry["status"] = "needs_reverify"
        if any(re.search(r"(?:mã tem|tài khoản nhận|số tiền)", str(r.get("name", "")), re.I) for r in refs):
            memory["_form_dirty"] = True
            memory["_form_invalidated_step"] = step
    form = (ctx or {}).get("form_values") or {}
    required = ["artifact_stamp", "receiver", "amount"]
    if any("nguồn ví" in str(r.get("name", "")).casefold() for r in refs):
        required.append("wallet_source")
    if any(r.get("role") == "checkbox" for r in refs):
        required.append("return_pledge")
    refilled = any("đã điền lại đầy đủ" in s.casefold() for s in statuses)
    if not events["form_rebuilt"] and not events["alert_appeared"]:
        if refilled or ((ctx or {}).get("last_submit_decision") == "FIX_FORM_AND_RESUBMIT"
                        and all(form.get(k) for k in required)):
            memory["_form_dirty"] = False
    return memory

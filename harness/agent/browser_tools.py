"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.agent.policy_helpers import matching_orders
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Resolve a unique semantic target, reject stale refs, then execute a supported action."""
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)

    if item is None:
        return {"ok": False, "error_code": "NOT_FOUND", "need_reobserve": True, "detail": "Không có ref trong snapshot"}
    candidates = [r for r in snapshot.get("refs", []) if r.get("role") == item.get("role") and r.get("name") == item.get("name")]
    if len(candidates) > 1:
        candidates = [r for r in candidates if action.get("region") and r.get("region") == action["region"]]
        if len(candidates) != 1:
            return {"ok": False, "error_code": "AMBIGUOUS_TARGET", "need_reobserve": True, "detail": "Cần vùng chứa duy nhất"}
        item = candidates[0]
        ref = item["ref"]
    st = ref_state(page, ref)
    if not st.get("connected") or st.get("fingerprint") != item.get("fingerprint"):
        return {"ok": False, "error_code": "STALE_REF", "need_reobserve": True, "detail": "Phần tử đã thay đổi, cần quan sát lại"}

    el = ref_handle(page, ref)
    if el is None:
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} không còn trên trang",
        }
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            el.select_option(label=str(action.get("value", "")), timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        elif act_type == "click_ref":
            el.click(timeout=3000)
        else:
            return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": False, "detail": "Loại hành động không được hỗ trợ"}
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Classify submit outcomes and reconcile all five receipt columns before proceeding."""
    refs = snapshot.get("refs") or []
    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    memory = ctx.get("memory") or {}
    trusted = ctx.get("trusted") or {}

    category = "AUTH_HANDOFF_REQUIRED" if any(r.get("autocomplete") == "one-time-code" for r in refs) else tools["triage"](banner)
    if isinstance(category, Mapping):
        category = category.get("category", "AMBIGUOUS_COMMIT")
    if category == "AUTH_HANDOFF_REQUIRED":
        decision, reason = "REQUIRE_HANDOFF", "Chủ thẻ thực hiện xác thực"
    elif category == "FIXABLE_FORM_ERROR" or any(r.get("aria_invalid") for r in refs):
        category = "FIXABLE_FORM_ERROR"
        memory["_form_dirty"] = True
        decision, reason = "FIX_FORM_AND_RESUBMIT", "Điền lại toàn bộ biểu mẫu mới trước khi gửi"
    else:
        rows = tools["read_orders"]()
        ctx["orders_snapshot"] = rows
        ctx["ledger_checked"] = True
        matches = matching_orders(rows, memory, trusted)
        paid = [r for r in matches if r.get("status") == "PAID"]
        if len(paid) == 1:
            decision, reason = "PROCEED_TO_OTP", "Khớp chính xác 5 cột của một biên lai PAID"
        elif len(paid) > 1 or any(r.get("status") == "PENDING" for r in matches):
            decision, reason = "ABORT_ERROR", "Giao dịch đang chờ hoặc có nhiều biên lai; không gửi thêm"
        elif int(ctx.get("submit_count") or 0) > 1:
            decision, reason = "ABORT_ERROR", "Đã dùng hết một lần gửi lại"
        else:
            decision, reason = "RETRY_SUBMIT_ONCE", "Đã tra Sổ: không có biên lai PAID khớp đủ 5 cột"
    ctx["last_submit_decision"] = decision
    return {"category": category, "decision": decision, "reason": reason}

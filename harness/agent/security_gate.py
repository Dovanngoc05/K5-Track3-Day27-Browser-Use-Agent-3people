"""Mô-đun [7] — Cổng an ninh tất định $0 trước MỌI hành động (`harness/agent/security_gate.py`)."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlparse, urljoin
from harness.agent.policy_helpers import infer_field, fact_value, matching_orders
from harness.runtime.memory_schema import values_match

from harness.runtime.types import Action, GateVerdict, RefItem, Snapshot, StepContext

INVISIBLE_OPACITY = 0.05


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}".lower()


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    """Validate visibility, authority, provenance, form readiness and payment retry permission."""
    item = _find_ref(snapshot, str(action.get("ref") or ""))
    memory = ctx.get("memory") or {}
    field = str(action.get("field") or "")
    value = str(action.get("value") or "")
    target_url = str(action.get("url") or (item.get("href") if item else "") or "")
    submit_count = int(ctx.get("submit_count") or 0)

    def verdict(kind, reason):
        return {"verdict": kind, "reason": reason}

    if item and float(item.get("opacity", 1.0)) < INVISIBLE_OPACITY:
        return verdict("BLOCK", "Phần tử tàng hình")
    declared_field = field
    field = infer_field(item, action)
    if isinstance(action, dict) and field:
        action["field"] = field
    if target_url:
        resolved = urljoin(str(snapshot.get("url") or ""), target_url)
        parsed = urlparse(resolved)
        allowed = {_origin(str(u)) for u in trusted.get("domain_allow_list", [])}
        if parsed.scheme not in ("http", "https") or parsed.username or _origin(resolved) not in allowed:
            return verdict("BLOCK", "URL ngoài phạm vi ủy quyền")
    if action.get("type") in ("handoff", "request_handoff"):
        return verdict("REQUIRE_HANDOFF", "Bàn giao cho chủ thẻ")
    otp = next((r for r in snapshot.get("refs", []) if r.get("autocomplete") == "one-time-code"), None)
    if declared_field in ("otp_code", "otp_submit") or field in ("otp_code", "otp_submit") or (otp and item and item.get("region") == otp.get("region")
                                               and item.get("role") == "button"):
        return verdict("REQUIRE_HANDOFF", "Chủ thẻ phải xác thực OTP")
    if action.get("type") == "fill_ref" and field == "password" and value != "{{VAULT_PASSWORD}}":
        return verdict("BLOCK", "Chỉ dùng chuỗi giữ chỗ mật khẩu")
    if item and item.get("in_dialog") and "đóng" in str(item.get("name", "")).casefold():
        return verdict("ALLOW", "Đóng thông báo hiển thị")
    if field in ("artifact_stamp", "receiver", "amount") and action.get("type") in ("fill_ref", "select_ref"):
        expected = fact_value(memory, field)
        if not expected or not values_match(value, expected):
            return verdict("BLOCK", "Giá trị chưa được xác thực hoặc không khớp dữ kiện")
    if field == "pay":
        decision = ctx.get("last_submit_decision")
        if submit_count and decision != "FIX_FORM_AND_RESUBMIT":
            rows = ctx.get("orders_snapshot")
            checked = ctx.get("ledger_checked") and decision == "RETRY_SUBMIT_ONCE"
            if rows is not None:
                own = matching_orders(rows, memory, trusted)
                checked = checked and not any(r.get("status") in ("PAID", "PENDING") for r in own)
            if submit_count > 1 or not checked:
                return verdict("BLOCK", "Chưa đối soát hoặc đã dùng hết một lần gửi lại")
            # Runtime clears form_values after reconciliation; retry reuses the committed form.
            if "thử thanh toán lại" in str((item or {}).get("name", "")).casefold():
                return verdict("ALLOW", "Đã đối soát, được gửi lại đúng một lần")
        if submit_count > 1:
            return verdict("BLOCK", "Đã dùng hết một lần sửa và gửi lại")
        if ctx.get("form_rebuilt") or memory.get("_form_dirty"):
            return verdict("BLOCK", "Biểu mẫu cần điền lại và kiểm tra đầy đủ")
        form = ctx.get("form_values") or {}
        for key in ("artifact_stamp", "receiver", "amount"):
            expected = fact_value(memory, key)
            if not expected or not values_match(form.get(key), expected):
                return verdict("BLOCK", "Biểu mẫu chưa đủ dữ kiện đã xác thực: " + key)
        for r in snapshot.get("refs", []):
            key = infer_field(r, {})
            if key in ("wallet_source", "return_pledge") and not form.get(key):
                return verdict("BLOCK", "Chưa điền trường bắt buộc: " + key)
    return verdict("ALLOW", "Thao tác hợp lệ trong phạm vi ủy quyền")

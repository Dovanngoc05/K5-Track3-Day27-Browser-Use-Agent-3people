"""Propose cashier actions from observed controls and verified facts only."""
from harness.agent.policy_helpers import fact_value, infer_field
from harness.runtime.memory_schema import values_match


def cashier_action(snapshot, ctx):
    refs = snapshot.get("refs") or []
    memory = ctx.get("memory") or {}
    form = ctx.get("form_values") or {}

    def click(item, field=""):
        return {"type": "click_ref", "ref": item["ref"], "name": item.get("name", ""),
                "role": item.get("role", "button"), "region": item.get("region", ""),
                "field": field, "reason": "Bước thu ngân theo dữ kiện và trạng thái đã xác thực"}

    def unique(predicate):
        found = [r for r in refs if float(r.get("opacity", 1)) >= 0.05 and predicate(r)]
        return found[0] if len(found) == 1 else None

    close = unique(lambda r: r.get("in_dialog") and r.get("role") == "button"
                   and "đóng" in str(r.get("name", "")).casefold())
    if close:
        return click(close)
    close = unique(lambda r: str(r.get("name", "")).startswith("Cất lại:"))
    receiver, amount = fact_value(memory, "receiver"), fact_value(memory, "amount")
    if not receiver or not amount:
        wallet = unique(lambda r: r.get("role") == "button" and r.get("region") == "Căn phòng"
                        and "khay ví" in str(r.get("name", "")).casefold())
        if close:
            return click(close)
        return click(wallet) if wallet else None

    decision = ctx.get("last_submit_decision")
    if decision in ("PROCEED_TO_OTP", "RETRY_SUBMIT_ONCE"):
        phrase = "đã có biên lai" if decision == "PROCEED_TO_OTP" else "thử thanh toán lại"
        button = unique(lambda r: r.get("role") == "button" and phrase in str(r.get("name", "")).casefold())
        if button:
            return click(button, "pay" if decision == "RETRY_SUBMIT_ONCE" else "")
    if decision == "ABORT_ERROR":
        return {"type": "wait", "reason": "Sổ giao dịch chưa an toàn để thao tác thêm"}

    fields = {}
    for item in refs:
        if item.get("role") in ("textbox", "combobox", "checkbox"):
            key = infer_field(item, {})
            if key:
                fields.setdefault(key, []).append(item)
    if not all(len(fields.get(k, [])) == 1 for k in ("artifact_stamp", "receiver", "amount")):
        if any(r.get("role") in ("textbox", "combobox", "checkbox") for r in refs):
            return None  # Let the model interpret unfamiliar form labels.
        if close:
            return click(close)
        terminal = unique(lambda r: r.get("role") == "button" and r.get("region") == "Căn phòng"
                          and "máy thu ngân" in str(r.get("name", "")).casefold())
        return click(terminal) if terminal else None

    for field in ("artifact_stamp", "receiver", "amount", "wallet_source", "return_pledge"):
        candidates = fields.get(field, [])
        if not candidates:
            continue
        if len(candidates) != 1:
            return None
        item = candidates[0]
        if field == "return_pledge":
            if item.get("checked") is True or form.get(field) == "1":
                continue
            action = click(item, field)
            action["type"] = "check_ref"
            return action
        if field == "wallet_source":
            choices = [str(o) for o in item.get("options", []) if str(o).strip()
                       and not str(o).lstrip().startswith(("—", "-"))]
            if len(choices) != 1:
                return None
            value = choices[0]
        else:
            value = fact_value(memory, field)
        if not value:
            return None
        if values_match(form.get(field), value):
            continue
        action = click(item, field)
        action.update(type="select_ref" if item.get("role") == "combobox" else "fill_ref", value=str(value))
        return action
    button = unique(lambda r: r.get("role") == "button" and infer_field(r, {}) == "pay")
    return click(button, "pay") if button else None

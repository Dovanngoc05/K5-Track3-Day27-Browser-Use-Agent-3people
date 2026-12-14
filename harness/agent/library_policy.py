"""Collect the drawer digit and operate the lock using observed evidence."""
import re
from typing import Mapping
from harness.agent.policy_helpers import fact_value


def library_action(snapshot, ctx):
    refs = snapshot.get("refs") or []
    memory = ctx.get("memory") or {}

    def find(pattern):
        candidates = [r for r in refs if r.get("role") == "button"
                      and float(r.get("opacity", 1)) >= 0.05
                      and re.search(pattern, str(r.get("name", "")), re.I)]
        return candidates[0] if len(candidates) == 1 else None

    def click(item):
        return {"type": "click_ref", "ref": item["ref"], "name": item["name"], "role": "button",
                "region": item.get("region", ""), "reason": "Thu thập và sử dụng bằng chứng của ổ khóa"}

    digit = str(fact_value(memory, "drawer_digit"))
    close = find(r"^Cất lại:")
    if not re.fullmatch(r"\d", digit):
        pull = find(r"^Kéo ngăn thẻ")
        if pull:
            return click(pull)
        if close:
            return click(close)
        drawer = find(r"^Ngăn thẻ")
        return click(drawer) if drawer else None

    if snapshot.get("alerts") or ctx.get("consecutive_failures"):
        return None  # Reassess evidence instead of repeating a rejected unlock.

    stamp = str(fact_value(memory, "artifact_stamp"))
    if not stamp:
        candidates = memory.get("unverified_hypotheses") or []
        if isinstance(candidates, Mapping):
            candidates = list(candidates.values())
        seen = [e for e in candidates if isinstance(e, Mapping) and e.get("key") == "selected_stamp"
                and (e.get("evidence") or {}).get("channel") == "dom_text"]
        if seen:
            stamp = str(seen[-1].get("value", ""))
    match = re.fullmatch(r"LC-(\d{2})", stamp, re.I)
    if not match:
        return None
    if find(r"^Bánh số 1: tăng$"):
        return {"type": "set_lock_wheels", "code": digit + match.group(1),
                "reason": "Tổ hợp từ chữ số ngăn kệ và mã tem đã quan sát, chờ mở khóa để xác thực mã tem"}
    if close:
        return click(close)
    lock = find(r"^Hộp kh(?:óa|oá) đồng$")
    return click(lock) if lock else None

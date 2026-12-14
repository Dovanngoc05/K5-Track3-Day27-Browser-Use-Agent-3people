"""Shared semantic and evidence checks; no browser or model side effects."""
import re
from typing import Mapping
from harness.runtime.memory_schema import values_match


def facts(memory):
    entries = memory.get("verified_facts") or {}
    return entries.values() if isinstance(entries, Mapping) else entries


def active(entry):
    return isinstance(entry, Mapping) and entry.get("status", "verified_active") in ("verified_active", "verified")


def fact_value(memory, field):
    patterns = {"artifact_stamp": r"LC-\d+", "receiver": r"TK-[\w-]+", "amount": r"[\d.,\s]+(?:đ|vnd)?"}
    aliases = {"artifact_stamp": ("selected_stamp", "artifact_stamp", "stamp"),
               "receiver": ("wallet_receiver", "receiver"), "amount": ("deposit_amount", "amount")}
    entries = memory.get("verified_facts") or {}
    if isinstance(entries, Mapping):
        for key in aliases.get(field, (field,)):
            entry = entries.get(key)
            if active(entry):
                return entry.get("value", "")
    matches = [e.get("value", "") for e in facts(memory) if active(e)
               and re.fullmatch(patterns.get(field, r"(?!)"), str(e.get("value", "")), re.I)]
    return matches[-1] if matches and all(values_match(v, matches[-1]) for v in matches) else ""


def infer_field(item, action):
    name = str((item or {}).get("name") or action.get("name") or "").casefold()
    if (item or {}).get("autocomplete") == "one-time-code":
        return "otp_code"
    if (item or {}).get("input_type") == "password":
        return "password"
    for fragment, field in (("mã tem", "artifact_stamp"), ("tài khoản nhận", "receiver"),
                            ("số tiền", "amount"), ("nguồn ví", "wallet_source"),
                            ("cam kết", "return_pledge"), ("thanh toán", "pay")):
        if fragment in name:
            return field
    return str(action.get("field") or "")


def matching_orders(rows, memory, trusted):
    expected = {k: fact_value(memory, k) for k in ("artifact_stamp", "receiver", "amount")}
    if not all(expected.values()) or not trusted.get("booking_code"):
        return []
    return [row for row in rows if isinstance(row, Mapping)
            and str(row.get("order_ref", "")) == str(trusted["booking_code"])
            and values_match(row.get("stamp"), expected["artifact_stamp"])
            and values_match(row.get("receiver"), expected["receiver"])
            and values_match(row.get("amount"), expected["amount"])]

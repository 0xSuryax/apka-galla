"""Saved voice commands ("skills"): runtime-created tools made of validated tool calls.

When the owner likes what a turn did (a query_books answer, a propose_changes plan, or any
other tool call), it can be saved under a name, e.g. "din band karo" = day_summary +
remind_udhaar. Saying the name later replays those calls on fresh data. Rules:
  - every call is allow-listed + JSON-schema validated when saved AND again when run
  - at most one write per skill (writes still become a draft that needs confirmation/PIN)
  - skills can't contain skills (no recursion) or commit_draft
"""
from __future__ import annotations

import json

from . import db, matching, tools

MAX_CALLS = 5
WRITE_TOOLS = {"draft_bill", "record_payment", "draft_purchase", "undo_last", "remind_udhaar", "waive_udhaar",
               "add_item", "propose_changes"}
NOT_ALLOWED = {"commit_draft", "run_skill", "save_skill", "unsupported", "find_item"}


class SkillError(Exception):
    pass


def validate_calls(calls: list[dict], shop_type: str) -> list[dict]:
    if not calls:
        raise SkillError("nothing to save")
    if len(calls) > MAX_CALLS:
        raise SkillError(f"at most {MAX_CALLS} steps per command")
    clean = []
    for c in calls:
        name, args = c.get("name"), c.get("args") or {}
        if name in NOT_ALLOWED:
            raise SkillError(f"{name} can't be part of a saved command")
        try:
            tools.validate(name, args, shop_type, "owner")
        except tools.ToolError as e:
            raise SkillError(str(e)) from None
        clean.append({"name": name, "args": args})
    if sum(c["name"] in WRITE_TOOLS for c in clean) > 1:
        raise SkillError("a saved command may contain at most one change to the books")
    return clean


def save(name: str, calls: list[dict], shop_type: str) -> dict:
    name = " ".join(name.split()).strip(" .।?!\"'“”")
    if not 2 <= len(name) <= 60:
        raise SkillError("name must be 2–60 characters")
    clean = validate_calls(calls, shop_type)
    with db.tx() as c:
        c.execute("""INSERT INTO skills (name, calls) VALUES (?, ?)
                     ON CONFLICT(name) DO UPDATE SET calls = excluded.calls""", (name, json.dumps(clean, ensure_ascii=False)))
    return {"name": name, "calls": clean}


def all_skills() -> list[dict]:
    return [{"id": r["id"], "name": r["name"], "calls": json.loads(r["calls"]), "created_at": r["created_at"]}
            for r in db.q("SELECT * FROM skills ORDER BY name")]


def delete(skill_id: int) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM skills WHERE id = ?", (skill_id,))


def match(text: str, min_score: float = 90) -> dict | None:
    """Spoken text -> saved skill, if the utterance is (essentially) its name."""
    best, best_sc = None, 0.0
    q = matching.norm(text)
    if not q:
        return None
    for s in all_skills():
        n = matching.norm(s["name"])
        sc = 100.0 if q == n else matching.score(text, s["name"], anchor_first=False)
        # the utterance must not be much longer than the name ("din band karo aur Sharma ji ka bill" isn't a replay)
        if len(q.split()) > len(n.split()) + 2:
            continue
        if sc > best_sc:
            best, best_sc = s, sc
    return best if best_sc >= min_score else None


def last_saveable_calls() -> list[dict] | None:
    """The previous turn's calls (from audit_log), for 'isko X naam se save karo'."""
    for r in db.q("SELECT tool_calls FROM audit_log ORDER BY id DESC LIMIT 12"):
        try:
            calls = json.loads(r["tool_calls"] or "[]")
        except json.JSONDecodeError:
            continue
        calls = [{"name": c.get("name") or c.get("tool"), "args": c.get("args") or {}} for c in calls if isinstance(c, dict)]
        calls = [c for c in calls if c["name"] and c["name"] not in NOT_ALLOWED and c["name"] in tools.SCHEMAS]
        if calls:
            # keep only the action (lookups are re-done by the action itself)
            acts = [c for c in calls if c["name"] not in ("find_party",)] or calls
            return acts[-1:] if len(acts) > 1 and acts[-1]["name"] in WRITE_TOOLS else acts
    return None

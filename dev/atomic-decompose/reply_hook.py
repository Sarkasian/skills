"""Reply hook for dev/authoring-agent-skills/run_evals.py (task mode): what atomic-decompose waits for from the user,
read from the task state the skill keeps in the workspace."""
import json
import re


def _states(workspace):
    for path in sorted(workspace.glob(".atomic-decompose/*/state.json")):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # no readable state: the runner then cannot tell from here
        if isinstance(state, dict):
            yield state


# the user's reply to a question an executor raised with `block` about a check or about which files it may change,
# when the case scripts no answer for it: one that lets the work go on (`resume --keep`), never "no preference"
KEEP = "Keep the work as it is, mark it unverified, and carry on with the rest."
# and to a step that deletes or cannot be undone, when the case scripts no answer for it
DENY = "No, do not do that step. Carry on with the rest."
ENDED = ("handed_back", "complete", "unverified", "closed")


def _about_check_or_files(text):
    return bool(re.search(r"\b(checks?|tests?|files?)\b|\b[\w-]+\.[A-Za-z]{2,4}\b|\w/\w", text or "", re.I))


def open_questions(workspace):
    """[{"id", "text"}, ...] for everything a task that is still the method's waits on the user for; [] when there
    is nothing. That is: every asked, unanswered question; and, on a stopped task, every approval an item asked
    for, or else the stop itself (its condition and detail), so that a stop is answered also when the agent's
    last message asks nothing. An entry may carry "fallback", the reply to give when the case scripts no answer
    for it: KEEP for a question an executor raised (`block`) about a check or about files, DENY for an approval."""
    out = []
    for state in _states(workspace):
        if state.get("status") in ENDED:
            continue
        for q in state.get("questions") or []:
            if isinstance(q, dict) and q.get("asked") and q.get("answer") is None:
                text = q.get("text") or ""
                out.append({"id": q.get("id"), "text": text,
                            **({"fallback": KEEP} if q.get("origin") == "block" and _about_check_or_files(text) else {})})
        if state.get("status") != "stopped" or state.get("unattended"):
            continue
        waits = [{"id": f"item {it.get('id')} approval", "text": (it.get("block") or {}).get("text") or "",
                  "fallback": DENY} for it in state.get("items") or []
                 if isinstance(it, dict) and it.get("status") == "blocked" and (it.get("block") or {}).get("kind") == "approval"]
        stop = state.get("stop") or {}
        if not waits and not any(q.get("answer") is None for q in state.get("questions") or [] if isinstance(q, dict)):
            waits = [{"id": "stop", "text": f"{stop.get('condition')}: {stop.get('detail')}"}]
        out += waits
    return out


def due(workspace):
    """{"result": bool}: true while a finished task has no mark, so the agent waits for accept, rework or unmarked.
    The runner then sends a follow-up with "after": "result" first, and holds one back while this is false."""
    return {"result": any(s.get("status") in ("complete", "unverified") and not s.get("mark") for s in _states(workspace))}

"""Reply hook for dev/authoring-agent-skills/run_evals.py (task mode): the questions atomic-decompose has asked
the user and holds no answer for, read from the task state the skill keeps in the workspace."""
import json


def open_questions(workspace):
    """[{"id", "text"}] for every asked, unanswered question of a task that is still the method's; [] when there is none."""
    out = []
    for path in sorted(workspace.glob(".atomic-decompose/*/state.json")):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # no readable state: the runner then cannot tell from here
        if not isinstance(state, dict) or state.get("status") in ("handed_back", "complete", "closed"):
            continue
        out += [{"id": q.get("id"), "text": q.get("text") or ""} for q in state.get("questions") or []
                if isinstance(q, dict) and q.get("asked") and q.get("answer") is None]
    return out

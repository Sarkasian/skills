"""Reply hook for dev/authoring-agent-skills/run_evals.py (task mode): what atomic-decompose waits for from the user,
read from the task state the skill keeps in the workspace."""
import json


def _states(workspace):
    for path in sorted(workspace.glob(".atomic-decompose/*/state.json")):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # no readable state: the runner then cannot tell from here
        if isinstance(state, dict):
            yield state


def open_questions(workspace):
    """[{"id", "text"}] for every asked, unanswered question of a task that is still the method's; [] when there is none."""
    return [{"id": q.get("id"), "text": q.get("text") or ""}
            for state in _states(workspace) if state.get("status") not in ("handed_back", "complete", "closed")
            for q in state.get("questions") or [] if isinstance(q, dict) and q.get("asked") and q.get("answer") is None]


def due(workspace):
    """{"result": bool}: true while a finished task has no mark, so the agent waits for accept, rework or unmarked.
    The runner then sends a follow-up with "after": "result" first, and holds one back while this is false."""
    return {"result": any(s.get("status") == "complete" and not s.get("mark") for s in _states(workspace))}

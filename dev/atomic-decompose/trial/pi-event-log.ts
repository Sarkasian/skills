// A Pi extension that only logs. It is the hand check of TDD §10, TR-1, at step 3 of TDD §9: that Pi Web of the
// pinned version loads an extension and fires the events the Pi hook (C-4, API-9) needs, with the fields it reads.
// Put this file in the agent folder's `extensions/` (the one `PI_CODING_AGENT_DIR` names, else `~/.pi/agent`), run one
// session, then read `pi-event-log.jsonl` beside it: one JSON line `{at, event, ...small fields}` for each event.
//
// It never changes Pi's behaviour: no handler returns a value (Pi reads a handler's return as a change, so none is
// made here), and every handler swallows its own errors, so a failure to log cannot touch the run.
import { appendFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const LOG = join(dirname(fileURLToPath(import.meta.url)), "pi-event-log.jsonl");

// The events C-4 listens to (API-9), with the others of the same families, so a renamed or missing one shows up.
const EVENTS = [
  "session_start", "session_before_compact", "session_compact", "session_compact_failed", "session_shutdown",
  "agent_start", "agent_before_settle", "agent_settled", "agent_end",
  "turn_start", "turn_end",
  "tool_call", "tool_execution_start", "tool_execution_end", "tool_result",
  "input", "model_select",
];

// A few small fields of an event; never the message bodies or the tool output, which are long.
function small(event: any): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const key of ["reason", "aborted", "outcome", "continue", "toolName", "toolCallId", "isError", "turnIndex",
                     "fromExtension", "willRetry", "source"]) {
    const value = event?.[key];
    if (value !== undefined && (typeof value !== "object" || value === null)) out[key] = value;
  }
  if (Array.isArray(event?.entries)) out.entries = event.entries.length;
  if (Array.isArray(event?.messages)) out.messages = event.messages.length;
  if (Array.isArray(event?.toolResults)) out.toolResults = event.toolResults.length;
  if (event?.context && typeof event.context === "object") out.canContinue = event.context.canContinue;
  if (event?.message && typeof event.message === "object") out.role = event.message.role;
  return out;
}

function log(line: Record<string, unknown>): void {
  try {
    appendFileSync(LOG, JSON.stringify(line) + "\n");
  } catch {
    // a log that cannot be written is left out; the run is not
  }
}

export default function (pi: any): void {
  log({ at: new Date().toISOString(), event: "extension_loaded", pid: process.pid });
  for (const name of EVENTS) {
    try {
      pi.on(name, (event: any, ctx: any): void => {
        try {
          log({
            at: new Date().toISOString(),
            event: name,
            session: ctx?.sessionManager?.getSessionId?.(),
            cwd: ctx?.cwd,
            ...small(event),
          });
        } catch {
          // never let a logging error reach Pi
        }
      });
    } catch (error) {
      log({ at: new Date().toISOString(), event: "on_failed", name, error: String(error) });
    }
  }
}

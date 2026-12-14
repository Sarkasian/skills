"""Running an item's or the task's check commands."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess

from ad.common import TAIL_CHARS, TAIL_LINES


def run_check(command, cwd, log_path, timeout):
    """Exit code of one shell command, or None when it ran past `timeout` (its process group is killed)."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "wb") as log:
        kw = ({"start_new_session": True} if os.name == "posix"
              else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP})
        p = subprocess.Popen(command, shell=True, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, **kw)
        try:
            return p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(p.pid, signal.SIGKILL)
            else:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            p.wait()
            return None


def check_unrunnable(command, exit_code, log_text):
    """Why `command` could not run at all (so its exit code judges the command, not the work), else None."""
    # ponytail: plain text matches on the log; a test that prints `command not found` itself reads as broken.
    # Upgrade path: run the command's first word through `shutil.which` before the check.
    # cmd.exe on Windows exits 1 (9009 from a batch file) for a missing command, and says so in the system's language:
    # only the English text is matched here, so on another language a missing command reads as a failed check.
    if exit_code in (126, 127, 9009):
        return f"the shell could not run it (exit {exit_code})"
    for text in ("command not found", "can't open file", "is not recognized as an internal or external command"):
        if text in log_text:
            return f"the log says {text!r}"
    m = re.search(r"(?:^|\s)-m\s+([\w.]+)", command)
    if m and re.search(rf"No module named '?{re.escape(m.group(1))}'?(?![\w.])", log_text):
        return f"the module {m.group(1)} is not installed"
    # The shell could not parse the command, or the code of a `python -c` in it did not compile. A syntax error in
    # the work is another thing: the shell names the script, and Python prints a traceback or names the file.
    m = re.search(r"^(?:/bin/)?(?:sh|bash|dash): .*syntax error.*", log_text, re.M | re.I)
    if m:
        return f"the shell could not parse it ({m.group(0).strip()})"
    m = re.search(r"^(?:Syntax|Indentation|Tab)Error: .*", log_text, re.M)
    if m and 'File "<string>"' in log_text and "Traceback (most recent call last)" not in log_text:
        return f"its `python -c` code does not compile ({m.group(0).strip()})"
    return None


def check_syntax(command):
    """Why `command` cannot be parsed, else None. Nothing of it runs: `sh -n` only reads it, and the code of a
    `python -c` in it is compiled, not executed, by the interpreter the command names."""
    # ponytail: POSIX only (cmd.exe has no parse-only mode), and only a `python... -c` written as plain words,
    # whose code the shell does not expand (`$`, backquote). Any other broken check is found when it first runs
    # (`check_unrunnable`). Upgrade path: a parse-only call per interpreter (`node --check`, `ruby -c`).
    if os.name != "posix" or not os.path.exists("/bin/sh"):
        return None
    p = subprocess.run(["/bin/sh", "-n", "-c", command], capture_output=True, text=True, errors="replace")
    if p.returncode:
        return f"the shell cannot parse it ({' '.join(p.stderr.split()) or f'sh -n exits {p.returncode}'})"
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    for i, word in enumerate(words[:-2]):
        code = words[i + 2]
        if re.fullmatch(r"python[\d.]*", os.path.basename(word)) and words[i + 1] == "-c" \
                and not re.search(r"[$`]", code) and shutil.which(word):
            p = subprocess.run([word, "-c", "import sys; compile(sys.argv[1], '<check>', 'exec')", code],
                               capture_output=True, text=True, errors="replace")
            m = re.search(r"^(?:Syntax|Indentation|Tab)Error: .*", p.stderr, re.M)
            if p.returncode and m:
                return f"the code of its `{word} -c` does not compile ({m.group(0).strip()})"
    return None


def resolved(task, command):
    """The command as it runs: `{checks}` is the task's own folder of check scripts, `<task>/checks`."""
    folder = os.path.join(task.dir, "checks")
    # cmd.exe does not know single quotes, which is what shlex.quote writes
    return command.replace("{checks}", subprocess.list2cmdline([folder]) if os.name == "nt" else shlex.quote(folder))


def run_checks(task, commands, cwd, stem, timeout):
    """[(command, exit code or None, log path)] for each command; stops at the first failure."""
    out = []
    for n, command in enumerate(commands, 1):
        log = os.path.join(task.dir, "logs", f"{stem}-{n}.log")
        code = run_check(resolved(task, command), cwd, log, timeout)
        out.append((command, code, log))
        if code != 0:
            break
    return out


def tail(path, n=TAIL_LINES, chars=TAIL_CHARS):
    """The last `n` lines of a log, and of those at most the last `chars` characters: one line can be megabytes."""
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 16 * chars))  # more than `chars` characters in any encoding
            text = "".join(f.read().decode("utf-8", "replace").splitlines(keepends=True)[-n:]).rstrip()
    except OSError:
        return ""
    return text if len(text) <= chars else f"[cut to the last {chars} characters; the whole log is {path}]\n" + text[-chars:]

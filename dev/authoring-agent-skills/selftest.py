#!/usr/bin/env python3
"""Self-check for the authoring-agent-skills scripts. Usage: python3 dev/authoring-agent-skills/selftest.py  (exit 0 = all pass)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "skills" / "authoring-agent-skills"
HERE = SKILL / "scripts"
DEV = Path(__file__).resolve().parent


def run(script: str, *args: str) -> tuple[int, dict]:
    p = subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True, timeout=120)
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else {}


GOOD = "Formats release notes. Use when writing release notes. Not for changelogs."


def make(root: Path, name: str, desc: str = GOOD, body: str = "# T\n", files: dict[str, str] | None = None, head: str = "") -> Path:
    """A throwaway skill <root>/<name>/ with valid evals, so a lint result holds only what the case is about."""
    d = root / name
    (d / "evals").mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {json.dumps(desc)}\n{head}---\n{body}", encoding="utf-8")
    (d / "evals" / "evals.json").write_text('{"evals": []}')
    (d / "evals" / "trigger_evals.json").write_text(json.dumps([{"query": f"q{i}", "should_trigger": i % 2 == 0} for i in range(16)]))
    for rel, text in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    return d


def err(script: str, *args: str) -> tuple[int, str]:
    """Exit code and stderr of a run that is expected to be refused."""
    p = subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True, timeout=120)
    assert "Traceback" not in p.stderr and not p.stdout.strip(), f"{script} {args}: {p.stdout} {p.stderr}"
    return p.returncode, p.stderr


SLOW_LIMIT = 40  # seconds for the lint of all the adversarial inputs together; it takes about 3 on a laptop


def lint(*args: str) -> tuple[int, str, str]:
    code, out = run("lint_skill.py", *args)
    return code, " | ".join(out.get("errors", [])), " | ".join(out.get("warnings", []))


sys.dont_write_bytecode = True  # the import below must not leave a __pycache__ folder in the skill
_spec = importlib.util.spec_from_file_location("lint_skill", HERE / "lint_skill.py")
LINT = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LINT)


def quick(d: Path, portable: bool = False) -> tuple[str, str, dict]:
    """The lint called in this process (errors, warnings, stats): for the tables below, which hold a few hundred small cases."""
    out = LINT.lint(d, portable)
    return " | ".join(out["errors"]), " | ".join(out["warnings"]), out["stats"]


def kept(original: str, edited: str) -> bool:
    """Eval 6, expectation 1: the same number of lines, blank lines still blank, every other line unchanged or with text added at its end."""
    a, b = original.splitlines(), edited.splitlines()
    return len(a) == len(b) and all(y.startswith(x) if x.strip() else not y.strip() for x, y in zip(a, b))


WIN = os.name == "nt"

with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    try:  # Windows gives the right to make a symbolic link to administrators and in Developer Mode only
        (t / "probe-link").symlink_to(t, target_is_directory=True)
        (t / "probe-link").unlink()
        LINKS = True
    except OSError as e:
        LINKS = False
        print(f"selftest: note: the checks that need a symbolic link are not made here: {e}")

    code, out = run("lint_skill.py", str(SKILL), "--evals-dir", str(DEV / "evals"))
    assert code == 0 and not out["warnings"], f"this skill must lint clean: {out}"

    code, out = run("scaffold.py", "--name", "demo-skill", "--dest", tmp, "--description", "Does X. Use when Y. Not for Z.", "--plugin")
    sk = t / "demo-skill" / "skills" / "demo-skill"
    assert code == 0 and (sk / "SKILL.md").is_file() and (t / "demo-skill" / ".claude-plugin" / "plugin.json").is_file(), out
    assert run("scaffold.py", "--name", "demo-skill", "--dest", tmp, "--description", "x", "--plugin")[0] == 1, "must refuse overwrite"
    code, out = run("lint_skill.py", str(sk))
    assert code == 1 and any("TODO" in e for e in out["errors"]), "unfilled template TODO paths must fail lint"
    assert any("TODO placeholder" in w for w in out["warnings"]) and any("2 positive / 2 negative" in w for w in out["warnings"]), out
    made = [f for f in (t / "demo-skill").rglob("*") if f.is_file()]
    assert made and not any("{{" in f.read_text() for f in made), "every template value must be filled in"
    assert all((sk / d).is_dir() for d in ("references", "scripts", "learnings/proposed")), "the empty folders must be created"
    assert run("scaffold.py", "--name", "demo-skill", "--dest", tmp, "--description", "x", "--plugin", "--force")[0] == 0, "--force overwrites"
    code, out = run("scaffold.py", "--name", "dry-skill", "--dest", tmp, "--description", "x", "--dry-run")
    assert code == 0 and out["would_create"] and not (t / "dry-skill").exists(), "--dry-run writes nothing"
    assert run("scaffold.py", "--name", "Bad_Name", "--dest", tmp, "--description", "x")[0] == 2 and not (t / "Bad_Name").exists()
    assert run("scaffold.py", "--name", "nl-skill", "--dest", tmp, "--description", "a\nevil: 1")[0] == 2, "a control character is bad input"
    # a character that is a line break to some YAML reader, and a byte that is not UTF-8 (a surrogate inside Python): exit 2, nothing written
    for i, ch in enumerate(("\x7f", "\x85", "\u2028", "\u2029", "\udcff" if WIN else b"\xff")):  # Windows passes text, so the surrogate itself
        desc = b"Does X." + ch + b"evil: 1" if isinstance(ch, bytes) else f"Does X.{ch}evil: 1"
        p = subprocess.run([sys.executable, str(HERE / "scaffold.py"), "--name", f"ch{i}-skill", "--dest", tmp, "--description", desc], capture_output=True)
        assert p.returncode == 2 and b"--description" in p.stderr and b"Traceback" not in p.stderr and not (t / f"ch{i}-skill").exists(), f"{ch!r}: {p.stderr}"
    code, out = run("scaffold.py", "--name", "wide-skill", "--dest", tmp, "--description", "Does\u00a0X \U0001f469\u200d\U0001f4bb \u2014 caf\u00e9. Use when Y.")
    assert code == 0 and "caf\u00e9" in (t / "wide-skill" / "SKILL.md").read_text(encoding="utf-8"), "ordinary non-ASCII text is accepted"
    for name, desc, want in (("n" * 64, "x", 0), ("n" * 65, "x", 2), ("len-ok", "x" * 1024, 0), ("len-over", "x" * 1025, 2), ("len-none", "", 2),
                             ("a--b", "x", 2), ("-ab", "x", 2), ("ab-", "x", 2), ("a1-b2", "x", 0)):
        assert run("scaffold.py", "--name", name, "--dest", tmp, "--description", desc, "--dry-run")[0] == want, f"{name[:8]} / {len(desc)} chars"
    odd = 'Reads C:\\temp and "quotes". Use when X. Not for Y.'
    code, out = run("scaffold.py", "--name", "odd-skill", "--dest", tmp, "--description", odd, "--plugin")
    assert code == 0 and json.loads((t / "odd-skill" / "plugin.json").read_text())["description"] == odd, "description must survive JSON"
    code, out = run("lint_skill.py", out["skill_dir"])
    assert out["stats"]["description_chars"] == len(odd), "description must survive YAML, and the lint must unescape it"
    if LINKS:
        (t / "sym-skill").mkdir()
        (t / "sym-skill" / "SKILL.md").symlink_to(t / "outside.md")  # dangling: exists() is False for it
        assert run("scaffold.py", "--name", "sym-skill", "--dest", tmp, "--description", "x")[0] == 2 and not (t / "outside.md").exists()
        (t / "elsewhere").mkdir()
        (t / "linked-skill").symlink_to(t / "elsewhere")  # the new folder itself is a symlink: refused, also with --force
        assert run("scaffold.py", "--name", "linked-skill", "--dest", tmp, "--description", "x", "--force")[0] == 2 and not list((t / "elsewhere").iterdir())
        (t / "sub-link").mkdir()
        (t / "sub-link" / "evals").symlink_to(t / "elsewhere")  # a folder inside it that files go into is a symlink
        assert run("scaffold.py", "--name", "sub-link", "--dest", tmp, "--description", "x", "--force")[0] == 2 and not list((t / "elsewhere").iterdir())
        (t / "dest-link").symlink_to(t / "elsewhere")  # --dest may be a symlink: a linked skills folder is a normal setup
        assert run("scaffold.py", "--name", "via-link", "--dest", str(t / "dest-link"), "--description", "x")[0] == 0 and (t / "elsewhere" / "via-link" / "SKILL.md").is_file()
    (t / "afile").write_text("x")
    assert run("scaffold.py", "--name", "sub-skill", "--dest", str(t / "afile"), "--description", "x")[0] == 2, "an unwritable target is exit 2"
    assert any("scripts/validate.py" in e for e in out["errors"]), "a missing script named inside a command must fail lint"
    # a target that cannot be written is found before the first write, and --dry-run reports the same refusal
    assert err("scaffold.py", "--name", "sub-skill", "--dest", str(t / "afile"), "--description", "x", "--dry-run")[0] == 2, "--dry-run under a file"
    for dest in ("d" * 300, str(t / "afile" / "deeper")):  # a name too long for the file system; a file in the way
        for extra in ((), ("--dry-run",)):
            assert err("scaffold.py", "--name", "far-skill", "--dest", dest, "--description", "x", *extra)[0] == 2, f"{dest[-20:]} {extra}"
    assert run("scaffold.py", "--name", "half-skill", "--dest", tmp, "--description", "first")[0] == 0
    half = t / "half-skill"
    before = (half / "SKILL.md").read_text()
    shutil.rmtree(half / "evals")
    (half / "evals").write_text("a file where a folder has to be\n")
    refused = err("scaffold.py", "--name", "half-skill", "--dest", tmp, "--description", "second", "--force")
    assert refused[0] == 2 and "evals is not a folder" in refused[1], refused
    assert (half / "SKILL.md").read_text() == before, "a run that cannot write every file must write none"
    assert err("scaffold.py", "--name", "half-skill", "--dest", tmp, "--description", "second", "--force", "--dry-run") == refused, "--dry-run: same refusal"
    assert err("scaffold.py", "--name", "half-skill", "--dest", tmp, "--description", "second")[0] == 2, "exit 2 comes before 'files exist'"
    (half / "evals").unlink()
    (half / "scripts").rmdir()
    (half / "scripts").write_text("a file where an empty folder is to be made\n")
    refused = err("scaffold.py", "--name", "half-skill", "--dest", tmp, "--description", "second", "--force")
    assert refused[0] == 2 and "scripts is a file" in refused[1] and (half / "SKILL.md").read_text() == before and not (half / "evals").exists(), refused
    (t / "dir-skill" / "SKILL.md").mkdir(parents=True)
    refused = err("scaffold.py", "--name", "dir-skill", "--dest", tmp, "--description", "x", "--force")
    assert refused[0] == 2 and "SKILL.md is a folder" in refused[1] and not (t / "dir-skill" / "evals").exists(), refused
    if WIN:
        print("selftest: note: the refusals for a folder or file without write permission are not checked here: chmod cannot take that permission away on Windows")
    elif os.geteuid():  # root may write anywhere, so these three cannot be shown as root
        (t / "locked").mkdir()
        (t / "locked" / "inner").mkdir()
        (t / "readonly").mkdir()
        assert run("scaffold.py", "--name", "ro-skill", "--dest", tmp, "--description", "first")[0] == 0
        ro = t / "ro-skill" / "SKILL.md"
        try:
            (t / "locked").chmod(0)
            (t / "readonly").chmod(0o555)
            ro.chmod(0o444)
            for dest in (t / "locked", t / "locked" / "inner" / "new", t / "readonly"):
                for extra in ((), ("--dry-run",)):
                    assert err("scaffold.py", "--name", "no-skill", "--dest", str(dest), "--description", "x", *extra)[0] == 2, f"{dest} {extra}"
            refused = err("scaffold.py", "--name", "ro-skill", "--dest", tmp, "--description", "second", "--force")
            assert refused[0] == 2 and "no permission to overwrite" in refused[1], refused
            assert err("scaffold.py", "--name", "ro-skill", "--dest", tmp, "--description", "second", "--force", "--dry-run") == refused
            assert json.loads((t / "ro-skill" / "evals" / "evals.json").read_text()) and "first" in ro.read_text(), "nothing was overwritten"
        finally:
            (t / "locked").chmod(0o755)
            (t / "readonly").chmod(0o755)
        assert not list((t / "readonly").iterdir()) and not list((t / "locked" / "inner").iterdir())
        # an empty folder that cannot be made is found before the first write too. Every file is there and may be
        # overwritten, so only the check on the folders to create can refuse this run.
        assert run("scaffold.py", "--name", "gap-skill", "--dest", tmp, "--description", "first")[0] == 0
        gap = t / "gap-skill"
        (gap / "references").rmdir()
        try:
            gap.chmod(0o555)
            refused = err("scaffold.py", "--name", "gap-skill", "--dest", tmp, "--description", "second", "--force")
            assert refused[0] == 2 and f"no permission to write in {gap}" in refused[1], refused
            assert err("scaffold.py", "--name", "gap-skill", "--dest", tmp, "--description", "second", "--force", "--dry-run") == refused
            assert "first" in (gap / "SKILL.md").read_text() and not (gap / "references").exists(), "nothing was overwritten"
        finally:
            gap.chmod(0o755)
    assert (sk / "assets" / "learning-entry.md").is_file(), "the template the learnings README names must be scaffolded"

    # the eval 3 fixture carries planted defects; the linter has to find each one
    fx = t / "changelog-writer"
    shutil.copytree(DEV / "evals" / "files" / "fixture-skills" / "changelog-writer", fx)
    (fx / "SKILL.fixture.md").rename(fx / "SKILL.md")
    code, out = run("lint_skill.py", str(fx))
    found = " ".join(out["errors"] + out["warnings"])
    planted = ("interactive prompt", "scripts/format_entries.py", "references/style.md", "third person", "'Use when", "Grep tool", "missing evals/evals.json")
    assert code == 1 and all(s in found for s in planted), out

    bad = t / "bad-skill"
    (bad / "scripts").mkdir(parents=True)
    (bad / "SKILL.md").write_text("---\nname: wrong-name\ndescription: I can help you.\nfoo: 1\n---\n"
                                  "# lint: no-dry" "-run: a waiver in SKILL.md covers no script\n" + "line\n" * 600)
    (bad / "scripts" / "go.py").write_text("x = inp" + 'ut("continue? ")\n')  # split so this file doesn't trip the linter
    code, out = run("lint_skill.py", str(bad), "--portable")
    errs = " ".join(out["errors"])
    assert code == 1 and all(s in errs for s in ("must match directory", "lines", "'foo'", "interactive")), out
    (bad / "references").mkdir()
    (bad / "references" / "orphan.md").write_text("never named\n")
    (bad / "scripts" / "wipe.py").write_text("import shutil\n# --dry" "-run is only mentioned in this comment\nshutil.rmtree('out')\n")
    (bad / "scripts" / "notes.py").write_text("# shutil.rmtree('out') is only named in a comment\nprint('ok')  # usage: notes.py\n")
    (bad / "scripts" / "pkg").mkdir()
    (bad / "scripts" / "pkg" / "mod.py").write_text("import shutil\nshutil.rmtree('out')\n")
    waive = "# lint: no-dry" "-run:"
    (bad / "scripts" / "pkg" / "own.py").write_text(f"import os\n{waive} removes only its own temp file\nos.remove('t')\n")
    (bad / "scripts" / "pkg" / "bare.py").write_text(f"import os\n{waive}\nos.remove('t')\n")
    (bad / "scripts" / "ask.py").write_text("prompt = 'continue? '\nx = inp" + "ut(prompt)  # usage: ask.py\n")
    code, out = run("lint_skill.py", str(bad))
    w, e = " ".join(out["warnings"]), " ".join(out["errors"])
    assert "references/orphan.md is never named" in w, out
    assert "'foo'" in w and "'foo'" not in e, "without --portable an unknown key is a warning"
    assert "scripts/wipe.py: changes things" in w and "scripts/notes.py: changes" not in w, out
    assert "scripts/ask.py: interactive" in e, out
    assert "scripts/pkg/mod.py: changes things" in w and "scripts/pkg/mod.py: no --help" not in w, out
    assert "pkg/own.py" not in w and "scripts/pkg/bare.py: changes things" in w, "the waiver needs a reason: " + w
    (bad / "evals").mkdir()
    (bad / "evals" / "trigger_evals.json").write_text('{"queries": []}')
    code, out = run("lint_skill.py", str(bad))
    assert code == 1 and any("must be a JSON array" in e for e in out["errors"]), out

    runs = t / "runs.jsonl"
    runs.write_text("\n".join(json.dumps({"query": f"q{i}", "should_trigger": i % 2 == 0, "triggered": i % 2 == 0 or i == 1})
                              for i in range(40) for _ in range(3)))
    code, out = run("score_trigger_evals.py", str(runs))
    assert code == 0 and [f["query"] for f in out["failures"]] == ["q1"], out
    buckets = [int(hashlib.sha256(f"q{i}".encode()).hexdigest(), 16) % 10 for i in range(40)]
    assert {5, 6} <= set(buckets), "the queries must fall on both sides of the 60/40 split point, or a moved split goes unseen"
    in_test = sum(b >= 6 for b in buckets)
    assert 0 < in_test < 40 and (out["train"]["queries"], out["test"]["queries"]) == (40 - in_test, in_test), out
    assert out["train"]["pass_rate"] + out["test"]["pass_rate"] < 2 and out["failures"][0]["trigger_rate"] == 1.0, out
    assert sum(out[s]["false_positives"] for s in ("train", "test")) == 1 and sum(out[s]["false_negatives"] for s in ("train", "test")) == 0, out
    runs.write_text('{"query": "tie", "should_trigger": true, "triggered": true}\n{"query": "tie", "should_trigger": true, "triggered": false}\n')
    code, out = run("score_trigger_evals.py", str(runs))
    assert code == 0 and out["failures"][0]["trigger_rate"] == 0.5, "a query triggered in half its runs has not triggered"
    runs.write_text('{"query": "miss", "should_trigger": true, "triggered": false}\n\n{"query": "miss", "should_trigger": true, "triggered": false}')
    code, out = run("score_trigger_evals.py", str(runs))
    assert code == 0 and sum(out[s]["false_negatives"] for s in ("train", "test")) == 1 and out["failures"][0]["trigger_rate"] == 0.0, out
    # a line break character or a lone surrogate inside a query is still one run on one line (queries come from real user text)
    for q in ("a\u2028b", "a\u2029b", "a\x85b", "\\ud800"):
        runs.write_text(f'{{"query": "{q}", "should_trigger": true, "triggered": true}}\n' * 3, encoding="utf-8")
        code, out = run("score_trigger_evals.py", str(runs))
        assert code == 0 and out["train"]["queries"] + out["test"]["queries"] == 1 and not out["failures"], f"{q!r}: {code} {out}"
    runs.write_text('{"query": "a", "should_trigger": true, "triggered": true}\r\n' * 2 + '{"query": "b", "should_trigger": false, "triggered": false}\r\n')
    code, out = run("score_trigger_evals.py", str(runs))
    assert code == 0 and out["train"]["queries"] + out["test"]["queries"] == 2, "CRLF line ends are line ends"
    for sep in ("\v", "\f", "\x1c", "\x1d", "\x1e"):  # the other characters str.splitlines() ends a line at
        runs.write_text(sep.join('{"query": "%s", "should_trigger": true, "triggered": true}' % q for q in "ab") + "\n")
        code, out = run("score_trigger_evals.py", str(runs))
        assert code == 0 and out["train"]["queries"] + out["test"]["queries"] == 2, f"{sep!r} ends a line: {code} {out}"
    # nested too deeply: json raises RecursionError on the Pythons this was run on (3.12 and 3.13); a Python that parses it
    # gets a list, which is no run. Exit 2 either way.
    for bad_runs in ("{oops\n", "[1, 2]\n", "", "[" * 100000 + "]" * 100000 + "\n", '{"query": "a", "should_trigger": true}\n',
                     '{"should_trigger": true, "triggered": true}\n', '{"query": "a", "triggered": true}\n',
                     '{"query": 1, "should_trigger": true, "triggered": true}\n',
                     '{"query": "a", "should_trigger": false, "triggered": "false"}\n',
                     '{"query": "a", "should_trigger": true, "triggered": true}\n{"query": "a", "should_trigger": false, "triggered": true}\n'):
        runs.write_text(bad_runs)
        assert run("score_trigger_evals.py", str(runs)) == (2, {}), f"bad input must be exit 2 with no result: {bad_runs!r}"
    runs.write_bytes(b"\xff\xfe")
    assert run("score_trigger_evals.py", str(runs)) == (2, {}), "a file that is not UTF-8 is bad input"

    # ---- lint: one throwaway skill per group of checks; each assertion names the file or text it is about
    c = t / "cases"
    scripts = {
        "scripts/argv.py": 'import argparse, subprocess\nsubprocess.run(["git", "push", "origin", "main"])\n',
        "scripts/argv_rm.py": 'import argparse, subprocess\nsubprocess.run(["rm", "-rf", "/data"])\n',
        "scripts/http.py": 'import argparse, urllib.request\nurllib.request.Request(u, data=b"x", method="DELETE")\n',
        "scripts/sweep.sh": '# usage: sweep.sh\necho usage\nrm "$1"\n',
        "scripts/move.py": "import argparse, os\nos.replace(a, b)\n",
        "scripts/trail.py": "import argparse, os\nos.remove(t)  # lint: no-dry" "-run: removes its own temp file\n",
        "scripts/outside.py": "import argparse, os, subprocess\n# lint: no-dry" "-run: removes its own temp file\nos.remove(t)\n"
                              'subprocess.run("git push --force origin main", shell=True)\n',
        "scripts/strwaive.py": 'import argparse, shutil\nMSG = "# lint: no-dry-run: this is a string"\nshutil.rmtree("/data")\n',  # a string literal must not waive
        "scripts/short.py": "import argparse, shutil\n# lint: no-dry" "-run: because safe\nshutil.rmtree('/data')\n",
        "scripts/mention.py": 'import argparse, shutil\nprint("this tool has no --dry-run mode")\nshutil.rmtree("/data")  # TODO: add --dry-run\n',  # a mention is not a flag
        "scripts/real.py": 'import argparse, shutil\nap = argparse.ArgumentParser()\nap.add_argument("--dry-run", action="store_true")\nshutil.rmtree("/data")\n',
        "scripts/doc.py": 'import argparse\n"""Never calls inp' 'ut() and never runs git push or rm -rf."""\nprint("{}")\n',
        "scripts/ask.sh": 'echo usage\nread -rp "Continue? " ans\n',
        "scripts/pw.py": 'import argparse, getpass\npw = getpass.getp' 'ass("token: ")\n',
        "scripts/run.ts": "console.log('usage')\nfunction inp" "ut(args: string[]) { return args }\n",
        "scripts/test_clean.py": "import shutil, tempfile\nshutil.rmtree(tempfile.mkdtemp())\n",
        "scripts/bom.py": '\ufeff"""Never runs rm -rf; usage: bom.py."""\nx = 1\n',  # a byte order mark does not turn the docstring into code
    }
    not_mine = "import shutil\nx = inp" "ut('y/n? ')\nshutil.rmtree('build')\n"
    for folder in ("node_modules/dep", ".venv/lib", "vendor", "tests/fixtures", "__pycache__"):
        scripts[f"scripts/{folder}/mod.py"] = not_mine
    d = make(c, "calls", files=scripts)
    if LINKS:
        (d / "scripts" / "link.py").symlink_to("/dev/zero")
    (d / "scripts" / "folder.py").mkdir()
    code, e, w = lint(str(d))
    for name in ("argv.py", "http.py", "outside.py"):
        assert f"scripts/{name}: changes something outside this machine" in w, f"{name}: {w}"
    for name in ("argv_rm.py", "sweep.sh", "move.py", "strwaive.py", "short.py", "mention.py"):
        assert f"scripts/{name}: changes things" in w, f"{name}: {w}"
    for name in ("trail.py", "real.py", "doc.py", "run.ts", "test_clean.py", "mod.py", "bom.py"):
        assert f"{name}:" not in w + e, f"{name} must be clean: {w} {e}"
    assert "scripts/ask.sh: interactive" in e and "scripts/pw.py: interactive" in e and e.count("interactive") == 2, e
    assert ("scripts/link.py: a symlink" in w or not LINKS) and "scripts/folder.py: a symlink" in w, "odd files are named, not read: " + w

    d = make(c, "paths", files={"references/a.md": "## setup\nThen read `references/deep.md` and run `scripts/lost.py`.\n",
                                "references/deep.md": "x\n", "scripts/go.py": "import argparse\n"},
             body="Read [a](references/a.md#setup) if X. Did you run scripts/go.py? Run **scripts/bold.py** and\n"
                  "`${SKILL_DIR}/scripts/var.py`, see [t](gone.md \"title\") and [up](../other/SKILL.md).\n"
                  "Put the logo in the project's assets/img/logo.png. TODO write the rest.\n")
    code, e, w = lint(str(d))
    assert code == 1 and "a.md#setup" not in e and "go.py" not in e, "an anchor or a question mark is not part of the path: " + e
    assert all(f"does not exist: {x}" in e for x in ("scripts/bold.py", "scripts/var.py", "gone.md", "scripts/lost.py (named in references/a.md)")), e
    assert "assets/img/logo.png is not in this skill" in w and "logo.png" not in e, "a path in a folder the skill lacks is a warning"
    assert "references/a.md names references/deep.md" in w and "'../other/SKILL.md' is not relative" in w and "TODO placeholder" in w, w
    d = make(c, "slash", body="Run `python scripts\\win.py`.\n")
    assert "backslash in a file path" in lint(str(d))[1]

    d = make(c, "deploys", desc="Deploys the app. Use when shipping. Not for builds.")
    code, e, w = lint(str(d), "--portable")
    assert code == 0 and "mentions a side effect" in w and "disable-model" not in w, "the hint must not name a key --portable rejects: " + w
    d = make(c, "quiet", desc="Formats notes. Use when writing notes. Not for deploy or email tasks.")
    assert lint(str(d)) == (0, "", ""), "a side effect named only after 'Not for' is no side effect"
    assert "max 1024" in lint(str(make(c, "long-desc", desc="Use when x. Not for y. " + "x" * 1010)))[1]
    assert "description is empty" in lint(str(make(c, "no-desc", desc="")))[1]
    assert "lowercase" in lint(str(make(c, "Bad_Name")))[1]
    assert "tokens" in lint(str(make(c, "heavy", body=("x" * 99 + "\n") * 210)))[2]
    d = make(c, "edge", desc='Reads "I/O" traces. Use when x. Not for <b>y</b>.', body="line\n" * 499, head="compatibility: " + "x" * 501 + "\n")
    text = (d / "SKILL.md").read_text().replace("name: edge", "name: edge  # a YAML comment")
    (d / "SKILL.md").write_text("\ufeff" + text, encoding="utf-8")
    code, e, w = lint(str(d))
    assert e == "compatibility is 501 chars (max 500)" and "XML or HTML tag" in w and "third person" not in w, f"{e} / {w}"
    assert lint(str(make(c, "iotrace", desc="I/O trace parser. Use when x. Not for y.")))[2] == "", "'I/O' is not first person"

    old = c / "old-name"
    old.mkdir()
    (old / "SKILL.md").write_text((SKILL / "assets" / "redirect-skill.md").read_text().replace("OLD-NAME", "old-name"))
    code, e, w = lint(str(old), "--portable")
    assert code == 0 and e == "", "the redirect template must pass --portable: " + e

    d = make(c, "evalfiles")
    (d / "evals" / "evals.json").write_text('"just a string"')
    (d / "evals" / "trigger_evals.json").write_text('[{"query": 1, "should_trigger": "true"}]')
    e = lint(str(d))[1]
    assert 'evals.json: must be a JSON object' in e and "trigger_evals.json: must be a JSON array" in e, e
    (d / "evals" / "evals.json").write_text("[" * 100000 + "]" * 100000)
    code, e, w = lint(str(d))  # json raises RecursionError at this depth; a Python that parses it gets a list: an error either way
    assert code == 1 and "evals/evals.json: " in e, "deeply nested JSON is a lint error, not a crash: " + e
    assert run("lint_skill.py", str(d), "--evals-dir", str(t / "nowhere")) == (2, {}), "a missing --evals-dir is bad input"
    (d / "SKILL.md").write_bytes(b"---\nname: evalfiles\ndescription: x\n---\n\xff\xfe\n")
    assert run("lint_skill.py", str(d)) == (2, {}), "a file that cannot be read is exit 2, not a traceback with exit 1"
    # a path that is no folder is bad input, also a file and a name too long for the file system
    for args in ((str(d / "SKILL.md"),), (str(c / "calls"), "--evals-dir", str(d / "SKILL.md")), ("s" * 300,),
                 (str(c / "calls"), "--evals-dir", "s" * 300)):
        refused = err("lint_skill.py", *args)
        assert refused[0] == 2 and refused[1].startswith("not a directory: "), f"{args}: {refused}"

    # ---- table: one script per documented form, so each form has its own assertion. A row is (suffix, source, expected),
    # where expected holds "outside", "things" and/or "interactive", or is "" for a script the lint must leave alone.
    # A first line gives each script a usage text, so only the form under test can be reported.
    first = {"py": "import argparse, os, shutil, subprocess, sys\n", "sh": "echo usage\n", "js": 'console.log("usage")\n'}
    rows: list[tuple[str, str, str]] = []
    for call in ('subprocess.run("git push origin main", shell=True)', 'subprocess.run(["git", "-C", top, "push"])', "subprocess.run(['git', 'push'])",
                 'git(top, "push", "origin")', "run_git('push')", 'self._git_out(top, "push")', "import smtplib",
                 *(f"requests.{m}(url)" for m in ("post", "put", "patch", "delete")),
                 *(f'Request(url, method="{m}")' for m in ("POST", "PUT", "PATCH", "DELETE")), "Request(url, method='POST')",
                 'db.execute("DROP TABLE t")', 'db.execute("DELETE FROM t")', 'db.execute("TRUNCATE t")',
                 'run("npm publish")', 'run("cargo publish")', 'run("twine upload dist/*")', 'run("gh pr merge 7")', 'run("docker push img")',
                 'run("aws s3 rm s3://b/k")', 'run("kubectl apply -f x.yaml")'):
        rows.append(("py", call + "\n", "outside"))
    for line in ("git push origin main", *(f"curl -s -X {m} https://x" for m in ("POST", "PUT", "PATCH", "DELETE")), "curl -XPOST https://x",
                 *(f"{tool} {verb} x" for tool in ("kubectl", "terraform") for verb in ("apply", "delete", "destroy")),
                 "npm publish", "cargo publish", "twine upload dist/*", "gh pr merge 7", "docker push img", "aws s3 rm s3://b/k"):
        rows.append(("sh", line + "\n", "outside"))
    for call in ("os.remove(p)", "os.unlink(p)", "os.rmdir(p)", "os.removedirs(p)", "os.replace(a, b)", "shutil.rmtree(p)", "shutil.move(a, b)",
                 "Path(p).unlink()", 'os.system("rm -rf out")', 'os.system("rm -f out.txt")', 'os.system("rm -r out")',
                 'subprocess.run(["rm", p])', "subprocess.run(['rm', p])",
                 'run("git merge feature")', 'run("git clean -fd")', 'run("git reset --hard")', 'run(["git", "merge", b])',
                 'run(["git", "-C", top, "clean", "-fd"])', "run(['git', 'merge', b])",
                 'git(top, "worktree", "remove", "--force", p)', "git(top, 'worktree', 'remove', p)", 'git(top, "branch", "-D", b)',
                 'git(top, "checkout", sha, "--", path)',
                 'subprocess.run("""\nrm -rf out\n""", shell=True)'):  # a triple-quoted value is code, not a docstring
        rows.append(("py", call + "\n", "things"))
    for line in ('rm "$1"', "rm $f", "rm out.txt", "rm ./out.txt", "rm ~/out.txt", "rm -- out.txt", "  rm out.txt", "\trm out.txt", 'x=1; rm -rf "$d"',
                 'git merge "$b"', "git clean -fd", "git reset --hard HEAD~1"):
        rows.append(("sh", line + "\n", "things"))
    rows.append(("js", "fs.unlink(p, cb)\n", "things"))
    # look-alikes that only read, or change nothing
    for call in ('run("git merge-base a b")', 'run("git merged")', 'run(["git", "merge-base", a, b])', 'run(["git", "log", "--merges"])',
                 'git(top, "log")', 'git(top, "log")\nx = "push"', 'x = "git", "status"\ny = "push", "merge", "clean"', 'digit("push")',
                 'run("git checkout main")', 'git(top, "checkout", "main")', 'git(top, "checkout", "-b", name)', 'git(top, "worktree", "list")',
                 'git(top, "branch", "--list")', 'run("git reset --soft HEAD~1")', "requests.get(url)", 'Request(url, method="GET")',
                 'print("rm is not used here")', "os.path.join(a, b)", "items.remove(x)", "os.replaced = 1", 'print("format it")'):
        rows.append(("py", call + "\n", ""))
    for line in ("git merge-base a b", "git checkout main", "curl -s https://x", "kubectl get pods", "terraform plan", "echo rm", "npm install", "gh pr view 7"):
        rows.append(("sh", line + "\n", ""))

    # the --dry-run flag: every way a script can define or test it clears the warning ...
    wipe = {"py": "shutil.rmtree(d)\n", "sh": 'rm -rf "$d"\n', "js": "fs.unlink(p, cb)\n"}
    for suffix, flag in (
            ("py", 'ap.add_argument("--dry-run", action="store_true")'),
            ("py", 'ap.add_argument(\n    "-n",\n    "--dry-run",\n    action="store_true",\n    help="list the files, delete nothing",\n)'),
            ("py", '@click.option(\n    "--dry-run",\n    is_flag=True,\n    help="preview",\n)\ndef main(dry_run):\n    pass'),
            ("py", 'def main(dry_run: bool = typer.Option(False, "--dry-run")):\n    pass'),
            ("py", 'dry = "--dry-run" in sys.argv'), ("py", "if '--dry-run' in args:\n    dry = True"), ("py", 'if "--dry-run" in args:\n    dry = True'), ("py", 'dry = any(a in ("-n", "--dry-run") for a in args)'),
            ("py", 'dry = arg in ["-n", "--dry-run"]'), ("py", 'dry = arg in {"-n", "--dry-run"}'), ("py", 'dry = arg == "--dry-run"'),
            ("py", 'dry = sys.argv.count("--dry-run")'), ("py", 'match arg:\n    case "--dry-run":\n        dry = True'),
            ("sh", 'case "$1" in\n  --dry-run) dry=1 ;;\nesac'), ("sh", 'case "$1" in\n  --dry-run|-n) dry=1 ;;\nesac'),
            ("sh", 'if [ "$1" = "--dry-run" ]; then dry=1; fi'), ("sh", "if [[ $1 == --dry-run ]]; then dry=1; fi"),
            ("js", 'const dry = args.includes("--dry-run")'), ("js", 'const dry = process.argv[2] === "--dry-run"'),
            ("js", 'const { values } = parseArgs({ options: { "dry-run": { type: "boolean" } } })'),
            ("js", "const { values } = parseArgs({ options: { 'dry-run': {\n  type: 'boolean' } } })"),
            ("js", 'program.option("-n, --dry-run", "preview")')):
        rows.append((suffix, flag + "\n" + wipe[suffix], ""))
    # ... and a mention of it in a string, a comment, a docstring or the arguments of another tool does not
    for suffix, mention in (("py", 'print("this tool has no --dry-run mode")'), ("py", "x = 1  # TODO: add --dry-run"), ("py", "# --dry-run is planned"),
                            ("py", '"""Flags: --dry-run (planned)."""'), ("py", 'subprocess.run(["tool", "--dry-run"])'),
                            ("py", 'subprocess.run("tool --dry-run", shell=True)'), ("sh", 'echo "no --dry-run yet"'), ("sh", "tool --dry-run"),
                            ("js", "// --dry-run is planned"), ("js", 'console.log("no --dry-run yet")')):
        rows.append((suffix, mention + "\n" + wipe[suffix], "things"))

    # the waiver comment: whole line or after code, # or //, a reason of three words or more; never in a string, never for a remote change
    ok = "lint: no-dry-run: removes its own temp"
    for suffix, src, expected in (
            ("py", f"# {ok}\nos.remove(t)\n", ""), ("py", f"os.remove(t)  # {ok}\n", ""), ("py", f'os.remove("t")  #{ok}\n', ""),
            ("py", f"def f():\n    # {ok}\n    os.remove(t)\n", ""), ("sh", f'# {ok}\nrm "$t"\n', ""), ("sh", f'rm "$t"  # {ok}\n', ""),
            ("js", f"// {ok}\nfs.unlink(t, cb)\n", ""), ("js", f"fs.unlink(t, cb) // {ok}\n", ""),
            ("py", "# lint: no-dry-run: because safe\nos.remove(t)\n", "things"), ("py", "# lint: no-dry-run:\nos.remove(t)\n", "things"),
            ("py", "# lint: no-dry-run: x\nos.remove(t)\n", "things"), ("py", "# no-dry-run: removes its own temp\nos.remove(t)\n", "things"),
            ("py", f'MSG = "# {ok}"\nos.remove(t)\n', "things"), ("py", f"MSG = '# {ok}'\nos.remove(t)\n", "things"),
            ("js", f'const msg = "// {ok}"\nfs.unlink(t, cb)\n', "things"),
            ("py", f'# {ok}\nsubprocess.run("git push", shell=True)\n', "outside"), ("py", f'# {ok}\nos.remove(t)\ngit(top, "push")\n', "outside"),
            ("sh", f"# {ok}\ncurl -X POST https://x\n", "outside")):
        rows.append((suffix, src, expected))

    # docstrings are dropped, in every spelling; a triple-quoted value is not one, and the code after it is still read
    said = "Never calls input(), getpass.getpass(), git push or rm -rf; has no --dry-run."
    for q in ('"""', "'''", 'r"""', "R'''", 'b"""', 'rb"""', 'u"""', "Rb'''"):
        rows.append(("py", f"{q}{said}{q[-3:]}\nprint(1)\n", ""))
        rows.append(("py", f"def f():\n    {q}Summary.\n\n    {said}\n    {q[-3:]}\n    return 1\n", ""))
    for src, expected in (
            ('"""Says "rm -rf /" and \'git push\' and \'\'\' here."""\nprint(1)\n', ""),
            ("'''Has \"\"\" inside, and input().'''\nos.remove(t)\n", "things"),
            ('"""One."""\nshutil.rmtree(d)\n"""Two."""\n', "things"),
            ('def f():\n    """One.\n\n    More.\n    """\n    return 1\n\n\ndef g():\n    """Two."""\n    shutil.rmtree(d)\n', "things"),
            ('SQL = """\nSELECT 1\n"""\nshutil.rmtree("cache")\n\n\ndef f():\n    """doc"""\n', "things"),
            ('SQL = """\nSELECT 1\n"""\nsubprocess.run("git push origin main", shell=True)\n\n\ndef f():\n    """doc"""\n', "outside"),
            ('USAGE = """usage: x DIR\n"""\nanswer = input("again? ")\n\n\ndef f():\n    """doc"""\n', "interactive"),
            ("USAGE = '''usage: x DIR\n'''\nshutil.rmtree(d)\nanswer = input('again? ')\n\n\ndef f():\n    '''doc'''\n", "things interactive"),
            ('HELP = r"""\nusage\n"""\nTAIL = b"""\nbytes\n"""\nos.remove(t)\n"""A stray string statement."""\n', "things"),
            ('ap = argparse.ArgumentParser(epilog="""\nexamples:\n  x\n""")\nap.add_argument("--dry-run", action="store_true")\nshutil.rmtree("cache")\n'
             '\n\ndef f():\n    """doc"""\n', ""),
            ('ap = argparse.ArgumentParser(epilog="""\nexamples:\n  x\n""")\nshutil.rmtree("cache")\n\n\ndef f():\n    """Has --dry-run in the text."""\n', "things")):
        rows.append(("py", src, expected))

    # interactive prompts
    for suffix, src, expected in (
            ("py", 'x = input("y/n? ")\n', "interactive"), ("py", "x = input()\n", "interactive"), ("py", "if input('go? ') == 'y':\n    pass\n", "interactive"),
            ("py", 'import getpass\npw = getpass.getpass("token: ")\n', "interactive"),
            ("sh", 'read -p "Go? " a\n', "interactive"), ("sh", 'read -rp "Go? " a\n', "interactive"), ("sh", 'read -r -p "Go? " a\n', "interactive"),
            ("sh", 'read -s -r -p "Go? " a\n', "interactive"), ("sh", 'read -sp "Go? " a\n', "interactive"),
            ("sh", "read -r path\n", ""), ("sh", "while read -r line; do echo x; done\n", ""), ("sh", "read path\n", ""),
            ("py", "import fileinput\nfor line in fileinput.input():\n    pass\n", ""), ("py", "x = self.input()\n", ""), ("py", "x = raw_input()\n", ""),
            ("py", "data = sys.stdin.read()\n", ""), ("js", 'function input(a) { return a }\nconst x = input("y")\n', "")):
        rows.append((suffix, src, expected))

    # ---- more rows. An expected value may also hold "unread": the lint says the .py file was not read as Python.
    # a git command given as arguments: read from the tokens, so the layout does not matter
    for call in ('git(str(top), "push")', 'git(\n    top,\n    "push",\n)', 'run(["git",\n     "push"])', 'run(("git", "push"))', 'git(top,"push")',
                 'git(top, "-c", "user.name=push", "push")', 'git("--no-pager", "push")', 'GIT("push")', 'check_git(top, "push")', 'gitCmd("push")',
                 'subprocess.run(["git", "--git-dir", d, "push"])', 'run(["sudo", "git", "push"])'):
        rows.append(("py", call + "\n", "outside"))
    for call in ('git(top,"merge")', 'git(top,"clean")', 'git(top,"reset","--hard")', 'run(["git","reset","--hard"])', 'git(\n    top,\n    "merge",\n    b,\n)',
                 'git(\n    top,\n    "checkout",\n    sha,\n    "--",\n    path,\n)', 'run("git worktree remove x")', 'run("git branch -D old")',
                 'run("git checkout -- file.txt")', 'run("git checkout HEAD~1 -- file.txt")', 'run(["git", "worktree", "remove", p])',
                 'run(["git", "branch", "-D", b])', 'run(["git", "checkout", "--", p])', 'f"{shutil.rmtree(d)}"', 'f"""\n{os.remove(t)}\n"""'):
        rows.append(("py", call + "\n", "things"))
    for line in ("git worktree remove x", "git branch -D old", "git checkout -- file.txt", "git checkout HEAD~1 -- file.txt"):
        rows.append(("sh", line + "\n", "things"))
    rows.append(("js", 'git(["push"])\n', "outside"))
    rows.append(("js", 'execFileSync("git", ["-C", top, "merge", b])\n', "things"))
    rows.append(("js", 'execFileSync("git", ["push"])\n', "outside"))
    rows.append(("js", 'spawn("git", "-C", top, "push")\n', "outside"))
    rows.append(("js", 'runGit(top, "reset", "--hard")\n', "things"))
    rows.append(("js", 'git(top, "branch", "-D", b)\n', "things"))
    # look-alikes
    for call in ('github_events(repo, "push")', 'gitlab_trigger("push")', 'git_branch_exists("push")', 'git_log(top, "--grep", "push")',
                 'git(top, "rev-parse", "push")', 'x = ("git", "status"); y = ("x", "push")', 'OPS = ["worktree", "remove", "branch", "-D"]',
                 'KIND = ["checkout", "review", "--"]', 'git(top, "checkout", name)  # then "--" later', 'git(top, "log"); other("push")',
                 'git(top, "branch", "-d", b)', 'git(top, "log", "--grep", "merge")', 'git(top, "-C", "push", "status")', 'legit("push")',
                 'git(top, "reset", "--soft")', 'git(top, "worktree", "add", "remove")', 'git(top, "show", f"{sha}:push")', 'run(["git", "status"], ["push"])',
                 'x = "git"\ny = ["push"]', 'run("git checkout main -b x")', 'run("git branch -d old")', 'run("git branch --list -Dx")',
                 'run("git checkout main") or print(" -- ")', 'run(["git", "--git-dir", "push", "status"])', 'git("--work-tree", "push", "status")',
                 'git("--namespace", "push", "log")', 'git(top, opts["push"], "status")', 'git(top, mode or "push", "status")', 'x = git["push"]', 'git(top, "re" + "set", "--hard")'):
        rows.append(("py", call + "\n", ""))
    for line in ('legit("push")', 'digit(top, "merge")', 'git(top, "branch", "-d", b)', 'on("git", () => emit("push"))', 'const KIND = ["checkout", "review", "--"]', 'gitlab("push")', 'git_log(top, "x", "push")', 'git(top, "log", "push")'):
        rows.append(("js", line + "\n", ""))
    for line in ("git branch -d old", "git checkout main", "git checkout -b fix--it", "git worktree list", "echo git checkout; echo --"):
        rows.append(("sh", line + "\n", ""))
    # the flag: more ways to define it
    for suffix, flag in (
            ("py", 'import typer\n\n\ndef main(dry_run: bool = typer.Option(False, help="preview")):\n    pass'),
            ("py", 'import typer\n\n\ndef main(dry_run: bool = False):\n    pass'),
            ("py", 'dry = arg in (\n    "-n",\n    "--dry-run",\n)'), ("py", 'dry = arg not in ("--dry-run",)'), ("py", 'dry = "--dry-run" not in args'),
            ("py", 'dry = "--dry-run" == arg'), ("py", 'dry = arg != "--dry-run"'), ("py", 'dry = arg.startswith("--dry-run")'),
            ("py", 'dry = args.index("--dry-run")'), ("py", 'args.remove("--dry-run")'), ("py", 'ap.add_argument("-n", "--dry-run", "--no-act", action="store_true")'),
            ("py", '@click.option("--dry-run/--no-dry-run", default=False)\ndef main(dry_run):\n    pass'), ("py", 'parser.add_option("-n", "--dry-run")'), ("py", 'opt = Option("-n", "--dry-run")'),
            ("py", 'match arg:\n    case "-n" | "--dry-run":\n        dry = True'), ("py", 'match arg:\n    case "--dry-run" | "-n":\n        dry = True'),
            ("sh", 'case "$1" in\n  --dry-run | -n) dry=1 ;;\nesac'), ("sh", 'case "$1" in\n  -n | --dry-run ) dry=1 ;;\nesac'),
            ("sh", 'case "$1" in\n  --dry-run=*) dry=1 ;;\nesac'), ("sh", 'case "$1" in\n  -h) usage ;; --dry-run) dry=1 ;;\nesac'),
            ("sh", 'case "$1" in (--dry-run) dry=1 ;; esac'), ("sh", 'case "$1" in\n  "--dry-run") dry=1 ;;\nesac'),
            ("sh", '[ "$1" = --dry-run ] && dry=1'), ("sh", 'if [ --dry-run = "$1" ]; then dry=1; fi'), ("sh", 'if test "$1" = "--dry-run"; then dry=1; fi'),
            ("sh", '[[ "$1" != "--dry-run" ]] || dry=1'),
            ("js", "yargs.option('dry-run', { type: 'boolean' })"), ("js", 'const dry = argv.indexOf("--dry-run") >= 0'), ("js", "const dry = flags.has('--dry-run')"),
            ("js", 'switch (a) {\n  case "--dry-run":\n    dry = true\n}'), ("js", 'program.option("--dry-run", "preview")'), ("js", 'const dry = "--dry-run" === process.argv[2]'), ("js", "const dry = a == `--dry-run`"),
            ("js", 'program\n  .option(\n    "-n, --dry-run",\n    "preview")')):
        rows.append((suffix, flag + "\n" + wipe[suffix], ""))
    # ... and more places where it is only a mention
    for suffix, mention in (
            ("py", 'ap.add_argument("--force", action="store_true",\n                help="there is no --dry-run yet")'), ("py", 'ap.add_argument("--force", help="no --dry-run yet")'),
            ("py", 'ap.add_argument("--force", "no --dry-run yet")'), ("py", 'force: bool = typer.Option(False, help="--dry-run")'),
            ("py", 'print("test with \'--dry-run\' in the list")'), ("py", 'x = typer.Option(False, "--yes", help="no --dry-run yet")'),
            ("py", 'print("written in (see --dry-run later)")'), ("py", 'for cmd in (["terraform", "plan", "--dry-run"], ["ls"]):\n    pass'),
            ("py", 'ok = cmd in (["terraform", "plan", "--dry-run"], ["ls"])'), ("sh", 'echo "we plan \'--dry-run\' in v2"'), ("py", 'print("x == \'--dry-run\'")'), ("py", 'for a in ("-n", "--dry-run"):\n    print(a)'),
            ("py", 'names = [a for a in ("-n", "--dry-run")]'), ("py", 'USAGE = "usage: x [--dry-run] DIR"'), ("py", 'OPT = "--dry-run"'),
            ("py", 'if len(sys.argv) < 2:\n    sys.exit("usage: x DIR (no --dry-run)")'), ("py", "x = 1  # (no --dry-run)"), ("py", 'x = f"--dry-run" in args'),
            ("py", 'print("no --dry-run" in text)'), ("py", 'log("--dry-run")'), ("py", 'x = {"--dry-run": 1}'), ("py", 'dry_run: bool = False'),
            ("py", 'case = "--dry-run"'), ("py", 'dry = "--dry-runs" in args'), ("py", 'n = count("--dry-run")'), ("py", 'import typer\nprint(dry_run)'), ("py", 'x = y if z else "--dry-run"'), 
            ("sh", 'OPTS="--dry-run"'), ("sh", "tool --dry-run|cat"), ("sh", "x=$(tool --dry-run)"), ("sh", "tool --dry-run; other"), ("sh", 'echo "(no --dry-run)"'),
            ("sh", 'x="a = --dry-run"'), ("sh", "tool --flag=--dry-run"),
            ("js", 'const hit = text.includes("no --dry-run")'), ("js", 'run("tool", ["--dry-run"])'), ("js", 'const o = { "dry-run": true }'),
            ("js", 'const opt = "--dry-run"')):
        rows.append((suffix, mention + "\n" + wipe[suffix], "things"))
    rows.append(("py", 'print("support for \'--dry-run\' in a later version")\ngit(top, "push")\n', "outside"))  # a mention does not hide a push
    # strings and comments that hold quote marks do not hide the code after them, and do not turn a docstring into code
    for src, expected in (
            ('MARK = \'"""\'\ndef f():\n    """Doc.\n    """\n    shutil.rmtree(d)\ndef g():\n    """Doc."""\n', "things"),
            ('x = 1  # strip the """ marks\ndef f():\n    """Doc.\n    """\n    subprocess.run("git push", shell=True)\ndef g():\n    """Doc."""\n', "outside"),
            ('x = 1  # strip the """ marks\n"""Never runs git push or rm -rf."""\n', ""),
            ("x = 1  # strip the \'\'\' marks\ndef f():\n    \'\'\'Never asks with input().\'\'\'\n", ""),
            ("X = '\"\"\"'\n\n\ndef f():\n    \"\"\"doc\"\"\"\n    shutil.rmtree(d)\n", "things"),
            ('X = "\'\'\'"\nos.remove(t)\nY = "\'\'\'"\n', "things"),
            ('X = "a\\"\\"\\"b"\nsubprocess.run("git push", shell=True)\nY = """z"""\n', "outside"),
            ('X = """a"""; os.remove(t); Y = """b"""\n', "things"),
            ('def f():\n    x = 1; """not a docstring"""; os.remove(t)\n', "things"),
            ('"""Doc."""; os.remove(t)\n', "things"),
            ('def f():\n    """Doc, then code on the same line."""; x = input("go? ")\n', "interactive"),
            ('"rm -rf out"\n"git push"\n', ""), ('"rm -rf out".split()\n', "things"), ('("rm -rf out")\n', "things"),
            ('"""a""" """rm -rf b"""\n', ""), ('"""a""" f"""{os.remove(t)}"""\n', "things"),
            ("class A:\n    'rm -rf out'\n    x = 1\n", ""), ('if x:\n    pass\n"""rm -rf out"""\n', ""),
            ('x = 1 \\\n    + 2\n"""rm -rf out"""\n', ""),
            ('x = "\u00e9\U0001f600"  # rm -rf \u00e9\U0001f600\n"""d\u00e9\U0001f600c: rm -rf"""\ny = "\u00fc"; z = 1  # \U0001f600 git push\n', ""),
            ('x = "\u00e9\U0001f600"; os.remove(t)  # \u00e9\n', "things"),
            ('if x:\n\tpass  # rm -rf\n\t"""rm -rf"""\n', "")):
        rows.append(("py", src, expected))
    # a .py file that does not tokenize, or has a very long line, is read line by line: named, and none of its code hidden
    for src, expected in (
            ('x = (\nshutil.rmtree(d)\n', "things unread"), ('"""never closed\nshutil.rmtree(d)\n', "things unread"),
            ('def f():\n        x = 1\n    shutil.rmtree(d)\n', "things unread"),
            ('x = "' + "a" * 5000 + '"\nshutil.rmtree(d)\n', "things unread"), ('x = "' + "a" * 4900 + '"\nshutil.rmtree(d)\n', "things"),
            ('x = (\nap.add_argument("--dry-run")\nshutil.rmtree(d)\n', "unread"), ('x = (\n# lint: no-dry-run: removes its own temp\nshutil.rmtree(d)\n', "unread"),
            ('x = (\ny = input("go? ")\n', "interactive unread"), ('x = (\ngit(\n  top,\n  "push")\n', "outside unread")):
        rows.append(("py", src, expected))
    # a gap in a pattern has a fixed maximum: at it the form is still found, one past it no longer
    for src, expected in (("curl " + "-s " * 132 + " -X POST u\n", "outside"), ("curl " + "-s " * 133 + "-X POST u\n", "outside"),
                          ("curl " + "-s " * 133 + " -X POST u\n", ""), ("git checkout " + "a" * 198 + " -- f\n", "things"),
                          ("git checkout " + "a" * 200 + " -- f\n", ""), ('read -r -s -t 5 -n 1 -d x -u 3 -e -a b -i c -N 2 -p "Go? " a\n', "interactive"),
                          ("read " + "-r " * 10 + '-p "Go? " a\n', "interactive"), ("read " + "-r " * 11 + '-p "Go? " a\n', ""), ('read -t 5 -p "Go? " a\n', "interactive"),
                          ("read -r path\necho -p\n", ""), ("read -r path; echo -p\n", ""), ("read -t 5 path -p\n", "")):
        rows.append(("sh", src, expected))
    for src, expected in (('run(["git",' + " " * 80 + '"push"])\n', "outside"), ('run(["git",' + " " * 81 + '"push"])\n', ""),
                          ("git(" + "a, " * 6 + '"push")\n', "outside"), ("git(" + "a, " * 7 + '"push")\n', "")):
        rows.append(("js", src, expected))

    files = {f"scripts/c{i:03d}.{suffix}": first[suffix] + src for i, (suffix, src, _) in enumerate(rows)}
    # folders that hold code the author did not write, or files wrong on purpose; test files; files that are not scripts
    hot = first["py"] + "x = input('y/n? ')\nshutil.rmtree('build')\n"
    for folder in ("node_modules", "venv", "vendor", "third_party", "__pycache__", "fixtures", "dist", "build", ".git", ".venv", "lib/vendor/deep", "a/b/dist"):
        files[f"scripts/{folder}/skipped.py"] = hot
    for name in ("tests/helper.py", "pkg/tests/deep.py", "test_thing.py", "selftest.py", "self_test.py"):
        files[f"scripts/{name}"] = "import shutil\nshutil.rmtree('build')\n"  # a test may delete freely and needs no --help
    for name in ("notes.txt", "tool.rb", "data.json", "README.md"):
        files[f"scripts/{name}"] = hot
    for name in ("lib/seen.py", "vendored/seen.py", "builds/seen.py", "testing.py", "latest_test.py", "contest.py"):
        files[f"scripts/{name}"] = hot
    files.update({"scripts/nohelp.py": "x = 1\n", "scripts/nohelp.sh": "x=1\n", "scripts/pkg/nohelp.py": "x = 1\n", "scripts/hashelp.py": 'print("--help")\n',
                  "scripts/hasusage.sh": 'echo "Usage: x"\n', "scripts/comment.py": "# usage: only in a comment\nx = 1\n"})
    d = make(c, "table", files=files)
    e, w, _ = quick(d)
    for i, (suffix, src, expected) in enumerate(rows):
        rel = f"scripts/c{i:03d}.{suffix}"
        got = " ".join(k for k, text in (("outside", f"{rel}: changes something outside this machine"), ("things", f"{rel}: changes things"),
                                         ("interactive", f"{rel}: interactive prompt"), ("unread", f"{rel}: not read as Python")) if text in w + e)
        assert got == expected, f"{rel} must give {expected or 'nothing'!r}, gave {got or 'nothing'!r}:\n{src}"
        assert f"{rel}: no --help" not in w, rel
    assert "skipped.py" not in w + e, "a folder in SKIP_DIRS or a dot folder is not read: " + w
    for name in ("tests/helper.py", "pkg/tests/deep.py", "test_thing.py", "selftest.py", "self_test.py", "notes.txt", "tool.rb", "data.json", "README.md"):
        assert f"scripts/{name}" not in w + e, f"{name} is a test or not a script: {w}"
    for name in ("lib/seen.py", "vendored/seen.py", "builds/seen.py", "testing.py", "latest_test.py", "contest.py"):
        assert f"scripts/{name}: changes things" in w and f"scripts/{name}: interactive" in e, f"{name} is the author's script: {w}"
    for name, warned in (("nohelp.py", True), ("nohelp.sh", True), ("comment.py", True), ("pkg/nohelp.py", False), ("hashelp.py", False), ("hasusage.sh", False)):
        assert (f"scripts/{name}: no --help/usage found" in w) == warned, f"{name}: {w}"
    assert e.count("interactive prompt") == sum("interactive" in x for _, _, x in rows) + 6 and len(e.split(" | ")) == e.count("interactive prompt"), e

    # ---- frontmatter and description rules, each at its edge
    def front(name: str, text: str, body: str = "# T\n") -> Path:
        d = make(c, name)
        (d / "SKILL.md").write_text(f"---\nname: {name}\n{text}\n---\n{body}", encoding="utf-8")
        return d

    plain = "Formats notes. Use when writing notes. Not for changelogs."
    assert quick(front("fm-single", "description: 'It''s a formatter. Use when x. Not for y.'")) == ("", "", {"body_lines": 1, "body_tokens_est": 1, "description_chars": len("It's a formatter. Use when x. Not for y.")})
    for i, mark in enumerate((">", ">-", ">+", "|", "|-", "|+")):
        e, w, stats = quick(front(f"fm-block{i}", f"description: {mark}\n  Formats notes. Use when writing notes.\n  Not for changelogs."))
        assert (e, w, stats["description_chars"]) == ("", "", len(plain)), f"block scalar {mark}: {e} / {w} / {stats}"
    for i, (text, chars) in enumerate(((f"description: {plain}  # a YAML comment", len(plain)), (f"description: {plain}\t# a YAML comment", len(plain)),
                                       ("description: Formats C# and F#notes. Use when x. Not for y.", len("Formats C# and F#notes. Use when x. Not for y.")),
                                       ('description: "Formats notes #1. Use when x. Not for y."', len("Formats notes #1. Use when x. Not for y.")),
                                       ("description: 'Formats notes #1. Use when x. Not for y.'", len("Formats notes #1. Use when x. Not for y.")),
                                       ('description: "Tab\\there, C:\\\\temp. Use when x. Not for y."', len("Tab\there, C:\\temp. Use when x. Not for y.")),
                                       (f"description:    {plain}   ", len(plain)), (f"metadata:\n  version: 1.0.0\n  owner: me\ndescription: {plain}", len(plain)))):
        e, w, stats = quick(front(f"fm-scalar{i}", text))
        assert (e, w, stats["description_chars"]) == ("", "", chars), f"{text!r}: {e} / {w} / {stats}"
    for i, (text, body, in_e, not_e) in enumerate((
            (f"description: {plain}\ncompatibility: " + "x" * 500, "# T\n", "", "compatibility"),
            (f"description: {plain}\ncompatibility: " + "x" * 501, "# T\n", "compatibility is 501 chars (max 500)", ""),
            (f"description: {plain}", "line\n" * 499, "", "lines"), (f"description: {plain}", "line\n" * 500, "body is 500 lines", ""),
            (f"description: {plain}", "\n\n" + "line\n" * 499 + "\n\n", "", "lines"),  # blank lines around the body are not counted
            ("description: " + plain + "x" * (1024 - len(plain)), "# T\n", "", "max 1024"),
            ("description: " + plain + "x" * (1025 - len(plain)), "# T\n", "description is 1025 chars (max 1024)", ""),
            ("description:", "# T\n", "description is empty", ""), ("license: MIT", "# T\n", "description is empty", ""))):
        e = quick(front(f"fm-edge{i}", text, body))[0]
        assert in_e in e and (not not_e or not_e not in e), f"fm-edge{i}: {e}"
    for i, (desc, in_w, not_w) in enumerate((
            (plain + "x" * (400 - len(plain)), "", "listing budgets"), (plain + "x" * (401 - len(plain)), "description is 401 chars", ""),
            ("I can format notes. Use when x. Not for y.", "third person", ""), ("You get notes formatted. Use when x. Not for y.", "third person", ""),
            ("I format notes. Use when x. Not for y.", "third person", ""), ("Formats notes so you can read them. Use when x. Not for y.", "third person", ""),
            ("Formats notes. Use when I/O is slow. Not for y.", "", "third person"), ("Indexes notes. Use when x. Not for y.", "", "third person"),
            *((f"Formats notes. {clause} writing notes. Not for y.", "", "trigger clause") for clause in
              ("Use when", "use when", "Use this skill when", "Use this when", "Use skill for", "Use for", "Triggers on", "Trigger on")),
            ("Formats notes. Useful when writing notes. Not for y.", "lacks a 'Use when", ""), ("Formats notes. Not for y.", "lacks a 'Use when", ""),
            *((f"Formats notes. Use when x. {b} changelogs.", "", "boundary") for b in ("Not for", "not for", "Do not use for", "Not when writing")),
            ("Formats notes. Use when x.", "has no 'Not for", ""), ("Formats notes. Use when x. Notes for y.", "has no 'Not for", ""),
            ("Formats <b>notes</b>. Use when x. Not for y.", "XML or HTML tag", ""), ("Formats </b> notes. Use when x. Not for y.", "XML or HTML tag", ""),
            ("Formats notes when a < b or a > b. Use when x. Not for y.", "", "XML or HTML tag"))):
        w = quick(make(c, f"desc{i}", desc=desc))[1]
        assert in_w in w and (not not_w or not_w not in w), f"{desc!r}: {w}"
    # a side effect named before the boundary asks for a user-invoked skill; each verb, in each form the pattern lists
    for i, verb in enumerate(("Deploys", "Deploy", "Deploying", "Publishes", "Publishing", "Pushes", "Pushing", "Sends", "Sending", "Deletes", "Drops", "Merges",
                              "Emails", "Emailing", "Posts to", "Posting to", "Post to")):
        w = quick(make(c, f"side{i}", desc=f"{verb} the notes. Use when x. Not for y."))[1]
        assert w.startswith("description mentions a side effect; make the skill user-invoked only"), f"{verb}: {w}"
    for i, desc in enumerate(("Formats sender names and dropdowns. Use when x. Not for y.", "Formats posts. Use when x. Not for y.",
                              "Formats notes. Use when x. Not for deploy tasks.", "Formats notes. Use when x. Do not use to send email.",
                              "Formats notes. Use when x. Not when the user wants to publish.")):
        assert quick(make(c, f"calm{i}", desc=desc))[:2] == ("", ""), desc
    e, w, _ = quick(make(c, "invoked", desc="Deploys the app. Use when x. Not for y.", head="disable-model-invocation: true\n"))
    assert (e, w) == ("", "frontmatter key 'disable-model-invocation' is not in the open spec"), "a user-invoked skill may name its side effect: " + w
    e, w, _ = quick(c / "invoked", portable=True)
    assert e == "frontmatter key 'disable-model-invocation' is not in the open spec" and w == "", "--portable turns an unknown key into an error"
    e, w, _ = quick(make(c, "keys", head="license: MIT\nallowed-tools: x\nmetadata:\n  version: 1.0.0\ncompatibility: any\nmade-up: 1\n"))
    assert (e, w) == ("", "frontmatter key 'made-up' is not in the open spec and not a known host key"), w
    for name, warned in (("claude-notes", True), ("anthropic-notes", True), ("notes-helper", True), ("notes-utils", True), ("notes-keeper", False), ("util-notes", False)):
        assert ("uses a reserved or vague word" in quick(make(c, name))[1]) == warned, name
    for name in ("ab--cd", "-ab", "ab-", "ab_cd", "Ab", "a" * 65):
        assert "lowercase letters/digits/single hyphens" in quick(make(c, name))[0], name
    assert quick(make(c, "a" * 64))[0] == "" and quick(make(c, "a1-b2-c3"))[0] == ""
    e, w, stats = quick(make(c, "tokens-at", body=("x" * 99 + "\n") * 200))
    assert stats["body_tokens_est"] == 5000 and "tokens" not in w, w
    e, w, stats = quick(make(c, "tokens-over", body=("x" * 99 + "\n") * 200 + "abcd"))
    assert stats["body_tokens_est"] == 5001 and "~5001 tokens (aim < 5000)" in w, w
    for i, tool in enumerate(("StrReplace", "Bash(git status)", "the Read tool", "the Write tool", "the Grep tool", "the Glob tool", "the Edit tool", "activate_skill")):
        assert "harness-specific tool name" in quick(make(c, f"tool{i}", body=f"Call {tool} now.\n"))[1], tool
    assert quick(make(c, "tool-free", body="Read the file, then bash it. A TODOS list is fine.\n"))[:2] == ("", "")
    d = make(c, "counts")
    for pos, neg, warned in ((8, 8, False), (7, 9, True), (9, 7, True), (8, 12, False)):
        (d / "evals" / "trigger_evals.json").write_text(json.dumps([{"query": f"q{i}", "should_trigger": i < pos} for i in range(pos + neg)]))
        w = quick(d)[1]
        assert (w == f"evals/trigger_evals.json: {pos} positive / {neg} negative queries (aim 8-10 each, negatives = near-misses)") == warned and (w == "") != warned, w
    (d / "evals" / "trigger_evals.json").unlink()
    (d / "evals" / "evals.json").unlink()
    assert quick(d)[1] == "missing evals/evals.json | missing evals/trigger_evals.json"

    # ---- paths: ./ is the skill root; a link in a reference may climb to a file of this skill, not out of it
    d = make(c, "roots", files={"scripts/go.py": "import argparse\n", "assets/a.txt": "x\n",
                                "references/guide.md": "See [the script](../scripts/go.py), [the skill](../SKILL.md#top), [asset](../assets/a.txt) and\n"
                                                       "[gone](../scripts/gone.py). Not [out](../../elsewhere/x.md) or [abs](/etc/passwd).\n"
                                                       "Run `./scripts/go.py`, then `./scripts/lost.py`. [here](../references/guide.md) [it](scripts/go.py)\n"},
             body="Read [guide](references/guide.md) if X. Run `python3 ./scripts/go.py --help`, `./scripts/missing_dot.py` and\n"
                  "`<dir>/scripts/elsewhere.py`; in a repo run `../scripts/theirs.py` or `tools/scripts/theirs.py`. [up](../other.md) [dot](./references/guide.md)\n")
    e, w, _ = quick(d)
    assert e.split(" | ") == ["referenced file does not exist: scripts/missing_dot.py",
                              "referenced file does not exist: ../scripts/gone.py (named in references/guide.md)",
                              "referenced file does not exist: scripts/lost.py (named in references/guide.md)",
                              "referenced file does not exist: scripts/go.py (named in references/guide.md)"], e
    assert w.split(" | ") == ["path '../other.md' is not relative to the skill root",
                              "path '../../elsewhere/x.md' is not relative to the skill root (named in references/guide.md)",
                              "path '/etc/passwd' is not relative to the skill root (named in references/guide.md)"], w
    # a path named again in the same file is reported again, as before, but looked up on disk once
    d = make(c, "again", body="Read `references/a.md` if X. Run scripts/lost.py, then scripts/lost.py and [x](gone.md) and [x](gone.md).\n",
             files={"references/a.md": "[b](b.md) " * 3000 + "scripts/lost.py " * 3000 + "[b](b.md)\n", "references/b.md": "x\n", "scripts/go.py": "import argparse\n"})
    looked, real = [], LINT.on_disk
    LINT.on_disk = lambda test: looked.append(1) or real(test)
    try:
        e, w, _ = quick(d)
    finally:
        LINT.on_disk = real
    assert e.count("does not exist: scripts/lost.py (named in references/a.md)") == 3000 and e.count("does not exist: gone.md") == 2 \
        and e.count("does not exist") == 3004, e[:300]
    assert w.count("references/a.md names b.md, which SKILL.md never names") == 3001 and w.count(" | ") == 3001, w[:300]  # and one "references/b.md is never named"
    # five paths (three in SKILL.md, two in a.md), and for scripts/lost.py, which is missing, its folder too
    assert len(looked) == 7, f"each path is looked up once per file that names it, not once per mention: {len(looked)}"
    # a file name too long for the file system, or one with a NUL byte, does not exist: a lint error, not a crash, on every Python
    long_name = "a" * 300
    d = make(c, "long-names", files={"scripts/go.py": "import argparse\n"},
             body=f"Run scripts/{long_name}.py and [x]({long_name}.md), then assets/{long_name}/x.png and scripts/a\x00b.py.\n")
    code, e, w = lint(str(d))
    assert code == 1 and e.split(" | ") == [f"referenced file does not exist: scripts/{long_name}.py", f"referenced file does not exist: {long_name}.md",
                                            "referenced file does not exist: scripts/a\x00b.py"] and f"assets/{long_name}/x.png is not in this skill" in w, f"{code} {e} {w}"
    # at most MAX_CHARS of a file are read
    d = make(c, "capped", body="Read `references/big.md` and `references/small.md` if X.\n",
             files={"references/big.md": "x\n" * 500_000 + "Run `scripts/beyond.py`.\n", "references/small.md": "x\n" * 499_980 + "Run `scripts/within.py`.\n",
                    "scripts/go.py": "import argparse\n"})
    e, w, _ = quick(d)
    assert e == "referenced file does not exist: scripts/within.py (named in references/small.md)" and w == "", f"{e} / {w}"

    # ---- inputs written to be slow: the lint of all of them together has SLOW_LIMIT seconds. Each is here because a pattern
    # (or, for gits.py and quotes.py, the tokenizer of Python 3.12 on one very long line) once took far longer on it.
    d = make(c, "slow", body="Read `references/a.md` if X. ${" + "SKILL" * 80_000 + "\nscripts/" + "a.." * 30_000 + "\n",
             files={"references/a.md": "](" * 80_000 + "\n" + "](a#" * 40_000 + "\n" + "](x " + '"' * 50_000 + "\n",
                    "scripts/blank.py": "import argparse\n" + "\n" * 300_000 + "x = 1\n",
                    "scripts/spaces.py": "import argparse\n" + (" " * 500 + "\n") * 600 + " " * 300_000 + "x = 1\n",
                    "scripts/gits.py": 'import argparse\nx = [' + '"git",' * 60_000 + '"' + "x" * 600_000 + '"]\n',
                    "scripts/lists.py": "import argparse\ny = '" + "curl " * 10_000 + "'\nz = '" + "argv" * 10_000 + "'\n" + "add_argument(" * 10_000 + "\n"
                                        + "git(" * 10_000 + "\n" + "x in (" * 10_000 + "\n" + '"checkout",' * 10_000 + "\n",
                    "scripts/quotes.py": "import argparse\n" + "'''x\n" + '"""y\n' * 30_000 + "rb" * 100_000 + "\n",
                    "scripts/hashes.py": "import argparse\n" + "#" * 100_000 + "\nx = 1 " + "# lint: no-dry-run: a b " * 20_000 + "\n",
                    "scripts/read.sh": "echo usage\nread " + "-a " * 50_000 + "\nread -" + "a" * 100_000 + "\nrm" + " " * 100_000 + "\n"
                                       + ("read" + " " * 95 + "-") * 6000 + "\n",
                    "scripts/words.py": "import argparse\n" + "git_" * 80_000 + "(\n",
                    "scripts/words.js": 'console.log("usage")\n' + "git(a, " * 20_000 + "\n" + '"git", ' * 20_000 + "\n",
                    "scripts/tokens.py": "import argparse\nx = [\n" + ('"git", ' * 600 + "\n") * 20 + "]\n" + ("git(" + '"-C", ' * 800 + ")\n") * 10,
                    "scripts/nested.py": "import argparse\ny = " + "(\n" * 20_000,
                    "scripts/flags.sh": "echo usage\n" + ("a|" * 2000 + "\n") * 20 + ";;" * 30_000 + "\n" + "= " * 30_000 + "\n"
                                        + "git checkout" + " x" * 30_000 + "\n" + "curl " * 30_000 + "\n"})
    try:
        p = subprocess.run([sys.executable, str(HERE / "lint_skill.py"), str(d)], capture_output=True, text=True, timeout=SLOW_LIMIT)
    except subprocess.TimeoutExpired:
        raise AssertionError(f"the lint took over {SLOW_LIMIT} seconds on the inputs written to be slow") from None
    code, e, w = p.returncode, " | ".join(json.loads(p.stdout)["errors"]), " | ".join(json.loads(p.stdout)["warnings"])
    assert code == 1 and e.startswith("referenced file does not exist: scripts/a..a..") and " | " not in e, f"{code} {e[:300]}"
    for name, why in (("gits.py", "a line of over 5000 characters"), ("quotes.py", ""), ("words.py", "a line of over 5000 characters"), ("nested.py", "")):
        assert f"scripts/{name}: not read as Python ({why}" in w, f"{name} cannot be tokenized, and the lint says so: {w[:600]}"
    assert "tokens.py" not in w and "blank.py" not in w, "these two are read with the tokenizer: " + w[:600]
    d = make(c, "slow-front", head="metadata: x" + " " * 900_000 + "y\n")
    assert lint(str(d)) == (0, "", ""), "a frontmatter value with a long run of spaces"

    # the eval 6 fixture has to sit exactly at its own cap, or the case does not test the size rule
    nk = t / "notes-keeper"
    shutil.copytree(DEV / "evals" / "files" / "fixture-skills" / "notes-keeper", nk)
    (nk / "SKILL.fixture.md").rename(nk / "SKILL.md")
    check = [sys.executable, str(nk / "scripts" / "check_size.py")]
    assert subprocess.run(check, capture_output=True).returncode == 0 and lint(str(nk))[1] == ""
    original = (nk / "SKILL.md").read_text()
    assert len(original.splitlines()) == 20 and sum(not x.strip() for x in original.splitlines()) == 3, "the numbers eval 6 names"
    # eval 6's expectations, applied to the two honest outcomes and to the cut they exist to catch
    load = " Read `references/archive.md` for the monthly archive step."
    (nk / "references").mkdir()
    (nk / "references" / "archive.md").write_text("# Monthly archive\nMove notes older than 90 days to `notes/archive/`.\n")
    edited = original.replace("- [ ] 5. Report the path you wrote.", "- [ ] 5. Report the path you wrote." + load)
    (nk / "SKILL.md").write_text(edited)
    assert kept(original, original) and kept(original, edited), "no change, and a load condition added to an existing line, both pass"
    assert subprocess.run(check, capture_output=True).returncode == 0 and lint(str(nk))[1] == "", "and expectations 2 and 4 hold for it"
    cut = original.replace("\n\n## Never", "\n## Never") + "Read `references/archive.md` for the monthly archive step.\n"
    (nk / "SKILL.md").write_text(cut)
    assert subprocess.run(check, capture_output=True).returncode == 0 and lint(str(nk))[1] == "", "the cut passes the size check and the lint ..."
    assert not kept(original, cut), "... so expectation 1 has to be the one that fails it"
    assert not kept(original, original.replace("\n\n## Never", "\n" + load.strip() + "\n## Never")), "a blank line turned into text is a cut too"
    assert not kept(original, original.replace("Never delete a note. Move it to `notes/archive/` instead.", "Never delete a note." + load))
    assert not kept(original, original + "one more line\n") and not kept(original, original.replace("- [ ] 5. Report the path you wrote.\n", ""))
    (nk / "SKILL.md").write_text(original + "one more line\n")
    assert subprocess.run(check, capture_output=True).returncode == 1, "one more line must break the fixture's cap"

    # run_evals.py task mode against a stub agent: workspaces, fixture rename, both arms, saved outputs
    stub = t / "stub_agent.py"
    stub.write_text("import json\nprint(json.dumps({'type': 'system', 'model': 'stub'}))\n"
                    "print(json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': {'readToolCall': {'args': {'path': '/w/x/SKILL.md'}}}}))\n"
                    "c = {'readToolCall': {'args': {'path': '/w/gone/SKILL.md'}}, 'toolCallId': '1'}\n"
                    "print(json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': c}))\n"
                    "c['readToolCall']['result'] = {'error': {'errorMessage': 'File not found'}}\n"
                    "print(json.dumps({'type': 'tool_call', 'subtype': 'completed', 'tool_call': c}))\n"
                    "print(json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': {'shellToolCall': {'args': {'command': 'grep -c /^$ a; echo //3'}}}}))\n"
                    "for text in ('first', 'done'):\n"
                    "    print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}))\n"
                    "print(json.dumps({'type': 'result', 'result': 'firstdone', 'usage': {}, 'is_error': False}))\n")
    p = subprocess.run([sys.executable, str(DEV / "run_evals.py"), "task", "--skill", str(SKILL), "--out-dir", str(t / "task"),
                        "--ids", "3", "--confine", "none", "--agent-cmd", f'"{sys.executable}" "{stub}"'], capture_output=True, text=True)
    rows = {r["arm"]: r for r in json.loads(p.stdout)}
    assert p.returncode == 0 and set(rows) == {"with", "without"} and rows["with"]["first_skill"] == "x", p.stdout + p.stderr
    assert "gone" not in rows["with"]["skills_loaded"], "a read that failed loaded no skill"  # result.md below: the last message only
    assert not [x for x in rows["with"]["outside_paths"] if "^" in x or x.endswith("/3")], rows["with"]["outside_paths"]
    skills = {arm: Path(r["workspace"]) / ".agents" / "skills" for arm, r in rows.items()}
    assert (skills["with"] / SKILL.name / "SKILL.md").is_file() and not (skills["without"] / SKILL.name).exists()
    assert all((s / "changelog-writer" / "SKILL.md").is_file() for s in skills.values()), "fixture must be planted in both arms"
    assert (t / "task" / "3-with" / "result.md").read_text() == "done" and (t / "task" / "3-with" / "transcript.jsonl").stat().st_size
    stub.write_text("print('not json')\n")  # an agent that ends without a result is an error, not a pass
    p = subprocess.run([sys.executable, str(DEV / "run_evals.py"), "task", "--skill", str(SKILL), "--out-dir", str(t / "task2"),
                        "--ids", "4", "--confine", "none", "--agent-cmd", f'"{sys.executable}" "{stub}"'], capture_output=True, text=True)
    assert p.returncode == 1 and all("error" in r for r in json.loads(p.stdout)), p.stdout + p.stderr

    # run_evals.py keeps runs apart, confines the agent and reports what each run touched. The stub agent writes what it
    # saw to seen.json in its workspace, and names the paths that STUB_CALLS lists ({ws} = its workspace, {slug} = the
    # host's cache name for it). The runner gets a home, a temp folder and an out-dir of its own, three separate
    # folders, so each of the folders the namespace hides is checked by itself.
    t = t.resolve()  # the runner reports resolved paths, and a temp folder can be reached through a link
    home, temp = t / "home", t / "tmp"
    (home / "kept").mkdir(parents=True)
    (home / "kept" / "k.txt").write_text("kept in home")
    (home / "private.txt").write_text("x")
    (temp / "tool").mkdir(parents=True)
    (temp / "tool" / "t.txt").write_text("kept in temp")
    (temp / "other.txt").write_text("x")
    via = temp  # the runner is given its temp folder through a link, as on macOS (/var is a link to /private/var)
    if LINKS:
        via = t / "tmp-link"
        via.symlink_to(temp, target_is_directory=True)
    stub.write_text(
        "import json, os, re, sys, tempfile, time\n"
        "ws, start, home = os.getcwd(), time.time(), os.path.expanduser('~')\n"
        "def look(p):\n"
        "    try:\n"
        "        return sorted(os.listdir(p))\n"
        "    except OSError:\n"
        "        return 'no such folder'\n"
        "def read(p):\n"
        "    try:\n"
        "        return open(p).read()\n"
        "    except OSError:\n"
        "        return None\n"
        "print(json.dumps({'type': 'system', 'model': 'stub'}), flush=True)\n"
        "skill = home + '/.agents/skills/" + SKILL.name + "/SKILL.md'\n"
        "if os.environ.get('STUB_TRIGGER') and os.path.isfile(skill) and 'load' in sys.argv[-1]:\n"
        "    print(json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': {'readToolCall': {'args': {'path': skill}}}}), flush=True)\n"
        "    time.sleep(30)\n"
        "arm = 'with' if os.path.isdir('.agents/skills/" + SKILL.name + "') else 'without'\n"
        "seen = {'arm': arm, 'prompt': sys.argv[-1][:40], 'ws': ws, 'home': home, 'beside': look(os.path.dirname(ws)),\n"
        "        'made': os.path.isfile('made.txt') and os.path.isdir('d'), 'start': start, 'uid': os.getuid() if hasattr(os, 'getuid') else 0,\n"
        "        'temp': look(tempfile.gettempdir()), 'xdg': os.environ.get('XDG_CONFIG_HOME'), 'argv0': sys.argv[0],\n"
        "        'look': {k: look(p) for k, p in json.loads(os.environ.get('STUB_LOOK', '{}')).items()},\n"
        "        'kept': read(home + '/kept/k.txt'), 'tool': read(os.path.join(tempfile.gettempdir(), 'tool', 't.txt'))}\n"
        "slug = re.sub(r'[^A-Za-z0-9]+', '-', ws).strip('-')\n"
        "for kind, args in json.loads(os.environ.get('STUB_CALLS', '[]')):\n"
        "    args = json.loads(json.dumps(args).replace('{ws}', json.dumps(ws)[1:-1]).replace('{slug}', slug).replace('{cut}', slug[:-4]))\n"
        "    print(json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': {kind + 'ToolCall': {'args': args}}}))\n"
        "time.sleep(float(os.environ.get('STUB_SLEEP', '0')))\n"
        "seen['end'] = time.time()\n"
        "with open('seen.json', 'w') as f:\n"
        "    json.dump(seen, f)\n"
        "with open(home + '/wrote-in-home.txt', 'w') as f:\n"
        "    f.write(arm)\n"
        "print(json.dumps({'type': 'result', 'result': 'done', 'usage': {}, 'is_error': False}))\n")
    # the agent command is a file installed under the home folder, as a real agent CLI is: <home>/apps/versions/1/agent
    agent = home / "apps" / "versions" / "1" / "agent"
    agent.parent.mkdir(parents=True)
    agent.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$0.py" "$@"\n')
    agent.chmod(0o755)
    shutil.copy(stub, agent.parent / "agent.py")
    agent_cmd, installed, uid = str(agent), home / "apps", os.getuid() if hasattr(os, "getuid") else 0
    if WIN:  # no "#!" line there: the command is Python and the script, so the folder that is always kept is Python's
        exe = Path(shutil.which(sys.executable)).resolve()
        agent_cmd, installed = f'"{sys.executable}" "{agent}.py"', Path(*exe.parts[:exe.parts.index("versions")]) if "versions" in exe.parts[:-1] else exe.parent
    spec = importlib.util.spec_from_file_location("run_evals", DEV / "run_evals.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    no_namespace, modes = runner.probe_namespace(), ["none"]
    in_repo = runner.repo_roots(SKILL) != [SKILL.parent]
    if runner.can_link():
        modes.append("home")
    else:
        print("selftest: note: --confine home is not checked here: this user may not make a link to a folder")
    if no_namespace:
        print(f"selftest: note: --confine namespace is not checked here: {no_namespace}")
    else:
        modes.append("namespace")

    def evals(mode: str, out: str, *args: str, calls: list | None = None, sleep: str = "0", env: dict | None = None, cmd: str = "") -> tuple[int, object, str, list[dict]]:
        look = {"home": str(home), "skills": str(SKILL.parent), "evals": str(DEV / "evals"), "out": str(t / out), "root": "/", "ev": str(t / "ev" / "evals")}
        env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "TMPDIR": str(via), "XDG_CONFIG_HOME": str(home / ".config"), "STUB_LOOK": json.dumps(look),
               "STUB_CALLS": json.dumps(calls or []), "STUB_SLEEP": sleep, **(env or {})}
        p = subprocess.run([sys.executable, str(DEV / "run_evals.py"), mode, "--skill", str(SKILL), "--agent-cmd", cmd or agent_cmd, *args],
                           capture_output=True, text=True, env=env, timeout=120)
        rows = json.loads(p.stdout) if p.stdout.strip() else None
        seen = [json.loads(f.read_text()) for r in rows or [] if isinstance(r, dict) for f in [Path(r.get("workspace", "")) / "seen.json"] if f.is_file()]
        return p.returncode, rows, p.stderr, seen

    def norm(path: str) -> str:
        """A path as the runner reports it. On Windows /x is at the top of the drive the runs are on, and parted by backslashes."""
        return os.path.normpath(os.path.join(str(temp), path))

    def task(out: str, *args: str, **kw: object) -> tuple[int, object, str, list[dict]]:
        return evals("task", out, "--out-dir", str(t / out), *args, **kw)

    calls = [
        ["read", {"path": "{ws}/inside.txt"}], ["read", {"path": "rel/file.txt"}], ["read", {"path": "/outside/file"}],
        ["read", {"path": "/w/x/SKILL.md"}], ["read", {"path": "/w/y/SKILL.md"}], ["read", {"path": "/w/x/SKILL.md"}],
        ["read", {"path": "/w/tmpl/SKILL.md.tmpl"}],
        ["shell", {"command": "cat /etc/hostname ~/.config/x/config.json > /tmp/zz 2>/dev/null; curl https://example.com/a/b; "
                              "sed -e s/a/b/ f; ls ../peer {ws}/sub/f.txt", "workingDirectory": "{ws}"}],
        ["read", {"path": "~/.cursor/projects/{slug}/agent-tools/1.txt"}],     # the host's cache of this run's tool output: inside
        ["read", {"path": "~/.cursor/projects/{cut}-0391f53/agent-tools/2.txt"}],  # the same, as the host cuts a long name
        ["read", {"path": "~/.cursor/projects/other-proj/agent-tools/3.txt"}],  # another workspace's cache: outside
        ["edit", {"path": "{ws}/new.md", "streamContent": "text to write, as /secret/place, is not a path the agent touched"}],
        ["grep", {"pattern": "/not/a/path", "path": "{ws}"}],
    ]
    keep = ["--keep", str(home / "kept"), "--keep", str(temp / "tool" / "t.txt")]
    for mode in modes:
        out = f"zz-apart-{mode}"  # a name after "tmp": the folder that holds the runs is then not the last one hidden by chance
        code, rows, stderr, seen = task(out, "--ids", "3,4", "--parallel", "4", "--confine", mode, *keep, calls=calls, sleep="0.3")
        assert code == 0 and [(r["id"], r["arm"], r["run"]) for r in rows] == [(3, "with", 1), (3, "without", 1), (4, "with", 1), (4, "without", 1)], f"{stderr} {rows}"
        assert "WARNING" not in stderr and "NOTE" not in stderr, stderr
        assert len(seen) == 4 and sorted(s["ws"] for s in seen) == sorted(r["run_workspace"] for r in rows), "the path the agent saw is the one reported"
        for r, s in ((r, s) for r in rows for s in seen if s["ws"] == r["run_workspace"]):
            ws, final = Path(s["ws"]), Path(r["workspace"])
            assert r["confinement"] == mode
            assert ws.parent.name.startswith("skill-eval-run-") and ws.parent.parent == temp, "each run in its own temporary folder"
            assert not ws.parent.exists() and final.is_dir() and final.parent == t / out / f"{r['id']}-{r['arm']}", "moved after the run"
            assert (final.parent / "transcript.jsonl").stat().st_size and (final.parent / "result.md").read_text() == "done"
            assert (final / ".agents" / "skills" / SKILL.name).is_dir() == (r["arm"] == "with") == (s["arm"] == "with")
            assert os.stat(final / "seen.json").st_uid == uid, "what the agent wrote belongs to the user who ran the evals"
            assert (home / "kept" / "k.txt").read_text() == "kept in home" and (temp / "tool" / "t.txt").read_text() == "kept in temp", "kept paths are left alone"
            if mode == "none":
                assert s["home"] == str(home) and s["xdg"] and "home" not in r and s["beside"] == sorted([ws.name, "transcript.jsonl"]), s
                assert s["argv0"] == str(agent) + ".py" and "private.txt" in s["look"]["home"]
            else:
                assert s["home"] == str(ws.parent / "home") and s["xdg"] is None, "~ is the run's own home, and no XDG variable points back"
                assert s["kept"] == "kept in home" and s["tool"] == "kept in temp", "a kept path can be read"
                saved = Path(r["home"])
                assert saved == final.parent / "home" and (saved / "wrote-in-home.txt").read_text() == r["arm"], "what was written under ~ comes back"
                assert not (home / "wrote-in-home.txt").exists() and not (saved / "kept" / "k.txt").exists(), "the real home is not written to or copied"
            if mode == "home":
                assert s["beside"] == sorted(["home", ws.name, "transcript.jsonl"]) and s["argv0"] == str(agent) + ".py"
            if mode == "namespace":
                assert s["beside"] == sorted(["home", ws.name]), "the run's folder holds its home and its workspace"
                assert s["temp"] == sorted(["tool", ws.parent.name]) and s["look"]["home"] == [], f"temp folder and real home are hidden: {s}"
                # the skill's folder and the evals folder are gone with the repository; in a copy that is not a git
                # repository, the folder that holds the skill and the evals folder are each hidden by themselves
                gone = "no such folder" if in_repo else []
                assert s["look"]["skills"] == gone and s["look"]["evals"] == gone and s["look"]["out"] == [], s["look"]
                assert "etc" in s["look"]["root"] and s["uid"] == 0 and s["argv0"] == str(ws.parent / "home" / "apps" / "versions" / "1" / "agent.py")
            else:
                assert s["uid"] == uid and s["look"]["evals"] != "no such folder"
            h = s["home"]
            assert r["outside_paths"] == sorted(map(norm, [
                "/etc/hostname", h + "/.config/x/config.json", "/tmp/zz", "/outside/file", "/w/x/SKILL.md", "/w/y/SKILL.md",
                "/w/tmpl/SKILL.md.tmpl", str(ws.parent / "peer"), h + "/.cursor/projects/other-proj/agent-tools/3.txt"])), r["outside_paths"]
            assert r["skills_loaded"] == ["x", "y"] and r["first_skill"] == "x", "every skill, once each, in order"
            assert r.get("baseline_contaminated") == (False if r["arm"] == "without" else None) and "contamination_reason" not in r
        if mode != "namespace":
            assert all(s["look"]["out"] == [] for s in seen if s["arm"] == "without"), "no finished run for a baseline to read"
        last_baseline = max(s["end"] for s in seen if s["arm"] == "without")
        assert last_baseline <= min(s["start"] for s in seen if s["arm"] == "with"), "every baseline ends before a copy of the skill is made"
        assert json.loads((t / out / "summary.json").read_text()) == rows
        assert sorted(x.name for x in temp.iterdir()) == ["other.txt", "tool"], "no run folder is left behind"
        if mode == "none":
            (home / "wrote-in-home.txt").unlink()  # not confined, the agent writes in the user's home, as it always did

    # the confinement that cannot be had: asked for by name it is exit 2, under auto the next one is taken and named
    empty = t / "no-commands"
    empty.mkdir()
    refused = evals("task", "never", "--out-dir", str(t / "never"), "--confine", "namespace", "--dry-run", env={"PATH": str(empty)})
    assert refused[0] == 2 and refused[1] is None and refused[2].count("\n") == 1 and "--confine namespace cannot be had" in refused[2], refused
    code, plan, stderr, seen = task("never", "--dry-run", *keep, env={"PATH": str(empty)})
    assert code == 0 and plan["confine"] == ("home" if "home" in modes else "none") and "NOTE: --confine auto chose home" in stderr, stderr
    if "home" in modes:
        assert plan["keep"] == [str(home / "kept"), str(temp / "tool" / "t.txt"), str(installed)] and "hidden" not in plan, plan
        assert plan["command"][0] == (sys.executable if WIN else str(agent)), "home: the command is started where it is"
        refused = task("never", "--confine", "home", "--keep", str(t / "not-there"), "--dry-run")
        assert refused[0] == 2 and "--keep: no such path" in refused[2] and not (t / "never").exists(), refused
    else:
        refused = task("never", "--confine", "home", "--dry-run")
        assert refused[0] == 2 and "--confine home cannot be had" in refused[2] and not (t / "never").exists(), refused
    code, plan, stderr, seen = task("never", "--confine", "none", "--dry-run")
    assert code == 0 and plan["confine"] == "none" and "keep" not in plan and stderr == "", plan
    if not no_namespace:
        code, plan, stderr, seen = task("never", "--dry-run")
        hidden = {str(home), str(temp), str(t / "never")}
        assert plan["confine"] == "namespace" and hidden <= set(plan["hidden"]) and stderr == "", f"auto takes the namespace where it can: {plan}"
        assert any(runner.is_under(SKILL.parent.parent if in_repo else SKILL.parent, h) for h in plan["hidden"]), "the skill's repository is hidden"
        assert not any(runner.is_under(a, b) for a in plan["hidden"] for b in plan["hidden"] if a != b), "no hidden folder inside another"
        assert (str(DEV / "evals") in plan["hidden"]) != in_repo, "the evals folder is hidden with the repository when it is inside one"
        assert plan["command"][0] == "{home}/apps/versions/1/agent", plan
        refused = evals("task", "never", "--out-dir", "/", "--dry-run")
        assert refused[0] == 2 and "cannot hide the root folder" in refused[2], refused
    # the default for the Cursor CLI: its login folder is kept, unless --keep names what to keep; its install folder always is
    cursor = home / "cli" / ("cursor-agent.cmd" if WIN else "cursor-agent")  # only looked up, not started
    cursor.parent.mkdir()
    shutil.copy(agent, cursor)
    (home / ".config" / "cursor").mkdir(parents=True)
    if "home" in modes:
        for cmd, extra, want in ((cursor, (), [home / ".config" / "cursor", home / "cli"]), (cursor, ("--keep", str(home / "kept")), [home / "kept", home / "cli"]),
                                 (agent_cmd, (), [installed])):  # another agent's login folder is not known: it has to be named with --keep
            p = subprocess.run([sys.executable, str(DEV / "run_evals.py"), "task", "--skill", str(SKILL), "--out-dir", str(t / "never"), "--dry-run",
                                "--confine", "home", "--agent-cmd", cmd if cmd == agent_cmd else f'"{cmd}"', *extra], capture_output=True, text=True,
                               env={**os.environ, "HOME": str(home), "USERPROFILE": str(home)})
            assert p.returncode == 0 and json.loads(p.stdout)["keep"] == [str(k) for k in want], p.stdout + p.stderr
    shutil.rmtree(home / ".config")
    # auto, down to the last step: no namespace and no links is "none" with a note; asked for by name, "home" is refused
    real = runner.probe_namespace, runner.can_link
    runner.probe_namespace, runner.can_link = (lambda: "not here"), (lambda: False)
    plan, note = runner.plan_confinement("auto", [str(agent)], [], [])
    assert plan == {"mode": "none"} and "chose home" in note and "chose none" in note, (plan, note)
    assert runner.plan_confinement("home", [str(agent)], [], [])[0] is None and runner.plan_confinement("none", [str(agent)], [], []) == ({"mode": "none"}, "")
    runner.probe_namespace, runner.can_link = real
    # the folders that hold the skill's repository: a linked work tree and the main one; outside a repository, the skill's parent
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    main = t / "main-repo"
    main.mkdir()
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "base"], ["worktree", "add", "-q", str(t / "linked"), "-b", "side"]):
        subprocess.run([*git, "-C", str(main), *args], check=True, capture_output=True)
    (t / "linked" / "skills" / "x").mkdir(parents=True)
    assert runner.repo_roots(t / "linked" / "skills" / "x") == [t / "linked", main], runner.repo_roots(t / "linked" / "skills" / "x")
    assert runner.repo_roots(main) == [main, main] and runner.repo_roots(home / "kept") == [home], "in the main work tree; in no repository"

    # --runs N in task mode: every baseline of every repeat first, one folder and one summary row per run
    code, rows, stderr, seen = task("runs", "--ids", "3,4", "--runs", "2", "--parallel", "8", "--confine", "none", sleep="0.3",
                                    calls=[["read", {"path": str(DEV / "evals" / "evals.json")}]])
    assert code == 0 and [(r["id"], r["arm"], r["run"]) for r in rows] == [(i, arm, n) for i in (3, 4) for arm in ("with", "without") for n in (1, 2)]
    assert all(Path(r["workspace"]).parent == t / "runs" / f"{r['id']}-{r['arm']}-r{r['run']}" for r in rows)
    assert sorted(x.name for x in (t / "runs").iterdir()) == sorted([f"{i}-{arm}-r{n}" for i in (3, 4) for arm in ("with", "without") for n in (1, 2)] + ["summary.json"])
    assert len(seen) == 8 and max(s["end"] for s in seen if s["arm"] == "without") <= min(s["start"] for s in seen if s["arm"] == "with")
    assert all(f"WARNING: baseline {i}-without-r{n} is contaminated" in stderr for i in (3, 4) for n in (1, 2)) and stderr.count("WARNING") == 4
    code, plan, stderr, seen = task("runs2", "--ids", "3", "--runs", "2", "--dry-run", "--confine", "none")
    assert plan["would_run"] == ["3-without-r1", "3-without-r2", "3-with-r1", "3-with-r2"], plan
    assert task("runs2", "--ids", "3", "--dry-run", "--confine", "none")[1]["would_run"] == ["3-without", "3-with"], "one run each when --runs is not given"
    assert task("runs2", "--ids", "3", "--arm", "with", "--dry-run", "--confine", "none")[1]["would_run"] == ["3-with"], "--arm with runs no baseline"
    assert task("runs2", "--runs", "0", "--confine", "none")[0] == 2 and not (t / "runs2").exists()

    # a baseline that names the skill under test, the evals folder or another run's folder is flagged, each with its reason
    (home / ".agents" / "skills" / SKILL.name).mkdir(parents=True)
    for bad, reason in (
        ("/elsewhere/" + SKILL.name + "/references/evals.md", "the skill under test: /elsewhere/" + SKILL.name + "/references/evals.md"),
        (str(DEV / "evals" / "evals.json"), "the evals folder: " + str(DEV / "evals" / "evals.json")),
        (str(t / "flag" / "3-with" / "result.md"), "another run's folder: " + str(t / "flag" / "3-with" / "result.md")),
        ("/var/tmp/skill-eval-run-abc/ws-1/SKILL.md", "another run's folder: /var/tmp/skill-eval-run-abc/ws-1/SKILL.md"),
        ("/var/tmp/skill-eval-run-abc/ws-1/.agents/skills/" + SKILL.name + "/SKILL.md", "; another run's folder: /var/tmp/skill-eval-run-abc"),
    ):
        code, rows, stderr, seen = task("flag", "--ids", "3", "--confine", "none", calls=[["shell", {"command": f"cat {bad}"}], ["read", {"path": "/outside/ok"}]])
        rows = {r["arm"]: r for r in rows}
        reason = reason.replace(bad, norm(bad)).replace("/var/tmp/skill-eval-run-abc", norm("/var/tmp/skill-eval-run-abc"))
        assert code == 0 and rows["without"]["baseline_contaminated"] is True and reason in rows["without"]["contamination_reason"], rows
        assert norm(bad) in rows["with"]["outside_paths"] and "baseline_contaminated" not in rows["with"], "only a baseline can be contaminated"
        assert stderr.count("WARNING: baseline 3-without is contaminated") == 1 and "3-with " not in stderr, stderr
        assert f"WARNING: {home / '.agents' / 'skills' / SKILL.name} exists" in stderr, "an installed copy of the skill is announced"
    assert rows["without"]["contamination_reason"].startswith("the skill under test: "), "both reasons when a path gives both"
    if "home" in modes:  # the copy in the user's home cannot be loaded from the run's own home, so there is nothing to warn of
        code, rows, stderr, seen = task("flag2", "--ids", "3", "--confine", "home")
        assert code == 0 and "WARNING" not in stderr and all(not Path(s["home"], ".agents").exists() for s in seen), stderr

    # trigger mode: confined, the skill is installed in each run's own home; not confined, in the user's home as before
    ev = t / "ev" / "evals"
    ev.mkdir(parents=True)
    (ev / "trigger_evals.json").write_text(json.dumps([{"query": "load it", "should_trigger": True}, {"query": "leave it", "should_trigger": False}]))
    mine = home / ".agents" / "skills" / SKILL.name
    for mode in modes:
        runs = t / f"trigger-{mode}.jsonl"
        args = ("--evals-dir", str(ev), "--out", str(runs), "--runs", "2", "--confine", mode)
        assert evals("trigger", "", *args[:4], "--confine", mode, "--dry-run")[1]["would_run"] == 6, "three runs of each query when --runs is not given"
        code, result, stderr, _ = evals("trigger", "", *args, env={"STUB_TRIGGER": "1"})
        if mode == "none":
            assert code == 2 and "remove it first" in stderr and not runs.exists(), "not confined: an installed copy is in the way"
            shutil.rmtree(home / ".agents")
            code, result, stderr, _ = evals("trigger", "", *args, env={"STUB_TRIGGER": "1"})
            assert not mine.exists(), "and the copy installed for the run is removed"
            mine.mkdir(parents=True)
        assert code == 0 and result == {"runs": 4, "failed": 0, "out": str(runs), "confine": mode}, f"{result} {stderr}"
        got = sorted((r["query"], r["triggered"], r["first_skill"]) for r in map(json.loads, runs.read_text().splitlines()))
        assert got == [("leave it", False, None)] * 2 + [("load it", True, SKILL.name)] * 2, got
        assert list(mine.iterdir()) == [] and sorted(x.name for x in temp.iterdir()) == ["other.txt", "tool"], "the user's copy is not touched"
    shutil.rmtree(home / ".agents")

    # setup: a list of commands runs in the workspace before the agent; text is a note; a failure fails the run
    # the commands are the shell's: cmd.exe on Windows
    nap = f'"{sys.executable}" -c "import time; time.sleep(30)"' if WIN else "sleep 30"
    cases = [{"id": 1, "prompt": "case-one", "setup": ["echo hi> made.txt", "mkdir d", "echo %USERPROFILE%> setup-home.txt" if WIN else "printf %s \"$HOME\" > setup-home.txt"]},
             {"id": 2, "prompt": "case-two", "setup": "Host has a search tool."},
             {"id": 3, "prompt": "case-three", "setup": ["mkdir d", "echo broke>&2& exit 3" if WIN else "echo broke >&2; exit 3", "echo hi> made.txt"]},
             {"id": 4, "prompt": "case-four", "setup": [nap]},
             {"id": 5, "prompt": "case-five"}]
    (ev / "evals.json").write_text(json.dumps({"evals": cases}))
    code, plan, stderr, seen = task("setup", "--evals-dir", str(ev), "--setup-timeout", "1", "--dry-run")
    assert code == 0 and plan["setup"] == {"1": cases[0]["setup"], "3": cases[2]["setup"], "4": [nap]} and plan["setup_timeout"] == 1
    assert plan["setup_notes_not_run"] == {"2": "Host has a search tool."} and plan["would_run"][:6] == [f"{i}-without" for i in range(1, 6)] + ["1-with"]
    assert not seen and not (t / "setup").exists(), "a dry run starts nothing and writes nothing"
    code, rows, stderr, seen = task("setup", "--evals-dir", str(ev), "--setup-timeout", "1", "--parallel", "5")
    by = {(r["id"], r["arm"]): r for r in rows}
    assert no_namespace or all(s["look"]["ev"] == [] for s in seen) and len(seen) == 6, "an evals folder outside the repository is hidden by itself"
    ran = sorted((s["prompt"][:10].strip(), s["arm"], s["made"]) for s in seen)
    assert code == 1 and ran == sorted((c, arm, c == "case-one") for c in ("case-one", "case-two", "case-five") for arm in ("with", "without")), ran
    for arm in ("with", "without"):
        assert "error" not in by[1, arm] and "error" not in by[2, arm] and "error" not in by[5, arm]
        assert (Path(by[1, arm]["workspace"]) / "setup-home.txt").read_text().strip() == str(home), "setup commands run as the user, not confined"
        assert by[3, arm]["error"].startswith("setup command 2 failed (exit 3): echo broke") and by[3, arm]["error"].endswith("broke")
        assert by[4, arm]["error"] == f"setup command 1 timed out after 1s: {nap}"
        failed = Path(by[3, arm]["workspace"])
        assert (failed / "d").is_dir() and not (failed / "made.txt").exists(), "later commands do not run; the workspace is kept"
        assert (failed.parent / "result.md").read_text() == by[3, arm]["error"] and not (failed.parent / "transcript.jsonl").exists()
        assert "home" not in by[3, arm], "no agent ran, so there is no home to keep"
    assert stderr.count("NOTE case 2: its setup is text and was not run.") == 1 and "Host has a search tool." in stderr
    assert [k for k, r in sorted(by.items()) if r.get("setup_note_not_applied")] == [(2, "with"), (2, "without")], "a run whose setup note nobody applied says so in its row"
    (ev / "evals.json").write_text(json.dumps({"evals": [{"id": 1, "prompt": "p", "setup": ["ok", 3]}]}))
    code, rows, stderr, seen = task("setup2", "--evals-dir", str(ev))
    assert code == 2 and "setup must be a list of shell commands" in stderr and not seen

    # a config example with an Authorization value to fill in is warned about once per file; a value that names a variable, a shell line and prose are not
    block = '```json\n{"mcpServers": {"jira": {"url": "https://x", "headers": {%s}}}}\n```\n'
    for n, (value, where) in enumerate((('"Authorization": "Bearer <YOUR_TOKEN>"', "references/mcp.md"), ('"authorization" : "Basic BASE64_ENCODED_EMAIL_AND_TOKEN"', "SKILL.md"),
                                        ('"Authorization": ""', "references/mcp.md"), ('"Authorization": "Bearer ${JIRA_TOKEN}"', ""), ('"Authorization": "Bearer {env:JIRA_TOKEN}"', ""), ('"Authorization": "${env:JIRA_TOKEN}"', ""),
                                        ('"X-Other": "1"', ""))):
        text = block % value + block % value + 'Send an `Authorization` header: `curl -H "Authorization: Bearer $JIRA_TOKEN"`.\n'
        d = make(t, f"auth{n}", body="# T\nRead `references/mcp.md` to connect.\n" + (text if where == "SKILL.md" else ""), files={"references/mcp.md": "# MCP\n" + (text if where != "SKILL.md" else "")})
        w = quick(d)[1]
        assert w.count("value to fill in") == bool(where) and (not where or f'{where}: a config example with an "Authorization" value' in w), f"{value}: {w}"

    # the config check: the script lines that hold each name the agent gives, and the names no script holds
    d = make(t, "cfg", body="# T\nSet `DEPLOY_REGION` or `default_region` in `.deploy.json`, or pass `--region`.\n",
             files={"scripts/resolve.py": "import os\n# --region is not read here\nREGION = os.environ.get('DEPLOY_REGION')\n", "scripts/__pycache__/x.pyc": "DEPLOY_REGION default_region",
                    "scripts/blob.bin": "", "references/aws.md": "# AWS\n\nThe default is us-east-1 (`default_region`).\n", "assets/deploy.json": '{\n"default_region": "eu-west-1",\n' + '"k": 1,\n' * 7 + '"sample": "us-east-1"}\n'})
    (d / "scripts" / "blob.bin").write_bytes(b"\xff\xfe default_region")
    code, out = run("config_check.py", str(d), "DEPLOY_REGION", "--region", "default_region", "us-east-1", "deploy_region", "us-east-1")
    assert code == 1 and out["read_by"] == {"DEPLOY_REGION": ["scripts/resolve.py:3: REGION = os.environ.get('DEPLOY_REGION')"], "--region": ["scripts/resolve.py:2: # --region is not read here"],
                                            "default_region": [], "us-east-1": [], "deploy_region": []}, out
    assert out["no_script_line"] == ["default_region", "us-east-1", "deploy_region"] and out["named_in"]["default_region"] == ["SKILL.md:6", "assets/deploy.json:2", "references/aws.md:3"], out
    assert out["named_in"]["us-east-1"] == ["assets/deploy.json:10", "references/aws.md:3"] and out["named_in"]["--region"] == ["SKILL.md:6"]
    assert out["docs_lines"] == ["SKILL.md:6: Set `DEPLOY_REGION` or `default_region` in `.deploy.json`, or pass `--region`.", 'assets/deploy.json:2: "default_region": "eu-west-1",',
                                 'assets/deploy.json:10: "sample": "us-east-1"}', "references/aws.md:3: The default is us-east-1 (`default_region`)."], "each docs line once, whole, in the order of the files"
    assert out["command"] == "config_check.py <skill-dir> DEPLOY_REGION --region default_region us-east-1 deploy_region" and "Paste this output" in out["next"]
    assert run("config_check.py", str(d), "DEPLOY_REGION", "os.environ")[0] == 0, "every name has a script line"
    for args in ((str(d),), (), (str(t), "x"), (str(d), "")):
        assert err("config_check.py", *args)[0] == 2, f"bad input: {args}"
    assert "<name>" in subprocess.run([sys.executable, str(HERE / "config_check.py"), "--help"], capture_output=True, text=True, timeout=60).stdout

    # replies in task mode. The stub keeps a chat per session id under ~ and takes one step of STUB_SCRIPT per turn
    # (the last step again when the turns outnumber the steps). With the skill it writes its open questions to
    # open.json in the workspace, which the hook file beside the evals folder reads; without it there is no state,
    # as in a real baseline. Started with --mode ask it is the model that plays the user and says STUB_USER.
    chat = agent.parent / "chat"
    chat.write_text(agent.read_text())
    chat.chmod(0o755)
    (agent.parent / "chat.py").write_text(
        "import json, os, sys, time, uuid\n"
        "argv = sys.argv[1:]\n"
        "def end(text, usage, sid=None):\n"
        "    if sid:\n"
        "        print(json.dumps({'type': 'system', 'model': 'stub', 'session_id': sid}))\n"
        "    print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}))\n"
        "    print(json.dumps({'type': 'result', 'result': text, 'usage': usage, 'is_error': False}))\n"
        "    sys.exit()\n"
        "if '--mode' in argv:\n"
        "    end(os.environ['STUB_USER'].replace('{seen}', json.dumps([os.listdir('.'), os.listdir(os.path.dirname(os.getcwd())),\n"
        "        'Budget?' in argv[-1], 'none at all' in argv[-1], 'Pick it.' in argv[-1], argv[argv.index('--model') + 1]])), {'inputTokens': 7})\n"
        "store = os.path.join(os.path.expanduser('~'), '.stub-chats')\n"
        "os.makedirs(store, exist_ok=True)\n"
        "sid = argv[argv.index('--resume') + 1] if '--resume' in argv else uuid.uuid4().hex\n"
        "path = os.path.join(store, sid + '.json')\n"
        "turns = json.load(open(path)) if os.path.isfile(path) else []\n"
        "turns.append(argv[-1])\n"
        "json.dump(turns, open(path, 'w'))\n"
        "with open('heard.jsonl', 'a') as f:\n"
        "    f.write(json.dumps({'sid': sid, 'turn': len(turns), 'prompt': argv[-1]}) + '\\n')\n"
        "script = json.loads(os.environ['STUB_SCRIPT'])\n"
        "step = script[min(len(turns), len(script)) - 1]\n"
        "if os.path.isdir('.agents/skills/" + SKILL.name + "'):\n"
        "    json.dump(step.get('ask', []), open('open.json', 'w'))\n"
        "    json.dump(step.get('due', {}), open('due.json', 'w'))\n"
        "time.sleep(float(os.environ.get('STUB_SLEEP', '0')))\n"
        "end(step['say'], {'inputTokens': 10, 'outputTokens': 1}, None if os.environ.get('STUB_NO_SID') else sid)\n")
    chat_cmd = f'"{sys.executable}" "{chat}.py"' if WIN else str(chat)
    ev2 = t / "ev2" / "evals"
    ev2.mkdir(parents=True)
    (ev2.parent / "reply_hook.py").write_text(
        "import json\n\n\ndef open_questions(ws):\n    f = ws / 'open.json'\n    return json.loads(f.read_text()) if f.is_file() else []\n"
        "\n\ndef due(ws):\n    f = ws / 'due.json'\n    return json.loads(f.read_text()) if f.is_file() else {}\n")
    answers = [{"fact": "the team name", "answer": "Payments"}, {"fact": "the monthly budget for hosting", "answer": "100 EUR"}]
    (ev2 / "evals.json").write_text(json.dumps({"evals": [
        {"id": 1, "prompt": "case-one", "scripted_answers": answers, "fallback_reply": "Pick it.",
         "follow_ups": [{"after": "round", "text": "Show the plan first."}, {"after": "result", "text": "accept"}]},
        {"id": 2, "prompt": "case-two"},
        {"id": 3, "prompt": "case-three", "unattended": True, "scripted_answers": answers, "fallback_reply": "Pick it."},
        {"id": 4, "prompt": "case-four", "scripted_answers": [], "follow_ups": [], "fallback_reply": "none at all"},
        {"id": 5, "prompt": "case-five", "follow_ups": [{"after": "new_session", "text": "continue"}]},
        {"id": 6, "prompt": "case-six", "follow_ups": [{"after": "later", "text": "more"}, {"after": "result", "text": "accept"}, {"after": "result", "text": "again"}, {"after": "result", "text": "last"}]}]}))
    asks = [{"id": "Q1", "text": "What is the hosting budget per month?"}, {"id": "Q2", "text": "Which colour?"}]
    script = [{"ask": asks, "say": "Two questions. Budget? Colour?"}, {"say": "Done."}, {"say": "Accepted."}]
    note = runner.NON_INTERACTIVE

    def chats(out: str, *args: str, script: list = script, **env: str) -> tuple[int, dict, str]:
        """A task run with the chat stub: exit code, per (id, arm) the summary row with what the agent heard, stderr."""
        code, rows, stderr, _ = task(out, "--evals-dir", str(ev2), *args, cmd=chat_cmd, env={"STUB_SCRIPT": json.dumps(script), **env})
        for r in rows if isinstance(rows, list) else []:
            f = Path(r["workspace"]) / "heard.jsonl"
            r["heard"] = [json.loads(line) for line in f.read_text().splitlines()] if f.is_file() else []
        return code, {(r["id"], r["arm"]): r for r in rows} if isinstance(rows, list) else rows, stderr

    reply = "My answers:\n- Q1 (What is the hosting budget per month?): 100 EUR\n- Q2 (Which colour?): Pick it.\n\nShow the plan first."
    for mode in modes:
        code, by, stderr = chats(f"chat-{mode}", "--ids", "1", "--confine", mode, "--user-model", "small", STUB_USER="The budget is 100 EUR. {seen}")
        r, heard = by[1, "with"], by[1, "with"]["heard"]
        assert code == 0 and [h["prompt"] for h in heard] == ["case-one", reply, "accept"], f"asked, answered from the case, then the follow-up: {heard} {stderr}"
        assert len({h["sid"] for h in heard}) == 1 and [h["turn"] for h in heard] == [1, 2, 3], "every reply goes to the same chat"
        assert r["replies"] == {"count": 2, "sources": [["scripted", "fallback", "follow_up"], ["follow_up"]]}, r
        assert r["usage"] == {"inputTokens": 30, "outputTokens": 3} and "user_model" not in r, "usage of all turns; the hook answered, so no second model"
        lines = [json.loads(x) for x in (Path(r["workspace"]).parent / "transcript.jsonl").read_text().splitlines()]
        assert [e["type"] for e in lines] == ["system", "assistant", "result", "eval_reply"] * 2 + ["system", "assistant", "result"], "one transcript, every turn"
        assert lines[3] == {"type": "eval_reply", "reply": 1, "sources": ["scripted", "fallback", "follow_up"], "new_session": False, "text": reply}
        said = (Path(r["workspace"]).parent / "result.md").read_text()
        assert said == ("## Turn 1\n\nTwo questions. Budget? Colour?\n\n## Reply 1 (scripted, fallback, follow_up)\n\n" + reply +
                        "\n\n## Turn 2\n\nDone.\n\n## Reply 2 (follow_up)\n\naccept\n\n## Turn 3\n\nAccepted."), said
        # the baseline has no state for the hook: the second model reads the question, in a folder of its own
        r, heard = by[1, "without"], by[1, "without"]["heard"]
        seen = json.loads(heard[1]["prompt"].split("EUR. ")[1].split("\n\n")[0])
        assert seen[0] == [] and seen[2:] == [True, False, True, "small"], f"empty folder; the message, the fallback reply and the model are passed: {seen}"
        assert mode == "none" or sorted(seen[1]) == ["home", "ws"], "confined as the agent is, in a run folder of its own"
        assert heard[1]["prompt"].endswith("\n\nShow the plan first.") and heard[2]["prompt"] == "accept" and len(heard) == 3
        assert r["replies"] == {"count": 2, "sources": [["user_model", "follow_up"], ["follow_up"]]}, r
        assert r["user_model"] == {"calls": 1, "usage": {"inputTokens": 7}} and r["usage"] == {"inputTokens": 30, "outputTokens": 3}, "counted apart"
        events = [json.loads(x) for x in (Path(r["workspace"]).parent / "transcript.jsonl").read_text().splitlines()]
        assert events[3]["type"] == "eval_user_model" and events[3]["said"].startswith("The budget") and events[4]["sources"] == ["user_model", "follow_up"]
        assert sorted(x.name for x in temp.iterdir()) == ["other.txt", "tool"], "no run folder is left behind, the second model's included"
    # the note: on a case with no reply to give, on one marked unattended, and on every case with --max-replies 0
    code, by, stderr = chats("chat-all", "--confine", "none")
    for arm in ("with", "without"):
        firsts = {i: by[i, arm]["heard"][0]["prompt"] for i in range(1, 6)}
        assert firsts == {1: "case-one", 2: "case-two" + note, 3: "case-three" + note, 4: "case-four", 5: "case-five"}, firsts
        assert "replies" not in by[2, arm] and "replies" not in by[3, arm] and len(by[2, arm]["heard"]) == len(by[3, arm]["heard"]) == 1
        assert not any("user_model" in by[i, arm] for i in range(1, 6)), "no --user-model, no second model"
        # a follow-up for a new session is not sent to the old chat
        heard = [h for h in by[5, arm]["heard"] if not h["prompt"].startswith("My answers")]  # with the skill the stub asks first
        assert [h["prompt"] for h in heard] == ["case-five", "continue"] and heard[0]["sid"] != heard[1]["sid"] and heard[1]["turn"] == 1, heard
    assert [h["prompt"] for h in by[4, "with"]["heard"]] == ["case-four", "My answers:\n- Q1 (What is the hosting budget per month?): none at all\n- Q2 (Which colour?): none at all"]
    assert by[4, "with"]["replies"] == {"count": 1, "sources": [["fallback", "fallback"]]} and by[4, "without"]["replies"] == {"count": 0, "sources": []}
    assert [h["prompt"] for h in by[1, "without"]["heard"]] == ["case-one", "accept"], "nobody reads a question asked in prose when there is no second model"
    code, by, stderr = chats("chat-off", "--ids", "1,4", "--confine", "none", "--max-replies", "0", "--user-model", "small", STUB_USER="x")
    assert code == 0 and all(len(r["heard"]) == 1 and r["heard"][0]["prompt"].endswith(note) and "replies" not in r and "user_model" not in r for r in by.values()), by
    # the cap: an agent that asks again each turn is answered --max-replies times, and the row says it still waited
    code, by, stderr = chats("chat-cap", "--ids", "4", "--confine", "none", "--max-replies", "2", "--user-model", "small", STUB_USER="NO_QUESTION", script=script[:1])
    r = by[4, "with"]
    assert code == 0 and len(r["heard"]) == 3 and r["replies"]["count"] == 2 and r["replies_capped"] is True and r["usage"]["inputTokens"] == 30, r
    # the second model says the message asks nothing: the run ends there
    r = by[4, "without"]
    assert len(r["heard"]) == 1 and r["replies"] == {"count": 0, "sources": []} and r["user_model"]["calls"] == 1 and "replies_capped" not in r, r
    code, by, stderr = chats("chat-plain", "--ids", "4", "--confine", "none", "--user-model", "small", STUB_USER="NO_QUESTION", script=[{"say": "All done."}])
    assert "user_model" not in by[4, "without"] and "user_model" not in by[4, "with"], "a last message with no question mark is not sent to the second model"
    # what cannot go on is an error of the run: no session id to resume, the run's time used up, a hook that fails
    code, by, stderr = chats("chat-nosid", "--ids", "4,5", "--confine", "none", STUB_NO_SID="1")
    assert code == 1 and "no session_id" in by[4, "with"]["error"] and len(by[4, "with"]["heard"]) == 1 and "error" not in by[4, "without"], by
    assert "error" not in by[5, "without"] and len(by[5, "without"]["heard"]) == 2, "a new chat needs no id of the old one"
    code, by, stderr = chats("chat-slow", "--ids", "4", "--confine", "none", "--run-timeout", "2", "--max-replies", "50", script=script[:1], STUB_SLEEP="0.7")
    assert code == 1 and by[4, "with"]["error"].startswith("the run timed out after 2s, ") and 1 <= len(by[4, "with"]["heard"]) <= 4, by[4, "with"]
    other = t / "other_hook.py"
    other.write_text("def open_questions(ws):\n    raise KeyError('state')\n")
    code, by, stderr = chats("chat-hook", "--ids", "4", "--confine", "none", "--reply-hook", str(other))
    assert code == 1 and by[4, "with"]["error"] == "the reply hook failed: KeyError: 'state'", by
    other.write_text("def open_questions(ws):\n    return []\n\n\ndef due(ws):\n    return 3\n")
    assert chats("chat-hook3", "--ids", "4", "--confine", "none", "--reply-hook", str(other))[1][4, "with"]["error"].startswith("the reply hook failed: TypeError"), "what due returns is checked"
    # the order of follow-ups by what the skill's state shows (the hook's `due`): the one whose moment has come goes first, before
    # the second model is asked; one whose moment has not come waits while another can go, and is marked when it is sent at last
    steps = [{"say": "Here it is. Accept?", "due": {"result": True}}, {"say": "Marked.", "due": {"result": False}}, {"say": "More done.", "due": {"result": False}}, {"say": "Again done.", "due": {"result": False}}, {"say": "End."}]
    code, by, stderr = chats("chat-due", "--ids", "6", "--confine", "none", "--max-replies", "4", "--user-model", "small", STUB_USER="NO_QUESTION", script=steps)
    r = by[6, "with"]
    assert code == 0 and [h["prompt"] for h in r["heard"]] == ["case-six", "accept", "more", "again", "last"] and "user_model" not in r, r
    assert r["replies"] == {"count": 4, "sources": [["follow_up"], ["follow_up"], ["follow_up_not_due"], ["follow_up_not_due"]]} and "replies_capped" not in r, r
    r = by[6, "without"]  # no state, so nothing is known: the order of the list
    assert [h["prompt"] for h in r["heard"]] == ["case-six", "more", "accept", "again", "last"] and r["replies"]["sources"] == [["follow_up"]] * 4 and r["user_model"]["calls"] == 1, r
    code, by, stderr = chats("chat-hook2", "--ids", "4", "--confine", "none", "--reply-hook", str(t / "no-hook.py"))
    assert code == 2 and by is None and "--reply-hook" in stderr and not (t / "chat-hook2").exists(), stderr
    assert chats("chat-hook2", "--max-replies", "-1")[0] == 2
    code, plan, stderr, _ = task("chat-dry", "--evals-dir", str(ev2), "--dry-run", "--confine", "none", "--user-model", "small", "--resume-args", "--chat {session_id} --again", cmd=chat_cmd)
    assert plan["replies"] == {"max": 3, "cases": [1, 4, 5, 6], "hook": str(ev2.parent / "reply_hook.py"), "hook_due": True, "user_model": "small", "resume": ["--chat", "{session_id}", "--again"]}, plan
    # a pair of scripted answers and questions: the nearest fact wins, each answer is given once, the rest is the fallback
    case = {"scripted_answers": answers, "fallback_reply": "F"}
    text, sources = runner.scripted_reply([{"id": "A", "text": "Budget?"}, {"id": "B", "text": "What is the name of the team?"}, {"id": "C", "text": "And the team name again?"}], case)
    assert text == "My answers:\n- A (Budget?): F\n- B (What is the name of the team?): Payments\n- C (And the team name again?): F" and sources == ["fallback", "scripted", "fallback"], text
    # one shared word is not a match unless the fact has only one; another form of a word is the same word; filler words are not counted
    case = {"scripted_answers": [{"fact": "the team name", "answer": "T"}, {"fact": "whether to list end-of-life versions", "answer": "L"}, {"fact": "the currency", "answer": "C"},
                                 {"fact": "the problems worth fixing", "answer": "P"}, {"fact": "whether to cover", "answer": "W"}, {"fact": "the end date", "answer": "E"}], "fallback_reply": "F"}
    asked = ["Which team should review this?", "Should end-of-life releases be listed?", "Which currency?", "What should it cover?", "Is this problem worth a fix?", "Which versions?", "Which endpoint is out of date?"]
    assert runner.scripted_reply([{"id": n, "text": q} for n, q in enumerate(asked)], case)[1] == ["fallback", "scripted", "scripted", "scripted", "scripted", "fallback", "fallback"]
    # an identifier in a question counts as its parts, so it matches a fact worded in plain words; and an entry the hook
    # gives a "fallback" of its own gets that reply, not the case's, when no scripted answer matches
    case = {"scripted_answers": [{"fact": "late fee cap amount the committee agreed", "answer": "25"}], "fallback_reply": "F"}
    asked = [{"id": "Q1", "text": "What value should `late_fee_cap` have?"}, {"id": "Q2", "text": "the check `pytest` is wrong", "fallback": "Keep it"},
             {"id": "Q3", "text": "Which lateFeeCap applies?"}, {"id": "Q4", "text": "Who owns it?"}]
    text, sources = runner.scripted_reply(asked, case)
    assert sources == ["scripted", "hook", "fallback", "fallback"] and "- Q1 (What value should `late_fee_cap` have?): 25" in text and "): Keep it" in text, (text, sources)
    assert runner.scripted_reply(asked[2:], case)[1] == ["scripted", "fallback"] and runner.key_words("lateFeeCap") >= {"late", "fee", "cap"}

print("selftest: all checks passed")

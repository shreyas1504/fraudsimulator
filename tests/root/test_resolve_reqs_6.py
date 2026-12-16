"""REQ-15: a gate stands when main moved elsewhere; the queue gates and lands the exact merge commit."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentlib as al  # noqa: E402
import test_agent_ops  # noqa: E402
from test_agent_ops import mq, script, sh, write_task_tests  # noqa: E402
from test_parallel_workflow import parents, ready_but_not_done  # noqa: E402

repo = test_agent_ops.repo  # the throwaway-repository fixture


def move_main(repo: Path, path: str, text: str = "main moved\n") -> str:
    """Commit one file on main (as another merge would), leaving the branch's uncommitted files alone."""
    branch = al.current_branch(repo)
    dirty = bool(al.dirty_files(repo))
    if dirty:
        sh("git", "stash", "-q", "--include-untracked", cwd=repo)
    sh("git", "switch", "-q", "main", cwd=repo)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    sh("git", "add", path, cwd=repo)
    sh("git", "commit", "-q", "-m", f"main: {path}", cwd=repo)
    moved = al.head_sha(repo)
    sh("git", "switch", "-q", branch, cwd=repo)
    if dirty:
        sh("git", "stash", "pop", "-q", cwd=repo)
    return moved


def last_json(r) -> dict:
    return json.loads(r.stdout.strip().splitlines()[-1])


def done(repo: Path) -> None:
    ready_but_not_done(repo)
    assert script(repo, "agent_done", "b1", "--no-push").returncode == 0


# --------------------------------------------------------------------------- agent_done


def test_agent_done_accepts_a_gate_when_main_moved_outside_the_task_paths(repo):
    ready_but_not_done(repo)
    move_main(repo, "README.md")  # nobody's task paths for claude-b's b1
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "re-runs the gate on the merged result" in r.stdout + r.stderr
    assert al.read_status("b1", repo)["status"] == "done"


def test_agent_done_refuses_when_main_touched_the_owners_paths(repo):
    ready_but_not_done(repo)
    move_main(repo, "fraudlab/other.py", "x = 1\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0
    assert "fraudlab/other.py" in r.stdout + r.stderr and "agent_sync" in r.stdout + r.stderr


def test_agent_done_refuses_when_main_touched_a_file_on_the_card(repo):
    board = json.loads((repo / ".agents" / "board.json").read_text())
    next(t for t in board["tasks"] if t["id"] == "b1")["files"] = ["shared/config.yaml"]
    (repo / ".agents" / "board.json").write_text(json.dumps(board, indent=2))
    sh("git", "commit", "-qam", "b1 lists a shared file", cwd=repo)
    ready_but_not_done(repo)
    move_main(repo, "shared/config.yaml", "a: 2\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "shared/config.yaml" in r.stdout + r.stderr


def test_agent_done_refuses_when_the_branch_does_not_merge_cleanly(repo):
    (repo / ".agents" / "requests.md").write_text("# Requests\nline\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-qm", "requests", cwd=repo)
    ready_but_not_done(repo)
    (repo / ".agents" / "requests.md").write_text("# Requests\nbranch says this\n")
    sh("git", "commit", "-qam", "branch request", cwd=repo)
    move_main(repo, ".agents/requests.md", "# Requests\nmain says that\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "does not merge cleanly" in r.stdout + r.stderr


# --------------------------------------------------------------------------- the merge queue


def test_queue_merges_a_branch_behind_main_after_gating_the_merge(repo):
    done(repo)
    moved = move_main(repo, "README.md")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    r = mq(repo, "--once", "--no-push")
    assert last_json(r)["merged"] == ["agent/claude-b/b1"], r.stdout
    tip = al.git("rev-parse", "main", root=repo)
    assert parents(repo, tip) == [moved, al.git("rev-parse", "agent/claude-b/b1", root=repo)]
    assert (repo / "README.md").exists() or al.git("show", f"{tip}:README.md", root=repo)


def test_queue_gates_the_merge_not_the_branch_tip(repo):
    """main breaks the branch's tests after its gate passed: gating the tip would merge it."""
    script(repo, "agent_claim", "b1")
    d = repo / "tests" / "fraudlab" / "b1"
    d.mkdir(parents=True)
    (d / "test_it.py").write_text(
        "from pathlib import Path\n\n"
        "ROOT = Path(__file__).resolve().parents[3]\n\n\n"
        "def test_flag():\n"
        "    flag = ROOT / 'shared' / 'flag.txt'\n"
        "    assert not flag.exists() or flag.read_text() == 'ok'\n"
    )
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-qm", "tests b1", cwd=repo)
    assert script(repo, "run_gate.py", "b1", check=False).returncode == 0
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")
    assert script(repo, "agent_done", "b1", "--no-push").returncode == 0
    move_main(repo, "shared/flag.txt", "broken")
    before = al.git("rev-parse", "main", root=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    r = mq(repo, "--once", "--no-push")
    assert last_json(r)["rejected"] == ["agent/claude-b/b1"], r.stdout
    assert "re-run on the merge failed" in r.stdout
    assert al.git("rev-parse", "main", root=repo) == before


def test_queue_without_rerun_applies_the_same_rule_as_agent_done(repo):
    done(repo)
    move_main(repo, "fraudlab/other.py", "x = 1\n")
    before = al.git("rev-parse", "main", root=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    r = mq(repo, "--once", "--no-rerun", "--no-push")
    assert last_json(r)["rejected"] == ["agent/claude-b/b1"], r.stdout
    assert "fraudlab/other.py" in r.stdout
    assert al.git("rev-parse", "main", root=repo) == before


def test_queue_without_rerun_merges_when_main_moved_elsewhere(repo):
    done(repo)
    move_main(repo, "README.md")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    r = mq(repo, "--once", "--no-rerun", "--no-push")
    assert last_json(r)["merged"] == ["agent/claude-b/b1"], r.stdout


def load_queue(repo: Path):
    spec = importlib.util.spec_from_file_location("mq_test", repo / "scripts" / "merge_queue.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_main_moving_during_the_check_waits_and_never_merges_twice(repo, monkeypatch):
    done(repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    q = load_queue(repo)
    branch = "agent/claude-b/b1"

    def gate_while_someone_else_merges(root, commit, br, task, main):
        tree = al.git("rev-parse", f"{main}^{{tree}}", root=root)
        other = al.git("commit-tree", tree, "-p", main, "-m", "someone else", root=root)
        al.git("update-ref", "refs/heads/main", other, main, root=root)
        return None

    monkeypatch.setattr(q, "rerun_gate", gate_while_someone_else_merges)
    first = q.one_pass(repo, rerun=True, push=False)
    assert first["skipped"] == [branch] and not first["merged"]
    log = (repo / ".agents" / "logs" / "merge_queue.log").read_text()
    assert "WAIT agent/claude-b/b1" in log
    monkeypatch.setattr(q, "rerun_gate", lambda *a: None)
    second = q.one_pass(repo, rerun=True, push=False)
    assert second["merged"] == [branch]
    assert q.one_pass(repo, rerun=True, push=False)["merged"] == []
    merges = al.git("log", "--merges", "--format=%s", "main", root=repo).splitlines()
    assert sum(branch in m for m in merges) == 1


def test_queue_reports_the_commit_it_landed(repo):
    done(repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    r = mq(repo, "--once", "--no-push")
    tip = al.git("rev-parse", "--short=7", "main", root=repo)
    assert f"MERGED agent/claude-b/b1 -> main ({tip})" in r.stdout


# --------------------------------------------------------------------------- the real repository


def test_setup_github_never_enables_auto_merge_or_requires_prs():
    text = (ROOT / "scripts" / "setup_github.sh").read_text()
    assert "allow_auto_merge=true" not in text
    assert "allow_auto_merge=false" in text
    assert '"required_pull_request_reviews": null' in text
    assert '"allow_force_pushes": false' in text and '"allow_deletions": false' in text


def test_d3_and_d7_are_closed():
    text = (ROOT / ".agents" / "DECISIONS_NEEDED.md").read_text()
    for d in ("D-3", "D-7"):
        m = re.search(rf"^## {d} .*\(from: [^,]+, status: ([^)]*)\)", text, re.M)
        assert m and m.group(1).startswith("closed"), d


def test_d3_pins_are_real_checksums():
    manifest = json.loads((ROOT / "data" / "manifest.json").read_text())
    blob = json.dumps(manifest)
    assert len(re.findall(r"\b[0-9a-f]{64}\b", blob)) >= 2


def test_existing_refusal_test_still_moves_main_inside_the_task_paths():
    src = (Path(__file__).parent / "test_parallel_workflow.py").read_text()
    body = src.split("def test_agent_done_refuses_a_branch_that_is_behind_main", 1)[1].split(
        "\ndef ", 1
    )[0]
    assert "fraudlab/" in body


def test_write_task_tests_helper_is_unchanged():
    assert (
        "assert {'True' if passing else 'False'}"
        in (Path(__file__).parent / "test_agent_ops.py").read_text()
    )
    assert callable(write_task_tests)

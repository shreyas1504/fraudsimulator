"""REQ-13: working in parallel without hiccups (docs, prompts and the tooling list)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentlib as al  # noqa: E402
import build_board  # noqa: E402
import check_results  # noqa: E402
import test_agent_ops  # noqa: E402
from test_agent_ops import finish_task, mq, script, sh, write_task_tests  # noqa: E402

repo = test_agent_ops.repo  # the throwaway-repository fixture


def move_main(repo: Path, path: str = "README.md", text: str = "main moved\n") -> str:
    """Advance main by one commit (as a merge by the queue would) and return to the branch."""
    branch = al.current_branch(repo)
    sh("git", "switch", "-q", "main", cwd=repo)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", f"main: {path}", cwd=repo)
    moved = al.head_sha(repo)
    sh("git", "switch", "-q", branch, cwd=repo)
    return moved


def ready_but_not_done(repo: Path) -> None:
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    assert script(repo, "run_gate.py", "b1", check=False).returncode == 0
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")


def is_ancestor(repo: Path, a: str, b: str = "HEAD") -> bool:
    return sh("git", "merge-base", "--is-ancestor", a, b, cwd=repo, check=False).returncode == 0


def parents(repo: Path, rev: str = "HEAD") -> list[str]:
    return al.git("rev-list", "--parents", "-n", "1", rev, root=repo).split()[1:]


# --------------------------------------------------------------------------- agent_done


def test_agent_done_refuses_a_branch_that_is_behind_main(repo):
    ready_but_not_done(repo)
    move_main(repo, "fraudlab/moved.py", "x = 1\n")  # in the task's paths (REQ-15)
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0
    assert "up to date with main" in (r.stdout + r.stderr)


def test_agent_done_accepts_after_sync_and_a_fresh_gate(repo):
    ready_but_not_done(repo)
    move_main(repo)
    assert script(repo, "agent_sync").returncode == 0
    assert script(repo, "run_gate.py", "b1", check=False).returncode == 0
    assert script(repo, "agent_done", "b1", "--no-push").returncode == 0


def test_agent_done_refuses_a_gate_from_before_the_sync(repo):
    ready_but_not_done(repo)
    move_main(repo, "fraudlab/other.py", "x = 1\n")
    assert script(repo, "agent_sync").returncode == 0
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "re-run" in (r.stdout + r.stderr).lower()


def test_agent_done_never_turns_on_github_auto_merge():
    src = (ROOT / "scripts" / "agentcli.py").read_text()
    assert "--auto" not in src


# --------------------------------------------------------------------------- merge queue pushes main


def test_merge_queue_pushes_main_after_each_merge(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert out["merged"] == ["agent/claude-b/b1"]
    remote = al.git("ls-remote", "origin", "refs/heads/main", root=repo).split()[0]
    assert remote == al.git("rev-parse", "main", root=repo)


def test_merge_queue_no_push_leaves_the_remote_alone(repo):
    before = al.git("ls-remote", "origin", "refs/heads/main", root=repo).split()[0]
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    mq(repo, "--once", "--no-rerun", "--no-push")
    assert al.git("ls-remote", "origin", "refs/heads/main", root=repo).split()[0] == before


def test_a_failed_push_does_not_undo_the_local_merge(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    sh("git", "remote", "set-url", "origin", str(repo / "nowhere.git"), cwd=repo)
    r = mq(repo, "--once", "--no-rerun")
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["merged"] == ["agent/claude-b/b1"]
    assert "not pushed" in (r.stdout + r.stderr)


# --------------------------------------------------------------------------- ownership in a merge commit


def test_ownership_hook_checks_only_what_the_merge_adds_beyond_main(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 1)
    move_main(repo, "scripts/new_tool.py", "y = 1\n")  # cursor's file, arriving with main
    sh("git", "merge", "--no-commit", "--no-ff", "main", cwd=repo)
    r = script(repo, "check_ownership.py", "--staged", check=False, env={"AGENT_ROLE": "claude-b"})
    assert r.returncode == 0, r.stderr


def test_ownership_hook_still_catches_a_worker_edit_inside_a_merge(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 1)
    move_main(repo, "scripts/new_tool.py", "y = 1\n")
    sh("git", "merge", "--no-commit", "--no-ff", "main", cwd=repo)
    (repo / "scripts" / "new_tool.py").write_text("y = 2  # edited by a worker\n")
    sh("git", "add", "scripts/new_tool.py", cwd=repo)
    r = script(repo, "check_ownership.py", "--staged", check=False, env={"AGENT_ROLE": "claude-b"})
    assert r.returncode == 1 and "scripts/new_tool.py" in r.stderr


# --------------------------------------------------------------------------- agent_sync


def test_agent_sync_rebases_a_branch_that_was_never_pushed(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 1)
    moved = move_main(repo)
    assert script(repo, "agent_sync").returncode == 0
    assert is_ancestor(repo, moved) and len(parents(repo)) == 1


def test_agent_sync_merges_main_into_a_pushed_branch_without_rewriting_it(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 1)
    pushed = al.head_sha(repo)
    sh("git", "push", "-q", "-u", "origin", al.current_branch(repo), cwd=repo)
    moved = move_main(repo)
    r = script(repo, "agent_sync")
    assert r.returncode == 0 and "merged" in r.stdout
    assert is_ancestor(repo, pushed) and is_ancestor(repo, moved)
    assert len(parents(repo)) == 2


def _status_conflict(repo: Path) -> None:
    status = repo / ".agents" / "status" / "b1.json"
    al.write_status("b1", repo, note="branch copy")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "branch status", cwd=repo)
    move_main(repo, ".agents/status/b1.json", json.dumps({"task": "b1", "note": "main copy"}))
    assert status.exists()


def test_status_file_conflicts_resolve_to_the_branch_copy_on_merge(repo):
    script(repo, "agent_claim", "b1")
    sh("git", "push", "-q", "-u", "origin", al.current_branch(repo), cwd=repo)
    _status_conflict(repo)
    r = script(repo, "agent_sync", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((repo / ".agents/status/b1.json").read_text())["note"] == "branch copy"
    assert not al.dirty_files(repo)


def test_status_file_conflicts_resolve_to_the_branch_copy_on_rebase(repo):
    script(repo, "agent_claim", "b1")
    _status_conflict(repo)
    r = script(repo, "agent_sync", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((repo / ".agents/status/b1.json").read_text())["note"] == "branch copy"
    assert not (repo / ".git" / "rebase-merge").exists()


def test_a_real_code_conflict_still_stops_agent_sync(repo):
    script(repo, "agent_claim", "b1")
    (repo / "fraudlab").mkdir(exist_ok=True)
    (repo / "fraudlab" / "x.py").write_text("a = 1\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "branch x", cwd=repo)
    move_main(repo, "fraudlab/x.py", "a = 2\n")
    r = script(repo, "agent_sync", check=False)
    assert r.returncode != 0 and "conflict" in (r.stdout + r.stderr).lower()
    assert not (repo / ".git" / "rebase-merge").exists()


# --------------------------------------------------------------------------- request and decision IDs


def _append_on_main(repo: Path, rel: str, text: str) -> None:
    branch = al.current_branch(repo)
    sh("git", "switch", "-q", "main", cwd=repo)
    p = repo / rel
    p.write_text((p.read_text() if p.exists() else "") + text)
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", f"main: {rel}", cwd=repo)
    if branch != "main":
        sh("git", "switch", "-q", branch, cwd=repo)


def test_next_request_id_is_prefixed_by_worker(repo):
    assert script(repo, "agent_next_id", "REQ", "claude-b").stdout.strip() == "REQ-B-1"
    assert script(repo, "agent_next_id", "D", "cursor").stdout.strip() == "D-C-1"


def test_next_request_id_reads_main_not_only_the_branch(repo):
    script(repo, "agent_claim", "b1")
    _append_on_main(repo, ".agents/requests.md", "\n## REQ-B-4 something   (from: claude-b)\n")
    assert script(repo, "agent_next_id", "REQ", "claude-b").stdout.strip() == "REQ-B-5"


def test_next_request_id_counts_unmerged_entries_on_the_branch_too(repo):
    script(repo, "agent_claim", "b1")
    (repo / ".agents" / "requests.md").write_text("## REQ-B-7 local   (from: claude-b)\n")
    assert script(repo, "agent_next_id", "REQ", "claude-b").stdout.strip() == "REQ-B-8"


def test_other_workers_numbers_do_not_matter(repo):
    _append_on_main(repo, ".agents/requests.md", "\n## REQ-A-9 x\n## REQ-12 legacy\n")
    assert script(repo, "agent_next_id", "REQ", "claude-b").stdout.strip() == "REQ-B-1"


def test_templates_ask_for_prefixed_ids():
    assert "REQ-<A|B|C>-<n>" in (ROOT / ".agents" / "requests.md").read_text()
    assert "D-<A|B|C>-<n>" in (ROOT / ".agents" / "DECISIONS_NEEDED.md").read_text()


# --------------------------------------------------------------------------- coverage paths


def spec(files: list[str], cov: list[str]) -> dict:
    return {"id": "t", "files": files, "cov": cov}


@pytest.mark.parametrize(
    ("files", "cov"),
    [
        (["pipeline/bench.py"], ["pipeline/bench.py"]),
        (["fraudlab/queue/{des,policies}.py"], ["fraudlab/queue"]),
        (["agentguard/{firewall,decision}.py"], ["agentguard/decision.py"]),
        (["agentguard/layers/**"], ["agentguard/layers"]),
        (["agentguard/layers/behavior.py (swap)"], ["agentguard/layers/behavior.py"]),
    ],
)
def test_coverage_on_the_tasks_own_modules_is_accepted(files, cov):
    assert build_board.coverage_problems(spec(files, cov)) == []


@pytest.mark.parametrize(
    ("files", "cov", "why"),
    [
        (["experiments/m02b_pipeline_bench.py"], ["pipeline"], "own"),
        (["pipeline/bench.py"], ["pipeline/daily.py"], "own"),
        (["scripts/gen_readme.py"], ["gen_readme"], "path"),
    ],
)
def test_coverage_outside_the_tasks_files_is_rejected(files, cov, why):
    problems = build_board.coverage_problems(spec(files, cov))
    assert problems and why in " ".join(problems)


def test_the_real_board_passes_coverage_validation():
    import board_spec

    assert [p for t in board_spec.T for p in build_board.coverage_problems(t)] == []


# --------------------------------------------------------------------------- results from a clean commit


def test_results_from_a_dirty_tree_are_refused_when_cleanliness_is_required(tmp_path):
    from contracts import results

    env = results.build_envelope(
        task="t",
        experiment="e",
        seed=1,
        config={},
        data_paths=[],
        metrics={"m": {"value": 1}},
        preregistration=None,
        limitations=[],
        runtime_seconds=0.1,
    )
    env["provenance"]["git_dirty"] = True
    f = tmp_path / "r.json"
    f.write_text(json.dumps(env))
    assert any("clean" in p for p in check_results.check_file(f, require_clean=True))
    env["provenance"]["git_dirty"] = False
    f.write_text(json.dumps(env))
    assert not any("clean" in p for p in check_results.check_file(f, require_clean=True))


def test_the_gate_requires_task_results_from_a_clean_commit():
    assert "--require-clean" in (ROOT / "scripts" / "run_gate.py").read_text()


# --------------------------------------------------------------------------- docs and prompts

RULES = [
    "bring your branch up to date with main",
    "rebase if never pushed, merge main in if pushed; never force-push",
    "re-run the gate on that exact commit",
    "Produce results only from a clean commit",
    "one entry per line",
    "Check main before taking a REQ/D number",
    "must stay out of the results hash, with a test proving it",
    "Only the merge queue merges",
    "Don't trust GitHub checks until main is pushed",
]


@pytest.mark.parametrize("who", ["claude-a", "claude-b", "cursor"])
def test_every_prompt_carries_the_parallel_rules(who):
    text = (ROOT / ".agents" / f"PROMPT_{who}.md").read_text()
    assert "PARALLEL RULES" in text
    for rule in RULES:
        assert rule in text, (who, rule)


def test_plan_has_the_section_right_after_the_worker_loop():
    text = (ROOT / "docs" / "PLAN.md").read_text()
    heads = re.findall(r"^### .*$", text, re.M)
    i = next(n for n, h in enumerate(heads) if h.startswith("### The loop every worker runs"))
    assert heads[i + 1] == "### Working in parallel without hiccups"
    section = text.split("### Working in parallel without hiccups", 1)[1].split("\n### ", 1)[0]
    for needle in ("ready to merge", "Pre-PR checklist", "merge queue", "REQ-B-12", "volatile"):
        assert needle in section, needle

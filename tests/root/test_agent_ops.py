"""agent-ops gate (part 2): board, claim, next, gate evidence, done, block, ownership, run_agent."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import agentlib as al  # noqa: E402

OWNERSHIP = {
    "cursor": ["**"],
    "claude-a": ["agentguard/**", "tests/agentguard/**", "mk/product.mk"],
    "claude-b": ["fraudlab/**", "tests/fraudlab/**", "mk/lab.mk"],
}

BOARD = {
    "version": 1,
    "ownership": OWNERSHIP,
    "tasks": [
        {
            "id": "prereg-t1",
            "owner": "cursor",
            "priority": 1,
            "depends_on": [],
            "launch": 1,
            "gate": {},
        },
        {
            "id": "t1",
            "owner": "claude-a",
            "priority": 1,
            "depends_on": ["prereg-t1"],
            "launch": 1,
            "gate": {"tests": ["tests/agentguard/t1"], "min_tests": 2},
        },
        {
            "id": "t2",
            "owner": "claude-a",
            "priority": 2,
            "depends_on": ["t1"],
            "launch": 1,
            "gate": {"tests": ["tests/agentguard/t2"], "min_tests": 1},
        },
        {
            "id": "b1",
            "owner": "claude-b",
            "priority": 1,
            "depends_on": [],
            "launch": 1,
            "gate": {"tests": ["tests/fraudlab/b1"], "min_tests": 1},
        },
    ],
}


SCRUB_ENV = (
    "AGENT_ROLE",
    "AGENT_MAIN_REF",
    "AGENT_ROOT",
    "AGENT_GATE_BASE",
    "GITHUB_HEAD_REF",
)


def sh(*cmd: str, cwd: Path, env: dict | None = None, check: bool = True):
    full_env = {k: v for k, v in os.environ.items() if k not in SCRUB_ENV}
    full_env.update(env or {})
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=full_env)
    if check and r.returncode != 0:
        raise AssertionError(f"{cmd} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    return r


@pytest.fixture()
def repo(tmp_path: Path):
    origin = tmp_path / "origin.git"
    sh("git", "init", "-q", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    sh("git", "init", "-q", "-b", "main", cwd=work)
    sh("git", "config", "user.email", "t@example.com", cwd=work)
    sh("git", "config", "user.name", "t", cwd=work)
    shutil.copytree(
        ROOT / "scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copytree(
        ROOT / "contracts", work / "contracts", ignore=shutil.ignore_patterns("__pycache__")
    )
    (work / ".agents").mkdir()
    (work / ".agents" / "board.json").write_text(json.dumps(BOARD, indent=2))
    (work / ".agents" / "handoff").mkdir()
    (work / ".gitignore").write_text(
        "__pycache__/\n.agents/workers/\n.agents/STOP\n.agents/logs/\n.pytest_cache/\n"
    )
    sh("git", "add", "-A", cwd=work)
    sh("git", "commit", "-q", "-m", "init", cwd=work)
    sh("git", "remote", "add", "origin", str(origin), cwd=work)
    sh("git", "push", "-q", "-u", "origin", "main", cwd=work)
    return work


def script(repo: Path, name: str, *args: str, env: dict | None = None, check: bool = True):
    return sh(sys.executable, str(repo / "scripts" / name), *args, cwd=repo, env=env, check=check)


def mark_done_on_main(repo: Path, task: str) -> None:
    sh("git", "switch", "-q", "main", cwd=repo)
    al.write_status(task, repo, status="done")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", f"done {task}", cwd=repo)
    sh("git", "push", "-q", "origin", "main", cwd=repo)


# ---------------------------------------------------------------- real board sanity


def test_real_board_is_consistent():
    board = al.load_board(ROOT)
    tasks = al.tasks_by_id(board)
    assert len(tasks) == len(board["tasks"]), "duplicate task ids"
    for t in board["tasks"]:
        assert t["owner"] in al.WORKERS
        for d in t["depends_on"]:
            assert d in tasks, f"{t['id']} depends on unknown {d}"
        assert (ROOT / ".agents" / "tasks" / f"{t['id']}.md").exists(), f"card for {t['id']}"
    # no cycles
    state: dict[str, int] = {}

    def visit(tid: str) -> None:
        assert state.get(tid) != 1, f"cycle through {tid}"
        if state.get(tid) == 2:
            return
        state[tid] = 1
        for d in tasks[tid]["depends_on"]:
            visit(d)
        state[tid] = 2

    for tid in tasks:
        visit(tid)


def test_real_board_follows_plan_ownership_and_dependencies():
    tasks = al.tasks_by_id(al.load_board(ROOT))
    assert tasks["x1-agent-sim"]["owner"] == "claude-a"
    assert tasks["m1-leaky-vs-honest"]["owner"] == "claude-b"
    assert tasks["x4-arena"]["owner"] == "cursor"
    assert {"x2-firewall", "x3-eval"} <= set(tasks["x4-arena"]["depends_on"])
    assert "prereg-x3-eval" in tasks["x3-eval"]["depends_on"]
    assert "prereg-m1-leaky-vs-honest" in tasks["m1-leaky-vs-honest"]["depends_on"]
    assert {"m3-leaderboard", "m4-decision"} <= set(tasks["x6-upgrades"]["depends_on"])
    for t in tasks.values():
        if t["owner"] != "cursor":
            assert t["gate"]["tests"], f"{t['id']} needs gate tests"
            assert t["gate"].get("min_tests", 0) >= 3, f"{t['id']} min_tests too low"


def test_every_card_has_required_sections():
    for t in al.load_board(ROOT)["tasks"]:
        text = (ROOT / ".agents" / "tasks" / f"{t['id']}.md").read_text()
        for sec in [
            "Owner",
            "Depends on",
            "Files allowed",
            "Acceptance tests",
            "Pre-registration",
            "Definition of done",
        ]:
            assert f"## {sec}" in text, f"{t['id']} card lacks '{sec}'"


# ---------------------------------------------------------------- glob + ownership


@pytest.mark.parametrize(
    "path,pattern,ok",
    [
        ("agentguard/a/b.py", "agentguard/**", True),
        ("agentguardx/a.py", "agentguard/**", False),
        ("tests/agentguard/x/test_a.py", "tests/agentguard/**", True),
        ("mk/product.mk", "mk/product.mk", True),
        ("mk/lab.mk", "mk/product.mk", False),
        ("app/pages/agent_arena.py", "app/pages/agent_*", True),
        ("app/pages/agent_x/y.py", "app/pages/agent_*", False),
        ("docs/a/b.md", "**", True),
        ("a.py", "**/*.py", True),
    ],
)
def test_glob_matching(path, pattern, ok):
    assert al.matches(path, [pattern]) is ok


def test_ownership_allows_own_paths_and_blocks_others(repo):
    co = repo / "scripts" / "check_ownership.py"
    sh("git", "switch", "-q", "-c", "agent/claude-a/t1", cwd=repo)
    for rel in [
        "agentguard/x.py",
        "tests/agentguard/t1/test_a.py",
        ".agents/status/t1.json",
        ".agents/handoff/claude-a.md",
        ".agents/requests.md",
    ]:
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    sh("git", "add", "-A", cwd=repo)
    assert sh(sys.executable, str(co), "--staged", cwd=repo, check=False).returncode == 0
    for bad in [
        "fraudlab/y.py",
        "Makefile",
        "contracts/z.json",
        ".agents/handoff/claude-b.md",
        ".agents/status/b1.json",
        "results/gates/b1.json",
    ]:
        p = repo / bad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        sh("git", "add", "-A", cwd=repo)
        r = sh(sys.executable, str(co), "--staged", cwd=repo, check=False)
        assert r.returncode == 1 and bad in r.stderr, bad
        sh("git", "rm", "-q", "--cached", "-f", bad, cwd=repo)
        p.unlink()


def test_ownership_cursor_may_touch_everything(repo):
    sh("git", "switch", "-q", "-c", "agent/cursor/prereg-t1", cwd=repo)
    for rel in ["Makefile", "fraudlab/a.py", "agentguard/b.py"]:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("x")
    sh("git", "add", "-A", cwd=repo)
    assert script(repo, "check_ownership.py", "--staged", check=False).returncode == 0


def test_worker_may_not_commit_on_main(repo):
    (repo / "agentguard").mkdir()
    (repo / "agentguard" / "a.py").write_text("x")
    sh("git", "add", "-A", cwd=repo)
    r = script(repo, "check_ownership.py", "--staged", env={"AGENT_ROLE": "claude-a"}, check=False)
    assert r.returncode == 1 and "agent/<worker>/<task>" in r.stderr
    # a human (no AGENT_ROLE) on main is not blocked by the hook
    assert script(repo, "check_ownership.py", "--staged", check=False).returncode == 0


def test_ownership_ci_mode_against_base(repo):
    sh("git", "switch", "-q", "-c", "agent/claude-b/b1", cwd=repo)
    (repo / "fraudlab").mkdir()
    (repo / "fraudlab" / "a.py").write_text("x")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "ok", cwd=repo)
    assert (
        script(
            repo,
            "check_ownership.py",
            "--base",
            "main",
            "--branch",
            "agent/claude-b/b1",
            check=False,
        ).returncode
        == 0
    )
    (repo / "agentguard").mkdir()
    (repo / "agentguard" / "evil.py").write_text("x")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "bad", cwd=repo)
    r = script(
        repo, "check_ownership.py", "--base", "main", "--branch", "agent/claude-b/b1", check=False
    )
    assert r.returncode == 1 and "agentguard/evil.py" in r.stderr and "claude-a" in r.stderr


def test_ownership_rejects_unknown_task_branch(repo):
    (repo / "agentguard").mkdir()
    (repo / "agentguard" / "a.py").write_text("x")
    sh("git", "switch", "-q", "-c", "agent/claude-a/nope", cwd=repo)
    sh("git", "add", "-A", cwd=repo)
    r = script(repo, "check_ownership.py", "--staged", check=False)
    assert r.returncode == 1 and "not on the board" in r.stderr


# ---------------------------------------------------------------- next / claim


def test_next_respects_owner_and_dependencies(repo):
    assert script(repo, "agent_next", "claude-b").stdout.strip() == "b1"
    # t1 needs prereg-t1 (cursor) which is not done
    r = script(repo, "agent_next", "claude-a")
    assert r.stdout.strip() == "idle" and "prereg-t1" in r.stderr
    mark_done_on_main(repo, "prereg-t1")
    assert script(repo, "agent_next", "claude-a").stdout.strip() == "t1"


def test_next_unknown_worker_and_idle_state_file(repo):
    r = script(repo, "agent_next", "someone", check=False)
    assert r.returncode != 0
    script(repo, "agent_next", "claude-a")
    ov = json.loads((repo / ".agents" / "workers" / "claude-a.json").read_text())
    assert ov["state"] == "idle"


def test_next_prints_stop_when_stop_file_exists(repo):
    (repo / ".agents" / "STOP").write_text("")
    assert script(repo, "agent_next", "claude-b").stdout.strip() == "stop"


def test_claim_creates_branch_from_main_and_status(repo):
    mark_done_on_main(repo, "prereg-t1")
    out = script(repo, "agent_claim", "t1").stdout.strip()
    assert out == "agent/claude-a/t1"
    assert al.current_branch(repo) == "agent/claude-a/t1"
    st = al.read_status("t1", repo)
    assert st["status"] == "claimed" and st["owner"] == "claude-a"
    # claim is committed, tree is clean
    assert al.dirty_files(repo) == []
    # next resumes the claimed task
    assert script(repo, "agent_next", "claude-a").stdout.strip() == "t1"


def test_claim_refuses_unmet_dependency_and_wrong_role(repo):
    r = script(repo, "agent_claim", "t1", check=False)
    assert r.returncode != 0 and "prereg-t1" in r.stderr
    r = script(repo, "agent_claim", "b1", env={"AGENT_ROLE": "claude-a"}, check=False)
    assert r.returncode != 0 and "AGENT_ROLE" in r.stderr


def test_claim_refuses_dirty_tree(repo):
    (repo / "junk.txt").write_text("x")
    r = script(repo, "agent_claim", "b1", check=False)
    assert r.returncode != 0 and "uncommitted" in r.stderr


# ---------------------------------------------------------------- gate + done


def write_task_tests(repo: Path, task: str, area: str, n: int, passing: bool = True) -> None:
    d = repo / "tests" / area / task
    d.mkdir(parents=True, exist_ok=True)
    body = "\n".join(
        f"def test_{i}():\n    assert {'True' if passing else 'False'}\n" for i in range(n)
    )
    (d / "test_it.py").write_text(body)
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", f"tests {task}", cwd=repo)


def test_gate_requires_tests_first(repo):
    script(repo, "agent_claim", "b1")
    r = script(repo, "run_gate.py", "b1", check=False)
    assert r.returncode == 1 and "tests first" in r.stdout
    rec = json.loads((repo / "results" / "gates" / "b1.json").read_text())
    assert rec["passed"] is False


def test_gate_pass_then_done_flow(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    r = script(repo, "run_gate.py", "b1", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    rec = json.loads((repo / "results" / "gates" / "b1.json").read_text())
    assert rec["passed"] is True and rec["sha"] == al.head_sha(repo)
    # no handoff note yet: refuse
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "handoff" in r.stderr
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n- done\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode == 0, r.stderr
    assert al.read_status("b1", repo)["status"] == "done"
    assert al.dirty_files(repo) == []


def test_done_refuses_without_gate_record(repo):
    script(repo, "agent_claim", "b1")
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "make gate" in r.stderr
    assert al.read_status("b1", repo)["status"] == "claimed"


def test_done_refuses_stale_gate_after_code_change(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    assert script(repo, "run_gate.py", "b1", check=False).returncode == 0
    (repo / "fraudlab").mkdir()
    (repo / "fraudlab" / "late.py").write_text("x = 1\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "late change", cwd=repo)
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "Re-run" in r.stderr


def test_done_refuses_failed_gate_record(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3, passing=False)
    assert script(repo, "run_gate.py", "b1", check=False).returncode == 1
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")
    r = script(repo, "agent_done", "b1", "--no-push", check=False)
    assert r.returncode != 0 and "did not pass" in r.stderr


def test_gate_rejects_too_few_tests(repo):
    mark_done_on_main(repo, "prereg-t1")
    script(repo, "agent_claim", "t1")
    write_task_tests(repo, "t1", "agentguard", 1)  # min_tests is 2 for t1
    r = script(repo, "run_gate.py", "t1", check=False)
    assert r.returncode == 1 and "need >= 2" in r.stdout
    write_task_tests(repo, "t1", "agentguard", 2)
    assert script(repo, "run_gate.py", "t1", check=False).returncode == 0


def test_gate_fails_on_dirty_tree(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    (repo / "fraudlab").mkdir()
    (repo / "fraudlab" / "wip.py").write_text("x")
    r = script(repo, "run_gate.py", "b1", check=False)
    assert r.returncode == 1 and "uncommitted" in r.stdout


def test_three_failed_gates_block_the_task(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3, passing=False)
    codes = [script(repo, "run_gate.py", "b1", check=False).returncode for _ in range(3)]
    assert codes == [1, 1, 3]
    assert al.read_status("b1", repo)["gate_attempts"] == 3
    assert script(repo, "run_gate.py", "b1", check=False).returncode in (1, 3)


def test_time_limit_blocks_on_failure(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3, passing=False)
    al.write_status("b1", repo, claimed_at=1.0)  # ancient
    r = script(repo, "run_gate.py", "b1", check=False)
    assert r.returncode == 3 and "90 minutes" in r.stdout


def test_block_preserves_wip_and_records_status_on_clean_branch(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3, passing=False)
    (repo / "fraudlab").mkdir()
    (repo / "fraudlab" / "wip.py").write_text("half = True\n")
    script(repo, "agent_block", "b1", "3 failed gates: parity off by one", "--no-push")
    assert al.current_branch(repo) == "agent/claude-b/b1-blocked"
    assert al.read_status("b1", repo)["status"] == "blocked"
    assert not (repo / "fraudlab" / "wip.py").exists()  # WIP is not on the clean branch
    wip = sh("git", "show", "agent/claude-b/b1:fraudlab/wip.py", cwd=repo).stdout
    assert "half" in wip
    assert "## b1 (BLOCKED)" in (repo / ".agents" / "handoff" / "claude-b.md").read_text()
    # ownership allows the blocked-status branch, and its gate is status-only
    assert script(repo, "check_ownership.py", "--base", "main", check=False).returncode == 0
    assert script(repo, "run_gate.py", "b1-blocked", check=False).returncode == 0
    # the worker never re-picks a blocked task
    assert script(repo, "agent_next", "claude-b").stdout.strip() == "idle"


def test_pending_merge_is_reported_not_done(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    script(repo, "run_gate.py", "b1")
    (repo / ".agents" / "handoff" / "claude-b.md").write_text("## b1\n")
    script(repo, "agent_done", "b1", "--no-push")
    r = script(repo, "agent_next", "claude-b")
    assert r.stdout.strip() == "idle" and "not merged to main yet" in r.stderr


def test_board_command_lists_every_task(repo):
    out = script(repo, "agent_board").stdout
    for t in BOARD["tasks"]:
        assert t["id"] in out


# ---------------------------------------------------------------- run_agent.sh


@pytest.fixture()
def runner(repo, tmp_path):
    (repo / ".agents" / "PROMPT_claude-b.md").write_text("PROMPT TEXT\n")
    counter = tmp_path / "count.txt"
    fake = tmp_path / "fake_agent.sh"
    fake.write_text(f"#!/bin/bash\ncat > {tmp_path}/last_prompt.txt\necho x >> {counter}\n")
    fake.chmod(0o755)
    return repo, fake, counter


def runs(counter: Path) -> int:
    return len(counter.read_text().split()) if counter.exists() else 0


def run_agent(repo: Path, fake: Path, *args: str, role: str = "claude-b", env: dict | None = None):
    e = {
        "AGENT_CMD": str(fake),
        "AGENT_WAIT": "0",
        "AGENT_NEXT": str(repo / "scripts" / "agent_next"),
    }
    e.update(env or {})
    return sh(
        "bash", str(repo / "scripts" / "run_agent.sh"), role, *args, cwd=repo, env=e, check=False
    )


def test_run_agent_runs_and_caps(runner):
    repo, fake, counter = runner
    r = run_agent(repo, fake, "--max-runs", "2")
    assert r.returncode == 0, r.stderr
    assert runs(counter) == 2 and "run cap (2) reached" in r.stdout
    prompt = (counter.parent / "last_prompt.txt").read_text()
    assert "PROMPT TEXT" in prompt and "RUN MODE: single task" in prompt


def test_run_agent_honors_stop_file(runner):
    repo, fake, counter = runner
    (repo / ".agents" / "STOP").write_text("")
    r = run_agent(repo, fake)
    assert "STOP present" in r.stdout and runs(counter) == 0


def test_run_agent_exits_on_idle(runner):
    repo, fake, counter = runner
    al.write_status("b1", repo, status="done")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "b1 done", cwd=repo)
    sh("git", "push", "-q", "origin", "main", cwd=repo)
    r = run_agent(repo, fake)
    assert "idle; exiting" in r.stdout and runs(counter) == 0


def test_run_agent_stops_after_consecutive_failures(runner, tmp_path):
    repo, _, counter = runner
    bad = tmp_path / "bad.sh"
    bad.write_text(f"#!/bin/bash\ncat >/dev/null\necho x >> {counter}\nexit 1\n")
    bad.chmod(0o755)
    r = run_agent(repo, bad, "--max-runs", "10")
    assert runs(counter) == 3 and "too many failures" in r.stderr


def test_run_agent_requires_cmd_for_cursor(repo):
    (repo / ".agents" / "PROMPT_cursor.md").write_text("x")
    r = sh(
        "bash",
        str(repo / "scripts" / "run_agent.sh"),
        "cursor",
        cwd=repo,
        check=False,
        env={"AGENT_CMD": ""},
    )
    assert r.returncode == 2 and "AGENT_CMD" in r.stderr


# ---------------------------------------------------------------- results + prereg checks


def test_prereg_checker_enforces_sections_and_number(tmp_path):
    good = textwrap.dedent(
        """\
        # t
        Status: pre-registered
        ## Question
        q
        ## Hypothesis
        h
        ## Metrics
        m
        ## Success threshold
        PR-AUC gap >= 0.05
        ## Data and split
        d
        ## Method
        m
        ## Baselines
        b
        ## What would count as a miss
        x
        ## Limitations
        l
        ## Result
        pending
        """
    )
    p = tmp_path / "p.md"
    p.write_text(good)
    ok = script_path("check_prereg.py", str(p))
    assert ok.returncode == 0, ok.stderr
    p.write_text(good.replace("PR-AUC gap >= 0.05", "it should be better"))
    assert script_path("check_prereg.py", str(p)).returncode == 1
    p.write_text(good.replace("## Limitations\nl\n", ""))
    assert script_path("check_prereg.py", str(p)).returncode == 1


def script_path(name: str, *args: str):
    return sh(sys.executable, str(ROOT / "scripts" / name), *args, cwd=ROOT, check=False)


def test_check_results_validates_envelope(tmp_path):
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
    f = tmp_path / "r.json"
    results.write_results(f, env)
    assert script_path("check_results.py", str(f)).returncode == 0
    h = script_path("check_results.py", "--hash", str(f)).stdout.strip()
    assert h == results.results_hash(env)
    env["provenance"].pop("seed")
    f.write_text(json.dumps(env))
    assert script_path("check_results.py", str(f)).returncode == 1
    assert script_path("check_results.py", str(tmp_path / "missing.json")).returncode == 1


def test_committed_board_and_prompts_are_not_stale():
    r = script_path("build_board.py", "--check")
    assert r.returncode == 0, r.stderr


def test_worker_prompts_exist_and_state_the_rules():
    for role in ("claude-a", "claude-b", "cursor"):
        text = (ROOT / ".agents" / f"PROMPT_{role}.md").read_text()
        assert text.startswith(f"ROLE = {role}")
        for needle in [
            "agent_next",
            "agent_claim",
            "make gate",
            "agent_done",
            "agent_block",
            ".agents/STOP",
            "Never skip, delete or weaken a test",
            "No secrets, no force push",
            "3 gate attempts",
        ]:
            assert needle in text, (role, needle)


def test_dirty_files_reports_leading_space_paths(repo):
    (repo / "scripts" / "check_results.py").write_text("# touched\n")  # tracked, modified
    (repo / "newfile.txt").write_text("x")  # untracked
    files = al.dirty_files(repo)
    assert "scripts/check_results.py" in files and "newfile.txt" in files


def test_dirty_tree_is_not_a_failed_attempt(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3)
    (repo / "fraudlab").mkdir()
    (repo / "fraudlab" / "wip.py").write_text("x")
    for _ in range(4):
        assert script(repo, "run_gate.py", "b1", check=False).returncode == 1
    assert al.read_status("b1", repo).get("gate_attempts", 0) == 0


# ---------------------------------------------------------------- main_ref + merge queue


def test_main_ref_prefers_the_later_of_origin_and_local_main(repo):
    assert al.main_ref(repo) == "origin/main"  # equal
    (repo / "x.txt").write_text("x")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "local ahead", cwd=repo)
    assert al.main_ref(repo) == "main"  # local main ahead (offline merge-queue mode)
    sh("git", "push", "-q", "origin", "main", cwd=repo)
    assert al.main_ref(repo) == "origin/main"


def finish_task(repo: Path, task: str, area: str, worker: str, passing: bool = True, n: int = 3):
    script(repo, "agent_claim", task)
    write_task_tests(repo, task, area, n, passing=passing)
    assert script(repo, "run_gate.py", task, check=False).returncode == (0 if passing else 1)
    (repo / ".agents" / "handoff" / f"{worker}.md").write_text(f"## {task}\n")
    script(repo, "agent_done", task, "--no-push")


def mq(repo: Path, *args: str):
    return script(repo, "merge_queue.py", *args, check=False)


def test_merge_queue_merges_a_verified_branch(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    before = al.git("rev-parse", "main", root=repo)
    r = mq(repo, "--once")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["merged"] == ["agent/claude-b/b1"], r.stdout
    assert al.git("rev-parse", "main", root=repo) != before
    assert al.read_status_on_main("b1", repo)["status"] == "done"
    # the worker's next lookup sees b1 as done on main and has nothing pending
    assert script(repo, "agent_next", "claude-b").stdout.strip() == "idle"


def test_merge_queue_refuses_when_main_is_checked_out(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "main", cwd=repo)
    r = mq(repo, "--once", "--no-rerun")
    assert "main is checked out" in r.stdout


def test_merge_queue_rejects_ownership_violations_and_stale_gates(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    # sneak a file owned by claude-a onto the branch AFTER the gate passed
    (repo / "agentguard").mkdir()
    (repo / "agentguard" / "evil.py").write_text("x = 1\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "evil", cwd=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    before = al.git("rev-parse", "main", root=repo)
    r = mq(repo, "--once", "--no-rerun")
    assert json.loads(r.stdout.strip().splitlines()[-1])["rejected"] == ["agent/claude-b/b1"]
    assert "agentguard/evil.py" in r.stdout and "code changed after the gate passed" in r.stdout
    assert al.git("rev-parse", "main", root=repo) == before


def test_merge_queue_skips_in_progress_and_rejects_forged_done(repo):
    script(repo, "agent_claim", "b1")  # claimed, and has real work in progress
    (repo / "fraudlab").mkdir(exist_ok=True)
    (repo / "fraudlab" / "wip.py").write_text("x = 1\n")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "wip", cwd=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert out["skipped"] == ["agent/claude-b/b1"] and not out["merged"] and not out["rejected"]
    # forge: status done without any gate record
    sh("git", "switch", "-q", "agent/claude-b/b1", cwd=repo)
    al.write_status("b1", repo, status="done")
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "forged", cwd=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert out["rejected"] == ["agent/claude-b/b1"]


def test_merge_queue_independent_gate_rerun_catches_forged_evidence(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    # break the tests but keep the (now false) passing evidence valid by committing only a test change
    # AFTER evidence is not allowed (non-bookkeeping), so instead forge the record's content
    gate = repo / "results" / "gates" / "b1.json"
    rec = json.loads(gate.read_text())
    (repo / "tests" / "fraudlab" / "b1" / "test_it.py").write_text(
        "def test_x():\n    assert False\n"
    )
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "break tests", cwd=repo)
    rec["sha"] = al.head_sha(repo)  # forged: claims pass for the broken commit
    gate.write_text(json.dumps(rec))
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "forge evidence", cwd=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once").stdout.strip().splitlines()[-1])
    assert out["rejected"] == ["agent/claude-b/b1"], out


def test_merge_queue_merges_blocked_status_branch(repo):
    script(repo, "agent_claim", "b1")
    write_task_tests(repo, "b1", "fraudlab", 3, passing=False)
    script(repo, "agent_block", "b1", "stuck", "--no-push")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert "agent/claude-b/b1-blocked" in out["merged"], out
    assert al.read_status_on_main("b1", repo)["status"] == "blocked"


def test_agent_sync_rebases_onto_main(repo):
    finish_task(repo, "b1", "fraudlab", "claude-b")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    mq(repo, "--once", "--no-rerun")
    mark_task = al.git("rev-parse", "main", root=repo)
    sh("git", "switch", "-q", "-c", "agent/claude-a/t1", mark_task, cwd=repo)
    assert script(repo, "agent_sync").returncode == 0


def _cursor_task_not_on_main(repo: Path) -> None:
    """An integrator branch that introduces its own task (board.json edit) and finishes it."""
    sh("git", "switch", "-q", "-c", "agent/cursor/newc", cwd=repo)
    board = json.loads((repo / ".agents" / "board.json").read_text())
    board["tasks"].append(
        {"id": "newc", "owner": "cursor", "priority": 9, "depends_on": [], "launch": 1, "gate": {}}
    )
    (repo / ".agents" / "board.json").write_text(json.dumps(board, indent=2))
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "board: newc", cwd=repo)
    script(repo, "agent_claim", "newc")
    assert script(repo, "run_gate.py", "newc", check=False).returncode == 0
    (repo / ".agents" / "handoff" / "cursor.md").write_text("## newc\n")
    script(repo, "agent_done", "newc", "--no-push")
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)


def test_merge_queue_refuses_unknown_task_unless_integrator_flag(repo):
    _cursor_task_not_on_main(repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert out["rejected"] == ["agent/cursor/newc"], out  # default: main's board is authoritative
    out = json.loads(
        mq(repo, "--once", "--no-rerun", "--integrator-board").stdout.strip().splitlines()[-1]
    )
    assert out["merged"] == ["agent/cursor/newc"], out


def test_integrator_flag_does_not_extend_to_workers(repo):
    sh("git", "switch", "-q", "-c", "agent/claude-b/rogue", cwd=repo)
    board = json.loads((repo / ".agents" / "board.json").read_text())
    board["tasks"].append(
        {
            "id": "rogue",
            "owner": "claude-b",
            "priority": 9,
            "depends_on": [],
            "launch": 1,
            "gate": {},
        }
    )
    (repo / ".agents" / "board.json").write_text(json.dumps(board, indent=2))
    (repo / ".agents" / "status").mkdir(exist_ok=True)
    (repo / ".agents" / "status" / "rogue.json").write_text(
        json.dumps({"task": "rogue", "status": "done"})
    )
    sh("git", "add", "-A", cwd=repo)
    sh("git", "commit", "-q", "-m", "rogue", cwd=repo)
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(
        mq(repo, "--once", "--no-rerun", "--integrator-board").stdout.strip().splitlines()[-1]
    )
    assert out["rejected"] == ["agent/claude-b/rogue"] and not out["merged"], out


def test_generated_files_do_not_embed_the_checkout_path():
    """Prompts and cards must be identical in every worktree and in CI, so no absolute paths."""
    for p in [*(ROOT / ".agents").glob("PROMPT_*.md"), *(ROOT / ".agents" / "tasks").glob("*.md")]:
        assert str(ROOT) not in p.read_text(), p


def test_agent_sync_leaves_a_done_branch_alone(repo):
    """REQ-8: rebasing a done branch moves the commit the gate record pins, and the queue rejects it."""
    finish_task(repo, "b1", "fraudlab", "claude-b")
    branch = al.current_branch(repo)
    pinned = al.head_sha(repo)
    sh("git", "switch", "-q", "main", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "main moves on", cwd=repo)
    sh("git", "switch", "-q", branch, cwd=repo)
    r = script(repo, "agent_sync")
    assert r.returncode == 0, r.stderr
    assert "done" in r.stdout
    assert al.head_sha(repo) == pinned
    sh("git", "switch", "-q", "--detach", "main", cwd=repo)
    out = json.loads(mq(repo, "--once", "--no-rerun").stdout.strip().splitlines()[-1])
    assert out["merged"] == ["agent/claude-b/b1"], out


def test_agent_sync_still_rebases_a_claimed_branch(repo):
    script(repo, "agent_claim", "b1")
    branch = al.current_branch(repo)
    sh("git", "switch", "-q", "main", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "main moves on", cwd=repo)
    moved = al.head_sha(repo)
    sh("git", "switch", "-q", branch, cwd=repo)
    assert script(repo, "agent_sync").returncode == 0
    assert (
        sh("git", "merge-base", "--is-ancestor", moved, "HEAD", cwd=repo, check=False).returncode
        == 0
    )

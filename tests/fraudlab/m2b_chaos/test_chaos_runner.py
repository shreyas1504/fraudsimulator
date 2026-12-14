"""The dying hook used by the chaos runner process."""

from __future__ import annotations


def test_dying_hook_exits_with_137_at_the_nth_stage_only():
    from streaming.chaos import KILLED_EXIT_CODE, dying_hook

    codes = []
    hook = dying_hook("before_commit", 2, die=codes.append)
    for stage in ["before_write", "before_commit", "after_file", "before_commit", "before_commit"]:
        hook(stage)
    assert codes == [KILLED_EXIT_CODE] == [137]

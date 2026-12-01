"""tools/publish_public.sh makes one commit on top of the public repository and never pushes. Tested with a bare repository standing in for the
public one and a small stand-in for the export."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "publish_public.sh"
GIT = {"GIT_AUTHOR_NAME": "Pub Lisher", "GIT_AUTHOR_EMAIL": "pub@example.org", "GIT_COMMITTER_NAME": "Pub Lisher", "GIT_COMMITTER_EMAIL": "pub@example.org"}


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env={**os.environ, **GIT}).stdout.strip()


@pytest.fixture
def world(tmp_path):
    bare = tmp_path / "public.git"
    git("init", "-q", "--bare", "-b", "main", str(bare))
    seed = tmp_path / "seed"
    seed.mkdir()
    git("init", "-q", "-b", "main", cwd=seed)
    (seed / "keep.txt").write_text("old")
    (seed / "gone.txt").write_text("will be deleted")
    git("add", "-A", cwd=seed)
    git("commit", "-q", "-m", "first", cwd=seed)
    git("remote", "add", "origin", str(bare), cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    export = tmp_path / "fake_export.sh"
    export.write_text('#!/usr/bin/env bash\nset -e\nout="$2"\nmkdir -p "$out"\nif [ -n "${FAKE_EXPORT_FAIL:-}" ]; then echo "hit" >&2; exit 1; fi\necho "${FAKE_CONTENT:-new}" > "$out/keep.txt"\necho added > "$out/added.txt"\n')
    export.chmod(0o755)
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "PUBLISH_PUBLIC_URL": str(bare), "PUBLISH_CLONE": str(tmp_path / "clone"), "PUBLISH_EXPORT": str(export)}
    return tmp_path, bare, env


def publish(env, message="Update", **extra):
    return subprocess.run(["bash", str(SCRIPT), *([message] if message is not None else [])], env={**env, **extra}, capture_output=True, text=True)


def test_one_commit_on_top_with_the_author_of_the_last_public_commit_and_nothing_pushed(world):
    tmp, bare, env = world
    before = git("rev-parse", "main", cwd=bare)
    done = publish(env, "Deploy: something")
    assert done.returncode == 0, done.stderr
    clone = tmp / "clone"
    assert git("rev-list", "--count", "origin/main..HEAD", cwd=clone) == "1"
    assert git("log", "-1", "--format=%s|%an|%ae", cwd=clone) == "Deploy: something|Pub Lisher|pub@example.org"
    assert (clone / "keep.txt").read_text().strip() == "new"
    assert (clone / "added.txt").exists()
    assert not (clone / "gone.txt").exists()  # what the export no longer has is deleted
    assert git("rev-parse", "main", cwd=bare) == before  # the script never pushes
    assert "git -C" in done.stdout and "push" in done.stdout


def test_a_staging_clone_that_is_behind_the_public_repository_starts_from_what_is_there_now(world):
    tmp, bare, env = world
    assert publish(env, "First").returncode == 0
    git("push", "-q", "origin", "main", cwd=tmp / "clone")
    other = tmp / "other"
    git("clone", "-q", str(bare), str(other))
    (other / "from_elsewhere.txt").write_text("x")
    git("add", "-A", cwd=other)
    git("commit", "-q", "-m", "someone pushed", cwd=other)
    git("push", "-q", "origin", "main", cwd=other)
    assert publish(env, "Second", FAKE_CONTENT="third").returncode == 0
    clone = tmp / "clone"
    assert git("log", "--format=%s", cwd=clone).splitlines()[:2] == ["Second", "someone pushed"]  # built on top of the newest public commit


def test_when_nothing_changed_no_commit_is_made(world):
    tmp, bare, env = world
    assert publish(env, "First").returncode == 0
    git("push", "-q", "origin", "main", cwd=tmp / "clone")
    again = publish(env, "Second")
    assert again.returncode == 0
    assert "Nothing to publish" in again.stdout
    assert git("rev-list", "--count", "origin/main..HEAD", cwd=tmp / "clone") == "0"


def test_an_export_that_finds_problems_changes_nothing_and_fails(world):
    tmp, bare, env = world
    done = publish(env, "Update", FAKE_EXPORT_FAIL="1")
    assert done.returncode != 0
    assert "nothing was published" in done.stderr
    assert not (tmp / "clone").exists()


def test_a_staging_clone_with_an_unpushed_commit_is_not_overwritten(world):
    tmp, bare, env = world
    assert publish(env, "First").returncode == 0  # committed in the clone, not pushed
    done = publish(env, "Second", FAKE_CONTENT="other")
    assert done.returncode != 0
    assert "never pushed" in done.stderr
    assert git("log", "-1", "--format=%s", cwd=tmp / "clone") == "First"


def test_a_clone_of_another_repository_is_refused(world):
    tmp, bare, env = world
    assert publish(env, "First").returncode == 0
    done = publish(env, "Second", PUBLISH_PUBLIC_URL=str(tmp / "other.git"))
    assert done.returncode != 0
    assert "another repository" in done.stderr


def test_a_commit_message_is_required(world):
    _, _, env = world
    assert publish(env, None).returncode != 0

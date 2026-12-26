"""Exercise the two-way sync in disposable, independent trees."""
import json
import sys

import pytest

import sync


@pytest.fixture
def pair(tmp_path, monkeypatch):
    here = tmp_path / "local"
    up = tmp_path / "upstream"
    here.mkdir()
    up.mkdir()
    (up / "Kaiacord.py").touch()
    manifest, lock = here / "sync.json", here / "sync.lock.json"
    manifest.write_text(json.dumps({"upstream": str(up), "shared": ["track.py"]}))
    monkeypatch.delenv("KAIACORD_DIR", raising=False)
    monkeypatch.setattr(sync, "HERE", here)
    monkeypatch.setattr(sync, "MANIFEST", manifest)
    monkeypatch.setattr(sync, "LOCK", lock)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["sync.py", *args])
        return sync.main()

    local, remote = here / "track.py", up / "track.py"
    remote.write_text("base")
    assert run("pull") == 0 and local.read_text() == "base"
    return run, local, remote


def test_deletion_versus_edit_is_a_conflict_in_both_directions(pair):
    run, local, remote = pair
    local.unlink()
    remote.write_text("changed upstream")
    for command in ("status", "pull", "push"):
        assert run(command) == 1
        assert not local.exists() and remote.read_text() == "changed upstream"
    assert run("pull", "--force", local.name) == 0
    assert local.read_text() == "changed upstream"
    local.write_text("changed locally")
    remote.unlink()
    assert run("pull") == 1 and not remote.exists()
    assert run("push", "--force", local.name) == 0
    assert remote.read_text() == "changed locally"


def test_push_cannot_delete_without_an_explicit_named_force(pair):
    run, local, remote = pair
    local.unlink()
    assert run("push") == 0 and remote.exists()
    with pytest.raises(SystemExit):
        run("push", "--force")
    with pytest.raises(SystemExit):
        run("push", "--force", local.name, "typo")
    assert remote.read_text() == "base"
    assert run("push", "--force", local.name) == 0 and not remote.exists()


def test_removed_manifest_entry_is_no_longer_a_sync_target(pair):
    run, local, remote = pair
    sync.MANIFEST.write_text(json.dumps({"upstream": str(remote.parent), "shared": []}))
    remote.unlink()
    assert run("pull") == 0 and local.read_text() == "base"
    assert not json.loads(sync.LOCK.read_text())


def test_copy_failure_preserves_target_and_lock(pair, monkeypatch):
    run, local, remote = pair
    remote.write_text("new")
    before = sync.LOCK.read_bytes()

    def failed_copy(src, dst):
        dst.write_text("partial")
        raise OSError("disk full")

    monkeypatch.setattr(sync.shutil, "copy2", failed_copy)
    with pytest.raises(OSError, match="disk full"):
        run("pull")
    assert local.read_text() == "base" and sync.LOCK.read_bytes() == before

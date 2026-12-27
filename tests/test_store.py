"""The account database: the parts that only matter on a hosted site. Run them with REPLAY_TEST_DATABASE_URL set to a Postgres."""
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from api import app as api_module  # noqa: E402
from api import auth, copy_to_postgres, store  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "raw" / "ocel20_example.jsonocel"
postgres_only = pytest.mark.skipif(not os.environ.get("REPLAY_TEST_DATABASE_URL"), reason="needs REPLAY_TEST_DATABASE_URL")


def _user_with_log(uid, folder):
    store.upsert_user(uid, f"{uid}@example.com", uid, None, "password")
    path = store.upload_dir(uid) / "log.jsonocel"
    shutil.copy(SAMPLE, path)
    return store.save_log(uid, "ocel2", "file", "upload", "digest", "log", str(path), 1, 1)


def test_simultaneous_actions_get_different_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    store.upsert_user("a", None, "a", None, None)
    with ThreadPoolExecutor(5) as pool:
        got = list(pool.map(lambda i: store.add_action("a", None, None, "swap", "c", {}, {"i": i})["seq"], range(20)))
    assert sorted(got) == list(range(1, 21))


@postgres_only
def test_everything_survives_the_loss_of_the_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path / "before"))
    _user_with_log("a", tmp_path)
    store.add_action("a", 1, "log", "swap", "c", {"x": 1}, {"y": 2})
    shutil.rmtree(tmp_path / "before")
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path / "after"))
    log = store.active_log("a")
    assert Path(log["path"]).is_relative_to(tmp_path / "after") and Path(log["path"]).read_bytes() == SAMPLE.read_bytes()
    assert store.list_actions("a")[0]["snapshot"] == {"y": 2}


@postgres_only
def test_copying_the_local_history_once(tmp_path, monkeypatch):
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    url = os.environ["DATABASE_URL"]
    monkeypatch.delenv("DATABASE_URL")
    log = _user_with_log("a", tmp_path)
    for i in range(3):
        store.add_action("a", log["id"], "log", "swap", "c", {}, {"i": i})
    store.add_audit("a", "RUN_SAVED", "a run")
    local, audit = store.list_actions("a"), store.list_audit("a", 10)
    monkeypatch.setenv("DATABASE_URL", url)
    assert copy_to_postgres.copy() == {"users": 1, "logs": 1, "actions": 3, "audit": 1}
    assert store.list_actions("a") == local and store.list_audit("a", 10) == audit
    shutil.rmtree(tmp_path / "logs")
    assert Path(store.active_log("a")["path"]).read_bytes() == SAMPLE.read_bytes()
    assert store.add_action("a", None, None, "swap", "c", {}, {})["id"] == max(a["id"] for a in local) + 1
    with pytest.raises(SystemExit, match="already holds"):
        copy_to_postgres.copy()


def test_an_unreachable_database_is_a_clear_503(tmp_path, monkeypatch):
    def down(*a, **k):
        raise store.StoreUnavailable("down")
    monkeypatch.setattr(auth, "verify_token", lambda t: {"uid": t, "email": "a@example.com", "email_verified": True})
    monkeypatch.setattr(store, "upsert_user", down)
    api_module.app.dependency_overrides.pop(api_module.scope_request, None)
    r = TestClient(api_module.app).get("/api/me", headers={"Authorization": "Bearer a"})
    assert r.status_code == 503 and "database" in r.json()["detail"]

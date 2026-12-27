"""Sign-in, per-user event logs, history of actions and the comparison report, through the real API.

Only the token check itself is replaced: each test token names its user. Everything behind it runs for real.
"""
import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("firebase_admin")

from fastapi.testclient import TestClient  # noqa: E402

from api import app as api_module  # noqa: E402
from api import auth, log_source  # noqa: E402

OCEL_SAMPLE = Path(__file__).resolve().parents[1] / "data" / "raw" / "ocel20_example.jsonocel"
CASE_40 = "RSC-2026-00040"
LIMITS = {"max_hops": 3, "max_events": 7, "min_events": 7}


def _verify(token):
    if token.startswith("unverified"):
        raise auth.AuthError("Please verify your email address first.", 403)
    if token == "bad":
        raise auth.AuthError("Your sign-in has expired or is not valid. Please sign in again.")
    return {"uid": token, "email": f"{token}@example.com", "name": token.title(), "email_verified": True,
            "firebase": {"sign_in_provider": "password"}}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REPLAY_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(auth, "verify_token", _verify)
    return TestClient(api_module.app)


def h(user="kavya"):
    return {"Authorization": f"Bearer {user}"}


def _benchmark(client, user="kavya"):
    r = client.post("/api/logs/sample", json={"sample": "benchmark"}, headers=h(user))
    assert r.status_code == 200
    return r.json()["log"]


def _upload(client, user="kavya", name="my log.jsonocel"):
    r = client.post("/api/logs/upload", params={"filename": name}, content=OCEL_SAMPLE.read_bytes(), headers=h(user))
    assert r.status_code == 200, r.text
    return r.json()["log"]


def _swap(client, order, user="kavya"):
    r = client.post("/api/history", headers=h(user), json={
        "kind": "swap", "case_id": CASE_40, "subset": ["e3", "e4"], "order": order, "limits": LIMITS})
    assert r.status_code == 200, r.text
    return r.json()


# ---- sign-in ----
def test_every_api_call_needs_a_valid_sign_in(client):
    for path in ("/api/cases", "/api/dashboard", "/api/me", "/api/logs", "/api/history", "/api/policies"):
        assert client.get(path).status_code == 401, path
        assert client.get(path, headers=h("bad")).status_code == 401, path


def test_an_unverified_email_is_refused(client):
    r = client.get("/api/me", headers=h("unverified-user"))
    assert r.status_code == 403 and "verify" in r.json()["detail"]


def test_the_real_token_check_refuses_unverified_emails_and_garbage(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-test")
    monkeypatch.setattr(auth.firebase_auth, "verify_id_token", lambda t, app=None, clock_skew_seconds=0: {"uid": "u", "email_verified": False})
    with pytest.raises(auth.AuthError) as e:
        auth.verify_token("t")
    assert e.value.status == 403

    def boom(t, app=None, clock_skew_seconds=0):
        raise ValueError("bad signature")
    monkeypatch.setattr(auth.firebase_auth, "verify_id_token", boom)
    with pytest.raises(auth.AuthError) as e:
        auth.verify_token("t")
    assert e.value.status == 401


@pytest.fixture()
def real_firebase(monkeypatch):
    """The real token check with no emulator and no service account key, as on a developer's PC. Only Google's public
    keys are stood in for: tokens are signed here with a matching test key, so the signature check really runs."""
    import datetime
    import firebase_admin
    import jwt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.oauth2 import id_token

    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo-real")

    def reset():
        try:
            firebase_admin.delete_app(firebase_admin.get_app())
        except ValueError:
            pass
    reset()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    monkeypatch.setattr(id_token, "_fetch_certs", lambda request, url: {"k1": pem})

    def sign(project="demo-real", verified=True, signer=key, iat_offset=-5):
        t = int(now.timestamp())
        return jwt.encode({"aud": project, "iss": f"https://securetoken.google.com/{project}", "sub": "user-1", "email": "a@example.com",
                           "email_verified": verified, "iat": t + iat_offset, "auth_time": t - 5, "exp": t + 3000,
                           "firebase": {"sign_in_provider": "google.com"}},
                          signer, algorithm="RS256", headers={"kid": "k1"})
    yield sign
    reset()


def test_a_real_token_is_accepted_without_a_service_account_key(real_firebase):
    claims = auth.verify_token(real_firebase())
    assert claims["uid"] == "user-1" and claims["email"] == "a@example.com"


def test_a_slightly_slow_pc_clock_does_not_refuse_a_good_token(real_firebase):
    assert auth.verify_token(real_firebase(iat_offset=10))["uid"] == "user-1"


def test_real_tokens_that_must_be_refused(real_firebase):
    from cryptography.hazmat.primitives.asymmetric import rsa
    for bad in (real_firebase(project="another-project"), real_firebase(signer=rsa.generate_private_key(public_exponent=65537, key_size=2048)), "garbage"):
        with pytest.raises(auth.AuthError) as e:
            auth.verify_token(bad)
        assert e.value.status == 401
    with pytest.raises(auth.AuthError) as e:
        auth.verify_token(real_firebase(verified=False))
    assert e.value.status == 403


def test_a_server_without_a_firebase_project_says_so(monkeypatch):
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    with pytest.raises(auth.AuthError) as e:
        auth.verify_token("t")
    assert e.value.status == 503 and "FIREBASE_PROJECT_ID" in str(e.value)


def test_the_first_sign_in_creates_a_profile_and_a_rename_stays(client):
    me = client.get("/api/me", headers=h()).json()
    assert me["user"]["email"] == "kavya@example.com" and me["user"]["name"] == "Kavya" and me["active_log"] is None
    assert client.patch("/api/me", json={"name": "Kavya Mehra"}, headers=h()).json()["user"]["name"] == "Kavya Mehra"
    assert client.get("/api/me", headers=h()).json()["user"]["name"] == "Kavya Mehra"


# ---- event logs ----
def test_the_benchmark_opens_only_its_65_cases_and_an_ocel_log_only_its_25(client):
    samples = client.get("/api/logs", headers=h()).json()["samples"]
    assert next(s for s in samples if s["id"] == "benchmark")["cases"] == 65
    _benchmark(client)
    cases = client.get("/api/cases", headers=h()).json()["cases"]
    assert len(cases) == 65 and all(c["case_id"].startswith("RSC-") for c in cases)
    assert client.get("/api/dashboard", headers=h()).json()["available_cases"] == 65

    vbfa = Path(__file__).resolve().parents[1] / "data" / "raw" / "vbfa_o2c_2019_2021_eur.jsonocel"
    r = client.post("/api/logs/upload", params={"filename": vbfa.name}, content=vbfa.read_bytes(), headers=h())
    assert r.status_code == 200, r.text
    cases = client.get("/api/cases", headers=h()).json()["cases"]
    assert len(cases) == 25 and not any(c["case_id"].startswith("RSC-") for c in cases)
    assert client.get("/api/dashboard", headers=h()).json()["available_cases"] == 25


def test_nothing_is_loaded_until_the_user_loads_a_log(client):
    assert client.get("/api/cases", headers=h()).status_code == 409
    assert client.get("/api/dashboard", headers=h()).status_code == 409
    _benchmark(client)
    cases = client.get("/api/cases", headers=h()).json()["cases"]
    assert cases and all(c["case_id"].startswith("RSC-") for c in cases)


def test_an_uploaded_log_shows_only_its_own_cases_and_stops_at_the_constraints(client):
    log = _upload(client)
    assert log["label"] == "my log.jsonocel" and log["events"] > 0 and "path" not in log
    cases = client.get("/api/cases", headers=h()).json()["cases"]
    assert cases and not any(c["case_id"].startswith("RSC-") for c in cases)
    assert client.get(f"/api/cases/{CASE_40}/replay", headers=h()).status_code == 404
    d = client.get(f"/api/cases/{cases[0]['case_id']}/replay", headers=h()).json()
    assert d["stage_5_verdict"]["status"] == "not_applicable" and d["source"] == "my log.jsonocel"
    assert client.get(f"/api/cases/{cases[0]['case_id']}/analysis", headers=h()).status_code == 422
    assert client.get("/api/dashboard", headers=h()).json()["log_label"] == "my log.jsonocel"


def test_a_file_that_is_not_a_log_is_refused_and_not_saved(client, tmp_path):
    r = client.post("/api/logs/upload", params={"filename": "x.jsonocel"}, content=b"not json", headers=h())
    assert r.status_code == 422 and "OCEL" in r.json()["detail"]
    assert client.post("/api/logs/upload", params={"filename": "x.exe"}, content=b"x", headers=h()).status_code == 422
    assert client.post("/api/logs/upload", params={"filename": "x.jsonocel"}, content=b"", headers=h()).status_code == 422
    assert client.get("/api/logs", headers=h()).json()["logs"] == []
    assert not list((tmp_path / "logs" / "kavya").glob("*"))


def test_saved_logs_reopen_without_entering_them_again_and_survive_a_new_session(client):
    first, second = _upload(client), _benchmark(client)
    assert client.get("/api/me", headers=h()).json()["active_log"]["id"] == second["id"]
    logs = client.get("/api/logs", headers=h()).json()
    assert {x["id"] for x in logs["logs"]} == {first["id"], second["id"]} and logs["active_log_id"] == second["id"]
    assert client.post(f"/api/logs/{first['id']}/open", headers=h()).status_code == 200
    assert client.get("/api/me", headers=h()).json()["active_log"]["id"] == first["id"]
    assert not any(c["case_id"].startswith("RSC-") for c in client.get("/api/cases", headers=h()).json()["cases"])
    # the same file again is the same saved log, not a second row
    assert _upload(client)["id"] == first["id"]
    assert len(client.get("/api/logs", headers=h()).json()["logs"]) == 2


def test_users_cannot_reach_each_others_logs_or_history(client):
    log = _upload(client, "kavya")
    _benchmark(client, "rohit")
    assert client.post(f"/api/logs/{log['id']}/open", headers=h("rohit")).status_code == 404
    assert all(c["case_id"].startswith("RSC-") for c in client.get("/api/cases", headers=h("rohit")).json()["cases"])
    assert not any(c["case_id"].startswith("RSC-") for c in client.get("/api/cases", headers=h("kavya")).json()["cases"])
    action = _swap(client, ["e3", "e4"], "rohit")["action"]
    assert client.get("/api/history", headers=h("kavya")).json()["actions"] == []
    assert client.post("/api/history/compare", json={"ids": [action["id"], action["id"] + 1]}, headers=h("kavya")).status_code == 404


@pytest.mark.parametrize("url", [
    "http://localhost/x.jsonocel", "http://127.0.0.1/x.jsonocel", "http://[::1]/x.jsonocel", "http://10.0.0.5/x.jsonocel",
    "http://192.168.1.1/x.jsonocel", "http://169.254.169.254/latest/meta-data/x.jsonocel", "file:///etc/passwd", "ftp://example.com/x.jsonocel", "not a link",
])
def test_links_to_private_addresses_and_other_schemes_are_refused(client, url):
    r = client.post("/api/logs/url", json={"url": url}, headers=h())
    assert r.status_code == 422, r.text
    assert client.get("/api/logs", headers=h()).json()["logs"] == []


def test_a_redirect_to_a_private_address_is_refused(client, monkeypatch):
    import httpx
    import socket

    def resolve(host, port, *a, **k):
        ip = "93.184.216.34" if host == "public.example" else socket.gethostbyname(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
    monkeypatch.setattr(log_source.socket, "getaddrinfo", resolve)

    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret.jsonocel"})
    real = httpx.Client
    monkeypatch.setattr(log_source.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(handler), **k))
    r = client.post("/api/logs/url", json={"url": "http://public.example/x.jsonocel"}, headers=h())
    assert r.status_code == 422 and "private" in r.json()["detail"]
    assert calls == ["http://public.example/x.jsonocel"]  # the private address was never requested


def test_a_public_link_loads_and_a_web_page_is_explained(client, monkeypatch):
    import httpx
    import socket
    monkeypatch.setattr(log_source.socket, "getaddrinfo", lambda h_, p, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", p))])

    def handler(request):
        if request.url.path.endswith(".jsonocel"):
            return httpx.Response(200, content=OCEL_SAMPLE.read_bytes())
        return httpx.Response(200, content=b"<html></html>")
    real = httpx.Client
    monkeypatch.setattr(log_source.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(handler), **k))
    log = client.post("/api/logs/url", json={"url": "https://public.example/data/orders.jsonocel"}, headers=h()).json()["log"]
    assert log["label"] == "orders.jsonocel" and log["url"] == "https://public.example/data/orders.jsonocel"
    r = client.post("/api/logs/url", json={"url": "https://public.example/dashboard"}, headers=h())
    assert r.status_code == 422 and "web page" in r.json()["detail"]


# ---- history ----
def test_each_action_gets_the_next_number_and_stores_its_result(client):
    _benchmark(client)
    a1 = client.post("/api/history", headers=h(), json={"kind": "run_case", "case_id": CASE_40, "limits": LIMITS}).json()["action"]
    a2 = _swap(client, ["e3", "e4"])["action"]
    a3 = _swap(client, ["e4", "e3"])["action"]
    assert [a1["seq"], a2["seq"], a3["seq"]] == [1, 2, 3]
    assert a1["snapshot"]["verdict"] == "POLICY_ORDERED" and float(a1["snapshot"]["total"]) == 906570
    assert float(a2["snapshot"]["total"]) == 906570 and a2["snapshot"]["changes"] == []
    assert round(float(a3["snapshot"]["total"]), 2) == 897504.30
    assert a3["snapshot"]["changes"][0]["node"] == "e3" and a3["log_label"].startswith("ReplaySemantics benchmark")
    # it reads the same in a later session (a new client), newest first
    again = TestClient(api_module.app).get("/api/history", headers=h()).json()["actions"]
    assert [x["seq"] for x in again] == [3, 2, 1] and again[0]["snapshot"] == a3["snapshot"]


def test_reopening_the_same_swap_is_not_a_new_action_but_running_a_case_again_is(client):
    _benchmark(client)
    assert _swap(client, ["e3", "e4"])["recorded"] is True
    assert _swap(client, ["e3", "e4"])["recorded"] is False
    body = {"kind": "run_case", "case_id": CASE_40, "limits": LIMITS}
    seqs = [client.post("/api/history", headers=h(), json=body).json()["action"]["seq"] for _ in range(2)]
    assert seqs == [2, 3]


def test_deleting_chosen_actions_and_all_of_them(client):
    _benchmark(client)
    body = {"kind": "run_case", "case_id": CASE_40, "limits": LIMITS}
    ids = [client.post("/api/history", headers=h(), json=body).json()["action"]["id"] for _ in range(3)]
    # delete the middle one: the others keep their numbers
    r = client.post("/api/history/delete", headers=h(), json={"ids": [ids[1]]})
    assert r.status_code == 200 and r.json() == {"deleted": 1}
    assert [a["seq"] for a in client.get("/api/history", headers=h()).json()["actions"]] == [3, 1]
    # nothing to delete, and an empty list, are told apart
    assert client.post("/api/history/delete", headers=h(), json={"ids": [ids[1]]}).json() == {"deleted": 0}
    assert client.post("/api/history/delete", headers=h(), json={"ids": []}).status_code == 422
    # another user cannot delete someone else's action
    _benchmark(client, "rohit")
    assert client.post("/api/history/delete", headers=h("rohit"), json={"ids": [ids[0]]}).json() == {"deleted": 0}
    assert client.delete("/api/history", headers=h("rohit")).json() == {"deleted": 0}
    assert len(client.get("/api/history", headers=h()).json()["actions"]) == 2
    # delete all: the history is empty, and numbering starts again at 1
    assert client.delete("/api/history", headers=h()).json() == {"deleted": 2}
    assert client.get("/api/history", headers=h()).json()["actions"] == []
    assert client.post("/api/history", headers=h(), json=body).json()["action"]["seq"] == 1


def test_pair_and_change_actions(client):
    _benchmark(client)
    p = client.post("/api/history", headers=h(), json={"kind": "pair", "case_id": CASE_40, "a": "e3", "b": "e4", "limits": LIMITS}).json()["action"]
    assert len(p["snapshot"]["outcomes"]) == 2
    c = client.post("/api/history", headers=h(), json={
        "kind": "change", "case_id": CASE_40, "edits": {"e3": {"rate": "0.2"}}, "swap": ["e3", "e4"], "limits": LIMITS}).json()["action"]
    assert c["snapshot"]["changes"] == [{"node": "e3", "field": "rate", "before": None, "after": "0.2"}] and len(c["snapshot"]["outcomes"]) == 2


def test_a_run_on_an_uploaded_log_is_recorded_without_a_total(client):
    _upload(client)
    cid = client.get("/api/cases", headers=h()).json()["cases"][0]["case_id"]
    a = client.post("/api/history", headers=h(), json={"kind": "run_case", "case_id": cid}).json()["action"]
    assert a["snapshot"]["total"] is None and a["snapshot"]["verdict"] is None and a["snapshot"]["note"]


def test_an_action_needs_a_loaded_log_and_a_valid_kind(client):
    assert client.post("/api/history", headers=h(), json={"kind": "run_case", "case_id": "x"}).status_code == 409
    _benchmark(client)
    assert client.post("/api/history", headers=h(), json={"kind": "nonsense", "case_id": CASE_40}).status_code == 422


# ---- compare ----
def test_compare_two_actions_reports_the_real_differences(client):
    _benchmark(client)
    a = _swap(client, ["e3", "e4"])["action"]
    b = _swap(client, ["e4", "e3"])["action"]
    r = client.post("/api/history/compare", json={"ids": [b["id"], a["id"]]}, headers=h()).json()
    assert [c["seq"] for c in r["columns"]] == [1, 2]  # oldest first, whatever order they were ticked in
    assert round(float(r["columns"][1]["total_vs_first"]), 2) == -9065.70 and float(r["columns"][0]["moved"]) == 0
    row = r["node_rows"][0]
    assert (row["node"], row["field"]) == ("e3", "amount") and "1" not in row["values"] and "2" in row["values"]
    text = " ".join(r["findings"])
    assert "same case" in text and "9,065.70 apart" in text and "Action 1: unchanged" in text


def test_compare_any_number_of_actions_across_cases_and_logs(client):
    _benchmark(client)
    ids = [_swap(client, ["e3", "e4"])["action"]["id"], _swap(client, ["e4", "e3"])["action"]["id"]]
    other = client.post("/api/history", headers=h(), json={"kind": "run_case", "case_id": "RSC-2026-00005"}).json()["action"]["id"]
    r = client.post("/api/history/compare", json={"ids": [*ids, other]}, headers=h()).json()
    assert len(r["columns"]) == 3 and "different cases" in r["findings"][0]
    _upload(client)
    cid = client.get("/api/cases", headers=h()).json()["cases"][0]["case_id"]
    last = client.post("/api/history", headers=h(), json={"kind": "run_case", "case_id": cid}).json()["action"]["id"]
    r = client.post("/api/history/compare", json={"ids": [*ids, other, last]}, headers=h()).json()
    assert len(r["columns"]) == 4 and "different event logs" in r["findings"][0] and "no total" in r["findings"][-1]
    json.dumps(r)


def test_compare_needs_at_least_two_actions(client):
    _benchmark(client)
    a = _swap(client, ["e3", "e4"])["action"]
    assert client.post("/api/history/compare", json={"ids": [a["id"]]}, headers=h()).status_code == 422
    assert client.post("/api/history/compare", json={"ids": [a["id"], a["id"]]}, headers=h()).status_code == 422


# ---- what-if attribution, money budget, situations, change summary (Dec 2026 additions) ----
CASE_5 = "RSC-2026-00005"
LIM_5 = {"max_hops": 2, "max_events": 4, "min_events": 4}


def test_what_if_attribution_for_the_policy_order_and_the_other_order(client):
    _benchmark(client)
    off = client.get(f"/api/cases/{CASE_5}/attribution/what-if", params={**LIM_5, "order": "e2,e3"}, headers=h())
    assert off.status_code == 200, off.text
    assert off.json()["is_official"] is True
    official = client.get(f"/api/cases/{CASE_5}/attribution", params=LIM_5, headers=h()).json()
    assert off.json()["attribution"]["values"] == official["attribution"]["values"]
    other = client.get(f"/api/cases/{CASE_5}/attribution/what-if", params={**LIM_5, "order": "e3,e2"}, headers=h()).json()
    assert other["is_official"] is False and other["chosen_order"] == ["e3", "e2"]
    vals = {k: float(v) for k, v in other["attribution"]["values"].items()}
    assert vals == {"e2": 162842.77, "e3": 38194.03}
    bad = client.get(f"/api/cases/{CASE_5}/attribution/what-if", params={**LIM_5, "order": "e2,e9"}, headers=h())
    assert bad.status_code == 422


def test_best_coalition_with_money_costs(client):
    _benchmark(client)
    r = client.get(f"/api/cases/{CASE_5}/best-coalition",
                   params={**LIM_5, "budget": "5000", "costs": "e2:4000,e3:1500"}, headers=h()).json()
    assert r["status"] == "optimal" and r["cost_source"] == "custom"
    assert r["best"]["members"] == ["e2"] and float(r["best"]["total_cost"]) == 4000
    both = client.get(f"/api/cases/{CASE_5}/best-coalition",
                      params={**LIM_5, "budget": "5500", "costs": "e2:4000,e3:1500"}, headers=h()).json()
    assert sorted(both["best"]["members"]) == ["e2", "e3"]
    assert client.get(f"/api/cases/{CASE_5}/best-coalition",
                      params={**LIM_5, "budget": "10", "costs": "e2:abc"}, headers=h()).status_code == 422


def test_situations_list_the_original_then_each_change_in_order(client):
    _benchmark(client)
    first = client.get(f"/api/cases/{CASE_5}/situations", params=LIM_5, headers=h()).json()["situations"]
    assert [s["n"] for s in first] == [1] and first[0]["kind"] == "original" and first[0]["changed_values"] == []
    client.post("/api/history", headers=h(), json={"kind": "swap", "case_id": CASE_5, "subset": ["e2", "e3"], "order": ["e3", "e2"], "limits": LIM_5})
    client.post("/api/history", headers=h(), json={"kind": "change", "case_id": CASE_5, "edits": {"e2": {"rate": "0.20"}}, "swap": [], "sequence": "both", "limits": LIM_5})
    sits = client.get(f"/api/cases/{CASE_5}/situations", params=LIM_5, headers=h()).json()["situations"]
    assert [s["kind"] for s in sits] == ["original", "swap", "change"]
    assert float(sits[2]["analysis"]["totals"]["posted_total"]) == 1480388.80
    assert any(c["node"] == "e2" and c["field"] == "rate" for c in sits[2]["changed_values"])
    # another user sees only the original
    _benchmark(client, "ravi")
    assert len(client.get(f"/api/cases/{CASE_5}/situations", params=LIM_5, headers=h("ravi")).json()["situations"]) == 1


def test_change_without_a_swap_says_there_is_nothing_to_compare(client):
    _benchmark(client)
    r = client.post(f"/api/cases/{CASE_5}/change", params=LIM_5, headers=h(),
                    json={"edits": {"e2": {"rate": "0.20"}}, "swap": [], "sequence": "both"}).json()
    assert len(r["runs"]) == 1 and r["compared"] is False and "No swap order was chosen" in r["summary"]
    both = client.post(f"/api/cases/{CASE_5}/change", params=LIM_5, headers=h(),
                       json={"edits": {"e2": {"rate": "0.20"}}, "swap": ["e3", "e2"], "sequence": "both"}).json()
    assert both["compared"] is True and both["sequences_agree"] is False
    assert {float(x["final_net"]) for x in both["runs"]} == {1480388.80, 1421173.25}
    assert all(x["changed"] for x in both["runs"])


def test_the_best_fix_has_a_report_and_becomes_a_situation(client):
    _benchmark(client)
    best = client.get(f"/api/cases/{CASE_5}/best-coalition",
                      params={**LIM_5, "budget": "4500", "costs": "e2:4000,e3:1500"}, headers=h()).json()
    assert best["best"]["members"] == ["e2"]
    rep = best["report"]
    recovered = float(best["best"]["improvement_vs_empty"])
    assert abs(float(rep["explanation"]["move"]) - recovered) < 0.01 and rep["explanation"]["causes"][0]["node"] == "e2"
    body = {"kind": "fix", "case_id": CASE_5, "subset": ["e2"], "limits": LIM_5, "budget": "4500", "costs": {"e2": "4000", "e3": "1500"}}
    a = client.post("/api/history", headers=h(), json=body).json()
    assert a["recorded"] is True and client.post("/api/history", headers=h(), json=body).json()["recorded"] is False
    s = client.get(f"/api/cases/{CASE_5}/situations", params=LIM_5, headers=h()).json()["situations"][-1]
    assert s["kind"] == "fix" and s["action_id"] == a["action"]["id"] and "cost 4000" in " ".join(s["what_changed"])
    assert s["analysis"]["totals"]["realised_loss"] == rep["loss_after"]
    assert client.post("/api/history", headers=h(), json={**body, "subset": ["e9"]}).status_code == 422


def test_editing_the_case_terms_is_recorded_as_a_situation(client):
    _benchmark(client)
    a = client.get(f"/api/cases/{CASE_5}/analysis", params=LIM_5, headers=h()).json()
    assert set(a["editable_extra"]) == {"REF", "e4"}
    client.post("/api/history", headers=h(), json={"kind": "change", "case_id": CASE_5, "edits": {"REF": {"unit_price": "300"}}, "limits": LIM_5})
    s = client.get(f"/api/cases/{CASE_5}/situations", params=LIM_5, headers=h()).json()["situations"][-1]
    assert s["analysis"]["totals"]["compliant_total"] == a["totals"]["compliant_total"]
    assert s["changed_values"][0] == {"node": "REF", "field": "unit_price", "before": "298.240000", "after": "300"}
    assert s["explanation"]["causes"]


def test_the_dashboard_lists_every_stage_as_built(client):
    _benchmark(client)
    d = client.get("/api/dashboard", headers=h()).json()
    assert d["pipeline_stages_pending"] == [] and any("Shapley" in x for x in d["pipeline_stages_implemented"])


# ---- audit log ----
def _audit(client, user="kavya"):
    r = client.get("/api/audit", headers=h(user))
    assert r.status_code == 200, r.text
    return r.json()


def _events(client, user="kavya"):
    return [r["event"] for r in _audit(client, user)["rows"]]


def test_the_audit_log_records_each_change_once(client):
    assert client.get("/api/audit").status_code == 401
    assert _events(client) == []  # it can be read before any log is loaded
    log = _benchmark(client)
    _swap(client, ["e4", "e3"])
    assert not _swap(client, ["e4", "e3"])["recorded"]  # the same page opened again is no new action, so no new line
    client.post(f"/api/logs/{log['id']}/open", headers=h())
    for name in ("Kavya M", "Kavya M"):  # the second one changes nothing
        assert client.patch("/api/me", json={"name": name}, headers=h()).status_code == 200
    d = _audit(client)
    assert [r["event"] for r in d["rows"]] == ["NAME_CHANGED", "LOG_OPENED", "RUN_SAVED", "LOG_LOADED"] and d["total"] == 4
    run = d["rows"][2]
    assert run["case_id"] == CASE_40 and run["log_label"] == log["label"] and "e4 → e3" in run["detail"]
    assert {r["event"] for r in d["rows"]} <= set(d["events"])


def test_a_refused_log_or_run_leaves_no_audit_line(client):
    _benchmark(client)
    assert client.post("/api/logs/upload", params={"filename": "x.jsonocel"}, content=b"not a log", headers=h()).status_code == 422
    assert client.post("/api/logs/9999/open", headers=h()).status_code == 404
    assert client.post("/api/history", json={"kind": "nonsense", "case_id": CASE_40, "limits": LIMITS}, headers=h()).status_code == 422
    assert _events(client) == ["LOG_LOADED"]


def test_deleting_history_adds_an_audit_line_and_removes_none(client):
    _benchmark(client)
    a = _swap(client, ["e4", "e3"])["action"]["id"]
    _swap(client, ["e3", "e4"])
    client.post("/api/history/delete", json={"ids": [a, 9999]}, headers=h())
    client.delete("/api/history", headers=h())
    client.delete("/api/history", headers=h())  # nothing left: nothing to record
    rows = _audit(client)["rows"]
    assert [r["event"] for r in rows] == ["HISTORY_DELETED", "HISTORY_DELETED", "RUN_SAVED", "RUN_SAVED", "LOG_LOADED"]
    assert all(r["detail"].startswith("1 saved run deleted") for r in rows[:2])
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)("/api/audit", headers=h()).status_code == 405


def test_nobody_sees_another_users_audit_log(client):
    _benchmark(client)
    _benchmark(client, "rohan")
    _swap(client, ["e4", "e3"], "rohan")
    assert _events(client) == ["LOG_LOADED"] and len(_events(client, "rohan")) == 2


def test_an_account_database_from_before_the_audit_log_still_works(client, tmp_path):
    import sqlite3
    _benchmark(client)
    _swap(client, ["e4", "e3"])
    con = sqlite3.connect(tmp_path / "replay.db")
    con.execute("DROP TABLE audit")
    con.commit()
    con.close()
    assert len(client.get("/api/history", headers=h()).json()["actions"]) == 1 and _events(client) == []
    _swap(client, ["e3", "e4"])
    assert _events(client) == ["RUN_SAVED"]

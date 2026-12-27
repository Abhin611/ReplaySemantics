"""
api/account.py
--------------
Everything that belongs to the signed-in user: the profile, the event logs they have loaded, their history of actions and
the comparison report. app.py's scope_request has already checked the sign-in and put the user on request.state.
"""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from api import history, log_source, store

router = APIRouter(prefix="/api")

PLATFORMS = [
    {"id": "ocel2", "label": "OCEL 2.0 event log", "formats": [".jsonocel", ".xmlocel", ".sqlite", ".csv"], "available": True},
]
SAMPLES = {
    "benchmark": {"label": "ReplaySemantics benchmark (synthetic)", "kind": "benchmark",
                  "description": "Ready-made synthetic cases with prices, discounts, tax and rounding. Every stage runs: verdicts, swaps and Analysis."},
    "vbfa": {"label": "SAP order-to-cash (VBFA)", "kind": "file",
             "description": "A real SAP document flow. No financial fields, so a run stops at the order constraints."},
}


def current_user(request: Request) -> dict:
    return request.state.user


AUDIT_EVENTS = {"LOG_LOADED": "Loaded an event log", "LOG_OPENED": "Switched to an event log", "RUN_SAVED": "Saved a run",
                "HISTORY_DELETED": "Deleted history", "NAME_CHANGED": "Changed the profile name"}
MAX_AUDIT_ROWS = 500


def _core():
    from api import app as core  # imported here because app.py includes this router
    return core


def _profile(user: dict) -> dict:
    return {k: user.get(k) for k in ("uid", "email", "name", "photo_url", "provider", "created_at", "last_login_at")}


class NameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.get("/me")
def get_me(user: dict = Depends(current_user)):
    active = store.active_log(user["uid"])
    return {"user": _profile(user), "active_log": store.public_log(active) if active else None}


@router.patch("/me")
def patch_me(body: NameRequest, user: dict = Depends(current_user)):
    name = body.name.strip()
    updated = store.set_name(user["uid"], name)
    if updated["name"] != user.get("name"):
        store.add_audit(user["uid"], "NAME_CHANGED", f"New name: {updated['name']}")
    return {"user": _profile(updated)}


# ------------------------------------------------------------------------------------------ event logs
@router.get("/logs")
def get_logs(user: dict = Depends(current_user)):
    active = store.active_log(user["uid"])
    return {"logs": store.list_logs(user["uid"]), "active_log_id": active["id"] if active else None, "platforms": PLATFORMS,
            "samples": _samples()}


def _samples() -> list[dict]:
    """What can be opened without a link. The benchmark says how many cases it has, and is left out if none was generated."""
    core = _core()
    try:
        benchmark_cases = len(core.load_benchmark_index(core.BENCHMARK_DIR))
    except core.BenchmarkNotFound:
        benchmark_cases = 0
    return [{"id": k, "label": v["label"], "description": v["description"], "cases": benchmark_cases if k == "benchmark" else None}
            for k, v in SAMPLES.items() if k != "benchmark" or benchmark_cases]


def _logged(user: dict, log: dict) -> dict:
    """A log was just loaded: put it in the audit log."""
    store.add_audit(user["uid"], "LOG_LOADED", f"From a {({'url': 'link', 'upload': 'file upload'}).get(log['source'], log['source'])}",
                    log_label=log["label"])
    return log


def _check_platform(platform: str) -> None:
    if not any(p["id"] == platform and p["available"] for p in PLATFORMS):
        raise HTTPException(status_code=422, detail=f"The platform '{platform}' is not supported yet.")


def _adopt_file(user: dict, platform: str, source: str, source_ref: str, label: str, path) -> dict:
    """Read the file with the real ingestion code: a log that fails here is never saved."""
    core = _core()
    try:
        graph = core.graph_for(path)
    except Exception as exc:  # noqa: BLE001  (pm4py and the validator raise many types for a bad file)
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"That file could not be read as an OCEL 2.0 log: {exc}") from exc
    return _logged(user, store.save_log(user["uid"], platform, "file", source, source_ref, label, str(path),
                                        len(graph.log.events), len(graph.log.objects)))


class SampleRequest(BaseModel):
    sample: str


@router.post("/logs/sample")
def load_sample(body: SampleRequest, user: dict = Depends(current_user)):
    sample = SAMPLES.get(body.sample)
    if sample is None:
        raise HTTPException(status_code=404, detail="Unknown sample.")
    core = _core()
    if sample["kind"] == "benchmark":
        return {"log": _logged(user, store.save_log(user["uid"], "ocel2", "benchmark", "sample", body.sample, sample["label"], None, None, None))}
    graph = core.graph_for(core.OCEL_PATH)
    return {"log": _logged(user, store.save_log(user["uid"], "ocel2", "file", "sample", body.sample, sample["label"],
                                                str(core.OCEL_PATH), len(graph.log.events), len(graph.log.objects)))}


class UrlRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    platform: str = "ocel2"


@router.post("/logs/url")
def load_from_url(body: UrlRequest, user: dict = Depends(current_user)):
    _check_platform(body.platform)
    url = body.url.strip()
    try:
        path, name = log_source.download(url, store.upload_dir(user["uid"]) / uuid.uuid4().hex)
    except log_source.LogSourceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"log": _adopt_file(user, body.platform, "url", url, log_source.clean_label(name), path)}


@router.post("/logs/upload")
async def load_from_upload(request: Request, filename: str, platform: str = "ocel2", user: dict = Depends(current_user)):
    """The file is the raw request body."""
    _check_platform(platform)
    try:
        ext = log_source.extension_of(filename)
    except log_source.LogSourceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    digest, size = hashlib.sha256(), 0
    path = store.upload_dir(user["uid"]) / f"{uuid.uuid4().hex}{ext}"
    with path.open("wb") as out:
        async for chunk in request.stream():
            size += len(chunk)
            if size > log_source.MAX_BYTES:
                out.close()
                path.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"That log is larger than the {log_source.MAX_BYTES // (1024 * 1024)} MB limit.")
            digest.update(chunk)
            out.write(chunk)
    if not size:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="That file is empty.")
    log = await run_in_threadpool(_adopt_file, user, platform, "upload", digest.hexdigest(), log_source.clean_label(filename), path)
    return {"log": log}


@router.post("/logs/{log_id}/open")
def open_log(log_id: int, user: dict = Depends(current_user)):
    log = store.open_log(user["uid"], log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Unknown event log.")
    store.add_audit(user["uid"], "LOG_OPENED", "Opened a log loaded earlier", log_label=log["label"])
    return {"log": log}


# --------------------------------------------------------------------------------------------- history
class LimitsBody(BaseModel):
    max_events: int | None = None
    min_events: int = 3
    max_hops: int | None = None  # None: the depth this case needs


class ActionRequest(BaseModel):
    kind: str
    case_id: str
    limits: LimitsBody = LimitsBody()
    subset: list[str] = []
    order: list[str] = []
    a: str | None = None
    b: str | None = None
    edits: dict[str, dict[str, Any]] = {}
    swap: list[str] = []
    sequence: str = "both"
    budget: str | None = None  # kind "fix": the money (or number of corrections) that was available
    costs: dict[str, str] = {}


def _fixed_case(core, case_id: str, subset: list[str], lim: tuple):
    """(case, state): the case with these corrections applied in the order the verdict uses, as Best coalition values them."""
    core._benchmark_case(case_id, lim)
    lc, cv = core._checked_case_cached(str(core.BENCHMARK_DIR), case_id, *lim)
    sv = cv.subsets.get(",".join(sorted(set(subset))))
    if not subset or sv is None:
        raise HTTPException(status_code=422, detail=f"Choose corrections of this case ({', '.join(sorted(cv.players))}).")
    if sv.order_used is None:
        raise HTTPException(status_code=422, detail="The policy cannot order these corrections, so there is no single result.")
    return lc, lc.operator().replay(sv.subset, sv.order_used)


def _snapshot(body: ActionRequest) -> dict:
    """Run the action through the same functions the page used, so the record and the screen cannot disagree."""
    core = _core()
    lim = body.limits.model_dump()
    if body.kind == "run_case":
        return history.snapshot_run_case(core.run_replay(body.case_id, **lim))
    if body.kind == "swap":
        return history.snapshot_swap(core.get_scenario(body.case_id, ",".join(body.subset), ",".join(body.order) or None, **lim))
    if body.kind == "pair":
        return history.snapshot_pair(core.get_pair_run(body.case_id, body.a or "", body.b or "", **lim))
    if body.kind == "change":
        return history.snapshot_change(core.post_change(
            body.case_id, core.ChangeRequest(edits=body.edits, swap=body.swap, sequence=body.sequence), **lim))
    if body.kind == "fix":
        lc, res = _fixed_case(core, body.case_id, body.subset, (lim["max_events"], lim["min_events"], lim["max_hops"]))
        return history.snapshot_fix(core.BENCHMARK_SOURCE, lc, res)
    raise HTTPException(status_code=422, detail=f"Unknown action kind '{body.kind}'.")


@router.post("/history")
def record_action(body: ActionRequest, user: dict = Depends(current_user)):
    active = store.active_log(user["uid"])
    lim = body.limits
    lim.max_hops = _core()._limits(body.case_id, lim.max_events, lim.min_events, lim.max_hops)[2]  # record what was used
    params = body.model_dump()
    latest = store.latest_action(user["uid"])
    # opening the same swap page, or the same fix report, again is not a new action
    if body.kind in ("swap", "fix") and latest and latest["kind"] == body.kind and latest["params"] == params and latest["log_id"] == (active and active["id"]):
        return {"action": latest, "recorded": False}
    action = store.add_action(user["uid"], active and active["id"], active and active["label"], body.kind, body.case_id, params, _snapshot(body))
    verdict = action["snapshot"].get("verdict")
    store.add_audit(user["uid"], "RUN_SAVED", action["snapshot"].get("title", body.kind) + (f" ({verdict.replace('_', '-')})" if verdict else ""),
                    body.case_id, active and active["label"])
    return {"action": action, "recorded": True}


@router.get("/history")
def get_history(user: dict = Depends(current_user)):
    return {"actions": store.list_actions(user["uid"]), "kinds": history.ACTION_KINDS}


class CompareRequest(BaseModel):
    ids: list[int]


class DeleteRequest(BaseModel):
    ids: list[int] = Field(min_length=1)


@router.post("/history/delete")
def delete_actions(body: DeleteRequest, user: dict = Depends(current_user)):
    """Delete the chosen actions. Ids that are not the user's own are left alone, so nobody can delete another's history."""
    return _deleted(user, store.delete_actions(user["uid"], sorted(set(body.ids))))


@router.delete("/history")
def delete_all_actions(user: dict = Depends(current_user)):
    return _deleted(user, store.delete_actions(user["uid"]))


def _deleted(user: dict, count: int) -> dict:
    if count:
        store.add_audit(user["uid"], "HISTORY_DELETED", f"{count} saved run{'' if count == 1 else 's'} deleted from History")
    return {"deleted": count}


@router.get("/audit")
def get_audit(user: dict = Depends(current_user)):
    """The user's own audit log. There is no endpoint that edits or deletes it."""
    rows, total = store.list_audit(user["uid"], MAX_AUDIT_ROWS)
    return {"rows": rows, "total": total, "events": AUDIT_EVENTS}


@router.post("/history/compare")
def compare_actions(body: CompareRequest, user: dict = Depends(current_user)):
    ids = sorted(set(body.ids))
    if len(ids) < 2:
        raise HTTPException(status_code=422, detail="Choose at least two actions to compare.")
    actions = store.get_actions(user["uid"], ids)
    if len(actions) != len(ids):
        raise HTTPException(status_code=404, detail="One of those actions is not in your history.")
    return history.compare(actions)


# ------------------------------------------------------------------------------------------- situations
_SITUATION_KINDS = ("swap", "change", "fix")
_situation_cache: dict[str, dict] = {}


def _situation_from_action(core, case_id: str, a: dict) -> dict:
    """Rebuild the case as it stood after one recorded swap or change, and analyse it."""
    import json
    from replay_core.ledger import change_situation, fix_situation

    p = a["params"]
    lim = p.get("limits") or {}
    key = json.dumps([case_id, a["kind"], p], sort_keys=True)
    if key in _situation_cache:
        return _situation_cache[key]
    limits = (lim.get("max_events"), lim.get("min_events", 3), lim.get("max_hops", 3))
    lc = core._benchmark_case(case_id, limits)
    if a["kind"] == "fix":
        lc, res = _fixed_case(core, case_id, p.get("subset") or [], limits)
        parts = fix_situation(lc, res.state)
        what = [f"Fixed {', '.join(res.subset)} to the policy values"]
        if p.get("costs"):
            spent = sum(Decimal(str(p["costs"].get(n, 0))) for n in res.subset)
            what.append(f"Best use of {p.get('budget')}: these corrections cost {spent:f}")
    elif a["kind"] == "swap":
        parts = change_situation(lc, None, p.get("order") or p.get("subset"), "swap_first")
        what = [f"Ran {' → '.join(p.get('order') or p.get('subset') or [])} in that order"]
    else:
        seq = p.get("sequence", "both")
        parts = change_situation(lc, p.get("edits"), p.get("swap"), "edit_first" if seq == "edit_first" else "swap_first")
        what = [f"Set {n}.{f} to {v}" for n, d in sorted((p.get("edits") or {}).items()) for f, v in sorted(d.items())]
        if p.get("swap"):
            what.append(f"Ran {' → '.join(p['swap'])} in that order")
        if p.get("swap") and p.get("edits"):
            what.append("Swap first, then edit" if seq != "edit_first" else "Edit first, then swap")
    out = {"what_changed": what, **parts, "limits": lim}
    _situation_cache[key] = out
    return out


@router.get("/cases/{case_id}/situations")
def get_situations(case_id: str, max_events: int | None = None, min_events: int = 3, max_hops: int | None = None,
                   user: dict = Depends(current_user)):
    """Situation 1 is the case as recorded; every swap or change the user ran on this case (in this event log) is
    one more situation, oldest first, each analysed the same way as situation 1."""
    core = _core()
    max_events, min_events, max_hops = lim = core._limits(case_id, max_events, min_events, max_hops)
    lc = core._benchmark_case(case_id, lim)
    from replay_core.ledger import analyse

    active = store.active_log(user["uid"])
    situations = [{"n": 1, "kind": "original", "title": "Original case, as recorded", "action_id": None,
                   "created_at": None, "what_changed": ["Nothing changed: every value as recorded in the log."],
                   "changed_values": [], "analysis": analyse(lc),
                   "limits": {"max_events": max_events, "min_events": min_events, "max_hops": max_hops}}]
    actions = [a for a in store.list_actions(user["uid"])
               if a["case_id"] == case_id and a["kind"] in _SITUATION_KINDS
               and a["log_id"] == (active and active["id"])]
    for a in sorted(actions, key=lambda x: x["seq"]):
        try:
            sit = _situation_from_action(core, case_id, a)
        except Exception as exc:  # an old action that no longer runs: show it, with the reason
            sit = {"what_changed": [a["snapshot"].get("title", "")], "changed_values": [], "analysis": None,
                   "error": str(exc), "limits": a["params"].get("limits")}
        situations.append({"n": len(situations) + 1, "kind": a["kind"], "title": a["snapshot"].get("title"),
                           "action_id": a["id"], "seq": a["seq"], "created_at": a["created_at"], **sit})
    return {"case_id": case_id, "situations": situations}

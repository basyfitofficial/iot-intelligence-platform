"""Per-visitor context. A new request invalidates the entire answer before analysis."""

import asyncio

from .contracts import DATASET, POLICY, site
from .questions import suggestions
from .service import fleet


def context(s):
    return s.device, s.cutoff, s.scenario, DATASET, POLICY, s.location


def is_current(s, run):
    return s.get("signature") == context(s) and s.active.request == run.request


def activate(s):
    signature = context(s)
    if s.get("signature") == signature:
        return s.active
    s.answer = None
    s.previous_route = None
    s.questions = []
    s.why = False
    s.pop("query", None)
    s.pop("ask_key", None)
    s.pop("text", None)
    # Invalidate before waiting for embedded or optional model work.
    s.signature = None
    runs = asyncio.run(fleet(s.cutoff, s.device, s.scenario))
    if context(s) != signature:
        return None
    run = next(r for r in runs if r.request.device == s.device)
    # A changed clock or fault can move the active pump into another state.
    # Do not show an unrelated queue member as the active investigation.
    if (
        s.state_filter != "All states"
        and run.decision.status != s.state_filter
        and any(
            candidate.decision.status == s.state_filter
            and (s.location == "All sites" or site(candidate.request.device) == s.location)
            for candidate in runs
        )
    ):
        s.state_filter = "All states"
        s.assessment_filter = s.state_filter
    s.runs = runs
    s.active = run
    s.signature = signature
    s.text = suggestions(run)[0]
    s.reference = s.gold.fleet(runs)
    s.history.append(
        {
            "Pump": s.device,
            "Cutoff UTC": s.cutoff.strftime("%d %b %H:%M"),
            "Test": s.scenario,
            "State": run.decision.status,
            "Priority": run.decision.priority,
            "Coverage %": run.decision.coverage,
            "Snapshot": s.reference[:12],
            "Run": run.request.run_id,
        }
    )
    s.history = s.history[-40:]
    if s.gold.db.execute("SELECT COUNT(*) FROM fleet").fetchone()[0] > 40:
        from .storage import Gold

        s.gold = Gold()
        s.gold.fleet(runs)
    return run


def choose(s, device):
    if s.device != device:
        s.device = device
        s.scenario = "normal"
        s.why = False
        s.state_filter = "All states"
        if s.location != "All sites" and s.location != site(device):
            s.location = "All sites"


def export(run):
    return run.model_dump_json(indent=2)

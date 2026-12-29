import json

from fastapi import FastAPI
from fastapi import Query as Param
from fastapi import Request as HTTPRequest
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime

from .contracts import DATA, DEVICES, FEATURED, Device, Record, Request, site
from .retrieval import Query
from .service import Run, answer, assess
from .tools import Readings, Window, get_device_window

app = FastAPI(title="IoT Intelligence Platform", version="1.0")


class Problem(Record):
    detail: str
    fields: list[str]


@app.exception_handler(RequestValidationError)
async def invalid(request: HTTPRequest, exc: RequestValidationError):
    error = Problem(
        detail="Invalid demo input",
        fields=[".".join(map(str, e["loc"][:2]))[:80] for e in exc.errors()[:8]],
    )
    return JSONResponse(status_code=422, content=error.model_dump())


@app.get("/health")
def health():
    return {"status": "ok", "data": "synthetic"}


@app.get("/v1/devices")
def devices():
    return [{"device": d, "site": site(d)} for d in DEVICES]


@app.get("/v1/devices/{device_id}/telemetry", responses={422: {"model": Problem}})
def telemetry(
    device_id: Device, hours: int = Param(8, ge=1, le=24), cutoff: AwareDatetime = FEATURED
) -> Readings:
    try:
        args = Window(device=device_id, hours=hours, cutoff=cutoff)
    except ValueError as exc:
        raise RequestValidationError([{"loc": ["query", "cutoff"]}]) from exc
    return get_device_window(args)


@app.post("/v1/assessments", responses={422: {"model": Problem}})
def assessment(request: Request) -> Run:
    return assess(request)


@app.post("/v1/knowledge/query", responses={422: {"model": Problem}})
def knowledge(request: Query):
    run = assess(Request(device=request.device, cutoff=request.cutoff), explain=False)
    hits, exp = answer(run, request.question, request.lexical, limit=request.limit)
    return {"passages": hits, "explanation": exp, "decision": run.decision.status}


@app.get("/v1/evaluation")
def evaluation():
    return json.loads((DATA / "evaluation.json").read_text())

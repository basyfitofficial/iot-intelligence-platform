"""Typed allowlist shared by embedded and stdio transports."""

from pydantic import Field

from .agents.peer import match
from .contracts import Receipt, Record, Scope, Service
from .retrieval import Passage, Query, search
from .storage import snapshot
from .telemetry import services


class Window(Scope):
    hours: int = Field(8, ge=1, le=24)


class Readings(Record):
    rows: tuple[Receipt, ...]


class Events(Record):
    events: tuple[Service, ...]


class Matches(Record):
    hits: tuple[Passage, ...]


def get_device_window(request: Window) -> Readings:
    return Readings(
        rows=tuple(r for r in snapshot(request.cutoff, request.hours) if r.device == request.device)
    )


def get_peer_summary(request: Scope) -> Readings:
    rows = snapshot(request.cutoff)
    target = next((r for r in reversed(rows) if r.device == request.device), None)
    return Readings(rows=match(rows, target) if target else ())


def get_maintenance_events(request: Scope) -> Events:
    return Events(events=services(request.device, request.cutoff))


def search_manuals(request: Query) -> Matches:
    return Matches(hits=search(request))


TOOLS = {
    t.__name__: t
    for t in (get_device_window, get_peer_summary, get_maintenance_events, search_manuals)
}

"""Shared public contracts. All replay time is UTC."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, field_validator

DATA = Path(__file__).resolve().parents[1] / "data" / "demo"
START = datetime(2026, 1, 1, tzinfo=UTC)
MIN = timedelta(minutes=1)
END = START + timedelta(days=15)
FEATURED = END - timedelta(hours=12)
DEVICES = tuple(f"P-{i:03}" for i in range(1, 25))
SITES = ("Cedar Basin", "Slate Point", "Alder Quay")
DATASET = "basin-1"
POLICY = "review-1"
Device = Annotated[str, Field(pattern=r"^P-0(0[1-9]|1[0-9]|2[0-4])$")]
Unit = Annotated[float, Field(ge=0, le=1)]
Scenario = Literal["normal", "stale", "invalid", "no_peers", "outage", "offline"]
Family = Literal["Temperature", "Vibration", "Peers"]


def site(device):
    return SITES[(int(device[-2:]) - 1) // 8]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Scope(Record):
    device: Device = "P-017"
    cutoff: AwareDatetime = FEATURED

    @field_validator("cutoff")
    @classmethod
    def valid(cls, t):
        if not START + timedelta(hours=8) <= t <= END or t.second or t.microsecond:
            raise ValueError("Select a whole minute within the replay after the warmup.")
        return t.astimezone(UTC)


class Request(Scope):
    scenario: Scenario = "normal"
    horizon_hours: Literal[3] = 3
    dataset: Literal["basin-1"] = DATASET
    policy: Literal["review-1"] = POLICY
    run_id: str = Field(default_factory=lambda: uuid4().hex, pattern="^[0-9a-f]{32}$")


class Reading(Record):
    device: Device
    observed: AwareDatetime
    temp: float | None = Field(ge=0, le=140)
    vibration: float | None = Field(ge=0, le=25)
    load: float = Field(ge=0, le=100)
    kw: float = Field(ge=0, le=300)
    units: Literal["°C|mm/s|%|kW"]
    status: Literal["running", "service"]
    quality: Literal["valid", "gap", "revised"]


class Receipt(Reading):
    received: AwareDatetime
    event_id: str
    digest: str
    source: str


class Service(Record):
    id: str
    device: Device
    at: AwareDatetime
    text: str


class Finding(Record):
    family: Family
    severity: Unit | None
    quality: Unit
    roots: tuple[str, ...]
    ids: tuple[str, ...]
    delta: float | None = None
    baseline: float | None = None
    note: str
    observations: tuple[tuple[AwareDatetime, AwareDatetime], ...] = ()

    @computed_field
    @property
    def status(self) -> str:
        return "excluded" if not self.quality else "partial" if self.quality < 1 else "eligible"


class Factor(Record):
    finding: Finding
    weight: Unit
    usable: Unit
    points: float


class Decision(Record):
    priority: float | None
    coverage: float
    denominator: float
    sources: int
    factors: tuple[Factor, ...]
    status: Literal["Review", "Monitor", "Assessment withheld"]
    reasons: tuple[str, ...]
    conflicts: tuple[str, ...]


class Event(Record):
    step: str
    kind: str
    tool: str = ""
    transport: str = "Python"
    inputs: dict
    ids: tuple[str, ...] = ()
    summary: str
    elapsed_ms: float
    validated: bool
    attempts: int = 1
    conflict: bool = False

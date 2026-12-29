from pydantic import Field

from .contracts import Record, Unit


class Assumptions(Record):
    hours: float = Field(8, ge=0, le=744)
    hourly: float = Field(2000, ge=0, le=100000)
    avoidable: Unit = 0.25
    intervention: float = Field(1000, ge=0, le=1000000)
    platform: float = Field(500, ge=0, le=1000000)

    def estimate(self):
        gross = self.hours * self.hourly
        avoid = gross * self.avoidable
        return {
            "Gross exposure": gross,
            "Avoidable loss": avoid,
            "Net modeled benefit": avoid - self.intervention - self.platform,
        }

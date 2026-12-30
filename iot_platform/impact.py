"""Independent monthly and per-check sensitivities, all amounts in USD."""

from pydantic import Field

from .contracts import Record, Unit

DISCLAIMER = "Illustrative assumptions • no realized savings"


def money(value):
    return f"{'−' if value < 0 else ''}${abs(value):,.2f}"


class Monthly(Record):
    exposure: float
    avoided: float
    total_cost: float
    remaining: float
    with_intervention: float
    net: float
    roi: float | None
    break_even: float | None

    @property
    def roi_label(self):
        return "undefined" if self.roi is None else f"{self.roi:,.2f}%"

    @property
    def break_even_label(self):
        if self.break_even is None:
            return "undefined"
        return f"{self.break_even:,.3f}%" + (" · unreachable" if self.break_even > 100 else "")


class Assumptions(Record):
    hours: float = Field(8, ge=0, le=744)
    hourly: float = Field(2000, ge=0, le=100000)
    avoidable: Unit = 0.25
    intervention: float = Field(1000, ge=0, le=1000000)
    platform: float = Field(500, ge=0, le=1000000)

    def monthly(self):
        exposure = self.hours * self.hourly
        avoided = exposure * self.avoidable
        cost = self.intervention + self.platform
        remaining = exposure - avoided
        net = avoided - cost
        return Monthly(
            exposure=exposure,
            avoided=avoided,
            total_cost=cost,
            remaining=remaining,
            with_intervention=remaining + cost,
            net=net,
            roi=100 * net / cost if cost else None,
            break_even=100 * cost / exposure if exposure else None,
        )

    def estimate(self):
        m = self.monthly()
        return {
            "Gross exposure": m.exposure,
            "Avoidable loss": m.avoided,
            "Net modeled benefit": m.net,
        }


class AlertCosts(Record):
    false_alarm: float = Field(100, ge=0, le=1000000)
    miss: float = Field(500, ge=0, le=1000000)

    def cost(self, matrix):
        return matrix["fp"] * self.false_alarm + matrix["fn"] * self.miss

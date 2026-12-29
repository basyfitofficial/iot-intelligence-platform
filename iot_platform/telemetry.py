"""Seeded fictional signals. This module emits no outcome labels."""

from math import pi, sin
from random import Random

from .contracts import DEVICES, MIN, START, Service


def deliveries():
    rng = Random(631)
    for i in range(15 * 96 + 1):
        t = START + 15 * i * MIN
        for n, d in enumerate(DEVICES, 1):
            if (n == 23 and 1388 <= i <= 1393) or (i + n * 83) % 1229 == 0:
                continue
            load = 64 + 7 * sin(i * pi / 48 + n / 5) + rng.uniform(-1, 1)
            if n == 6 and i % 192 > 160:
                load += 22
            heat = shake = 0
            for k in range(2, 15):
                if n in [(7 * k) % 24 + 1, (7 * k + 9) % 24 + 1]:
                    phase = (i - k * 96 - 8) / 24
                    if 0 < phase < 1.5:
                        heat = 9 * min(phase, 1)
                        shake = 2.5 * min(phase, 1)
            if n in (17, 4, 12) and i >= 1368:
                f = min((i - 1368) / 24, 1)
                heat, shake = {17: (11 * f, 3.2 * f), 4: (6 * f, 2.3 * f), 12: (2 * f, 3.6 * f)}[n]
            temp = round(
                45 + 0.23 * load + 0.45 * sin(i * 0.21 + n) + heat + rng.uniform(-0.22, 0.22), 2
            )
            vib = round(1.44 + 0.006 * load + shake + rng.uniform(-0.09, 0.09), 2)
            body = dict(
                device=d,
                observed=t.isoformat(),
                temp=temp,
                vibration=vib,
                load=round(load, 2),
                kw=round(0.64 * load, 2),
                units="°C|mm/s|%|kW",
                status="service"
                if (n == 17 and 1240 <= i <= 1242) or (n == 2 and 715 <= i < 720)
                else "running",
                quality="valid",
            )
            if (i + 113 * n) % 917 == 0:
                body.update(vibration=None, quality="gap")
            if n == 8 and i == 100:
                yield t, dict(body, units="F")
            if n == 9 and i == 200:
                yield t, dict(body, load=110)
            yield t + (26 if (i + 7 * n) % 811 == 0 else 0) * MIN, body
            if (i + n) % 491 == 0:
                yield t + 2 * MIN, body
            if n == 3 and i % 233 == 0:
                yield t + 31 * MIN, dict(body, temp=temp + 1, quality="revised")
            if n == 1 and i == 40:
                # An off-grid late observation, then a correction to that observation.
                late = dict(body, observed=(t - 2 * MIN).isoformat(), temp=61.5)
                yield t + 3 * MIN, late
                yield t + 17 * MIN, dict(late, temp=62.0, quality="revised")


def services(device, cutoff):
    rows = [
        Service(
            id=f"LOG-{device}",
            device=device,
            at=START + MIN * 60 * 24,
            text="Simulated commissioning record. Instrument channels paired.",
        )
    ]
    if device == "P-017":
        rows.append(
            Service(
                id="LOG-417",
                device=device,
                at=START + 1242 * 15 * MIN,
                text="Simulated bearing inspection found no visible wear. This earlier check weakens the wear hypothesis but cannot establish current condition.",
            )
        )
    if device == "P-002":
        rows.append(
            Service(
                id="LOG-202",
                device=device,
                at=START + 720 * 15 * MIN,
                text="Simulated service interval ended.",
            )
        )
    return tuple(r for r in rows if r.at <= cutoff)

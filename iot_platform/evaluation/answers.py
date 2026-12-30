"""Authored regression fixtures. Offline only. Expected outcomes never drive routing."""

import argparse
import json

from ..contracts import DATA, DATASET, FEATURED, Request
from ..knowledge import respond
from ..questions import Ask
from ..service import assess

OUTPUT = DATA / "answers-v2.json"
# Device, scenario, utterance, route, expected answer fragments, required citation or link.
TEMP = ("71.88 °C", "12:00 UTC", "Received 15 Jan 12:00 UTC")
RECEIPT = "EV-6b170e0eaedb6b7d"
CASES = [
    ("P-017", "normal", "What is the current bearing temperature?", "point", TEMP, RECEIPT),
    (
        "P-017",
        "normal",
        "What is the latest bearing temperature for P-017 at 12:00 UTC?",
        "point",
        TEMP,
        RECEIPT,
    ),
    ("P-017", "normal", "How hot is it right now?", "point", TEMP, RECEIPT),
    (
        "P-017",
        "normal",
        "What was the last vibration reading?",
        "point",
        ("5.08 mm/s", "12:00 UTC"),
        RECEIPT,
    ),
    (
        "P-017",
        "normal",
        "How much did temperature change?",
        "trend",
        ("+12.40 °C", "70.84 °C", "58.43 °C", "04:00", "11:00"),
        RECEIPT,
    ),
    (
        "P-017",
        "normal",
        "Why does it need review?",
        "decision",
        ("93.6/100", "Temperature", "Vibration", "11 peers", "no visible wear"),
        "LOG-417",
    ),
    (
        "P-004",
        "normal",
        "What is the bearing temperature?",
        "point",
        ("64.82 °C", "median 64.50 °C"),
        "EV-fdc11587b1fbf9bb",
    ),
    (
        "P-004",
        "normal",
        "Why is this pump being monitored?",
        "decision",
        ("44.5/100", "below", "50"),
        "POLICY.r1#alerts",
    ),
    (
        "P-023",
        "normal",
        "Why was it withheld?",
        "decision",
        ("75 min", "30 min", "10:45 UTC"),
        "EV-ed198598326be497",
    ),
    (
        "P-017",
        "normal",
        "Which pump needs review first?",
        "fleet",
        ("Review P-017 first", "12:00 UTC"),
        "P-017",
    ),
    (
        "P-017",
        "stale",
        "Is the temperature current?",
        "point",
        ("11:00 UTC", "60 min", "withheld"),
        None,
    ),
    (
        "P-017",
        "normal",
        "How do we compare to other pumps?",
        "peers",
        ("+11.30 °C", "11 peers"),
        RECEIPT,
    ),
    (
        "P-002",
        "normal",
        "Show the service history!",
        "maintenance",
        ("P-002",),
        "SERVICE2.r1#inspection",
    ),
    (
        "P-004",
        "normal",
        "What does the manual say about shaking?",
        "manual",
        ("vibration",),
        "BULLETIN.r1#vibration",
    ),
    (
        "P-017",
        "normal",
        "Show me the load matching guide",
        "manual",
        ("similar loads",),
        "FLEET.r1#load",
    ),
]
NEGATIVE = [
    ("P-004", "normal", "What is P-017’s temperature?", "scope", ("Switch to P-017",), "P-017"),
    (
        "P-017",
        "normal",
        "When will this pump fail?",
        "unsupported",
        ("failure time", "ranks"),
        None,
    ),
    (
        "P-017",
        "normal",
        "What was the reading at 15:00 UTC today?",
        "future",
        ("after the active cutoff",),
        None,
    ),
    ("P-006", "normal", "Temperature at 11:37 UTC?", "point", ("no eligible", "11:37"), None),
    ("P-006", "normal", "What was the last reading?", "clarify", ("Which reading",), None),
    ("P-006", "normal", "Read p-123's load", "scope", ("unavailable",), None),
    ("P-017", "outage", "Latest temperature", "point", ("unavailable",), None),
    (
        "P-017",
        "normal",
        "What is the root cause?",
        "unsupported",
        ("No supporting evidence",),
        None,
    ),
    ("P-023", "normal", "What is this year's weather?", "unknown", ("recognize",), None),
]


def evaluate():
    runs = {}
    result = dict(
        version="answers-v2",
        dataset=DATASET,
        cutoff=FEATURED.isoformat(),
        answerable=len(CASES),
        unsupported=len(NEGATIVE),
        correct=0,
        abstained=0,
        failures=[],
    )
    for cases, key in [(CASES, "correct"), (NEGATIVE, "abstained")]:
        for device, scenario, question, intent, fragments, cite in cases:
            if (device, scenario) not in runs:
                runs[device, scenario] = assess(
                    Request(device=device, scenario=scenario), explain=False
                )
            a = respond(
                runs[device, scenario], Ask(device=device, scenario=scenario, question=question)
            )
            ok = a.route.intent == intent and all(x in a.explanation.text for x in fragments)
            if cite:
                ok &= cite in a.citations or (
                    a.link_device == cite and f"device={cite}&" in a.investigation_link
                )
            if cases is NEGATIVE:
                ok &= not a.citations and a.explanation.validation == "Abstained"
            else:
                ok &= a.explanation.validation != "Abstained"
                if intent == "point":
                    ok &= bool(
                        a.readings
                        and a.readings[0].device == device
                        and a.readings[0].event_id in a.explanation.text
                    )
            if ok:
                result[key] += 1
            else:
                result["failures"].append(question)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = evaluate()
    rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    print(rendered)
    if report["failures"] or (args.check and OUTPUT.read_text() != rendered):
        raise SystemExit(1)
    if not args.check:
        OUTPUT.write_text(rendered)

"""Opt-in genuine recordings. Run from the project root with python -m scripts.record."""

import json

from iot_platform.contracts import DATA, Request
from iot_platform.inference import ollama, select
from iot_platform.retrieval import QUESTIONS, Query, search
from iot_platform.service import assess, question_body

run = assess(Request(), explain=False)
recordings = {}
for q in QUESTIONS[:2]:
    body = question_body(run, q, search(Query(question=q)))
    raw = ollama(body)
    result = select(body, provider=lambda _, raw=raw: raw)
    print(q, result)
    if result.selection is None or result.mode == "Deterministic fallback":
        raise ValueError("Invalid response")
    recordings[result.payload_hash] = raw
(DATA / "recordings.json").write_text(json.dumps(recordings, indent=2) + "\n")

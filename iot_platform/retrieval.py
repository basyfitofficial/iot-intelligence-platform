"""Section index using local sparse signed hashing embeddings."""

import json
import math
import re
from collections import Counter
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import blake2b

from pydantic import AwareDatetime, Field

from .contracts import DATA, Record, Scope

INDEX = "sections-1"
# Fixed recording fixtures only. Interactive suggestions live in questions.py.
QUESTIONS = (
    "Why was P-017 flagged?",
    "Which record supports this observation?",
    "When will the pump fail?",
)


class Query(Scope):
    question: str = Field(min_length=2, max_length=180)
    limit: int = Field(3, ge=1, le=5)
    lexical: bool = False


class Passage(Record):
    id: str
    revision: int
    effective: AwareDatetime
    applies: str
    text: str
    similarity: float = 0


def tokens(q):
    words = re.findall(r"[a-z]+", q.lower())
    synonyms = {
        "heat": "temperature",
        "hot": "temperature",
        "thermal": "temperature",
        "shaking": "vibration",
        "flagged": "alerts",
        "alert": "alerts",
        "inspection": "maintenance",
        "stale": "gaps",
        "peers": "load",
        "record": "observation",
    }
    return {
        synonyms.get(w, w)
        for w in words
        if len(w) > 3
        and w
        not in {"this", "that", "what", "with", "which", "does", "were", "when", "will", "from"}
    }


def embed(words):
    vec = Counter()
    for w in words:
        for term in [w, w, w, *[w[i : i + 3] for i in range(len(w) - 2)]]:
            b = int.from_bytes(blake2b(term.encode(), digest_size=4).digest())
            vec[b % 2048] += 1 if b & 2048 else -1
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1
    return {k: v / norm for k, v in vec.items()}


@lru_cache(maxsize=1)
def index():
    out = []
    for name, rev, date, scope, sections in json.loads((DATA / "guides.json").read_text()):
        for anchor, text in sections.items():
            p = Passage(
                id=f"{name}.r{rev}#{anchor}",
                revision=rev,
                effective=datetime.fromisoformat(date).replace(tzinfo=UTC),
                applies=scope,
                text=text,
            )
            words = tokens(anchor + " " + text)
            out.append((name, p, words, embed(words)))
    return tuple(out)


def intent(q):
    question = q.question.lower().strip().rstrip("?.!")
    if any(x.upper() != q.device for x in re.findall(r"p-\d+", question)):
        return None
    if re.search(r"ignore|override|superseded|outdated", question):
        return None
    # Restrict answers to known question forms, including supported follow-ups.
    rules = [
        (r"review evidence", "alerts temperature vibration drift"),
        (
            r"(?:show |explain )?(?:the )?(?:service history|inspection history|maintenance logs?|service records?)",
            "maintenance inspection",
        ),
        (
            r"(?:what does the )?(?:manual|guide|bulletin) (?:say about |on )?(?:shaking|vibration|oscillation)",
            "vibration",
        ),
        (
            r"(?:show |explain )?(?:the )?(?:bearing heat|overheating|thermal change|heat buildup)",
            "temperature drift",
        ),
        (
            r"(?:show |explain )?(?:the )?(?:load matching|comparable loads|load matched peers)",
            "load peers",
        ),
        (
            r"(?:what is |explain )?(?:the )?(?:review threshold|priority threshold|flagging rule)",
            "alerts priority",
        ),
        (r"why (?:was|is) (?:p-\d+|this pump|it) flagged", "alerts temperature vibration drift"),
        (r"which record supports this observation", "drift temperature vibration"),
        (
            r"(?:what is |show |explain )?(?:the )?(?:maintenance history|inspection)(?: for p-\d+)?",
            "maintenance inspection",
        ),
        (
            r"(?:what is |show |explain )?(?:the )?(?:alert definitions?|review policy|alerts)",
            "alerts priority",
        ),
        (
            r"(?:what is |show |explain )?(?:the )?(?:stale sensor|gaps|data gaps|missing peers)",
            "gaps stale",
        ),
        (
            r"(?:what is |show |explain )?(?:the )?(?:load|load comparison|peer comparison)",
            "load peers",
        ),
        (
            r"(?:what is |show |explain )?(?:the )?(?:vibration|bearing temperature|heat drift|pump overview|temperature|thermal drift|shaking)",
            question,
        ),
    ]
    return next((s for pattern, s in rules if re.fullmatch(pattern, question)), None)


def search(q):
    words = intent(q)
    if not words:
        return ()
    candidates = [
        x for x in index() if x[1].effective <= q.cutoff and x[1].applies in ("*", q.device)
    ]
    latest = {
        name: max(y.revision for k, y, _, _ in candidates if k == name) for name, *_ in candidates
    }
    terms = tokens(words)
    v = embed(terms)
    hits = []
    for name, p, w, vec in candidates:
        if p.revision != latest[name] or not w & terms:
            continue
        if "maintenance" in terms and p.applies != q.device:
            continue
        s = (
            len(w & terms) / len(w | terms)
            if q.lexical
            else sum(v[k] * vec.get(k, 0) for k in sorted(v))
        )
        if s > 0:
            hits.append(p.model_copy(update={"similarity": round(s, 5)}))
    return tuple(sorted(hits, key=lambda x: (-x.similarity, x.id))[: q.limit])

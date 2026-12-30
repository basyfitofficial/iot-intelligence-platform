# Design notes

## Data flow

The virtual clock spans 15 days from 1 January 2026 UTC. Assessments start after an eight-hour warmup. Seed 631 generates 24 fictional R-series pumps at 15-minute intervals across Cedar Basin, Slate Point and Alder Quay. The generator includes thermal ramps, changing load, abnormal motion, service periods, duplicates, gaps, invalid units, out-of-order receipts and corrections.

| Field or table | Interpretation |
|---|---|
| device, status | P-001 through P-024, running or service |
| temp, vibration, kw, load | °C (0–140), mm/s (0–25), kW (0–300), percent (0–100). Synthetic schema bounds only |
| quality | valid, gap or revised. Trend medians omit unavailable readings |
| bronze | Canonically serialized original payload and SHA-256, source, observed UTC, first 16 digest characters in the event ID, receipt number and arrival minute since replay start |
| silver, rejects | Schema-valid revisions and rejection reasons. Identical payloads share an event ID. For each device and observed minute take the latest accepted receipt at or before cutoff, with receipt number as tiebreaker |
| runs, fleet | Per-session Gold snapshots include versioned decisions, factors, source links and aggregate counts keyed by content digest. Each run includes its own ID and elapsed times, so scores reproduce while run hashes can differ |
| Service, Passage | Synthetic event timestamp or document effective date, equipment scope and stable identifier |
| Forecast | Temperature at issuance, target instant and binary prediction. Actual outcomes and episode labels live in evaluation only |

The archive is read-only after rebuild. A 09:58 P-001 observation arrives at 10:03 on 1 January. Its revision arrives at 10:17. Neither can change a frozen 10:00 decision. The session stores at most 40 recent history entries and periodically rotates its in-memory database. There is no persistent visitor history or feedback training.

## Review policy v1

For each channel compare the median over (cutoff − 1 h, cutoff] with the running median over [cutoff − 8 h, cutoff − 6 h]. The reference window is a proxy for ordinary operation and could itself be degraded. Require 3 recent samples and 6 earlier ones. Quality is min(1, recent count / 4, baseline count / 9). The peer tool excludes the target and matches running pumps in the same simulated class at the same observation time within five percentage points of load. At least two matches are required. Peer quality is min(1, count / 4).

A finding contains the source channel roots and ordered receipt IDs with corresponding observed and received times. Each family has one weight budget. Identical findings collapse, conflicting duplicates are rejected and repeated deliveries cannot add a vote. Temperature and peer difference use the same target channel. Together they receive at most 0.65 of configured weight before normalization. Vibration has a separate instrument channel. These proxies may remain correlated. Missing groups contribute zero usable weight. The service flags strong disagreement and surfaces the earlier inspection without making it an extra sensor.

Compute the weighted mean and coverage as shown in the README. Compare coverage to the minimum before rounding. Display one decimal, half up, and apply the review threshold to the displayed priority. The stale scenario removes recent temperature availability from the assessment view only. The immutable raw receipts stay intact. The other scenarios independently suppress peers, simulate a timed-out primary tool, disable the model or insert an unknown passage ID. A failed critical gate stops scoring and forecasting.

## Retrieval and model boundary

The original fictional guide collection is split at section anchors. Index **sections-1** encodes normalized tokens and character trigrams using signed BLAKE2 hashing into 2,048 dimensions. Token features count three times. The query follows the same projection. Exact cosine search over the small sparse index needs no downloads. The alternate lexical path uses token Jaccard similarity. Only supported question forms enter retrieval. The device, effective time and latest applicable revision are enforced first. Similarity describes text alignment only.

The loopback adapter sends a bounded question and candidate facts to Ollama. The model selects supporting, opposing and passage IDs. A strict schema forbids additional prose or numeric assertions. The renderer builds the answer from the original facts. Unsupported requests abstain. A missing model or a malformed or out-of-scope response triggers fallback. Two recorded selections use the SHA-256 of the canonical request including model, prompt version, indexed context, question, policy, dataset, device, cutoff and facts. The public profile never calls a remote model. A valid ID can still be irrelevant, documents can be incomplete and a matched peer can be a poor comparator.

The mandatory window precedes concurrent optional lookups, with one retry on transient transport errors. Embedded reads have an eight-second timeout per attempt, MCP reads twelve seconds. The SDK client checks remote records against the same deterministic replay, rejects altered rows and folds duplicate deliveries. The dashboard shows an actual test capture separately. Recreate it with `RECORD_MCP=1 python -m pytest tests/test_mcp.py`.

## Evaluation and business assumptions

The first ten days precede a final five-day holdout sampled every three hours including its endpoint. The fixed rules have no fitted parameters. Evaluation labels mark injected episodes from hour two until the episode ends. Each observation is a pump-time sample, so multiple positives can belong to one episode. Predictions extrapolate a rise of at least 3 °C over the previous three hours to the next three hours. Persistence holds the current temperature fixed. An exact running reading at the target available by that instant settles the outcome. Missing and future targets remain pending. The evaluation ledger is separate from decision inputs. Zero denominators return “insufficient data”.

A one-month scenario with 8 hours at $2,000/hour yields $16,000 exposure. At 25% avoidable, subtract $1,000 intervention and $500 platform costs from $4,000 to get $2,500 modeled net benefit. Zero avoidable hours yields −$1,500. Actual impact would require comparable downtime periods, closed maintenance tickets, intervention records and finance-confirmed costs with no double counting.

## Proposed deployment

A future MQTT gateway could send authenticated events through Azure IoT Hub to a Fabric lakehouse. Managed identity, scoped read-only MCP endpoints, observability, retention controls and an operator approval process would be required. No cloud ingestion, plant connectivity or equipment actuation is configured.

## Interactive evidence in the review build

The Streamlit session owns one assessment for a device, UTC cutoff, fault scenario, dataset and policy, plus a site filter. A new selection invalidates prior answers, citations, question history and follow-up context. The run ID prevents a late result from a previous assessment from replacing the active answer. Session history is separate from the active export. The site filter limits fleet ranking. All 24 synthetic pumps are publicly visible. A site filter is not an access control.

The [typed router](../iot_platform/questions.py) parses one bounded question into a metric, aggregation, timestamp and intent. Streamlit and FastAPI call the [same service](../iot_platform/knowledge.py). Latest samples come from the selected run. An explicit UTC sample uses only revisions eligible by the active cutoff. An “as of” timestamp also bounds receipt time at that instant. No missing exact sample is interpolated. A historical reading cannot reinstate a withheld score. For a historical trend or decision, move the replay clock to that cutoff.

Numeric observations never come from document similarity or model output. An operator can expand the raw receipt history, eligible revision and active scoring factors separately. A scoped guide can supplement a measurement. The original fixed passage questions remain a separate evaluation of retrieval and evidence selection. [Authored answer checks](../iot_platform/evaluation/answers.py) cover new wording, receipt IDs, scoped changes and abstention. The rules have a finite vocabulary, support one channel at a time and can request clarification. Free-form diagnosis and exact failure times are unsupported.

The original reference report retains its historical terms. The [versioned comparison](experiment-v2.md) computes full matrices, denominators, excluded cases and threshold curves offline. The dashboard reads small JSON reports. The monthly calculator divides modeled net benefit by intervention plus platform cost for ROI. Break-even divides that cost by gross exposure. Zero denominators are undefined. Per-check error costs compare paired samples within one period and stay outside monthly totals.

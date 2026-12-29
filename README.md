# IoT Intelligence Platform

**[Open live demo](https://basem-iot-intelligence.streamlit.app/)** · [Investigate P-017 directly](https://basem-iot-intelligence.streamlit.app/?device=P-017) · No account or API key needed

**Created by Basem Moustafa** · Independent engineering portfolio · [Source](https://github.com/basyfitofficial/iot-intelligence-platform) · [Tested source](https://github.com/basyfitofficial/iot-intelligence-platform/tree/b460ed7c04bb100261b74c7b25128ac3ff610399) · [Test suite](tests) · [Evaluation](data/demo/evaluation.json)

**Which pump should an operations manager review first?** At 12:00 UTC on 15 January 2026, P-017 ranks first at **93.6/100**. Its median bearing temperature rose 12.40 °C and vibration rose 3.01 mm/s. Eleven comparable pumps provide context. An earlier inspection found no visible wear. The simulator supports a closer look, without diagnosing a fault.

![Actual Streamlit fleet overview showing P-017 and the prioritized queue](docs/fleet.png)

[Phone preview](docs/mobile.png) · All telemetry, incidents, sites and guides are fictional. The software has no equipment controls.

## A 60-second tour

1. Select **Investigate P-017**. Compare both traces with the dotted medians. Select a point to inspect its original observation and receipt.
2. Open **Why this result?** Inspect family contributions, the guide, the inspection and the timed workflow. Export the assessment JSON.
3. Try **Test stale sensor**. A 60-minute-old primary reading exceeds the 30-minute limit. The score disappears. **Test invalid AI evidence** instead preserves the calculation and rejects the unknown citation. Select **Reset**.
4. Open **Architecture & Evidence** for source links, a real in-process FastAPI request, the recorded MCP exchange and a proposed cloud design. **Reliability lab** shows the evaluation, including missed episodes.

## Run from a clean checkout

Use Python 3.13. The runtime and development locks contain exact versions. The development lock includes the runtime. Commands below assume a POSIX shell in the repository root.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run streamlit_app.py --server.port 8543
```

Open [the local fleet](http://localhost:8543/) or [the featured scenario](http://localhost:8543/?device=P-017). No keys, files, separate server or model are needed. The initial archive rebuild takes a few seconds. The sidebar provides a tour, UTC clock, pause, step and reset. Use the expand control on a phone.

## Runtime and evidence

```mermaid
flowchart TD
  UI[Streamlit session] --> S[Assessment service]
  HTTP[Local FastAPI] --> S
  S --> T[In-process read-only tools]
  S --> C[Optional MCP client]
  C -->|stdio| M[MCP server]
  M --> T
  T --> A[SQLite replay archive]
  T --> B[Local section index]
  S --> G[Quality gate and specialists]
  G --> P[Deterministic score and validation]
  P --> E[Optional ID selector and verified renderer]
  E --> D[Session Gold and JSON export]
```

The hosted profile embeds the service. An HTTP request is made only within the explicitly labeled ASGI demonstration. The local client connects to the SDK server over stdio. Concurrent peer, maintenance and guide lookups run after the primary gate. Results are assembled in fixed order. The selector has no tools or write privileges. See [data, model and architecture notes](docs/design.md) and [third-party requirements](docs/dependencies.md).

| Capability | Implementation | Automated evidence | Example |
|---|---|---|---|
| Seeded replay and receipt history | [Generator](iot_platform/telemetry.py), [storage](iot_platform/storage.py) | [Point-in-time tests](tests/test_storage.py) | 09:58 reading received at 10:03 |
| Quality, trend, peers and maintenance | [Specialists](iot_platform/agents), [orchestration](iot_platform/service.py) | [Integration](tests/test_pipeline.py) | P-017 and LOG-417 |
| Priority and evidence coverage | [Policy](iot_platform/policy.py) | [Arithmetic](tests/test_policy.py) | 63/100 example |
| Scoped retrieval and Ollama | [Index](iot_platform/retrieval.py), [selector](iot_platform/inference.py) | [Scope and rejection](tests/test_knowledge.py) | [Recorded choices](data/demo/recordings.json) |
| FastAPI and MCP | [API](iot_platform/api.py), [tools](iot_platform/tools.py), [client](iot_platform/mcp_client.py) | [ASGI](tests/test_api.py), [stdio](tests/test_mcp.py) | [Captured exchange](data/demo/mcp.json) |
| Forecast, detection and retrieval benchmark | [Evaluation](iot_platform/evaluation) | [Replay comparison](tests/test_evaluation.py) | [Metrics](data/demo/evaluation.json) |
| Scenario economics | [Calculator](iot_platform/impact.py) | [Positive and negative](tests/test_pipeline.py) | $2,500 net modeled benefit |
| Dashboard | [Views](iot_platform/views.py) | [AppTest](tests/test_ui.py), [Chrome](scripts/browser.py) | [Rendered dashboard](docs/fleet.png) |

## Scoring and data dictionary

Each receipt carries a pump ID, UTC observation and receipt times, source, event ID, content digest, temperature (°C), vibration (mm/s), power (kW), load (%), status and quality flag. A missing value remains null. Outcomes are evaluated separately.

Use the last hour against running observations six to eight hours earlier. Divide positive departures by 12 °C for heat and 3.5 mm/s for vibration. Peer severity uses the simultaneous median temperature difference divided by 12 °C. Clip each to [0,1]. Weights are 0.40, 0.35 and 0.25 respectively. With usable weight **u = weight × quality**, priority is **100 × Σ(u × severity) / Σu** and coverage is **100 × Σu / Σweight**. With quality 1 and severities 0.8, 0.6, 0.4 the result is 63/100 and 100% coverage.

Require 60% coverage, at least two distinct channels, 26 observations, a running pump and a primary reading at most 30 minutes old. Review begins at 50. The score ranks observations. It has no calibrated probability interpretation. [Detailed rules and limits](docs/design.md) explain correlation, windows and exclusions.

## API, protocol and local inference

```bash
python -m uvicorn iot_platform.api:app --host 127.0.0.1 --port 8050
```

Open [Swagger UI](http://127.0.0.1:8050/docs). In another activated shell:

```bash
curl http://127.0.0.1:8050/health
curl http://127.0.0.1:8050/v1/devices
curl 'http://127.0.0.1:8050/v1/devices/P-017/telemetry?hours=2'
curl -H 'Content-Type: application/json' -d '{"device":"P-017","scenario":"stale"}' http://127.0.0.1:8050/v1/assessments
curl -H 'Content-Type: application/json' -d '{"question":"Why was P-017 flagged?"}' http://127.0.0.1:8050/v1/knowledge/query
curl http://127.0.0.1:8050/v1/evaluation
python -m iot_platform.mcp_client
```

The client launches `python -m iot_platform.mcp_server` itself. Four allowlisted tools return typed results. There is no public MCP listener. The default profile performs retrieval live, matches two exact payloads to local Llama 3.1 8B selections, and otherwise renders a deterministic answer or abstains. To enable optional loopback inference with an already installed model:

```bash
IOT_INFERENCE=local IOT_MODEL=llama3.1:8b streamlit run streamlit_app.py
TEST_OLLAMA=1 python -m pytest -q tests/test_knowledge.py::test_ollama
python -m scripts.record
```

The last command regenerates both recordings with local Ollama. Each selection is validated before writing. No model download is performed. For deployment select **main**, **streamlit_app.py**, **Python 3.13** and no secrets. Leave local inference disabled.

## Rebuild and verify

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python -m iot_platform.storage replay.sqlite
python -m iot_platform.evaluation --ledger outcomes.json
ruff format --check .
ruff check .
python -m pytest -q
python scripts/browser.py
python scripts/browser.py https://basem-iot-intelligence.streamlit.app/
```

The optional SQLite and ledger commands require unused output names. The browser test needs installed Chrome and the app running on port 8543. The standard suite runs without Chrome, a model or credentials. Local verification on Python 3.13.12 passed 15 tests with one opt-in test skipped. That Ollama test passed separately. Chrome exercised the desktop views, narrow layout, independent sessions, chart selection, failure controls, reset and JSON downloads. [GitHub Actions](https://github.com/basyfitofficial/iot-intelligence-platform/actions) lists any remote runs separately.

## Measured limits

The evaluation spans 11–16 January 2026 UTC in dataset **basin-1**. Fixed rules required no training and use no held-out outcomes. Of 984 requests, 982 assessments were issued. Detection flagged 12 of 37 positive pump-time samples, with 0 false alarms, 100% precision and **32.43% recall**. The examples overlap in time and share a simulator.

The experimental three-hour forecast found 6 of 18 temperature rises across 953 settled cases, with 12 false alarms. Persistence predicted no rises. Both precision and recall for the trend rule were 33.33%. Persistence recall was 0% and precision was undefined. Another 26 forecasts were pending and 5 were unissued. The small retrieval set yielded full passage recall at three, eight verified answers and four correct abstentions. Two questions used recorded choices and ten used fallback. This is a narrow regression benchmark, with no independent validation or real-world savings.

**Recruiter summary** — Basem Moustafa’s IoT Intelligence Platform turns synthetic telemetry into an auditable pump-review queue. It combines point-in-time data engineering, typed orchestration and constrained AI evidence selection with hands-on failure tests.

Basem defined the operational question, project direction and acceptance criteria. The design adapts his earlier time-series work. Astra assisted with architecture inspection, implementation, testing and documentation.

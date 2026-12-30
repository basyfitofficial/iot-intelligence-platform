import json
import platform
from base64 import b64encode

import streamlit as st

from .contracts import DATA
from .views import math_detail, sources

REPO = "https://github.com/basyfitofficial/iot-intelligence-platform"
LIVE = "https://basem-iot-intelligence.streamlit.app/"
VERSION = "8b9a5e858ef9219b0ded3c26c4a4ee81b3fe38bb"


def diagram(labels, caption):
    # Narrow SVG keeps the full diagram legible on a phone.
    height = len(labels) * 66
    svg = f'<svg viewBox="0 0 342 {height}" style="width:100%;max-width:385px" role="img" aria-label="{caption}">'
    for i, (title, sub) in enumerate(labels):
        y = i * 66 + 1
        svg += f'<rect x="2" y="{y}" width="338" height="49" rx="8" fill="#e2f2ef" stroke="#acd6cc"/><text x="171" y="{y + 19}" text-anchor="middle" font-size="14" font-weight="650" fill="#104454">{title}</text><text x="171" y="{y + 37}" text-anchor="middle" font-size="12" fill="#33596a">{sub}</text>'
        if i + 1 < len(labels):
            svg += f'<path d="M171 {y + 49}v15m-4 -5l4 5 4 -5" stroke="#32746d" stroke-width="1.5" fill="none"/>'
    st.html(image(svg + "</svg>", caption, 385))
    st.caption(caption)


def links():
    st.markdown(
        f"[Source repository]({REPO}) · [Pinned tests]({REPO}/tree/{VERSION}/tests) · [Failure tests]({REPO}/blob/{VERSION}/tests/test_knowledge.py) · [Remote CI status]({REPO}/actions)"
    )
    st.caption(
        f"Pinned public source snapshot {VERSION[:7]} · Runtime commit unavailable. Check GitHub Actions for remote status."
    )
    st.link_button("Public release · fleet overview", LIVE)
    st.markdown(f"[Public release · featured investigation]({LIVE}?device=P-017)")


def architecture(r):
    st.subheader("Architecture & Evidence")
    links()
    st.caption(
        "The hosted profile runs embedded Python tools on synthetic data. Only an exact recording can supply model-selected IDs in this profile. Python validates evidence and renders every number."
    )
    left, right = st.columns(2)
    with left:
        st.markdown("### Streamlit runtime")
        diagram(
            [
                ("Visitor session", "Streamlit · Plotly · isolated state"),
                ("Scoped, read-only Python tools", "Cutoff → eligible SQLite sensor receipts"),
                ("Specialists → fixed review policy", "Quality · trends · peers · inspection"),
                ("Typed questions", "Point → receipt · change → computed feature"),
                ("Document questions", "Sparse retrieval → effective passages"),
                ("Review and export", "Optional ID selection → validation → JSON"),
            ],
            "The UI calls Python directly. It requires no remote database, paid model or device connection.",
        )
    with right:
        st.markdown("### Local integration profile")
        diagram(
            [
                ("FastAPI or local client", "ASGI demo embedded · HTTP server optional"),
                ("Shared policy and answer service", "Typed requests → allowlisted operations"),
                ("Embedded or MCP stdio", "Official client → four read-only tools"),
                ("Telemetry + sparse vector lookup", "Device · cutoff · applicable revision"),
                ("Optional live Ollama", "ID selection → validation → rendering"),
            ],
            "The local client starts an MCP subprocess. Ollama is optional and limited to loopback.",
        )
    with st.expander("Proposed deployment"):
        diagram(
            [
                ("MQTT gateway", "Device identity and schema checks"),
                ("Azure IoT Hub", "Managed ingestion and routing"),
                ("Fabric lakehouse", "Versioned tables and audit history"),
                ("Governed MCP endpoints", "Entra ID · read-only permissions"),
                ("Review and monitoring", "Application telemetry and human review"),
            ],
            "Proposed deployment only. No enterprise cloud resources or physical equipment are connected.",
        )
    st.markdown(f"### {r.request.device} evidence sequence")

    st.write(
        "One simulated event → Bronze receipt and digest → Silver revision available by cutoff → quality gate → trend, peer and maintenance findings → policy → Gold snapshot → cited review. The vector lookup runs alongside the other tools before explanation validation."
    )
    from .storage import digest

    with st.expander("Sequence and Gold reference", expanded=True):
        st.caption("Frozen run · " + digest(r.model_dump(mode="json")))
        st.dataframe(
            [{"Step": e.step, "Result": e.summary, "Citations": len(e.ids)} for e in r.trace],
            hide_index=True,
        )
        st.caption(
            f"Gold · {r.decision.status} · "
            + (
                f"{r.decision.priority}/100"
                if r.decision.priority is not None
                else "No score issued"
            )
        )
    sources(r)
    with st.expander("Score mathematics"):
        math_detail()
    with st.expander("FastAPI · in-process ASGI demonstration"):
        import asyncio

        from .api import app
        from .asgi import request

        st.write(
            "This request uses the HTTPX ASGI transport inside this process. No network server is contacted."
        )
        body = r.request.model_dump(mode="json", exclude={"run_id"})
        st.code("POST /v1/assessments\n" + json.dumps(body))
        response = asyncio.run(request("POST", "/v1/assessments", body))
        st.write(f"HTTP {response.status_code}")
        st.json(response.json(), expanded=False)
        st.download_button(
            "Download OpenAPI",
            json.dumps(app.openapi(), indent=2),
            "openapi.json",
            "application/json",
        )
    with st.expander("MCP contracts and recorded exchange"):
        from .tools import TOOLS

        st.caption(
            "Recorded local stdio session · fixed example independent of the current pump. Run the MCP integration test locally to start a real subprocess."
        )
        for name, fn in TOOLS.items():
            st.write(name)
            st.json(
                {k: v.model_json_schema() for k, v in fn.__annotations__.items()}, expanded=False
            )
        st.json(json.loads((DATA / "mcp.json").read_text()))
    st.markdown("### Implementation matrix")
    st.caption(f"Each source and test link opens the same verified snapshot at {VERSION[:7]}.")
    st.caption(
        "A tool reads scoped data. A specialist computes a finding. The orchestrator schedules both. A constrained LLM selects IDs. A validator checks the choices before presenting source text."
    )
    for capability, path, test, example in [
        ("Receipts and revisions", "storage", "storage", "Late 09:58 receipt"),
        ("Specialists and validation", "service", "pipeline", "P-017 run JSON"),
        ("Scoring", "policy", "policy", "63/100 example"),
        ("Passage index", "retrieval", "knowledge", "GUIDE.r2#drift"),
        ("Model boundary", "inference", "knowledge", "Unknown ID rejected"),
        ("MCP", "mcp_client", "mcp", "Recorded tool exchange"),
        ("API", "api", "api", "ASGI response above"),
        ("Evaluation", "evaluation/__main__", "evaluation", "Held-out replay"),
        ("Grounded answers", "knowledge", "answers", "Receipt and median"),
        ("Pump context", "session", "ui", "Pump changes and replay reset"),
        ("Forecast comparison", "evaluation/comparison", "analysis", "Matched holdout"),
        ("Assistant evaluation", "evaluation/answers", "answers", "Answers and abstentions"),
        ("Impact", "impact", "analysis", "Break-even and alert costs"),
        ("Interface", "views", "ui", "Scenario reset"),
    ]:
        st.markdown(
            f"**{capability}** · [Source]({REPO}/blob/{VERSION}/iot_platform/{path}.py) · [Test]({REPO}/blob/{VERSION}/tests/test_{test}.py) · {example}"
        )
    st.write(
        "A valid citation may still be a poor choice. Scoped retrieval can miss a passage and a simulated inspection can be wrong. No model text or probabilities enter the score. Invalid selections fall back to verified facts. Without relevant context the assistant abstains."
    )
    st.caption(
        f"Public demo on Streamlit Community Cloud · Runtime Python {platform.python_version()} · Rebuildable synthetic SQLite archive · Local HTTP and MCP integrations are optional."
    )


def about():
    st.subheader("About the creator")
    st.markdown("### Basem Moustafa")
    st.write(
        "Which pump deserves an operator’s attention, and what evidence could change that decision? Basem framed this independent portfolio project around that question. He brought the cutoff discipline of his earlier time-series research to an industrial replay and specified an inspectable, deterministic ranking with optional AI assistance."
    )
    st.write(
        "The tradeoff is visible in the Reliability lab. An invented citation is rejected while a valid sensor score survives. When primary telemetry is stale, the system withholds the score itself. The failure tests below exercise that boundary."
    )
    st.write(
        "Astra assisted with the architecture review, synthetic replay, implementation, integrations, tests and documentation. Codex implemented this review sprint. This is a simulation with no connected plant, client deployment or measured savings."
    )
    links()


def image(svg, alt, width):
    svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    data = b64encode(svg.encode()).decode()
    return f'<img alt="{alt}" style="width:{width}px;max-width:100%" src="data:image/svg+xml;base64,{data}">'

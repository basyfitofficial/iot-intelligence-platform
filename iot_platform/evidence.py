import json
import platform
from base64 import b64encode

import streamlit as st

from .contracts import DATA, Request
from .service import assess
from .views import math_detail, sources

REPO = "https://github.com/basyfitofficial/iot-intelligence-platform"
LIVE = "https://basem-iot-intelligence.streamlit.app/"
VERSION = "b460ed7c04bb100261b74c7b25128ac3ff610399"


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
        f"[Source repository]({REPO}) · [Automated tests]({REPO}/tree/{VERSION}/tests) · [CI runs]({REPO}/actions)"
    )
    st.link_button("Open live demo", LIVE)
    st.markdown(f"[Open featured investigation]({LIVE}?device=P-017)")


def architecture():
    st.subheader("Architecture & Evidence")
    links()
    st.caption(
        "Live = Python work on demand · Simulated = replay inputs · Recorded = exact local output · Fallback = deterministic rendering"
    )
    left, right = st.columns(2)
    with left:
        st.markdown("### Streamlit runtime")
        diagram(
            [
                ("Visitor session", "Streamlit · Plotly · isolated state"),
                ("Live service", "Replay cutoff → eligibility check"),
                ("SQLite + read-only tools", "Simulated receipts · local vector index"),
                ("Specialists → validated priority", "Python findings · fixed quality weights"),
                ("Review and export", "Recorded selection or verified fallback"),
            ],
            "The UI calls Python directly. It requires no remote database, paid model or device connection.",
        )
    with right:
        st.markdown("### Local integration profile")
        diagram(
            [
                ("FastAPI or local client", "HTTP API · separate stdio example"),
                ("Shared assessment service", "API uses embedded tools by default"),
                ("Embedded or MCP stdio", "Official client → four read-only tools"),
                ("Replay + vector lookup", "Time and equipment scope checked"),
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
    st.markdown("### P-017 evidence sequence")
    r = assess(Request())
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
            f"Gold · {r.decision.status} at {r.decision.priority}/100 → operator review. Inspect one of its linked inputs below."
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
        body = {"device": "P-017", "scenario": "normal"}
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

        for name, fn in TOOLS.items():
            st.write(name)
            st.json(
                {k: v.model_json_schema() for k, v in fn.__annotations__.items()}, expanded=False
            )
        st.json(json.loads((DATA / "mcp.json").read_text()))
    st.markdown("### Implementation matrix")
    st.caption(
        f"Source revision {VERSION[:7]} · 15 local checks passed plus a separate local Ollama test. Open CI runs for the current remote status."
    )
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
        ("Impact", "impact", "pipeline", "$2,500 modeled"),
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
        "Basem’s independent portfolio project explores time-series engineering, AI orchestration and evidence validation. He defined the operational question, the showcase requirements and the design direction, drawing on his earlier time-series work."
    )
    st.write(
        "Astra, the AI implementation assistant, inspected the architecture and implemented the synthetic replay, Python application, integrations, tests and documentation. This demonstrator has no client, production equipment, or measured financial results."
    )
    links()


def image(svg, alt, width):
    svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    data = b64encode(svg.encode()).decode()
    return f'<img alt="{alt}" style="width:{width}px;max-width:100%" src="data:image/svg+xml;base64,{data}">'

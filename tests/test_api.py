import asyncio

from iot_platform.asgi import request


def get(path):
    return asyncio.run(request("GET", path))


def post(path, body):
    return asyncio.run(request("POST", path, body))


def test_api():
    assert get("/health").json()["data"] == "synthetic"
    assert len(get("/v1/devices").json()) == 24
    path = "/v1/devices/P-017/telemetry"
    assert get(path).json()["rows"]
    assert get(path + "?hours=25").status_code == 422
    assert get(path + "?cutoff=2027-01-01T10:00:00Z").status_code == 422
    assert get("/v1/evaluation").json()["requests"] > 0
    assert get("/openapi.json").json()["paths"]
    assert post("/v1/assessments", {}).json()["decision"]["status"] == "Review"
    for body in [
        {"scenario": "write"},
        {"device": "P-000"},
        {"cutoff": "invalid"},
        {"extra": 1},
    ]:
        res = post("/v1/assessments", body)
        assert res.status_code == 422 and res.json()["fields"]
    path = "/v1/knowledge/query"
    assert post(path, {"question": "a" * 181}).status_code == 422
    assert len(post(path, {"question": "Explain vibration", "limit": 1}).json()["passages"]) == 1

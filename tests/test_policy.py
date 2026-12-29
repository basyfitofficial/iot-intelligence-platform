import pytest

from iot_platform.contracts import Finding
from iot_platform.policy import WEIGHTS, score


def sample():
    return [
        Finding(family=n, severity=s, quality=1, roots=(n,), ids=(n,), note="test")
        for n, s in zip(WEIGHTS, (0.8, 0.6, 0.4), strict=True)
    ]


def test_example():
    x = sample()
    assert score(x).priority == 63 and score(x).coverage == 100
    assert score(x) == score([*reversed(x), x[0]])
    assert score(x, ["Stale"]).priority is None
    assert score([]).priority is None
    assert score(x[:2]).coverage == 75
    assert score([x[0], x[0]]).sources == 1
    assert (
        score([x[0], x[1].model_copy(update={"roots": x[0].roots, "ids": x[0].ids})]).priority
        is None
    )
    assert score([x[0], x[1].model_copy(update={"quality": 0.5})]).priority is None
    assert score([x[0], x[1].model_copy(update={"severity": None})]).coverage == 40
    with pytest.raises(ValueError):
        Finding(**(x[0].model_dump() | {"quality": 1.01}))
    assert score(x[1:]).coverage == 60 and score(x[1:]).priority == 51.7

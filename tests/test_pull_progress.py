"""Tests for WUD's Docker pull log format."""

from custom_components.wud.pull_progress import PullProgress

COMPONENT = "trigger.dockercompose.app"
CONTAINER = "local_matterjs-server"


def test_weighted_progress_and_log_correlation() -> None:
    progress = PullProgress(COMPONENT, CONTAINER, 1000)

    def record(msg: str, **fields: object) -> int | None:
        return progress.record(
            {"component": COMPONENT, "container": CONTAINER, "time": 1001, "msg": msg}
            | fields
        )

    assert record("Pull image example:v2", time=999) is None
    assert record("Layer a: Downloading [====>] 50MB/100MB") is None
    assert record("Pull image example:v2") == 5
    assert record("Layer cached: Already exists") is None
    assert record("Layer a: Pulling fs layer") == 5
    assert record("Layer b: Waiting") == 5
    assert record("Layer a: Downloading [====>] 50MB/100MB") == 18
    assert record("Layer b: Downloading [====>] 5MB/10MB", container="other") is None
    assert record("Layer b: Downloading [====>] 5MB/10MB") == 32
    assert record("Layer a: Extracting [====>] 2MB/100MB") == 57
    assert record("Layer b: Pull complete") == 59
    assert record("Image other:v2 pulled with success") is None
    assert record("Image example:v2 pulled with success", component="other") is None
    assert record("Image example:v2 pulled with success") == 60


def test_percentage_only_and_retry() -> None:
    progress = PullProgress(COMPONENT, CONTAINER, 1000)

    def record(msg: str) -> int | None:
        return progress.record(
            {"component": COMPONENT, "container": CONTAINER, "time": 1001, "msg": msg}
        )

    record("Pull image example:v2")
    assert record("Layer a: Downloading [80%]") == 49
    record("Pull image example:v2")
    assert record("Layer b: Downloading [40%]") == 27

    assert record("Layer c: Waiting") == 16
    assert record("Layer c: Downloading [20%]") == 21
    assert record("Layer c: Extracting") == 43

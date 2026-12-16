"""Edge-case tests for RetryPolicy (issue #27).

Covers the parts a retry policy has to get right on its own:
delay growth and its cap, jitter never making a delay negative, which
exceptions are retryable, the validation of the policy's own fields, and
the retry loop of a Stage ending after max_attempts.
"""

import pytest

from bedrock_core.exceptions import NonRetryableError, RetryableError
from bedrock_core.stage import RetryPolicy, Stage, StageContext


class _CountingStage(Stage):
    name = "counting"

    def __init__(self, error: BaseException) -> None:
        self.error = error
        self.calls = 0

    def run(self, input, context):
        self.calls += 1
        raise self.error


def test_delay_grows_by_the_backoff_factor():
    policy = RetryPolicy(initial_delay=0.1, backoff_factor=2.0)

    assert [policy.delay_for_attempt(attempt) for attempt in range(3)] == [0.1, 0.2, 0.4]


def test_delay_is_capped_by_max_delay():
    policy = RetryPolicy(initial_delay=0.1, backoff_factor=3.0, max_delay=0.5)

    assert [policy.delay_for_attempt(attempt) for attempt in range(4)] == pytest.approx(
        [0.1, 0.3, 0.5, 0.5])


def test_delay_applies_the_jitter_and_never_goes_negative():
    halved = RetryPolicy(initial_delay=0.2, jitter=lambda delay: delay / 2)
    negative = RetryPolicy(initial_delay=0.2, jitter=lambda delay: -delay)

    assert halved.delay_for_attempt(0) == pytest.approx(0.1)
    assert negative.delay_for_attempt(0) == 0.0


def test_should_retry_reads_the_exception_types():
    policy = RetryPolicy(max_attempts=3)

    assert policy.should_retry(RetryableError("transient")) is True
    assert policy.should_retry(NonRetryableError("permanent")) is False
    assert policy.should_retry(ValueError("unrelated")) is False

    custom = RetryPolicy(retryable_exceptions=(ValueError,))
    assert custom.should_retry(ValueError("now retryable")) is True
    assert custom.should_retry(RetryableError("no longer retryable")) is False


def test_policy_rejects_invalid_configuration():
    for kwargs in (
        {"max_attempts": 0},
        {"initial_delay": -0.1},
        {"backoff_factor": 0.5},
    ):
        try:
            RetryPolicy(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"RetryPolicy({kwargs}) should have raised ValueError")


def test_stage_stops_after_max_attempts_and_sleeps_between_them():
    sleeps: list[float] = []
    stage = _CountingStage(RetryableError("still unavailable"))
    policy = RetryPolicy(
        max_attempts=3,
        initial_delay=0.1,
        sleeper=sleeps.append,
    )

    result = stage.execute(1, StageContext("retry-exhaustion"), retry_policy=policy)

    assert result.succeeded is False
    assert result.error == "still unavailable"
    assert result.metadata["attempt"] == 3
    assert stage.calls == 3
    # one sleep between attempts 1-2 and 2-3, none after the final failure
    assert sleeps == [0.1, 0.2]


def test_stage_does_not_retry_a_non_retryable_exception():
    sleeps: list[float] = []
    stage = _CountingStage(NonRetryableError("permanent"))
    policy = RetryPolicy(max_attempts=3, initial_delay=0.1, sleeper=sleeps.append)

    result = stage.execute(1, StageContext("no-retry"), retry_policy=policy)

    assert result.succeeded is False
    assert result.error == "permanent"
    assert result.metadata["attempt"] == 1
    assert stage.calls == 1
    assert sleeps == []


def test_stage_without_a_policy_does_not_retry():
    stage = _CountingStage(RetryableError("transient"))

    result = stage.execute(1, StageContext("default-policy"))

    assert result.succeeded is False
    assert result.metadata["attempt"] == 1
    assert stage.calls == 1

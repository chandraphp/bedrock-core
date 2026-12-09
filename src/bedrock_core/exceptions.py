"""Internal exception types for runtime execution failures."""


class BedrockError(Exception):
    """Base type for bedrock-core runtime failures."""


class RetryableError(BedrockError):
    """A transient failure that may succeed when retried."""


class NonRetryableError(BedrockError):
    """A failure that should not be retried."""


class RetryExhaustedError(BedrockError):
    """A retryable operation failed after all configured attempts."""


class CancellationError(BedrockError):
    """Execution was cancelled cooperatively."""


class DeadlineExceededError(BedrockError):
    """Execution exceeded its shared deadline."""

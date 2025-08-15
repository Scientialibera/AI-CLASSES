"""
Retry Helper Module

Provides robust retry mechanisms with exponential backoff, jitter, and comprehensive error handling.
Supports both synchronous and asynchronous operations with configurable retry strategies.
"""
import asyncio
import logging
import random
import time
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Type, Union

from config.settings import (
    DEFAULT_MAX_RETRIES,
    DEFAULT_BACKOFF_FACTOR,
    DEFAULT_MIN_RETRY_DELAY,
    DEFAULT_MAX_RETRY_DELAY
)

logger = logging.getLogger(__name__)


class RetryConfig:
    """Configuration class for retry behavior."""
    
    def __init__(
        self,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_factor: float = DEFAULT_BACKOFF_FACTOR,
        min_retry_delay: float = DEFAULT_MIN_RETRY_DELAY,
        max_retry_delay: float = DEFAULT_MAX_RETRY_DELAY,
        retryable_exceptions: Optional[List[Type[Exception]]] = None,
        non_retryable_exceptions: Optional[List[Type[Exception]]] = None,
        use_jitter: bool = True
    ):
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.min_retry_delay = min_retry_delay
        self.max_retry_delay = max_retry_delay
        self.retryable_exceptions = retryable_exceptions or [
            ConnectionError, TimeoutError, OSError
        ]
        self.non_retryable_exceptions = non_retryable_exceptions or [
            ValueError, TypeError, KeyError, AttributeError
        ]
        self.use_jitter = use_jitter


class RetryableError(Exception):
    """Exception that indicates an operation should be retried."""
    pass


class NonRetryableError(Exception):
    """Exception that indicates an operation should not be retried."""
    pass


def calculate_delay(
    attempt: int,
    config: RetryConfig,
    base_delay: Optional[float] = None
) -> float:
    """
    Calculate the delay before the next retry attempt.
    
    Args:
        attempt: Current attempt number (1-based)
        config: Retry configuration
        base_delay: Base delay to use (overrides config if provided)
    
    Returns:
        Delay in seconds before next attempt
    """
    if base_delay is None:
        base_delay = config.min_retry_delay
    
    # Exponential backoff
    delay = base_delay * (config.backoff_factor ** (attempt - 1))
    delay = min(delay, config.max_retry_delay)
    
    # Add jitter to avoid thundering herd
    if config.use_jitter:
        jitter = random.uniform(0.1, 0.5) * delay
        delay += jitter
    
    return delay


def is_retryable_exception(
    exception: Exception,
    config: RetryConfig
) -> bool:
    """
    Determine if an exception should trigger a retry.
    
    Args:
        exception: The exception to check
        config: Retry configuration
    
    Returns:
        True if the exception is retryable, False otherwise
    """
    # Check non-retryable exceptions first
    if any(isinstance(exception, exc_type) for exc_type in config.non_retryable_exceptions):
        return False
    
    # Check retryable exceptions
    if any(isinstance(exception, exc_type) for exc_type in config.retryable_exceptions):
        return True
    
    # Check for specific Azure/HTTP error patterns
    error_message = str(exception).lower()
    retryable_patterns = [
        'timeout', 'connection', 'network', 'temporary', 'throttled',
        'rate limit', 'service unavailable', '503', '429', '502', '504'
    ]
    
    return any(pattern in error_message for pattern in retryable_patterns)


def retry_sync(
    config: Optional[RetryConfig] = None,
    on_retry: Optional[Callable[[int, Exception], None]] = None
):
    """
    Decorator for synchronous functions with retry logic.
    
    Args:
        config: Retry configuration
        on_retry: Callback function called on each retry attempt
    
    Usage:
        @retry_sync()
        def my_function():
            # Your code here
            pass
    """
    if config is None:
        config = RetryConfig()
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(1, config.max_retries + 2):  # +1 for initial attempt
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    
                    if attempt > config.max_retries:
                        logger.error(
                            f"Function {func.__name__} failed after {config.max_retries} retries. "
                            f"Last error: {str(e)}"
                        )
                        raise
                    
                    if not is_retryable_exception(e, config):
                        logger.error(
                            f"Non-retryable error in {func.__name__}: {str(e)}"
                        )
                        raise
                    
                    delay = calculate_delay(attempt, config)
                    logger.warning(
                        f"Attempt {attempt} for {func.__name__} failed: {str(e)}. "
                        f"Retrying in {delay:.2f}s..."
                    )
                    
                    if on_retry:
                        on_retry(attempt, e)
                    
                    time.sleep(delay)
            
            # This should never be reached, but just in case
            raise last_exception
        
        return wrapper
    return decorator


def retry_async(
    config: Optional[RetryConfig] = None,
    on_retry: Optional[Callable[[int, Exception], None]] = None
):
    """
    Decorator for asynchronous functions with retry logic.
    
    Args:
        config: Retry configuration
        on_retry: Callback function called on each retry attempt
    
    Usage:
        @retry_async()
        async def my_async_function():
            # Your async code here
            pass
    """
    if config is None:
        config = RetryConfig()
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(1, config.max_retries + 2):  # +1 for initial attempt
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    
                    if attempt > config.max_retries:
                        logger.error(
                            f"Async function {func.__name__} failed after {config.max_retries} retries. "
                            f"Last error: {str(e)}"
                        )
                        raise
                    
                    if not is_retryable_exception(e, config):
                        logger.error(
                            f"Non-retryable error in async {func.__name__}: {str(e)}"
                        )
                        raise
                    
                    delay = calculate_delay(attempt, config)
                    logger.warning(
                        f"Attempt {attempt} for async {func.__name__} failed: {str(e)}. "
                        f"Retrying in {delay:.2f}s..."
                    )
                    
                    if on_retry:
                        on_retry(attempt, e)
                    
                    await asyncio.sleep(delay)
            
            # This should never be reached, but just in case
            raise last_exception
        
        return wrapper
    return decorator


class RetryableOperation:
    """Context manager for retry operations with more control."""
    
    def __init__(self, config: Optional[RetryConfig] = None):
        self.config = config or RetryConfig()
        self.attempt = 0
        self.last_exception = None
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            return True
        
        self.attempt += 1
        self.last_exception = exc_val
        
        if self.attempt > self.config.max_retries:
            logger.error(
                f"Operation failed after {self.config.max_retries} retries. "
                f"Last error: {str(exc_val)}"
            )
            return False
        
        if not is_retryable_exception(exc_val, self.config):
            logger.error(f"Non-retryable error: {str(exc_val)}")
            return False
        
        delay = calculate_delay(self.attempt, self.config)
        logger.warning(
            f"Attempt {self.attempt} failed: {str(exc_val)}. "
            f"Retrying in {delay:.2f}s..."
        )
        
        time.sleep(delay)
        return True  # Suppress the exception and retry


# Convenience functions for common retry patterns
def with_retries(
    func: Callable,
    *args,
    config: Optional[RetryConfig] = None,
    **kwargs
) -> Any:
    """Execute a function with retry logic."""
    @retry_sync(config)
    def wrapper():
        return func(*args, **kwargs)
    return wrapper()


async def with_async_retries(
    func: Callable,
    *args,
    config: Optional[RetryConfig] = None,
    **kwargs
) -> Any:
    """Execute an async function with retry logic."""
    @retry_async(config)
    async def wrapper():
        return await func(*args, **kwargs)
    return await wrapper()


# Predefined retry configurations for common scenarios
AZURE_RETRY_CONFIG = RetryConfig(
    max_retries=3,
    backoff_factor=2.0,
    min_retry_delay=1.0,
    max_retry_delay=30.0,
    retryable_exceptions=[
        ConnectionError, TimeoutError, OSError, RetryableError
    ],
    non_retryable_exceptions=[
        ValueError, TypeError, KeyError, AttributeError, NonRetryableError
    ]
)

DATABASE_RETRY_CONFIG = RetryConfig(
    max_retries=5,
    backoff_factor=1.5,
    min_retry_delay=0.5,
    max_retry_delay=10.0,
    use_jitter=True
)

API_RETRY_CONFIG = RetryConfig(
    max_retries=3,
    backoff_factor=2.0,
    min_retry_delay=2.0,
    max_retry_delay=60.0,
    use_jitter=True
)

"""
AI Classes Package

Common reusable classes and helpers for AI workloads on Azure.
Includes clients for Azure services with DefaultAzureCredential support,
retry logic, and comprehensive error handling.
"""

__version__ = "1.0.0"
__author__ = "Your Name"
__email__ = "your.email@example.com"

# Import main clients for easy access
from clients.azure.azure_blob_client import AzureBlobClient, create_blob_client
from clients.azure.azure_openai_client import AzureOpenAIClient, create_openai_client
from clients.azure.azure_redis import AzureRedisClient, create_redis_client
from clients.azure.azure_search_client import AzureSearchClient, create_search_client

# Import helpers
from misc.retry_helper import (
    retry_sync, retry_async, RetryConfig, 
    AZURE_RETRY_CONFIG, DATABASE_RETRY_CONFIG, API_RETRY_CONFIG
)
from misc.chunking_helper import chunk_document
from misc.external_authenticator_helper import ExternalAuthenticator

__all__ = [
    # Azure Clients
    "AzureBlobClient",
    "AzureOpenAIClient", 
    "AzureRedisClient",
    "AzureSearchClient",
    
    # Convenience functions
    "create_blob_client",
    "create_openai_client",
    "create_redis_client", 
    "create_search_client",
    
    # Retry helpers
    "retry_sync",
    "retry_async",
    "RetryConfig",
    "AZURE_RETRY_CONFIG",
    "DATABASE_RETRY_CONFIG", 
    "API_RETRY_CONFIG",
    
    # Other helpers
    "chunk_document",
    "ExternalAuthenticator"
]

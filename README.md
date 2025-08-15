# AI Classes - Reusable Azure AI Workload Components

A comprehensive collection of Azure clients and helpers for AI workloads, built with best practices including Azure DefaultAzureCredential, retry logic, and proper error handling.

## Features

✅ **Azure DefaultAzureCredential** - Works seamlessly locally and in cloud  
✅ **Automatic Token Management** - Handles token refresh automatically  
✅ **Retry Logic** - Exponential backoff with jitter for resilient operations  
✅ **Connection Pooling** - Efficient resource usage  
✅ **PEP8 Compliant** - Clean, readable, maintainable code  
✅ **DRY Principles** - Centralized configuration and reusable components  
✅ **Comprehensive Error Handling** - Detailed logging and custom exceptions  
✅ **Type Hints** - Full typing support for better development experience

## Supported Services

- **Azure Blob Storage** - Upload, download, list, delete operations
- **Azure OpenAI** - Chat completions, embeddings, streaming support  
- **Azure Cache for Redis** - Caching with JSON/pickle serialization
- **Azure AI Search** - Document indexing, text/vector/hybrid search
- **JWT Authentication** - External auth for Azure Functions
- **Document Chunking** - Intelligent chunking for various file types

## Quick Start

### 1. Installation

```bash
pip install -r requirements.txt
```

### 2. Environment Configuration

Set these environment variables (or use the defaults in `config/settings.py`):

```bash
# Required
export AZURE_TENANT_ID="your-tenant-id"
export AZURE_STORAGE_ACCOUNT_NAME="yourstorageaccount"  
export AZURE_OPENAI_ENDPOINT="https://your-openai.openai.azure.com/"
export AZURE_REDIS_HOSTNAME="your-redis.redis.cache.windows.net"
export AZURE_SEARCH_ENDPOINT="https://your-search.search.windows.net"

# Optional (with sensible defaults)
export AZURE_OPENAI_CHAT_MODEL="gpt-4o"
export AZURE_OPENAI_EMBEDDING_MODEL="text-embedding-3-large"
export REDIS_DEFAULT_TTL="3600"
```

### 3. Basic Usage

```python
# Quick operations
from clients.azure.azure_blob_client import create_blob_client
from clients.azure.azure_openai_client import quick_chat

# Upload a file to blob storage
with create_blob_client() as blob_client:
    blob_client.upload_blob("my-file.txt", "Hello, World!")

# Quick AI chat
response = quick_chat("What is Azure?", system_prompt="You are a helpful assistant.")
print(response)
```

## Detailed Usage Examples

### Azure Blob Storage

```python
from clients.azure.azure_blob_client import AzureBlobClient

# Initialize client (uses DefaultAzureCredential)
with AzureBlobClient() as blob_client:
    # Create container if it doesn't exist
    blob_client.create_container_if_not_exists()
    
    # Upload different types of data
    blob_client.upload_blob("text.txt", "Hello World")
    blob_client.upload_blob("data.json", {"key": "value"})
    blob_client.upload_blob("document.pdf", Path("local_file.pdf"))
    
    # Download data
    content = blob_client.download_blob("text.txt", encoding="utf-8")
    
    # List blobs with prefix
    blobs = blob_client.list_blobs(prefix="documents/")
    
    # Check if blob exists
    exists = blob_client.blob_exists("text.txt")
```

### Azure OpenAI

```python
from clients.azure.azure_openai_client import AzureOpenAIClient

# Initialize client
with AzureOpenAIClient() as openai_client:
    # Simple chat completion
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Explain quantum computing"}
    ]
    response = openai_client.chat_completion(messages)
    print(openai_client.extract_content(response))
    
    # Create embeddings
    embedding_response = openai_client.create_embedding("Text to embed")
    vectors = openai_client.extract_embeddings(embedding_response)
    
    # Streaming response
    async def stream_example():
        async for chunk in openai_client.stream_chat_completion(messages):
            print(chunk, end="")
```

### Azure Redis

```python
from clients.azure.azure_redis import AzureRedisClient

# Initialize client (retrieves password from Key Vault or direct config)
with AzureRedisClient(
    key_vault_url="https://your-keyvault.vault.azure.net/",
    redis_key_secret_name="redis-access-key"
) as redis_client:
    
    # Basic operations
    redis_client.set("user:123", {"name": "John", "age": 30}, ttl=3600)
    user_data = redis_client.get("user:123")
    
    # Check existence
    exists = redis_client.exists("user:123")
    
    # Hash operations
    redis_client.hset("user:profile:123", {
        "email": "john@example.com",
        "preferences": {"theme": "dark"}
    })
    profile = redis_client.hgetall("user:profile:123")
    
    # List operations
    redis_client.lpush("recent:searches", "quantum computing", "azure ai")
    recent = redis_client.lrange("recent:searches", 0, 5)
```

### Azure AI Search

```python
from clients.azure.azure_search_client import AzureSearchClient

with AzureSearchClient() as search_client:
    # Create index with default schema
    search_client.create_or_update_index()
    
    # Upload documents
    documents = [
        {
            "id": "1",
            "title": "Introduction to AI",
            "content": "Artificial Intelligence is transforming...",
            "file_type": "pdf",
            "content_vector": [0.1, 0.2, 0.3, ...]  # Your embeddings
        }
    ]
    search_client.upload_documents(documents)
    
    # Text search
    results = search_client.search("artificial intelligence", top=10)
    
    # Vector search
    query_vector = [0.1, 0.2, 0.3, ...]  # Your query embedding
    vector_results = search_client.vector_search(query_vector, top=5)
    
    # Hybrid search (text + vector)
    hybrid_results = search_client.hybrid_search(
        query="machine learning",
        vector=query_vector,
        top=10
    )
```

### Document Chunking

```python
from misc.chunking_helper import chunk_document

# Chunk different document types
pdf_chunks = chunk_document(
    text="Extracted PDF content...",
    file_type="application/pdf",
    title="research_paper"
)

docx_chunks = chunk_document(
    text="Word document content...",
    file_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    title="business_plan"
)

for chunk in pdf_chunks:
    print(f"Chunk: {chunk['title_chunk']}")
    print(f"Content: {chunk['text'][:100]}...")
```

### JWT Authentication

```python
from misc.external_authenticator_helper import ExternalAuthenticator
import azure.functions as func

# Initialize authenticator
auth = ExternalAuthenticator()

def main(req: func.HttpRequest) -> func.HttpResponse:
    # Validate JWT token
    if not validate_request_token(req, auth):
        return func.HttpResponse("Unauthorized", status_code=401)
    
    # Process authorized request
    return func.HttpResponse("Success", status_code=200)
```

### Retry Logic

```python
from misc.retry_helper import retry_sync, retry_async, RetryConfig, AZURE_RETRY_CONFIG

# Use decorator for automatic retries
@retry_sync(AZURE_RETRY_CONFIG)
def unreliable_api_call():
    # This will retry up to 3 times with exponential backoff
    response = requests.get("https://api.example.com/data")
    response.raise_for_status()
    return response.json()

# Custom retry configuration
custom_config = RetryConfig(
    max_retries=5,
    backoff_factor=1.5,
    min_retry_delay=2.0,
    max_retry_delay=30.0
)

@retry_async(custom_config)
async def async_operation():
    # Your async code here
    pass
```

## Configuration

All configuration is centralized in `config/settings.py`. Key settings include:

- **Azure Service Endpoints** - Storage, OpenAI, Redis, Search
- **Authentication Settings** - Tenant ID, JWT validation
- **Retry Policies** - Max retries, backoff factors
- **Connection Limits** - Pool sizes, timeouts
- **Token Management** - Refresh buffers, cache TTL

## Authentication

The library uses **Azure DefaultAzureCredential** which automatically handles authentication in multiple environments:

- **Local Development** - Azure CLI, Visual Studio, Environment variables
- **Azure Services** - Managed Identity (System/User assigned)  
- **CI/CD Pipelines** - Service Principal, Workload Identity

No hardcoded secrets or connection strings required!

## Error Handling

All clients include comprehensive error handling:

```python
from clients.azure.azure_blob_client import AzureBlobStorageError

try:
    blob_client.upload_blob("test.txt", "content")
except AzureBlobStorageError as e:
    print(f"Blob operation failed: {e}")
    # Handle specific error
except Exception as e:
    print(f"Unexpected error: {e}")
    # Handle general error
```

## Logging

Enable detailed logging:

```python
import logging
logging.basicConfig(level=logging.INFO)

# Or configure specific loggers
logging.getLogger('clients.azure').setLevel(logging.DEBUG)
```

## Best Practices

1. **Use Context Managers** - Ensures proper resource cleanup
2. **Set Environment Variables** - Never hardcode credentials  
3. **Configure Retry Policies** - Customize based on your needs
4. **Monitor Token Usage** - OpenAI costs and rate limits
5. **Use Connection Pooling** - Enabled by default for performance
6. **Handle Exceptions** - Implement proper error handling
7. **Log Operations** - Use appropriate log levels

## Project Structure

```
AI-CLASSES/
├── clients/
│   └── azure/
│       ├── azure_blob_client.py      # Blob Storage operations
│       ├── azure_openai_client.py    # OpenAI chat & embeddings  
│       ├── azure_redis.py            # Redis caching
│       └── azure_search_client.py    # AI Search indexing
├── config/
│   └── settings.py                   # Centralized configuration
├── misc/
│   ├── retry_helper.py               # Retry logic & decorators
│   ├── chunking_helper.py            # Document chunking
│   └── external_authenticator_helper.py  # JWT auth
├── requirements.txt                  # Dependencies
└── README.md                         # This file
```

## Contributing

1. Follow PEP8 style guidelines
2. Add type hints to all functions
3. Include comprehensive docstrings
4. Add retry logic for external calls
5. Handle errors gracefully with custom exceptions
6. Update tests and documentation

## License

MIT License - see LICENSE file for details.

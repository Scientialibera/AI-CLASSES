# Azure AI Client Utilities

Python client wrappers for Azure services used by AI applications. The repository centralizes common connection, configuration and service-access logic rather than implementing a standalone application.

## Clients

`clients/azure/` contains wrappers for:

- Azure Blob Storage
- Azure OpenAI
- Azure Cache for Redis
- Azure AI Search

Supporting configuration is under `config/`, and `.env.template` documents the expected local environment variables.

## Repository structure

```text
clients/
  azure/
    azure_blob_client.py
    azure_openai_client.py
    azure_redis.py
    azure_search_client.py
config/                   # configuration helpers
misc/                     # supporting utilities
.env.template             # environment-variable template
requirements.txt          # Python dependencies
test_all_clients.py       # client integration checks
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create local configuration from `.env.template` and supply credentials through environment variables or Azure identity mechanisms as required by each client.

## Validation

`test_all_clients.py` exercises the configured service clients. These checks require access to the corresponding Azure resources and should be treated as integration tests rather than isolated unit tests.

Do not commit populated `.env` files, API keys, connection strings or service credentials.
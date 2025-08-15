"""
Configuration settings for AI workload clients and helpers.
All environment-specific values should be set via environment variables.
"""
import os
from typing import Optional

# ============================================================================
# CHUNKING SETTINGS
# ============================================================================
MAX_PPTX_TOKENS = int(os.getenv("MAX_PPTX_TOKENS", "1000"))
MAX_DOCX_TOKENS = int(os.getenv("MAX_DOCX_TOKENS", "1000"))
MAX_TXT_TOKENS = int(os.getenv("MAX_TXT_TOKENS", "1000"))
MAX_PDF_TOKENS = int(os.getenv("MAX_PDF_TOKENS", "1000"))
MAX_CSV_TOKENS = int(os.getenv("MAX_CSV_TOKENS", "1000"))
MAX_XLSX_TOKENS = int(os.getenv("MAX_XLSX_TOKENS", "1000"))
MAX_DEFAULT_TOKENS = int(os.getenv("MAX_DEFAULT_TOKENS", "1000"))

# ============================================================================
# AUTHENTICATION SETTINGS
# ============================================================================
TENANT_ID = os.getenv("AZURE_TENANT_ID", "your-tenant-id")
API_URI = os.getenv("API_URI", "https://api.example.com")
APP_ID_ROLES = os.getenv("APP_ID_ROLES", "your-app-id-roles")
AUTHORITY_URL = os.getenv("AUTHORITY_URL", f"https://login.microsoftonline.com/{TENANT_ID}")
ISSUER_URL = os.getenv("ISSUER_URL", f"https://sts.windows.net/{TENANT_ID}/")
AUTH_BYPASS = os.getenv("AUTH_BYPASS", "false").lower() == "true"
JWKS_URL = os.getenv("JWKS_URL", f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys")
ACCESS_ROLE = os.getenv("ACCESS_ROLE", "access_as_user")

# ============================================================================
# AZURE BLOB STORAGE SETTINGS
# ============================================================================
AZURE_STORAGE_ACCOUNT_NAME = os.getenv("AZURE_STORAGE_ACCOUNT_NAME", "")
AZURE_STORAGE_ACCOUNT_URL = os.getenv("AZURE_STORAGE_ACCOUNT_URL", f"https://{AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "documents")
BLOB_MAX_CONCURRENCY = int(os.getenv("BLOB_MAX_CONCURRENCY", "4"))
BLOB_MAX_SINGLE_UPLOAD_SIZE = int(os.getenv("BLOB_MAX_SINGLE_UPLOAD_SIZE", "64"))  # MB

# ============================================================================
# AZURE OPENAI SETTINGS
# ============================================================================
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")
AZURE_OPENAI_CHAT_MODEL = os.getenv("AZURE_OPENAI_CHAT_MODEL", "gpt-4o")
AZURE_OPENAI_EMBEDDING_MODEL = os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
AZURE_OPENAI_MAX_TOKENS = int(os.getenv("AZURE_OPENAI_MAX_TOKENS", "4096"))
AZURE_OPENAI_TEMPERATURE = float(os.getenv("AZURE_OPENAI_TEMPERATURE", "0.7"))
OPENAI_TOKEN_REFRESH_BUFFER = int(os.getenv("OPENAI_TOKEN_REFRESH_BUFFER", "300"))  # seconds

# ============================================================================
# AZURE REDIS SETTINGS
# ============================================================================
AZURE_REDIS_HOSTNAME = os.getenv("AZURE_REDIS_HOSTNAME", "")
AZURE_REDIS_PORT = int(os.getenv("AZURE_REDIS_PORT", "6380"))
AZURE_REDIS_SSL = os.getenv("AZURE_REDIS_SSL", "true").lower() == "true"
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "20"))
REDIS_CONNECTION_TIMEOUT = int(os.getenv("REDIS_CONNECTION_TIMEOUT", "10"))
REDIS_DEFAULT_TTL = int(os.getenv("REDIS_DEFAULT_TTL", "3600"))  # seconds

# ============================================================================
# AZURE AI SEARCH SETTINGS
# ============================================================================
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT", "")
AZURE_SEARCH_API_VERSION = os.getenv("AZURE_SEARCH_API_VERSION", "2024-05-01-preview")
AZURE_SEARCH_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME", "documents")
SEARCH_MAX_RETRIES = int(os.getenv("SEARCH_MAX_RETRIES", "3"))
SEARCH_BATCH_SIZE = int(os.getenv("SEARCH_BATCH_SIZE", "100"))

# ============================================================================
# RETRY SETTINGS
# ============================================================================
DEFAULT_MAX_RETRIES = int(os.getenv("DEFAULT_MAX_RETRIES", "3"))
DEFAULT_BACKOFF_FACTOR = float(os.getenv("DEFAULT_BACKOFF_FACTOR", "2.0"))
DEFAULT_MIN_RETRY_DELAY = float(os.getenv("DEFAULT_MIN_RETRY_DELAY", "1.0"))  # seconds
DEFAULT_MAX_RETRY_DELAY = float(os.getenv("DEFAULT_MAX_RETRY_DELAY", "60.0"))  # seconds

# ============================================================================
# LOGGING SETTINGS
# ============================================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = os.getenv("LOG_FORMAT", "%(asctime)s - %(name)s - %(levelname)s - %(message)s")

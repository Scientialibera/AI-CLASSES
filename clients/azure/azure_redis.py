"""
Azure Redis Client

Provides a comprehensive interface for Azure Cache for Redis using DefaultAzureCredential.
Supports connection pooling, retry logic, and common Redis operations with proper error handling.
"""
import json
import logging
import pickle
from typing import Any, Dict, List, Optional, Union
from datetime import timedelta

import redis
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient

from config.settings import (
    AZURE_REDIS_HOSTNAME,
    AZURE_REDIS_PORT,
    AZURE_REDIS_SSL,
    REDIS_MAX_CONNECTIONS,
    REDIS_CONNECTION_TIMEOUT,
    REDIS_DEFAULT_TTL
)
from misc.retry_helper import retry_sync, retry_async, AZURE_RETRY_CONFIG

logger = logging.getLogger(__name__)


class AzureRedisError(Exception):
    """Base exception for Azure Redis operations."""
    pass


class AzureRedisClient:
    """
    Azure Cache for Redis client with DefaultAzureCredential and connection pooling.
    
    This client handles:
    - Authentication using DefaultAzureCredential (for access key retrieval)
    - Connection pooling for efficient resource usage
    - Automatic retry with exponential backoff
    - JSON and pickle serialization support
    - Comprehensive error handling and logging
    """
    
    def __init__(
        self,
        hostname: Optional[str] = None,
        port: Optional[int] = None,
        ssl: Optional[bool] = None,
        credential: Optional[DefaultAzureCredential] = None,
        key_vault_url: Optional[str] = None,
        redis_key_secret_name: Optional[str] = None,
        redis_password: Optional[str] = None
    ):
        """
        Initialize Azure Redis client.
        
        Args:
            hostname: Redis hostname (uses config default if not provided)
            port: Redis port (uses config default if not provided)  
            ssl: Whether to use SSL (uses config default if not provided)
            credential: Azure credential for Key Vault access
            key_vault_url: Key Vault URL to retrieve Redis access key
            redis_key_secret_name: Secret name in Key Vault for Redis key
            redis_password: Direct Redis password (if not using Key Vault)
        """
        self.hostname = hostname or AZURE_REDIS_HOSTNAME
        self.port = port or AZURE_REDIS_PORT
        self.ssl = ssl if ssl is not None else AZURE_REDIS_SSL
        self.credential = credential or DefaultAzureCredential()
        
        if not self.hostname:
            raise ValueError("Redis hostname must be provided")
        
        # Connection pool and client
        self._connection_pool = None
        self._client = None
        
        # Authentication
        self.key_vault_url = key_vault_url
        self.redis_key_secret_name = redis_key_secret_name
        self.redis_password = redis_password
        self._cached_password = None
        
        logger.info(f"Initialized Azure Redis client for: {self.hostname}:{self.port}")
    
    def _get_redis_password(self) -> str:
        """Get Redis password from Key Vault or direct configuration."""
        if self._cached_password:
            return self._cached_password
        
        if self.redis_password:
            self._cached_password = self.redis_password
            return self._cached_password
        
        if self.key_vault_url and self.redis_key_secret_name:
            try:
                secret_client = SecretClient(
                    vault_url=self.key_vault_url,
                    credential=self.credential
                )
                secret = secret_client.get_secret(self.redis_key_secret_name)
                self._cached_password = secret.value
                logger.info("Retrieved Redis password from Key Vault")
                return self._cached_password
                
            except Exception as e:
                logger.error(f"Failed to retrieve Redis password from Key Vault: {str(e)}")
                raise AzureRedisError(f"Key Vault password retrieval failed: {str(e)}")
        
        raise ValueError(
            "Redis password must be provided either directly or via Key Vault configuration"
        )
    
    @property
    def connection_pool(self) -> redis.ConnectionPool:
        """Lazy initialization of Redis connection pool."""
        if self._connection_pool is None:
            password = self._get_redis_password()
            
            self._connection_pool = redis.ConnectionPool(
                host=self.hostname,
                port=self.port,
                password=password,
                ssl=self.ssl,
                ssl_cert_reqs=None,  # For Azure Redis
                max_connections=REDIS_MAX_CONNECTIONS,
                socket_timeout=REDIS_CONNECTION_TIMEOUT,
                socket_connect_timeout=REDIS_CONNECTION_TIMEOUT,
                decode_responses=True,
                encoding='utf-8'
            )
            
        return self._connection_pool
    
    @property
    def client(self) -> redis.Redis:
        """Lazy initialization of Redis client."""
        if self._client is None:
            self._client = redis.Redis(connection_pool=self.connection_pool)
        return self._client
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def ping(self) -> bool:
        """
        Test Redis connection.
        
        Returns:
            True if connection is successful, False otherwise
        """
        try:
            result = self.client.ping()
            logger.debug("Redis ping successful")
            return result
        except Exception as e:
            logger.error(f"Redis ping failed: {str(e)}")
            return False
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        serialize: str = "json"
    ) -> bool:
        """
        Set a key-value pair in Redis.
        
        Args:
            key: Redis key
            value: Value to store
            ttl: Time to live in seconds (uses default if not provided)
            serialize: Serialization method ('json', 'pickle', 'string')
        
        Returns:
            True if successful, False otherwise
        """
        try:
            ttl = ttl or REDIS_DEFAULT_TTL
            
            # Serialize value based on method
            if serialize == "json":
                serialized_value = json.dumps(value, ensure_ascii=False)
            elif serialize == "pickle":
                serialized_value = pickle.dumps(value)
            elif serialize == "string":
                serialized_value = str(value)
            else:
                raise ValueError(f"Unsupported serialization method: {serialize}")
            
            result = self.client.setex(key, ttl, serialized_value)
            logger.debug(f"Set Redis key: {key} (TTL: {ttl}s)")
            return result
            
        except Exception as e:
            logger.error(f"Failed to set Redis key {key}: {str(e)}")
            raise AzureRedisError(f"Redis set operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def get(
        self,
        key: str,
        deserialize: str = "json",
        default: Any = None
    ) -> Any:
        """
        Get a value from Redis.
        
        Args:
            key: Redis key
            deserialize: Deserialization method ('json', 'pickle', 'string')
            default: Default value if key doesn't exist
        
        Returns:
            Deserialized value or default
        """
        try:
            value = self.client.get(key)
            
            if value is None:
                logger.debug(f"Redis key not found: {key}")
                return default
            
            # Deserialize value based on method
            if deserialize == "json":
                return json.loads(value)
            elif deserialize == "pickle":
                return pickle.loads(value)
            elif deserialize == "string":
                return value
            else:
                raise ValueError(f"Unsupported deserialization method: {deserialize}")
                
        except json.JSONDecodeError as e:
            logger.error(f"Failed to deserialize JSON for key {key}: {str(e)}")
            return default
        except Exception as e:
            logger.error(f"Failed to get Redis key {key}: {str(e)}")
            raise AzureRedisError(f"Redis get operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def exists(self, key: str) -> bool:
        """
        Check if a key exists in Redis.
        
        Args:
            key: Redis key to check
        
        Returns:
            True if key exists, False otherwise
        """
        try:
            result = bool(self.client.exists(key))
            logger.debug(f"Redis key exists check for {key}: {result}")
            return result
        except Exception as e:
            logger.error(f"Failed to check Redis key existence {key}: {str(e)}")
            raise AzureRedisError(f"Redis exists operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def delete(self, *keys: str) -> int:
        """
        Delete one or more keys from Redis.
        
        Args:
            *keys: Keys to delete
        
        Returns:
            Number of keys deleted
        """
        try:
            result = self.client.delete(*keys)
            logger.debug(f"Deleted {result} Redis keys: {keys}")
            return result
        except Exception as e:
            logger.error(f"Failed to delete Redis keys {keys}: {str(e)}")
            raise AzureRedisError(f"Redis delete operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def expire(self, key: str, ttl: int) -> bool:
        """
        Set expiration time for a key.
        
        Args:
            key: Redis key
            ttl: Time to live in seconds
        
        Returns:
            True if expiration was set, False if key doesn't exist
        """
        try:
            result = bool(self.client.expire(key, ttl))
            logger.debug(f"Set expiration for Redis key {key}: {ttl}s")
            return result
        except Exception as e:
            logger.error(f"Failed to set expiration for Redis key {key}: {str(e)}")
            raise AzureRedisError(f"Redis expire operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def ttl(self, key: str) -> int:
        """
        Get time to live for a key.
        
        Args:
            key: Redis key
        
        Returns:
            TTL in seconds (-1 if no expiration, -2 if key doesn't exist)
        """
        try:
            result = self.client.ttl(key)
            logger.debug(f"TTL for Redis key {key}: {result}s")
            return result
        except Exception as e:
            logger.error(f"Failed to get TTL for Redis key {key}: {str(e)}")
            raise AzureRedisError(f"Redis TTL operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def keys(self, pattern: str = "*") -> List[str]:
        """
        Get keys matching a pattern.
        
        Args:
            pattern: Pattern to match (default: all keys)
        
        Returns:
            List of matching keys
        
        Warning:
            Use with caution in production - can be slow on large datasets
        """
        try:
            result = self.client.keys(pattern)
            logger.debug(f"Found {len(result)} keys matching pattern: {pattern}")
            return result
        except Exception as e:
            logger.error(f"Failed to get Redis keys with pattern {pattern}: {str(e)}")
            raise AzureRedisError(f"Redis keys operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def scan(
        self,
        cursor: int = 0,
        match: Optional[str] = None,
        count: Optional[int] = None
    ) -> tuple:
        """
        Incrementally scan keys (more efficient than keys()).
        
        Args:
            cursor: Starting cursor position
            match: Pattern to match
            count: Hint for number of keys to return
        
        Returns:
            Tuple of (next_cursor, keys_list)
        """
        try:
            result = self.client.scan(cursor=cursor, match=match, count=count)
            logger.debug(f"Scanned Redis keys from cursor {cursor}")
            return result
        except Exception as e:
            logger.error(f"Failed to scan Redis keys: {str(e)}")
            raise AzureRedisError(f"Redis scan operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def hset(self, name: str, mapping: Dict[str, Any]) -> int:
        """
        Set multiple hash fields.
        
        Args:
            name: Hash name
            mapping: Dictionary of field-value pairs
        
        Returns:
            Number of fields added
        """
        try:
            # Serialize values in mapping
            serialized_mapping = {
                k: json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
                for k, v in mapping.items()
            }
            
            result = self.client.hset(name, mapping=serialized_mapping)
            logger.debug(f"Set {len(mapping)} fields in Redis hash: {name}")
            return result
        except Exception as e:
            logger.error(f"Failed to set Redis hash {name}: {str(e)}")
            raise AzureRedisError(f"Redis hset operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def hget(self, name: str, key: str, deserialize: bool = True) -> Any:
        """
        Get a hash field value.
        
        Args:
            name: Hash name
            key: Field key
            deserialize: Whether to deserialize JSON values
        
        Returns:
            Field value or None
        """
        try:
            value = self.client.hget(name, key)
            
            if value is None:
                return None
            
            if deserialize:
                try:
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return value
            
            return value
            
        except Exception as e:
            logger.error(f"Failed to get Redis hash field {name}.{key}: {str(e)}")
            raise AzureRedisError(f"Redis hget operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def hgetall(self, name: str, deserialize: bool = True) -> Dict[str, Any]:
        """
        Get all hash fields and values.
        
        Args:
            name: Hash name
            deserialize: Whether to deserialize JSON values
        
        Returns:
            Dictionary of field-value pairs
        """
        try:
            result = self.client.hgetall(name)
            
            if deserialize:
                deserialized_result = {}
                for k, v in result.items():
                    try:
                        deserialized_result[k] = json.loads(v)
                    except (json.JSONDecodeError, TypeError):
                        deserialized_result[k] = v
                return deserialized_result
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get all Redis hash fields {name}: {str(e)}")
            raise AzureRedisError(f"Redis hgetall operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def lpush(self, name: str, *values: Any) -> int:
        """
        Push values to the left (head) of a list.
        
        Args:
            name: List name
            *values: Values to push
        
        Returns:
            Length of list after push
        """
        try:
            # Serialize values
            serialized_values = [
                json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
                for v in values
            ]
            
            result = self.client.lpush(name, *serialized_values)
            logger.debug(f"Pushed {len(values)} values to Redis list: {name}")
            return result
        except Exception as e:
            logger.error(f"Failed to push to Redis list {name}: {str(e)}")
            raise AzureRedisError(f"Redis lpush operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def rpush(self, name: str, *values: Any) -> int:
        """
        Push values to the right (tail) of a list.
        
        Args:
            name: List name
            *values: Values to push
        
        Returns:
            Length of list after push
        """
        try:
            # Serialize values
            serialized_values = [
                json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
                for v in values
            ]
            
            result = self.client.rpush(name, *serialized_values)
            logger.debug(f"Pushed {len(values)} values to Redis list: {name}")
            return result
        except Exception as e:
            logger.error(f"Failed to push to Redis list {name}: {str(e)}")
            raise AzureRedisError(f"Redis rpush operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def lrange(
        self,
        name: str,
        start: int = 0,
        end: int = -1,
        deserialize: bool = True
    ) -> List[Any]:
        """
        Get a range of elements from a list.
        
        Args:
            name: List name
            start: Start index
            end: End index (-1 for end of list)
            deserialize: Whether to deserialize JSON values
        
        Returns:
            List of values
        """
        try:
            result = self.client.lrange(name, start, end)
            
            if deserialize:
                deserialized_result = []
                for v in result:
                    try:
                        deserialized_result.append(json.loads(v))
                    except (json.JSONDecodeError, TypeError):
                        deserialized_result.append(v)
                return deserialized_result
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get range from Redis list {name}: {str(e)}")
            raise AzureRedisError(f"Redis lrange operation failed: {str(e)}")
    
    def flush_db(self) -> bool:
        """
        Flush all keys in current database.
        
        Warning:
            This will delete ALL keys in the current Redis database!
        
        Returns:
            True if successful
        """
        try:
            result = self.client.flushdb()
            logger.warning("Flushed all keys from Redis database")
            return result
        except Exception as e:
            logger.error(f"Failed to flush Redis database: {str(e)}")
            raise AzureRedisError(f"Redis flushdb operation failed: {str(e)}")
    
    def info(self, section: Optional[str] = None) -> Dict[str, Any]:
        """
        Get Redis server information.
        
        Args:
            section: Specific info section to retrieve
        
        Returns:
            Dictionary with server information
        """
        try:
            result = self.client.info(section)
            logger.debug("Retrieved Redis server info")
            return result
        except Exception as e:
            logger.error(f"Failed to get Redis info: {str(e)}")
            raise AzureRedisError(f"Redis info operation failed: {str(e)}")
    
    def close(self) -> None:
        """Close Redis connection pool."""
        if self._connection_pool:
            self._connection_pool.disconnect()
            logger.info("Closed Redis connection pool")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Convenience functions for quick Redis operations
def create_redis_client(
    hostname: Optional[str] = None,
    key_vault_url: Optional[str] = None,
    redis_key_secret_name: Optional[str] = "redis-access-key"
) -> AzureRedisClient:
    """
    Create an Azure Redis client with default configuration.
    
    Args:
        hostname: Redis hostname
        key_vault_url: Key Vault URL for access key retrieval
        redis_key_secret_name: Secret name for Redis access key
    
    Returns:
        Configured AzureRedisClient instance
    """
    return AzureRedisClient(
        hostname=hostname,
        key_vault_url=key_vault_url,
        redis_key_secret_name=redis_key_secret_name
    )


def quick_cache_set(key: str, value: Any, ttl: Optional[int] = None) -> bool:
    """
    Quick cache set operation.
    
    Args:
        key: Cache key
        value: Value to cache
        ttl: Time to live in seconds
    
    Returns:
        True if successful
    """
    with create_redis_client() as client:
        return client.set(key, value, ttl=ttl)


def quick_cache_get(key: str, default: Any = None) -> Any:
    """
    Quick cache get operation.
    
    Args:
        key: Cache key
        default: Default value if key doesn't exist
    
    Returns:
        Cached value or default
    """
    with create_redis_client() as client:
        return client.get(key, default=default)

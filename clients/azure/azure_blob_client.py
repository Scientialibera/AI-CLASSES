"""
Azure Blob Storage Client

Provides a comprehensive interface for Azure Blob Storage operations using DefaultAzureCredential.
Supports upload, download, list, and delete operations with retry logic and proper error handling.
"""
import asyncio
import io
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union, BinaryIO
from datetime import datetime, timedelta

from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, BlobClient, ContainerClient
from azure.storage.blob import BlobProperties, ContentSettings
from azure.core.exceptions import ResourceNotFoundError, ResourceExistsError

from config.settings import (
    AZURE_STORAGE_ACCOUNT_URL,
    AZURE_STORAGE_CONTAINER_NAME,
    BLOB_MAX_CONCURRENCY,
    BLOB_MAX_SINGLE_UPLOAD_SIZE
)
from misc.retry_helper import retry_sync, retry_async, AZURE_RETRY_CONFIG

logger = logging.getLogger(__name__)


class AzureBlobStorageError(Exception):
    """Base exception for Azure Blob Storage operations."""
    pass


class AzureBlobClient:
    """
    Azure Blob Storage client with DefaultAzureCredential and retry logic.
    
    This client handles:
    - Authentication using DefaultAzureCredential (works locally and in cloud)
    - Automatic retry with exponential backoff
    - Connection pooling and resource management
    - Comprehensive error handling and logging
    """
    
    def __init__(
        self,
        account_url: Optional[str] = None,
        container_name: Optional[str] = None,
        credential: Optional[DefaultAzureCredential] = None
    ):
        """
        Initialize Azure Blob Storage client.
        
        Args:
            account_url: Storage account URL (uses config default if not provided)
            container_name: Container name (uses config default if not provided)
            credential: Azure credential (creates new if not provided)
        """
        self.account_url = account_url or AZURE_STORAGE_ACCOUNT_URL
        self.container_name = container_name or AZURE_STORAGE_CONTAINER_NAME
        self.credential = credential or DefaultAzureCredential()
        
        if not self.account_url:
            raise ValueError("Azure Storage account URL must be provided")
        if not self.container_name:
            raise ValueError("Container name must be provided")
        
        # Initialize clients
        self._blob_service_client = None
        self._container_client = None
        
        logger.info(f"Initialized Azure Blob Client for account: {self.account_url}")
    
    @property
    def blob_service_client(self) -> BlobServiceClient:
        """Lazy initialization of BlobServiceClient."""
        if self._blob_service_client is None:
            self._blob_service_client = BlobServiceClient(
                account_url=self.account_url,
                credential=self.credential
            )
        return self._blob_service_client
    
    @property
    def container_client(self) -> ContainerClient:
        """Lazy initialization of ContainerClient."""
        if self._container_client is None:
            self._container_client = self.blob_service_client.get_container_client(
                container=self.container_name
            )
        return self._container_client
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def create_container_if_not_exists(self) -> bool:
        """
        Create container if it doesn't exist.
        
        Returns:
            True if container was created, False if it already existed
        """
        try:
            self.container_client.create_container()
            logger.info(f"Created container: {self.container_name}")
            return True
        except ResourceExistsError:
            logger.debug(f"Container already exists: {self.container_name}")
            return False
        except Exception as e:
            logger.error(f"Failed to create container {self.container_name}: {str(e)}")
            raise AzureBlobStorageError(f"Container creation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def upload_blob(
        self,
        blob_name: str,
        data: Union[bytes, str, BinaryIO, Path],
        content_type: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None,
        overwrite: bool = True
    ) -> Dict[str, Any]:
        """
        Upload data to blob storage.
        
        Args:
            blob_name: Name of the blob
            data: Data to upload (bytes, string, file-like object, or Path)
            content_type: MIME type of the content
            metadata: Custom metadata for the blob
            overwrite: Whether to overwrite existing blob
        
        Returns:
            Dictionary with upload information
        """
        try:
            # Handle different data types
            if isinstance(data, Path):
                if not data.exists():
                    raise FileNotFoundError(f"File not found: {data}")
                with open(data, 'rb') as file:
                    upload_data = file.read()
                if not content_type:
                    content_type = self._guess_content_type(data.suffix)
            elif isinstance(data, str):
                upload_data = data.encode('utf-8')
                if not content_type:
                    content_type = 'text/plain'
            elif hasattr(data, 'read'):
                upload_data = data.read()
            else:
                upload_data = data
            
            # Set content settings
            content_settings = None
            if content_type:
                content_settings = ContentSettings(content_type=content_type)
            
            # Upload blob
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            
            result = blob_client.upload_blob(
                data=upload_data,
                content_settings=content_settings,
                metadata=metadata,
                overwrite=overwrite,
                max_concurrency=BLOB_MAX_CONCURRENCY
            )
            
            logger.info(f"Successfully uploaded blob: {blob_name}")
            
            return {
                'blob_name': blob_name,
                'etag': result['etag'],
                'last_modified': result['last_modified'],
                'content_md5': result.get('content_md5'),
                'size': len(upload_data) if isinstance(upload_data, (bytes, str)) else None
            }
            
        except Exception as e:
            logger.error(f"Failed to upload blob {blob_name}: {str(e)}")
            raise AzureBlobStorageError(f"Blob upload failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def download_blob(
        self,
        blob_name: str,
        encoding: Optional[str] = None
    ) -> Union[bytes, str]:
        """
        Download blob content.
        
        Args:
            blob_name: Name of the blob to download
            encoding: Text encoding (if provided, returns string; otherwise bytes)
        
        Returns:
            Blob content as bytes or string
        """
        try:
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            
            download_stream = blob_client.download_blob()
            content = download_stream.readall()
            
            if encoding:
                content = content.decode(encoding)
            
            logger.info(f"Successfully downloaded blob: {blob_name}")
            return content
            
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_name}")
            raise AzureBlobStorageError(f"Blob not found: {blob_name}")
        except Exception as e:
            logger.error(f"Failed to download blob {blob_name}: {str(e)}")
            raise AzureBlobStorageError(f"Blob download failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def download_to_file(
        self,
        blob_name: str,
        file_path: Union[str, Path]
    ) -> None:
        """
        Download blob to a local file.
        
        Args:
            blob_name: Name of the blob to download
            file_path: Local file path to save the blob
        """
        try:
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(file_path, 'wb') as file:
                download_stream = blob_client.download_blob()
                download_stream.readinto(file)
            
            logger.info(f"Successfully downloaded blob {blob_name} to {file_path}")
            
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_name}")
            raise AzureBlobStorageError(f"Blob not found: {blob_name}")
        except Exception as e:
            logger.error(f"Failed to download blob {blob_name} to file: {str(e)}")
            raise AzureBlobStorageError(f"Blob download to file failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def list_blobs(
        self,
        prefix: Optional[str] = None,
        include_metadata: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List blobs in the container.
        
        Args:
            prefix: Filter blobs by prefix
            include_metadata: Whether to include blob metadata
        
        Returns:
            List of blob information dictionaries
        """
        try:
            blob_list = []
            
            blobs = self.container_client.list_blobs(
                name_starts_with=prefix,
                include=['metadata'] if include_metadata else None
            )
            
            for blob in blobs:
                blob_info = {
                    'name': blob.name,
                    'size': blob.size,
                    'last_modified': blob.last_modified,
                    'content_type': blob.content_settings.content_type if blob.content_settings else None,
                    'etag': blob.etag
                }
                
                if include_metadata and blob.metadata:
                    blob_info['metadata'] = blob.metadata
                
                blob_list.append(blob_info)
            
            logger.info(f"Listed {len(blob_list)} blobs with prefix '{prefix or 'all'}'")
            return blob_list
            
        except Exception as e:
            logger.error(f"Failed to list blobs: {str(e)}")
            raise AzureBlobStorageError(f"Blob listing failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def delete_blob(self, blob_name: str) -> bool:
        """
        Delete a blob.
        
        Args:
            blob_name: Name of the blob to delete
        
        Returns:
            True if deleted, False if blob didn't exist
        """
        try:
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            blob_client.delete_blob()
            
            logger.info(f"Successfully deleted blob: {blob_name}")
            return True
            
        except ResourceNotFoundError:
            logger.warning(f"Blob not found for deletion: {blob_name}")
            return False
        except Exception as e:
            logger.error(f"Failed to delete blob {blob_name}: {str(e)}")
            raise AzureBlobStorageError(f"Blob deletion failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def blob_exists(self, blob_name: str) -> bool:
        """
        Check if a blob exists.
        
        Args:
            blob_name: Name of the blob to check
        
        Returns:
            True if blob exists, False otherwise
        """
        try:
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            blob_client.get_blob_properties()
            return True
        except ResourceNotFoundError:
            return False
        except Exception as e:
            logger.error(f"Error checking blob existence {blob_name}: {str(e)}")
            raise AzureBlobStorageError(f"Blob existence check failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def get_blob_properties(self, blob_name: str) -> Dict[str, Any]:
        """
        Get blob properties and metadata.
        
        Args:
            blob_name: Name of the blob
        
        Returns:
            Dictionary with blob properties
        """
        try:
            blob_client = self.container_client.get_blob_client(blob=blob_name)
            properties = blob_client.get_blob_properties()
            
            return {
                'name': blob_name,
                'size': properties.size,
                'last_modified': properties.last_modified,
                'content_type': properties.content_settings.content_type if properties.content_settings else None,
                'etag': properties.etag,
                'metadata': properties.metadata or {},
                'creation_time': properties.creation_time,
                'content_md5': properties.content_settings.content_md5 if properties.content_settings else None
            }
            
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_name}")
            raise AzureBlobStorageError(f"Blob not found: {blob_name}")
        except Exception as e:
            logger.error(f"Failed to get blob properties {blob_name}: {str(e)}")
            raise AzureBlobStorageError(f"Get blob properties failed: {str(e)}")
    
    def generate_sas_url(
        self,
        blob_name: str,
        expiry_hours: int = 24,
        permissions: str = "r"
    ) -> str:
        """
        Generate a SAS URL for a blob (requires account key - not supported with DefaultAzureCredential).
        
        Args:
            blob_name: Name of the blob
            expiry_hours: Hours until the SAS token expires
            permissions: SAS permissions (r=read, w=write, d=delete, etc.)
        
        Returns:
            SAS URL for the blob
        
        Note:
            This method requires account key authentication and won't work with DefaultAzureCredential.
            Use Azure RBAC and direct blob access for managed identity scenarios.
        """
        logger.warning(
            "SAS URL generation requires account key authentication. "
            "Consider using Azure RBAC with DefaultAzureCredential for production scenarios."
        )
        raise NotImplementedError(
            "SAS URL generation not supported with DefaultAzureCredential. "
            "Use Azure RBAC and direct blob access instead."
        )
    
    @staticmethod
    def _guess_content_type(file_extension: str) -> str:
        """Guess content type from file extension."""
        content_types = {
            '.txt': 'text/plain',
            '.json': 'application/json',
            '.pdf': 'application/pdf',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            '.csv': 'text/csv',
            '.xml': 'application/xml',
            '.html': 'text/html',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif'
        }
        return content_types.get(file_extension.lower(), 'application/octet-stream')
    
    def close(self) -> None:
        """Close the blob service client connection."""
        if self._blob_service_client:
            self._blob_service_client.close()
            logger.info("Closed Azure Blob Storage client connection")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Convenience function for quick blob operations
def create_blob_client(
    account_url: Optional[str] = None,
    container_name: Optional[str] = None
) -> AzureBlobClient:
    """
    Create an Azure Blob Storage client with default configuration.
    
    Args:
        account_url: Storage account URL (uses config default if not provided)
        container_name: Container name (uses config default if not provided)
    
    Returns:
        Configured AzureBlobClient instance
    """
    return AzureBlobClient(
        account_url=account_url,
        container_name=container_name
    )

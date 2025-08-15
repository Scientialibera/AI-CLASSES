"""
Azure AI Search Client

Provides a comprehensive interface for Azure AI Search using DefaultAzureCredential.
Supports document indexing, searching, and index management with retry logic and proper error handling.
"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Union
from datetime import datetime

from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.models import VectorizedQuery
from azure.search.documents.indexes.models import (
    SearchIndex, SearchField, SearchFieldDataType, SimpleField, 
    SearchableField, VectorSearch, HnswAlgorithmConfiguration,
    VectorSearchProfile, SemanticConfiguration, SemanticSearch,
    SemanticPrioritizedFields, SemanticField
)
from azure.core.exceptions import ResourceNotFoundError, ResourceExistsError

from config.settings import (
    AZURE_SEARCH_ENDPOINT,
    AZURE_SEARCH_API_VERSION,
    AZURE_SEARCH_INDEX_NAME,
    SEARCH_MAX_RETRIES,
    SEARCH_BATCH_SIZE
)
from misc.retry_helper import retry_sync, retry_async, AZURE_RETRY_CONFIG

logger = logging.getLogger(__name__)


class AzureSearchError(Exception):
    """Base exception for Azure AI Search operations."""
    pass


class AzureSearchClient:
    """
    Azure AI Search client with DefaultAzureCredential and comprehensive features.
    
    This client handles:
    - Authentication using DefaultAzureCredential (works locally and in cloud)
    - Document indexing and searching
    - Vector search capabilities
    - Semantic search support
    - Index management operations
    - Batch operations with proper error handling
    """
    
    def __init__(
        self,
        endpoint: Optional[str] = None,
        index_name: Optional[str] = None,
        credential: Optional[DefaultAzureCredential] = None,
        api_version: Optional[str] = None
    ):
        """
        Initialize Azure AI Search client.
        
        Args:
            endpoint: Search service endpoint URL
            index_name: Default index name to use
            credential: Azure credential (creates new if not provided)
            api_version: API version to use
        """
        self.endpoint = endpoint or AZURE_SEARCH_ENDPOINT
        self.index_name = index_name or AZURE_SEARCH_INDEX_NAME
        self.credential = credential or DefaultAzureCredential()
        self.api_version = api_version or AZURE_SEARCH_API_VERSION
        
        if not self.endpoint:
            raise ValueError("Azure Search endpoint must be provided")
        if not self.index_name:
            raise ValueError("Index name must be provided")
        
        # Initialize clients (lazy initialization)
        self._search_client = None
        self._index_client = None
        
        logger.info(f"Initialized Azure Search client for: {self.endpoint}")
    
    @property
    def search_client(self) -> SearchClient:
        """Lazy initialization of SearchClient."""
        if self._search_client is None:
            self._search_client = SearchClient(
                endpoint=self.endpoint,
                index_name=self.index_name,
                credential=self.credential,
                api_version=self.api_version
            )
        return self._search_client
    
    @property
    def index_client(self) -> SearchIndexClient:
        """Lazy initialization of SearchIndexClient."""
        if self._index_client is None:
            self._index_client = SearchIndexClient(
                endpoint=self.endpoint,
                credential=self.credential,
                api_version=self.api_version
            )
        return self._index_client
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def create_or_update_index(
        self,
        index_name: Optional[str] = None,
        fields: Optional[List[SearchField]] = None,
        vector_search: Optional[VectorSearch] = None,
        semantic_search: Optional[SemanticSearch] = None
    ) -> SearchIndex:
        """
        Create or update a search index.
        
        Args:
            index_name: Name of the index (uses default if not provided)
            fields: List of search fields (uses default schema if not provided)
            vector_search: Vector search configuration
            semantic_search: Semantic search configuration
        
        Returns:
            Created or updated SearchIndex
        """
        try:
            index_name = index_name or self.index_name
            
            if fields is None:
                fields = self._create_default_fields()
            
            if vector_search is None:
                vector_search = self._create_default_vector_search()
            
            if semantic_search is None:
                semantic_search = self._create_default_semantic_search()
            
            index = SearchIndex(
                name=index_name,
                fields=fields,
                vector_search=vector_search,
                semantic_search=semantic_search
            )
            
            result = self.index_client.create_or_update_index(index)
            logger.info(f"Created/updated search index: {index_name}")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to create/update index {index_name}: {str(e)}")
            raise AzureSearchError(f"Index creation/update failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def delete_index(self, index_name: Optional[str] = None) -> None:
        """
        Delete a search index.
        
        Args:
            index_name: Name of the index to delete (uses default if not provided)
        """
        try:
            index_name = index_name or self.index_name
            self.index_client.delete_index(index_name)
            logger.info(f"Deleted search index: {index_name}")
            
        except ResourceNotFoundError:
            logger.warning(f"Index not found for deletion: {index_name}")
        except Exception as e:
            logger.error(f"Failed to delete index {index_name}: {str(e)}")
            raise AzureSearchError(f"Index deletion failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def index_exists(self, index_name: Optional[str] = None) -> bool:
        """
        Check if an index exists.
        
        Args:
            index_name: Name of the index to check
        
        Returns:
            True if index exists, False otherwise
        """
        try:
            index_name = index_name or self.index_name
            self.index_client.get_index(index_name)
            return True
        except ResourceNotFoundError:
            return False
        except Exception as e:
            logger.error(f"Error checking index existence {index_name}: {str(e)}")
            raise AzureSearchError(f"Index existence check failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def upload_documents(
        self,
        documents: List[Dict[str, Any]],
        index_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Upload documents to the search index.
        
        Args:
            documents: List of document dictionaries
            index_name: Target index name (uses default if not provided)
        
        Returns:
            List of upload results
        """
        try:
            if not documents:
                logger.warning("No documents provided for upload")
                return []
            
            # Use specific index client if different index specified
            client = self.search_client
            if index_name and index_name != self.index_name:
                client = SearchClient(
                    endpoint=self.endpoint,
                    index_name=index_name,
                    credential=self.credential,
                    api_version=self.api_version
                )
            
            # Process in batches
            results = []
            batch_size = SEARCH_BATCH_SIZE
            
            for i in range(0, len(documents), batch_size):
                batch = documents[i:i + batch_size]
                
                # Add @search.action to each document
                for doc in batch:
                    if '@search.action' not in doc:
                        doc['@search.action'] = 'upload'
                
                batch_result = client.upload_documents(documents=batch)
                results.extend(batch_result)
                
                logger.debug(f"Uploaded batch {i//batch_size + 1}: {len(batch)} documents")
            
            logger.info(f"Successfully uploaded {len(documents)} documents to index")
            return results
            
        except Exception as e:
            logger.error(f"Failed to upload documents: {str(e)}")
            raise AzureSearchError(f"Document upload failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def merge_or_upload_documents(
        self,
        documents: List[Dict[str, Any]],
        index_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Merge or upload documents (update existing, insert new).
        
        Args:
            documents: List of document dictionaries
            index_name: Target index name (uses default if not provided)
        
        Returns:
            List of operation results
        """
        try:
            if not documents:
                logger.warning("No documents provided for merge/upload")
                return []
            
            client = self.search_client
            if index_name and index_name != self.index_name:
                client = SearchClient(
                    endpoint=self.endpoint,
                    index_name=index_name,
                    credential=self.credential,
                    api_version=self.api_version
                )
            
            # Add @search.action to each document
            for doc in documents:
                doc['@search.action'] = 'mergeOrUpload'
            
            results = []
            batch_size = SEARCH_BATCH_SIZE
            
            for i in range(0, len(documents), batch_size):
                batch = documents[i:i + batch_size]
                batch_result = client.upload_documents(documents=batch)
                results.extend(batch_result)
            
            logger.info(f"Successfully merged/uploaded {len(documents)} documents")
            return results
            
        except Exception as e:
            logger.error(f"Failed to merge/upload documents: {str(e)}")
            raise AzureSearchError(f"Document merge/upload failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def delete_documents(
        self,
        documents: List[Dict[str, str]],
        index_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Delete documents from the search index.
        
        Args:
            documents: List of documents with key fields (typically just id)
            index_name: Target index name (uses default if not provided)
        
        Returns:
            List of deletion results
        """
        try:
            if not documents:
                logger.warning("No documents provided for deletion")
                return []
            
            client = self.search_client
            if index_name and index_name != self.index_name:
                client = SearchClient(
                    endpoint=self.endpoint,
                    index_name=index_name,
                    credential=self.credential,
                    api_version=self.api_version
                )
            
            # Add @search.action to each document
            for doc in documents:
                doc['@search.action'] = 'delete'
            
            result = client.upload_documents(documents=documents)
            logger.info(f"Successfully deleted {len(documents)} documents")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to delete documents: {str(e)}")
            raise AzureSearchError(f"Document deletion failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def search(
        self,
        query: str,
        search_fields: Optional[List[str]] = None,
        select: Optional[List[str]] = None,
        top: int = 50,
        skip: int = 0,
        filter_expression: Optional[str] = None,
        order_by: Optional[List[str]] = None,
        facets: Optional[List[str]] = None,
        highlight_fields: Optional[List[str]] = None,
        search_mode: str = "any",
        include_total_count: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Perform a text search in the index.
        
        Args:
            query: Search query string
            search_fields: Fields to search in
            select: Fields to return
            top: Number of results to return
            skip: Number of results to skip
            filter_expression: OData filter expression
            order_by: Fields to order results by
            facets: Fields to facet on
            highlight_fields: Fields to highlight matches in
            search_mode: Search mode ('any' or 'all')
            include_total_count: Whether to include total result count
            **kwargs: Additional search parameters
        
        Returns:
            Dictionary with search results and metadata
        """
        try:
            results = self.search_client.search(
                search_text=query,
                search_fields=search_fields,
                select=select,
                top=top,
                skip=skip,
                filter=filter_expression,
                order_by=order_by,
                facets=facets,
                highlight_fields=highlight_fields,
                search_mode=search_mode,
                include_total_count=include_total_count,
                **kwargs
            )
            
            # Convert results to list and extract metadata
            documents = list(results)
            
            search_results = {
                'documents': documents,
                'count': len(documents)
            }
            
            # Add total count if requested
            if include_total_count and hasattr(results, 'get_count'):
                try:
                    search_results['total_count'] = results.get_count()
                except:
                    pass
            
            logger.info(f"Search completed: {len(documents)} results for query '{query}'")
            return search_results
            
        except Exception as e:
            logger.error(f"Search failed for query '{query}': {str(e)}")
            raise AzureSearchError(f"Search operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def vector_search(
        self,
        vector: List[float],
        vector_fields: Optional[List[str]] = None,
        top: int = 50,
        select: Optional[List[str]] = None,
        filter_expression: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Perform a vector search in the index.
        
        Args:
            vector: Query vector (embedding)
            vector_fields: Vector fields to search in
            top: Number of results to return
            select: Fields to return
            filter_expression: OData filter expression
            **kwargs: Additional search parameters
        
        Returns:
            Dictionary with search results and metadata
        """
        try:
            if vector_fields is None:
                vector_fields = ["content_vector"]
            
            vector_queries = [
                VectorizedQuery(
                    vector=vector,
                    k_nearest_neighbors=top,
                    fields=",".join(vector_fields)
                )
            ]
            
            results = self.search_client.search(
                search_text=None,
                vector_queries=vector_queries,
                select=select,
                top=top,
                filter=filter_expression,
                **kwargs
            )
            
            documents = list(results)
            
            search_results = {
                'documents': documents,
                'count': len(documents)
            }
            
            logger.info(f"Vector search completed: {len(documents)} results")
            return search_results
            
        except Exception as e:
            logger.error(f"Vector search failed: {str(e)}")
            raise AzureSearchError(f"Vector search operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def hybrid_search(
        self,
        query: str,
        vector: List[float],
        search_fields: Optional[List[str]] = None,
        vector_fields: Optional[List[str]] = None,
        select: Optional[List[str]] = None,
        top: int = 50,
        filter_expression: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Perform a hybrid search (text + vector) in the index.
        
        Args:
            query: Search query string
            vector: Query vector (embedding)
            search_fields: Text fields to search in
            vector_fields: Vector fields to search in
            select: Fields to return
            top: Number of results to return
            filter_expression: OData filter expression
            **kwargs: Additional search parameters
        
        Returns:
            Dictionary with search results and metadata
        """
        try:
            if vector_fields is None:
                vector_fields = ["content_vector"]
            
            vector_queries = [
                VectorizedQuery(
                    vector=vector,
                    k_nearest_neighbors=top,
                    fields=",".join(vector_fields)
                )
            ]
            
            results = self.search_client.search(
                search_text=query,
                vector_queries=vector_queries,
                search_fields=search_fields,
                select=select,
                top=top,
                filter=filter_expression,
                **kwargs
            )
            
            documents = list(results)
            
            search_results = {
                'documents': documents,
                'count': len(documents)
            }
            
            logger.info(f"Hybrid search completed: {len(documents)} results for query '{query}'")
            return search_results
            
        except Exception as e:
            logger.error(f"Hybrid search failed for query '{query}': {str(e)}")
            raise AzureSearchError(f"Hybrid search operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def get_document_count(self, index_name: Optional[str] = None) -> int:
        """
        Get the number of documents in the index.
        
        Args:
            index_name: Index name (uses default if not provided)
        
        Returns:
            Number of documents in the index
        """
        try:
            client = self.search_client
            if index_name and index_name != self.index_name:
                client = SearchClient(
                    endpoint=self.endpoint,
                    index_name=index_name,
                    credential=self.credential,
                    api_version=self.api_version
                )
            
            result = client.get_document_count()
            logger.debug(f"Document count in index: {result}")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get document count: {str(e)}")
            raise AzureSearchError(f"Document count operation failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def get_document(
        self,
        key: str,
        selected_fields: Optional[List[str]] = None,
        index_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get a specific document by key.
        
        Args:
            key: Document key/ID
            selected_fields: Specific fields to retrieve
            index_name: Index name (uses default if not provided)
        
        Returns:
            Document dictionary
        """
        try:
            client = self.search_client
            if index_name and index_name != self.index_name:
                client = SearchClient(
                    endpoint=self.endpoint,
                    index_name=index_name,
                    credential=self.credential,
                    api_version=self.api_version
                )
            
            result = client.get_document(key=key, selected_fields=selected_fields)
            logger.debug(f"Retrieved document with key: {key}")
            
            return result
            
        except ResourceNotFoundError:
            logger.error(f"Document not found with key: {key}")
            raise AzureSearchError(f"Document not found: {key}")
        except Exception as e:
            logger.error(f"Failed to get document {key}: {str(e)}")
            raise AzureSearchError(f"Get document operation failed: {str(e)}")
    
    def _create_default_fields(self) -> List[SearchField]:
        """Create default field schema for document indexing."""
        return [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SearchableField(name="title", type=SearchFieldDataType.String),
            SearchableField(name="content", type=SearchFieldDataType.String),
            SimpleField(name="file_path", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="file_type", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="created_date", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
            SimpleField(name="updated_date", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,  # Default for text-embedding-ada-002
                vector_search_profile_name="default"
            ),
            SearchableField(name="metadata", type=SearchFieldDataType.String)
        ]
    
    def _create_default_vector_search(self) -> VectorSearch:
        """Create default vector search configuration."""
        return VectorSearch(
            algorithms=[
                HnswAlgorithmConfiguration(name="default")
            ],
            profiles=[
                VectorSearchProfile(
                    name="default",
                    algorithm_configuration_name="default"
                )
            ]
        )
    
    def _create_default_semantic_search(self) -> SemanticSearch:
        """Create default semantic search configuration."""
        return SemanticSearch(
            configurations=[
                SemanticConfiguration(
                    name="default",
                    prioritized_fields=SemanticPrioritizedFields(
                        title_field=SemanticField(field_name="title"),
                        content_fields=[SemanticField(field_name="content")],
                        keywords_fields=[SemanticField(field_name="metadata")]
                    )
                )
            ]
        )
    
    def close(self) -> None:
        """Close search client connections."""
        if self._search_client:
            self._search_client.close()
        if self._index_client:
            self._index_client.close()
        logger.info("Closed Azure Search client connections")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Convenience functions for quick search operations
def create_search_client(
    endpoint: Optional[str] = None,
    index_name: Optional[str] = None
) -> AzureSearchClient:
    """
    Create an Azure AI Search client with default configuration.
    
    Args:
        endpoint: Search service endpoint URL
        index_name: Default index name to use
    
    Returns:
        Configured AzureSearchClient instance
    """
    return AzureSearchClient(
        endpoint=endpoint,
        index_name=index_name
    )


def quick_search(
    query: str,
    top: int = 10,
    endpoint: Optional[str] = None,
    index_name: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Perform a quick text search.
    
    Args:
        query: Search query string
        top: Number of results to return
        endpoint: Search service endpoint URL
        index_name: Index name to search
    
    Returns:
        List of search result documents
    """
    with create_search_client(endpoint=endpoint, index_name=index_name) as client:
        results = client.search(query, top=top)
        return results['documents']


def quick_vector_search(
    vector: List[float],
    top: int = 10,
    endpoint: Optional[str] = None,
    index_name: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Perform a quick vector search.
    
    Args:
        vector: Query vector (embedding)
        top: Number of results to return
        endpoint: Search service endpoint URL
        index_name: Index name to search
    
    Returns:
        List of search result documents
    """
    with create_search_client(endpoint=endpoint, index_name=index_name) as client:
        results = client.vector_search(vector, top=top)
        return results['documents']

"""
Azure OpenAI Client

Provides a comprehensive interface for Azure OpenAI services using DefaultAzureCredential.
Supports chat completions, embeddings, and streaming with token management and retry logic.
"""
import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Union, AsyncGenerator, Generator
from datetime import datetime, timedelta

from azure.identity import DefaultAzureCredential
from openai import AzureOpenAI, AsyncAzureOpenAI
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from openai.types import CreateEmbeddingResponse

from config.settings import (
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_VERSION,
    AZURE_OPENAI_CHAT_MODEL,
    AZURE_OPENAI_EMBEDDING_MODEL,
    AZURE_OPENAI_MAX_TOKENS,
    AZURE_OPENAI_TEMPERATURE,
    OPENAI_TOKEN_REFRESH_BUFFER
)
from misc.retry_helper import retry_sync, retry_async, AZURE_RETRY_CONFIG

logger = logging.getLogger(__name__)


class AzureOpenAIError(Exception):
    """Base exception for Azure OpenAI operations."""
    pass


class TokenManager:
    """Manages Azure tokens for OpenAI API calls."""
    
    def __init__(self, credential: DefaultAzureCredential):
        self.credential = credential
        self._token = None
        self._token_expiry = None
        self._scope = "https://cognitiveservices.azure.com/.default"
    
    def get_token(self) -> str:
        """Get current valid token, refreshing if necessary."""
        current_time = datetime.now()
        
        # Check if we need to refresh the token
        if (self._token is None or 
            self._token_expiry is None or 
            current_time >= self._token_expiry - timedelta(seconds=OPENAI_TOKEN_REFRESH_BUFFER)):
            
            self._refresh_token()
        
        return self._token
    
    def _refresh_token(self):
        """Refresh the Azure token."""
        try:
            token_info = self.credential.get_token(self._scope)
            self._token = token_info.token
            self._token_expiry = datetime.fromtimestamp(token_info.expires_on)
            
            logger.debug(f"Token refreshed, expires at: {self._token_expiry}")
            
        except Exception as e:
            logger.error(f"Failed to refresh Azure token: {str(e)}")
            raise AzureOpenAIError(f"Token refresh failed: {str(e)}")


class AzureOpenAIClient:
    """
    Azure OpenAI client with DefaultAzureCredential and comprehensive features.
    
    This client handles:
    - Authentication using DefaultAzureCredential (works locally and in cloud)
    - Automatic token refresh
    - Chat completions (sync and async)
    - Text embeddings
    - Streaming responses
    - Retry logic with exponential backoff
    """
    
    def __init__(
        self,
        endpoint: Optional[str] = None,
        api_version: Optional[str] = None,
        credential: Optional[DefaultAzureCredential] = None,
        default_chat_model: Optional[str] = None,
        default_embedding_model: Optional[str] = None
    ):
        """
        Initialize Azure OpenAI client.
        
        Args:
            endpoint: Azure OpenAI endpoint URL
            api_version: API version to use
            credential: Azure credential (creates new if not provided)
            default_chat_model: Default model for chat completions
            default_embedding_model: Default model for embeddings
        """
        self.endpoint = endpoint or AZURE_OPENAI_ENDPOINT
        self.api_version = api_version or AZURE_OPENAI_API_VERSION
        self.credential = credential or DefaultAzureCredential()
        self.default_chat_model = default_chat_model or AZURE_OPENAI_CHAT_MODEL
        self.default_embedding_model = default_embedding_model or AZURE_OPENAI_EMBEDDING_MODEL
        
        if not self.endpoint:
            raise ValueError("Azure OpenAI endpoint must be provided")
        
        # Initialize token manager
        self.token_manager = TokenManager(self.credential)
        
        # Initialize OpenAI clients (lazy initialization)
        self._sync_client = None
        self._async_client = None
        
        logger.info(f"Initialized Azure OpenAI client for endpoint: {self.endpoint}")
    
    @property
    def sync_client(self) -> AzureOpenAI:
        """Lazy initialization of synchronous OpenAI client."""
        if self._sync_client is None:
            self._sync_client = AzureOpenAI(
                azure_endpoint=self.endpoint,
                api_version=self.api_version,
                api_key=self.token_manager.get_token()
            )
        else:
            # Update token for existing client
            self._sync_client.api_key = self.token_manager.get_token()
        
        return self._sync_client
    
    @property
    def async_client(self) -> AsyncAzureOpenAI:
        """Lazy initialization of asynchronous OpenAI client."""
        if self._async_client is None:
            self._async_client = AsyncAzureOpenAI(
                azure_endpoint=self.endpoint,
                api_version=self.api_version,
                api_key=self.token_manager.get_token()
            )
        else:
            # Update token for existing client
            self._async_client.api_key = self.token_manager.get_token()
        
        return self._async_client
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        stream: bool = False,
        **kwargs
    ) -> Union[ChatCompletion, Generator[ChatCompletionChunk, None, None]]:
        """
        Create a chat completion.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model to use (uses default if not provided)
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            stream: Whether to stream the response
            **kwargs: Additional parameters for the API call
        
        Returns:
            ChatCompletion object or generator for streaming responses
        """
        try:
            model = model or self.default_chat_model
            max_tokens = max_tokens or AZURE_OPENAI_MAX_TOKENS
            temperature = temperature if temperature is not None else AZURE_OPENAI_TEMPERATURE
            
            response = self.sync_client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                stream=stream,
                **kwargs
            )
            
            if not stream:
                logger.info(f"Chat completion successful with model: {model}")
                logger.debug(f"Usage: {response.usage}")
            
            return response
            
        except Exception as e:
            logger.error(f"Chat completion failed: {str(e)}")
            raise AzureOpenAIError(f"Chat completion failed: {str(e)}")
    
    @retry_async(AZURE_RETRY_CONFIG)
    async def async_chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        stream: bool = False,
        **kwargs
    ) -> Union[ChatCompletion, AsyncGenerator[ChatCompletionChunk, None]]:
        """
        Create an async chat completion.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model to use (uses default if not provided)
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            stream: Whether to stream the response
            **kwargs: Additional parameters for the API call
        
        Returns:
            ChatCompletion object or async generator for streaming responses
        """
        try:
            model = model or self.default_chat_model
            max_tokens = max_tokens or AZURE_OPENAI_MAX_TOKENS
            temperature = temperature if temperature is not None else AZURE_OPENAI_TEMPERATURE
            
            response = await self.async_client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                stream=stream,
                **kwargs
            )
            
            if not stream:
                logger.info(f"Async chat completion successful with model: {model}")
                logger.debug(f"Usage: {response.usage}")
            
            return response
            
        except Exception as e:
            logger.error(f"Async chat completion failed: {str(e)}")
            raise AzureOpenAIError(f"Async chat completion failed: {str(e)}")
    
    @retry_sync(AZURE_RETRY_CONFIG)
    def create_embedding(
        self,
        text: Union[str, List[str]],
        model: Optional[str] = None,
        **kwargs
    ) -> CreateEmbeddingResponse:
        """
        Create text embeddings.
        
        Args:
            text: Text string or list of strings to embed
            model: Embedding model to use (uses default if not provided)
            **kwargs: Additional parameters for the API call
        
        Returns:
            CreateEmbeddingResponse with embedding data
        """
        try:
            model = model or self.default_embedding_model
            
            # Ensure input is a list
            if isinstance(text, str):
                input_text = [text]
            else:
                input_text = text
            
            response = self.sync_client.embeddings.create(
                model=model,
                input=input_text,
                **kwargs
            )
            
            logger.info(f"Created embeddings for {len(input_text)} texts using model: {model}")
            logger.debug(f"Usage: {response.usage}")
            
            return response
            
        except Exception as e:
            logger.error(f"Embedding creation failed: {str(e)}")
            raise AzureOpenAIError(f"Embedding creation failed: {str(e)}")
    
    @retry_async(AZURE_RETRY_CONFIG)
    async def async_create_embedding(
        self,
        text: Union[str, List[str]],
        model: Optional[str] = None,
        **kwargs
    ) -> CreateEmbeddingResponse:
        """
        Create text embeddings asynchronously.
        
        Args:
            text: Text string or list of strings to embed
            model: Embedding model to use (uses default if not provided)
            **kwargs: Additional parameters for the API call
        
        Returns:
            CreateEmbeddingResponse with embedding data
        """
        try:
            model = model or self.default_embedding_model
            
            # Ensure input is a list
            if isinstance(text, str):
                input_text = [text]
            else:
                input_text = text
            
            response = await self.async_client.embeddings.create(
                model=model,
                input=input_text,
                **kwargs
            )
            
            logger.info(f"Created async embeddings for {len(input_text)} texts using model: {model}")
            logger.debug(f"Usage: {response.usage}")
            
            return response
            
        except Exception as e:
            logger.error(f"Async embedding creation failed: {str(e)}")
            raise AzureOpenAIError(f"Async embedding creation failed: {str(e)}")
    
    def extract_content(self, response: ChatCompletion) -> str:
        """
        Extract content from chat completion response.
        
        Args:
            response: ChatCompletion response
        
        Returns:
            Extracted content string
        """
        if response.choices and response.choices[0].message:
            return response.choices[0].message.content or ""
        return ""
    
    def extract_embeddings(self, response: CreateEmbeddingResponse) -> List[List[float]]:
        """
        Extract embedding vectors from embedding response.
        
        Args:
            response: CreateEmbeddingResponse
        
        Returns:
            List of embedding vectors
        """
        return [item.embedding for item in response.data]
    
    def count_tokens(self, text: str, model: Optional[str] = None) -> int:
        """
        Estimate token count for text (approximate).
        
        Args:
            text: Text to count tokens for
            model: Model to estimate for (affects tokenization)
        
        Returns:
            Estimated token count
        """
        # Simple approximation: ~4 characters per token for GPT models
        # For more accurate counting, consider using tiktoken library
        return len(text) // 4
    
    def format_messages(
        self,
        system_prompt: Optional[str] = None,
        user_message: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> List[Dict[str, str]]:
        """
        Format messages for chat completion.
        
        Args:
            system_prompt: System prompt (optional)
            user_message: User message (optional)
            conversation_history: Previous conversation messages
        
        Returns:
            Formatted messages list
        """
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        if conversation_history:
            messages.extend(conversation_history)
        
        if user_message:
            messages.append({"role": "user", "content": user_message})
        
        return messages
    
    async def stream_chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """
        Stream chat completion responses.
        
        Args:
            messages: List of message dictionaries
            model: Model to use
            **kwargs: Additional parameters
        
        Yields:
            Content chunks as they arrive
        """
        try:
            stream = await self.async_chat_completion(
                messages=messages,
                model=model,
                stream=True,
                **kwargs
            )
            
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
                    
        except Exception as e:
            logger.error(f"Stream chat completion failed: {str(e)}")
            raise AzureOpenAIError(f"Stream chat completion failed: {str(e)}")
    
    def close(self):
        """Close client connections."""
        if self._sync_client:
            self._sync_client.close()
        if self._async_client:
            # Note: AsyncAzureOpenAI doesn't have a close method in current version
            pass
        logger.info("Closed Azure OpenAI client connections")
    
    async def aclose(self):
        """Close async client connections."""
        if self._async_client:
            await self._async_client.close()
        logger.info("Closed async Azure OpenAI client connections")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.aclose()


# Convenience functions for quick operations
def create_openai_client(
    endpoint: Optional[str] = None,
    api_version: Optional[str] = None
) -> AzureOpenAIClient:
    """
    Create an Azure OpenAI client with default configuration.
    
    Args:
        endpoint: Azure OpenAI endpoint URL
        api_version: API version to use
    
    Returns:
        Configured AzureOpenAIClient instance
    """
    return AzureOpenAIClient(
        endpoint=endpoint,
        api_version=api_version
    )


def quick_chat(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None
) -> str:
    """
    Quick chat completion for simple prompts.
    
    Args:
        prompt: User prompt
        system_prompt: System prompt (optional)
        model: Model to use (optional)
    
    Returns:
        Response content
    """
    with create_openai_client() as client:
        messages = client.format_messages(
            system_prompt=system_prompt,
            user_message=prompt
        )
        response = client.chat_completion(messages, model=model)
        return client.extract_content(response)


async def async_quick_chat(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None
) -> str:
    """
    Async quick chat completion for simple prompts.
    
    Args:
        prompt: User prompt
        system_prompt: System prompt (optional)
        model: Model to use (optional)
    
    Returns:
        Response content
    """
    async with create_openai_client() as client:
        messages = client.format_messages(
            system_prompt=system_prompt,
            user_message=prompt
        )
        response = await client.async_chat_completion(messages, model=model)
        return client.extract_content(response)

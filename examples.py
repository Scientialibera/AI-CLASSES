"""
Example usage of AI Classes - Azure AI workload components

This script demonstrates how to use the various Azure clients and helpers
with best practices including DefaultAzureCredential and proper error handling.
"""
import asyncio
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Import clients
from clients.azure.azure_blob_client import create_blob_client
from clients.azure.azure_openai_client import create_openai_client, quick_chat
from clients.azure.azure_redis import create_redis_client
from clients.azure.azure_search_client import create_search_client

# Import helpers
from misc.chunking_helper import chunk_document
from misc.retry_helper import retry_sync, AZURE_RETRY_CONFIG


def example_blob_storage():
    """Example: Azure Blob Storage operations"""
    print("\n=== Azure Blob Storage Example ===")
    
    with create_blob_client() as blob_client:
        # Create container if it doesn't exist
        blob_client.create_container_if_not_exists()
        
        # Upload some test data
        test_data = {
            "message": "Hello from AI Classes!",
            "timestamp": "2025-01-15T10:30:00Z",
            "user_id": "user123"
        }
        
        blob_client.upload_blob(
            "test-data.json", 
            str(test_data), 
            content_type="application/json"
        )
        
        # List blobs
        blobs = blob_client.list_blobs()
        print(f"Found {len(blobs)} blobs in container")
        
        # Download the data back
        downloaded = blob_client.download_blob("test-data.json", encoding="utf-8")
        print(f"Downloaded: {downloaded}")
        
        # Clean up
        blob_client.delete_blob("test-data.json")
        print("✅ Blob storage example completed")


def example_openai():
    """Example: Azure OpenAI operations"""
    print("\n=== Azure OpenAI Example ===")
    
    # Quick chat example
    try:
        response = quick_chat(
            "Explain Azure AI in one sentence.",
            system_prompt="You are a helpful Azure expert."
        )
        print(f"Quick chat response: {response}")
    except Exception as e:
        print(f"Quick chat failed: {e}")
    
    # Full client example
    with create_openai_client() as openai_client:
        try:
            # Chat completion
            messages = [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "What are the benefits of using DefaultAzureCredential?"}
            ]
            
            completion = openai_client.chat_completion(messages, max_tokens=200)
            content = openai_client.extract_content(completion)
            print(f"Chat completion: {content[:100]}...")
            
            # Create embeddings
            text_to_embed = "Azure DefaultAzureCredential authentication"
            embedding_response = openai_client.create_embedding(text_to_embed)
            embeddings = openai_client.extract_embeddings(embedding_response)
            print(f"Created embedding vector with {len(embeddings[0])} dimensions")
            
            print("✅ OpenAI example completed")
            
        except Exception as e:
            print(f"OpenAI operations failed: {e}")


def example_redis():
    """Example: Azure Redis operations"""
    print("\n=== Azure Redis Example ===")
    
    try:
        with create_redis_client() as redis_client:
            # Test connection
            if not redis_client.ping():
                print("❌ Redis connection failed")
                return
            
            # Basic operations
            user_data = {
                "name": "John Doe",
                "email": "john@example.com",
                "preferences": {"theme": "dark", "language": "en"}
            }
            
            # Set data with TTL
            redis_client.set("user:123", user_data, ttl=300)  # 5 minutes
            
            # Get data back
            retrieved_data = redis_client.get("user:123")
            print(f"Retrieved user data: {retrieved_data}")
            
            # Hash operations
            redis_client.hset("user:profile:123", {
                "last_login": "2025-01-15T10:30:00Z",
                "login_count": 42
            })
            
            profile = redis_client.hgetall("user:profile:123")
            print(f"User profile: {profile}")
            
            # List operations
            redis_client.lpush("recent:searches", "azure ai", "machine learning", "python")
            searches = redis_client.lrange("recent:searches", 0, 2)
            print(f"Recent searches: {searches}")
            
            # Cleanup
            redis_client.delete("user:123", "user:profile:123", "recent:searches")
            
            print("✅ Redis example completed")
            
    except Exception as e:
        print(f"Redis operations failed: {e}")


def example_search():
    """Example: Azure AI Search operations"""
    print("\n=== Azure AI Search Example ===")
    
    try:
        with create_search_client() as search_client:
            # Create index if it doesn't exist
            if not search_client.index_exists():
                search_client.create_or_update_index()
                print("Created search index")
            
            # Sample documents
            documents = [
                {
                    "id": "doc1",
                    "title": "Introduction to Azure AI",
                    "content": "Azure AI provides comprehensive artificial intelligence services including machine learning, cognitive services, and bot framework.",
                    "file_type": "pdf",
                    "created_date": "2025-01-15T10:00:00Z",
                    "metadata": "azure ai introduction"
                },
                {
                    "id": "doc2", 
                    "title": "DefaultAzureCredential Best Practices",
                    "content": "DefaultAzureCredential is a credential chain that tries multiple authentication methods. It works seamlessly in local development and cloud environments.",
                    "file_type": "docx",
                    "created_date": "2025-01-15T11:00:00Z", 
                    "metadata": "authentication best practices"
                }
            ]
            
            # Upload documents
            upload_results = search_client.upload_documents(documents)
            print(f"Uploaded {len(upload_results)} documents")
            
            # Wait a moment for indexing
            import time
            time.sleep(2)
            
            # Text search
            search_results = search_client.search("Azure AI", top=5)
            print(f"Text search found {search_results['count']} results")
            
            for doc in search_results['documents']:
                print(f"  - {doc.get('title', 'No title')}: {doc.get('content', '')[:50]}...")
            
            # Get document count
            count = search_client.get_document_count()
            print(f"Total documents in index: {count}")
            
            print("✅ Search example completed")
            
    except Exception as e:
        print(f"Search operations failed: {e}")


def example_chunking():
    """Example: Document chunking helper"""
    print("\n=== Document Chunking Example ===")
    
    # Sample document content
    sample_pdf_content = """
    PAGE 1:
    This is the introduction to our research paper about machine learning applications in healthcare.
    We will explore various algorithms and their effectiveness.
    
    PAGE 2:
    Machine learning has shown promising results in medical diagnosis.
    Neural networks can identify patterns in medical images with high accuracy.
    
    PAGE 3:
    Our study involved 1000 patients across multiple hospitals.
    The results show 95% accuracy in detecting anomalies.
    """
    
    # Chunk the document
    chunks = chunk_document(
        text=sample_pdf_content,
        file_type="application/pdf", 
        title="healthcare_ml_paper"
    )
    
    print(f"Created {len(chunks)} chunks from PDF content")
    
    for i, chunk in enumerate(chunks):
        print(f"Chunk {i+1}: {chunk['title_chunk']}")
        print(f"Content preview: {chunk['text'][:100]}...")
        print()
    
    print("✅ Chunking example completed")


@retry_sync(AZURE_RETRY_CONFIG)
def example_with_retry():
    """Example: Using retry decorator"""
    print("\n=== Retry Logic Example ===")
    
    # This function will automatically retry on failures
    import random
    
    if random.random() < 0.7:  # 70% chance of failure for demo
        raise ConnectionError("Simulated network failure")
    
    print("Operation succeeded after retries!")
    return "Success"


async def example_async_operations():
    """Example: Async operations with Azure OpenAI"""
    print("\n=== Async Operations Example ===")
    
    try:
        async with create_openai_client() as openai_client:
            # Async chat completion
            messages = [
                {"role": "user", "content": "Count to 5 slowly"}
            ]
            
            response = await openai_client.async_chat_completion(messages)
            content = openai_client.extract_content(response)
            print(f"Async chat: {content}")
            
            # Async streaming
            print("Streaming response:")
            async for chunk in openai_client.stream_chat_completion(
                [{"role": "user", "content": "Tell me a short joke"}]
            ):
                print(chunk, end="")
            print()  # New line after streaming
            
        print("✅ Async operations example completed")
        
    except Exception as e:
        print(f"Async operations failed: {e}")


def main():
    """Run all examples"""
    print("🚀 AI Classes - Azure Workload Examples")
    print("=" * 50)
    
    # Run sync examples
    example_blob_storage()
    example_openai()
    example_redis()
    example_search()
    example_chunking()
    
    # Retry example
    try:
        result = example_with_retry()
        print(f"✅ Retry example: {result}")
    except Exception as e:
        print(f"❌ Retry example failed: {e}")
    
    # Run async examples
    asyncio.run(example_async_operations())
    
    print("\n🎉 All examples completed!")
    print("\nNext steps:")
    print("1. Set your environment variables in .env or system")
    print("2. Ensure you have the required Azure resources provisioned")
    print("3. Run: pip install -r requirements.txt")
    print("4. Customize the examples for your use case")


if __name__ == "__main__":
    main()

"""
Test script for Azure AI workload clients (except Redis).

This script tests:
- AzureBlobClient: upload, download, list, delete
- AzureOpenAIClient: chat completion, embedding
- AzureSearchClient: index creation, document upload, text search, vector search

Set environment variables or .env file before running.
"""
import logging
from pathlib import Path

from clients.azure.azure_blob_client import AzureBlobClient
from clients.azure.azure_openai_client import AzureOpenAIClient
from clients.azure.azure_search_client import AzureSearchClient

logging.basicConfig(level=logging.INFO)


def test_blob_client():
    print("\n--- Testing AzureBlobClient ---")
    with AzureBlobClient() as blob_client:
        # Create container if not exists
        blob_client.create_container_if_not_exists()
        # Upload a text blob
        blob_name = "test_blob.txt"
        upload_result = blob_client.upload_blob(blob_name, "Hello Azure Blob Storage!")
        print(f"Uploaded blob: {upload_result}")
        # List blobs
        blobs = blob_client.list_blobs()
        print(f"Blobs in container: {[b['name'] for b in blobs]}")
        # Download blob
        content = blob_client.download_blob(blob_name, encoding="utf-8")
        print(f"Downloaded content: {content}")
        # Delete blob
        deleted = blob_client.delete_blob(blob_name)
        print(f"Deleted blob: {deleted}")


def test_openai_client():
    print("\n--- Testing AzureOpenAIClient ---")
    with AzureOpenAIClient() as openai_client:
        # Chat completion
        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "What is Azure?"}
        ]
        response = openai_client.chat_completion(messages)
        print(f"Chat completion: {openai_client.extract_content(response)}")
        # Embedding
        embedding_response = openai_client.create_embedding(["Azure AI", "Blob Storage"])
        vectors = openai_client.extract_embeddings(embedding_response)
        print(f"Embeddings: {vectors}")


def test_search_client():
    print("\n--- Testing AzureSearchClient ---")
    with AzureSearchClient() as search_client:
        # Create index (if not exists)
        search_client.create_or_update_index()
        # Upload a document
        doc = {
            "id": "1",
            "title": "Azure AI Overview",
            "content": "Azure AI provides powerful cloud-based AI services.",
            "content_vector": [0.1] * 1536,
            "metadata": "test"
        }
        upload_result = search_client.upload_documents([doc])
        print(f"Uploaded document: {upload_result}")
        # Text search
        print(f"Text search results: {[d['title'] for d in results['documents']]}")
        # Vector search
        vector_results = search_client.vector_search([0.1] * 1536, top=3)
        print(f"Vector search results: {[d['title'] for d in vector_results['documents']]}")
        # Delete document
        search_client.delete_documents([{"id": "1"}])
        print("Deleted test document.")


def main():
    test_blob_client()
    test_openai_client()
    test_search_client()
    print("\nAll tests completed.")


if __name__ == "__main__":
    main()

import asyncio
from typing import List, Dict, Any, Optional
import httpx
from .config import settings
from .chunking_utils import CodeChunker

class EmbeddingGenerator:
    def __init__(self):
        self.base_url = settings.ollama_base_url.rstrip('/')
        self.model = settings.default_embedding_model
        self.chunker = CodeChunker()
        self.client = httpx.AsyncClient(timeout=60.0)

    async def generate_embedding(self, text: str, model: Optional[str] = None) -> Optional[List[float]]:
        """
        Generate embedding for text using Ollama.

        Args:
            text: Text to embed
            model: Model to use (optional, uses default if not specified)

        Returns:
            Embedding vector or None if failed
        """
        model = model or self.model

        payload = {
            "model": model,
            "prompt": text,
            "stream": False
        }

        try:
            response = await self.client.post(
                f"{self.base_url}/api/embeddings",
                json=payload
            )
            response.raise_for_status()
            data = response.json()

            # Ollama returns embeddings in different formats depending on model
            if "embedding" in data:
                return data["embedding"]
            elif "embeddings" in data and data["embeddings"]:
                return data["embeddings"][0]

        except Exception as e:
            print(f"Error generating embedding: {e}")
            return None

    async def generate_chunk_embeddings(self, chunks: List[Dict[str, Any]],
                                       model: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Generate embeddings for code chunks.

        Args:
            chunks: List of code chunks
            model: Embedding model to use

        Returns:
            Chunks with embeddings added
        """
        tasks = []
        for chunk in chunks:
            content = chunk.get("content", "")
            if content:
                task = self.generate_embedding(content, model)
                tasks.append(task)
            else:
                tasks.append(asyncio.create_task(asyncio.coroutine(lambda: None)()))

        # Execute all embedding generations concurrently
        embeddings = await asyncio.gather(*tasks, return_exceptions=True)

        # Add embeddings to chunks
        for i, chunk in enumerate(chunks):
            embedding = embeddings[i]
            if isinstance(embedding, Exception):
                chunk["embedding"] = None
                chunk["embedding_error"] = str(embedding)
            else:
                chunk["embedding"] = embedding
                chunk["embedding_model"] = model or self.model

        return chunks

    async def generate_file_embeddings(self, file_path: str,
                                      model: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Generate embeddings for all chunks in a file.

        Args:
            file_path: Path to code file
            model: Embedding model to use

        Returns:
            Chunks with embeddings
        """
        chunks = self.chunker.chunk_file(file_path)
        if not chunks:
            return []

        return await self.generate_chunk_embeddings(chunks, model)

    async def generate_repository_embeddings(self, repo_path: str,
                                           model: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
        """
        Generate embeddings for all files in a repository.

        Args:
            repo_path: Path to repository
            model: Embedding model to use

        Returns:
            Dictionary mapping file paths to chunks with embeddings
        """
        chunked_files = self.chunker.chunk_repository(repo_path)
        results = {}

        # Process files concurrently in batches to avoid overwhelming Ollama
        batch_size = 5
        file_paths = list(chunked_files.keys())

        for i in range(0, len(file_paths), batch_size):
            batch_paths = file_paths[i:i + batch_size]
            tasks = []

            for file_path in batch_paths:
                chunks = chunked_files[file_path]
                task = self.generate_chunk_embeddings(chunks, model)
                tasks.append(task)

            batch_results = await asyncio.gather(*tasks)

            for j, file_path in enumerate(batch_paths):
                results[file_path] = batch_results[j]

        return results

    async def check_model_availability(self, model: Optional[str] = None) -> bool:
        """
        Check if the embedding model is available in Ollama.

        Args:
            model: Model name to check

        Returns:
            True if model is available
        """
        model = model or self.model

        try:
            response = await self.client.get(f"{self.base_url}/api/tags")
            response.raise_for_status()
            data = response.json()

            models = data.get("models", [])
            return any(m.get("name") == model for m in models)

        except Exception:
            return False

    async def pull_model(self, model: str) -> bool:
        """
        Pull a model from Ollama registry.

        Args:
            model: Model name to pull

        Returns:
            True if successful
        """
        try:
            response = await self.client.post(
                f"{self.base_url}/api/pull",
                json={"name": model},
                timeout=300.0  # 5 minutes timeout for pulling
            )
            response.raise_for_status()
            return True

        except Exception as e:
            print(f"Error pulling model {model}: {e}")
            return False

    async def ensure_model_available(self, model: Optional[str] = None) -> bool:
        """
        Ensure the embedding model is available, pulling if necessary.

        Args:
            model: Model name

        Returns:
            True if model is available
        """
        model = model or self.model

        if await self.check_model_availability(model):
            return True

        print(f"Model {model} not available, pulling...")
        return await self.pull_model(model)

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

from typing import List, Dict, Any, Optional, Tuple
import uuid
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams
from .config import settings
from .encryption_utils import (
    get_aes_encryption, get_searchable_encryption,
    encrypt_embedding, decrypt_embedding,
    encrypt_embeddings_batch, decrypt_embeddings_batch,
    EncryptionError
)

class QdrantManager:
    def __init__(self, use_encryption: bool = True):
        self.client = QdrantClient(url=settings.qdrant_url)
        self.collection_name = "code_embeddings"
        self.use_encryption = use_encryption and settings.encryption_master_key is not None

        if self.use_encryption:
            self.aes = get_aes_encryption()
            self.searchable_encryption = get_searchable_encryption()
        else:
            self.aes = None
            self.searchable_encryption = None

    async def ensure_collection_exists(self, vector_size: int = 768) -> bool:
        """
        Ensure the embeddings collection exists with proper configuration.

        Args:
            vector_size: Dimension of embedding vectors

        Returns:
            True if collection exists or was created successfully
        """
        try:
            # Check if collection exists
            collections = self.client.get_collections()
            collection_names = [c.name for c in collections.collections]

            if self.collection_name not in collection_names:
                # Create collection
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=vector_size,
                        distance=Distance.COSINE
                    ),
                    optimizers_config=models.OptimizersConfigDiff(
                        indexing_threshold=0  # Index all vectors for better search
                    )
                )
                print(f"Created Qdrant collection: {self.collection_name}")
            else:
                print(f"Collection {self.collection_name} already exists")

            return True

        except Exception as e:
            print(f"Error ensuring collection exists: {e}")
            return False

    async def store_embeddings(self, chunks_with_embeddings: List[Dict[str, Any]],
                              repo_id: str, organization_id: Optional[int] = None) -> List[str]:
        """
        Store embeddings with metadata in Qdrant, with optional encryption.

        Args:
            chunks_with_embeddings: List of chunks with embeddings
            repo_id: Repository identifier
            organization_id: Organization identifier for encryption context

        Returns:
            List of stored point IDs
        """
        points = []
        stored_ids = []

        for chunk in chunks_with_embeddings:
            embedding = chunk.get("embedding")
            if not embedding:
                continue

            # Create unique ID for this chunk
            chunk_id = str(uuid.uuid4())

            # Prepare metadata
            metadata = {
                "repo_id": repo_id,
                "file_path": chunk.get("file_path", ""),
                "chunk_type": chunk.get("chunk_type", ""),
                "language": chunk.get("language", ""),
                "start_line": chunk.get("start_line", 0),
                "end_line": chunk.get("end_line", 0),
                "embedding_model": chunk.get("embedding_model", ""),
                "semantic_type": chunk.get("semantic_type", ""),
                "name": chunk.get("name", ""),
                "use_encryption": self.use_encryption,
            }

            # Add any additional metadata
            if "metadata" in chunk:
                metadata.update(chunk["metadata"])

            # Handle content and embedding based on encryption setting
            if self.use_encryption:
                # Encrypt sensitive content and embedding
                try:
                    # Encrypt the embedding
                    encrypted_embedding = encrypt_embedding(
                        np.array(embedding),
                        organization_id=organization_id,
                        repository_id=repo_id
                    )
                    metadata["encrypted_embedding"] = encrypted_embedding
                    metadata["content"] = ""  # Don't store content in cleartext

                    # Use searchable encryption for vector search
                    searchable_embedding = self.searchable_encryption.encrypt_with_search_index(
                        np.array(embedding),
                        f"embeddings:org_{organization_id}:repo_{repo_id}"
                    )
                    vector_to_store = searchable_embedding["search_index"]  # Use search index for vector

                    # Store encryption metadata
                    metadata["encryption_version"] = encrypted_embedding.get("version", "1.0")
                    metadata["search_enabled"] = True

                except EncryptionError as e:
                    print(f"Failed to encrypt embedding for chunk {chunk_id}: {e}")
                    continue
            else:
                # Store in cleartext (for development/testing)
                metadata["content"] = chunk.get("content", "")
                vector_to_store = embedding

            point = models.PointStruct(
                id=chunk_id,
                vector=vector_to_store,  # This is either the original embedding or search index
                payload=metadata
            )

            points.append(point)
            stored_ids.append(chunk_id)

        if points:
            try:
                self.client.upsert(
                    collection_name=self.collection_name,
                    points=points
                )
                print(f"Stored {len(points)} embeddings in Qdrant (encryption: {self.use_encryption})")
            except Exception as e:
                print(f"Error storing embeddings: {e}")
                return []

        return stored_ids

    async def search_similar(self, query_embedding: List[float],
                           repo_id: Optional[str] = None,
                           organization_id: Optional[int] = None,
                           limit: int = 10,
                           score_threshold: float = 0.0) -> List[Dict[str, Any]]:
        """
        Search for similar embeddings, with support for encrypted data.

        Args:
            query_embedding: Query embedding vector
            repo_id: Filter by repository (optional)
            organization_id: Organization identifier for encryption context
            limit: Maximum number of results
            score_threshold: Minimum similarity score

        Returns:
            List of similar chunks with scores and decrypted data
        """
        try:
            # Prepare filter
            filter_conditions = []
            if repo_id:
                filter_conditions.append(
                    models.FieldCondition(
                        key="repo_id",
                        match=models.MatchValue(value=repo_id)
                    )
                )
            if self.use_encryption:
                filter_conditions.append(
                    models.FieldCondition(
                        key="use_encryption",
                        match=models.MatchValue(value=True)
                    )
                )
            else:
                filter_conditions.append(
                    models.FieldCondition(
                        key="use_encryption",
                        match=models.MatchValue(value=False)
                    )
                )

            query_filter = models.Filter(must=filter_conditions) if filter_conditions else None

            # For encrypted search, we need to search using searchable indexes
            if self.use_encryption and self.searchable_encryption:
                # Get all candidate points first (this is simplified - in production,
                # you'd want to optimize this with better searchable encryption)
                candidates = await self.scroll_chunks(repo_id=repo_id, limit=1000)

                if not candidates:
                    return []

                # Use searchable encryption to find matches
                query_vector = np.array(query_embedding)
                encrypted_candidates = []

                for candidate in candidates:
                    payload = candidate["metadata"]
                    if payload.get("search_enabled") and "encrypted_embedding" in payload:
                        encrypted_candidates.append(payload["encrypted_embedding"])

                if encrypted_candidates:
                    # Search through encrypted embeddings
                    matches = self.searchable_encryption.search_encrypted(
                        query_vector, encrypted_candidates, top_k=limit
                    )

                    results = []
                    for match_idx, distance in matches:
                        candidate = candidates[match_idx]
                        payload = candidate["metadata"]

                        # Decrypt the embedding for the final result
                        try:
                            decrypted_embedding = decrypt_embedding(payload["encrypted_embedding"])
                            payload_copy = payload.copy()
                            payload_copy["content"] = ""  # Content was not stored for encrypted data

                            result = {
                                "id": candidate["id"],
                                "score": 1.0 - distance,  # Convert distance to similarity score
                                "metadata": payload_copy,
                                "embedding": decrypted_embedding.tolist() if hasattr(decrypted_embedding, 'tolist') else decrypted_embedding
                            }
                            results.append(result)

                        except EncryptionError as e:
                            print(f"Failed to decrypt embedding for result {candidate['id']}: {e}")
                            continue

                    return results

            # Fallback to standard search for non-encrypted data
            search_result = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                query_filter=query_filter,
                limit=limit,
                score_threshold=score_threshold
            )

            results = []
            for hit in search_result:
                payload = hit.payload

                # Handle encrypted content if present
                if payload.get("use_encryption") and "encrypted_embedding" in payload:
                    try:
                        # Decrypt content if it was stored (it shouldn't be for encrypted data)
                        if payload.get("content"):
                            payload = payload.copy()
                            # Note: In a fully encrypted system, content should not be stored
                            # This is for backward compatibility during migration
                    except EncryptionError as e:
                        print(f"Failed to decrypt content for result {hit.id}: {e}")
                        continue

                result = {
                    "id": hit.id,
                    "score": hit.score,
                    "metadata": payload
                }
                results.append(result)

            return results

        except Exception as e:
            print(f"Error searching embeddings: {e}")
            return []

    async def delete_repository_embeddings(self, repo_id: str) -> bool:
        """
        Delete all embeddings for a repository.

        Args:
            repo_id: Repository identifier

        Returns:
            True if successful
        """
        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="repo_id",
                                match=models.MatchValue(value=repo_id)
                            )
                        ]
                    )
                )
            )
            print(f"Deleted embeddings for repository: {repo_id}")
            return True

        except Exception as e:
            print(f"Error deleting repository embeddings: {e}")
            return False

    async def get_collection_stats(self) -> Dict[str, Any]:
        """
        Get collection statistics.

        Returns:
            Collection statistics
        """
        try:
            collection_info = self.client.get_collection(self.collection_name)
            return {
                "collection_name": self.collection_name,
                "vector_count": collection_info.points_count,
                "vector_size": collection_info.config.params.vectors.size,
                "distance": collection_info.config.params.vectors.distance
            }
        except Exception as e:
            print(f"Error getting collection stats: {e}")
            return {}

    async def scroll_chunks(self, repo_id: Optional[str] = None,
                           limit: int = 100) -> List[Dict[str, Any]]:
        """
        Scroll through chunks in the collection.

        Args:
            repo_id: Filter by repository (optional)
            limit: Maximum number of chunks to return

        Returns:
            List of chunks
        """
        try:
            query_filter = None
            if repo_id:
                query_filter = models.Filter(
                    must=[
                        models.FieldCondition(
                            key="repo_id",
                            match=models.MatchValue(value=repo_id)
                        )
                    ]
                )

            scroll_result = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=limit
            )

            chunks = []
            for point in scroll_result[0]:  # points are in the first element
                chunks.append({
                    "id": point.id,
                    "metadata": point.payload
                })

            return chunks

        except Exception as e:
            print(f"Error scrolling chunks: {e}")
            return []

    async def update_chunk_metadata(self, chunk_id: str,
                                   metadata_updates: Dict[str, Any]) -> bool:
        """
        Update metadata for a specific chunk.

        Args:
            chunk_id: Chunk ID
            metadata_updates: Metadata fields to update

        Returns:
            True if successful
        """
        try:
            self.client.set_payload(
                collection_name=self.collection_name,
                payload=metadata_updates,
                points=[chunk_id]
            )
            return True

        except Exception as e:
            print(f"Error updating chunk metadata: {e}")
            return False

    async def delete_file_chunks(self, repo_id: str, file_path: str) -> bool:
        """
        Delete all chunks for a specific file in a repository.

        Args:
            repo_id: Repository identifier
            file_path: Path to the file

        Returns:
            True if successful
        """
        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="repo_id",
                                match=models.MatchValue(value=repo_id)
                            ),
                            models.FieldCondition(
                                key="file_path",
                                match=models.MatchValue(value=file_path)
                            )
                        ]
                    )
                )
            )
            print(f"Deleted chunks for file: {repo_id}/{file_path}")
            return True

        except Exception as e:
            print(f"Error deleting file chunks: {e}")
            return False

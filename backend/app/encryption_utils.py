"""
Encryption utilities for secure data handling in TalkToGitLab.

This module provides encryption/decryption capabilities for sensitive data,
particularly embeddings and other AI-generated content that contains
potentially sensitive code information.
"""

import os
import base64
import hashlib
import secrets
from typing import Optional, Dict, Any, Union
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import padding
from cryptography.exceptions import InvalidKey, InvalidTag
import numpy as np
import json
from functools import lru_cache

from .config import settings


class EncryptionError(Exception):
    """Custom exception for encryption-related errors."""
    pass


class KeyManager:
    """Manages encryption keys for different data types and organizations."""

    def __init__(self, master_key: Optional[str] = None):
        """
        Initialize key manager with master key.

        Args:
            master_key: Base64-encoded master key. If None, uses environment variable.
        """
        self.master_key = master_key or settings.encryption_master_key
        if not self.master_key:
            raise EncryptionError("Master encryption key not configured")

        # Decode master key
        try:
            self._master_key_bytes = base64.b64decode(self.master_key)
        except Exception as e:
            raise EncryptionError(f"Invalid master key format: {e}")

        # Cache for derived keys
        self._key_cache = {}

    def _derive_key(self, context: str, salt: Optional[bytes] = None) -> bytes:
        """
        Derive a key from master key using context-specific salt.

        Args:
            context: Context string (e.g., "embeddings:org_123")
            salt: Optional salt bytes, generated if not provided

        Returns:
            Derived 32-byte key
        """
        if not salt:
            # Generate deterministic salt from context
            salt = hashlib.sha256(context.encode()).digest()[:16]

        # Use PBKDF2 to derive key
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )

        return kdf.derive(self._master_key_bytes)

    @lru_cache(maxsize=1000)
    def get_key(self, context: str) -> bytes:
        """
        Get or derive encryption key for a specific context.

        Args:
            context: Context identifier (e.g., "embeddings:org_123:repo_456")

        Returns:
            32-byte encryption key
        """
        cache_key = context
        if cache_key not in self._key_cache:
            self._key_cache[cache_key] = self._derive_key(context)

        return self._key_cache[cache_key]

    def rotate_key(self, old_context: str, new_context: str) -> bool:
        """
        Rotate encryption key for a context.

        Args:
            old_context: Old context identifier
            new_context: New context identifier

        Returns:
            True if rotation successful
        """
        # Clear cached keys to force re-derivation
        if old_context in self._key_cache:
            del self._key_cache[old_context]

        # Pre-warm new key
        self.get_key(new_context)
        return True

    def get_context_key(self, organization_id: Optional[int] = None,
                       repository_id: Optional[str] = None,
                       data_type: str = "embeddings") -> str:
        """
        Generate context key for encryption.

        Args:
            organization_id: Organization identifier
            repository_id: Repository identifier
            data_type: Type of data being encrypted

        Returns:
            Context string for key derivation
        """
        parts = [data_type]

        if organization_id:
            parts.append(f"org_{organization_id}")

        if repository_id:
            parts.append(f"repo_{repository_id}")

        return ":".join(parts)


class AESEncryption:
    """AES encryption/decryption utilities using GCM mode for authenticated encryption."""

    def __init__(self, key_manager: KeyManager):
        """
        Initialize AES encryption with key manager.

        Args:
            key_manager: KeyManager instance for key retrieval
        """
        self.key_manager = key_manager

    def encrypt(self, data: Union[str, bytes, np.ndarray, list],
                context: str) -> Dict[str, Any]:
        """
        Encrypt data using AES-GCM.

        Args:
            data: Data to encrypt (string, bytes, numpy array, or list)
            context: Context for key derivation

        Returns:
            Dictionary with encrypted data and metadata
        """
        try:
            # Get encryption key
            key = self.key_manager.get_key(context)

            # Convert data to bytes
            if isinstance(data, np.ndarray):
                # Convert numpy array to bytes
                data_bytes = data.tobytes()
                data_type = "numpy"
                shape = data.shape
                dtype = str(data.dtype)
            elif isinstance(data, list):
                # Convert list to JSON string then bytes
                data_bytes = json.dumps(data).encode('utf-8')
                data_type = "json_list"
                shape = None
                dtype = None
            elif isinstance(data, str):
                data_bytes = data.encode('utf-8')
                data_type = "string"
                shape = None
                dtype = None
            elif isinstance(data, bytes):
                data_bytes = data
                data_type = "bytes"
                shape = None
                dtype = None
            else:
                raise EncryptionError(f"Unsupported data type: {type(data)}")

            # Generate nonce
            nonce = os.urandom(12)

            # Create cipher
            cipher = Cipher(
                algorithms.AES(key),
                modes.GCM(nonce),
                backend=default_backend()
            )
            encryptor = cipher.encryptor()

            # Encrypt data
            ciphertext = encryptor.update(data_bytes) + encryptor.finalize()

            # Get authentication tag
            tag = encryptor.tag

            return {
                "ciphertext": base64.b64encode(ciphertext).decode('utf-8'),
                "nonce": base64.b64encode(nonce).decode('utf-8'),
                "tag": base64.b64encode(tag).decode('utf-8'),
                "data_type": data_type,
                "shape": shape,
                "dtype": dtype,
                "context": context,
                "version": "1.0"
            }

        except Exception as e:
            raise EncryptionError(f"Encryption failed: {e}")

    def decrypt(self, encrypted_data: Dict[str, Any]) -> Union[str, bytes, np.ndarray, list]:
        """
        Decrypt data using AES-GCM.

        Args:
            encrypted_data: Dictionary with encrypted data and metadata

        Returns:
            Decrypted data in original format
        """
        try:
            # Extract encrypted data components
            ciphertext = base64.b64decode(encrypted_data["ciphertext"])
            nonce = base64.b64decode(encrypted_data["nonce"])
            tag = base64.b64decode(encrypted_data["tag"])
            context = encrypted_data["context"]
            data_type = encrypted_data.get("data_type", "bytes")

            # Get decryption key
            key = self.key_manager.get_key(context)

            # Create cipher
            cipher = Cipher(
                algorithms.AES(key),
                modes.GCM(nonce, tag),
                backend=default_backend()
            )
            decryptor = cipher.decryptor()

            # Decrypt data
            plaintext = decryptor.update(ciphertext) + decryptor.finalize()

            # Convert back to original format
            if data_type == "numpy":
                # Convert bytes back to numpy array
                shape = encrypted_data["shape"]
                dtype = encrypted_data["dtype"]
                array = np.frombuffer(plaintext, dtype=dtype)
                return array.reshape(shape)
            elif data_type == "json_list":
                # Convert bytes back to list
                return json.loads(plaintext.decode('utf-8'))
            elif data_type == "string":
                # Convert bytes back to string
                return plaintext.decode('utf-8')
            else:
                # Return as bytes
                return plaintext

        except (InvalidKey, InvalidTag) as e:
            raise EncryptionError(f"Decryption failed - invalid key or corrupted data: {e}")
        except Exception as e:
            raise EncryptionError(f"Decryption failed: {e}")

    def encrypt_embeddings_batch(self, embeddings: np.ndarray,
                                contexts: list) -> list:
        """
        Encrypt a batch of embeddings with different contexts.

        Args:
            embeddings: Numpy array of embeddings (shape: n_embeddings x embedding_dim)
            contexts: List of context strings for each embedding

        Returns:
            List of encrypted embedding dictionaries
        """
        if len(embeddings) != len(contexts):
            raise EncryptionError("Number of embeddings must match number of contexts")

        encrypted_embeddings = []
        for i, embedding in enumerate(embeddings):
            encrypted = self.encrypt(embedding, contexts[i])
            encrypted_embeddings.append(encrypted)

        return encrypted_embeddings

    def decrypt_embeddings_batch(self, encrypted_embeddings: list) -> tuple:
        """
        Decrypt a batch of encrypted embeddings.

        Args:
            encrypted_embeddings: List of encrypted embedding dictionaries

        Returns:
            Tuple of (embeddings_array, contexts_list)
        """
        embeddings = []
        contexts = []

        for encrypted in encrypted_embeddings:
            embedding = self.decrypt(encrypted)
            context = encrypted["context"]

            embeddings.append(embedding)
            contexts.append(context)

        return np.array(embeddings), contexts


class SearchableEncryption:
    """
    Searchable encryption for embeddings that allows similarity search on encrypted data.

    This implements a simplified version of searchable symmetric encryption
    that enables approximate nearest neighbor search on encrypted vectors.
    """

    def __init__(self, key_manager: KeyManager):
        """
        Initialize searchable encryption.

        Args:
            key_manager: KeyManager instance
        """
        self.key_manager = key_manager
        self.aes = AESEncryption(key_manager)

    def encrypt_with_search_index(self, embedding: np.ndarray,
                                 context: str) -> Dict[str, Any]:
        """
        Encrypt embedding with searchable index.

        This creates a searchable index that allows approximate similarity search
        without decrypting all embeddings.

        Args:
            embedding: Embedding vector to encrypt
            context: Context for encryption

        Returns:
            Dictionary with encrypted data and search index
        """
        # Normalize embedding for better search
        normalized_embedding = embedding / np.linalg.norm(embedding)

        # Create search index using quantized representation
        # This is a simplified approach - in production, consider more sophisticated
        # techniques like locality-sensitive hashing
        search_index = self._create_search_index(normalized_embedding)

        # Encrypt the full embedding
        encrypted_embedding = self.aes.encrypt(embedding, context)

        # Encrypt search index with same context
        encrypted_index = self.aes.encrypt(search_index, f"{context}:search_index")

        return {
            **encrypted_embedding,
            "search_index": encrypted_index,
            "search_enabled": True
        }

    def _create_search_index(self, embedding: np.ndarray) -> np.ndarray:
        """
        Create a searchable index from embedding.

        This is a simplified implementation. In production, consider:
        - Random projection
        - Locality-sensitive hashing (LSH)
        - Product quantization
        """
        # Simple quantization: reduce precision and dimensionality
        # This allows approximate search while maintaining privacy
        quantized = np.round(embedding * 100) / 100  # Reduce precision

        # Reduce dimensionality using random projection (simplified)
        projection_matrix = np.random.randn(len(embedding), len(embedding) // 4)
        projection_matrix = projection_matrix / np.linalg.norm(projection_matrix, axis=0)

        projected = np.dot(quantized, projection_matrix)

        return projected

    def search_encrypted(self, query_embedding: np.ndarray,
                        encrypted_embeddings: list,
                        top_k: int = 10) -> list:
        """
        Search through encrypted embeddings using searchable indexes.

        Args:
            query_embedding: Query embedding vector
            encrypted_embeddings: List of encrypted embedding dictionaries
            top_k: Number of top results to return

        Returns:
            List of (index, distance) tuples for top-k matches
        """
        results = []

        for i, encrypted in enumerate(encrypted_embeddings):
            if not encrypted.get("search_enabled", False):
                continue

            try:
                # Decrypt search index
                search_index = self.aes.decrypt(encrypted["search_index"])

                # Compute approximate distance using search index
                # In production, this would use optimized distance computation
                distance = self._compute_search_distance(query_embedding, search_index)

                results.append((i, distance))

            except EncryptionError:
                # Skip corrupted or inaccessible embeddings
                continue

        # Sort by distance and return top-k
        results.sort(key=lambda x: x[1])
        return results[:top_k]

    def _compute_search_distance(self, query: np.ndarray, search_index: np.ndarray) -> float:
        """
        Compute approximate distance between query and search index.

        Args:
            query: Query embedding
            search_index: Encrypted search index

        Returns:
            Approximate distance score
        """
        # Simplified distance computation
        # In production, use proper distance metrics and optimizations
        return np.linalg.norm(query - search_index)


# Global instances
_key_manager = None
_aes_encryption = None
_searchable_encryption = None


def get_key_manager() -> KeyManager:
    """Get global key manager instance."""
    global _key_manager
    if _key_manager is None:
        _key_manager = KeyManager()
    return _key_manager


def get_aes_encryption() -> AESEncryption:
    """Get global AES encryption instance."""
    global _aes_encryption
    if _aes_encryption is None:
        _aes_encryption = AESEncryption(get_key_manager())
    return _aes_encryption


def get_searchable_encryption() -> SearchableEncryption:
    """Get global searchable encryption instance."""
    global _searchable_encryption
    if _searchable_encryption is None:
        _searchable_encryption = SearchableEncryption(get_key_manager())
    return _searchable_encryption


# Utility functions for common encryption operations
def encrypt_embedding(embedding: np.ndarray, organization_id: Optional[int] = None,
                     repository_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Encrypt a single embedding with proper context.

    Args:
        embedding: Embedding vector to encrypt
        organization_id: Organization identifier
        repository_id: Repository identifier

    Returns:
        Encrypted embedding dictionary
    """
    key_manager = get_key_manager()
    aes = get_aes_encryption()

    context = key_manager.get_context_key(organization_id, repository_id, "embeddings")

    return aes.encrypt(embedding, context)


def decrypt_embedding(encrypted_embedding: Dict[str, Any]) -> np.ndarray:
    """
    Decrypt a single embedding.

    Args:
        encrypted_embedding: Encrypted embedding dictionary

    Returns:
        Decrypted embedding vector
    """
    aes = get_aes_encryption()
    return aes.decrypt(encrypted_embedding)


def encrypt_embeddings_batch(embeddings: np.ndarray,
                           organization_id: Optional[int] = None,
                           repository_id: Optional[str] = None) -> list:
    """
    Encrypt a batch of embeddings.

    Args:
        embeddings: Batch of embedding vectors
        organization_id: Organization identifier
        repository_id: Repository identifier

    Returns:
        List of encrypted embeddings
    """
    key_manager = get_key_manager()
    aes = get_aes_encryption()

    context = key_manager.get_context_key(organization_id, repository_id, "embeddings")

    # Create individual contexts for each embedding
    contexts = [f"{context}:embedding_{i}" for i in range(len(embeddings))]

    return aes.encrypt_embeddings_batch(embeddings, contexts)


def decrypt_embeddings_batch(encrypted_embeddings: list) -> np.ndarray:
    """
    Decrypt a batch of embeddings.

    Args:
        encrypted_embeddings: List of encrypted embedding dictionaries

    Returns:
        Array of decrypted embeddings
    """
    aes = get_aes_encryption()
    embeddings, _ = aes.decrypt_embeddings_batch(encrypted_embeddings)
    return embeddings

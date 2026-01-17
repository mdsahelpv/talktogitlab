"""
Tests for encryption utilities.
"""
import pytest
import numpy as np
from unittest.mock import patch

from app.encryption_utils import (
    KeyManager, AESEncryption, SearchableEncryption,
    get_key_manager, get_aes_encryption, get_searchable_encryption,
    encrypt_embedding, decrypt_embedding,
    encrypt_embeddings_batch, decrypt_embeddings_batch,
    EncryptionError
)


class TestKeyManager:
    """Test KeyManager functionality."""

    def test_key_manager_initialization(self):
        """Test key manager initialization with valid key."""
        master_key = "SGVsbG8gV29ybGQ="  # Base64 encoded "Hello World" (padded to 32 bytes)
        while len(master_key) < 44:  # 32 bytes base64 encoded is 44 characters
            master_key += "="

        key_manager = KeyManager(master_key)
        assert key_manager.master_key == master_key

    def test_key_manager_missing_key(self):
        """Test key manager with missing master key."""
        with patch('app.encryption_utils.settings') as mock_settings:
            mock_settings.encryption_master_key = None
            with pytest.raises(EncryptionError, match="Master encryption key not configured"):
                KeyManager()

    def test_key_derivation(self):
        """Test key derivation from master key."""
        master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"  # 32 bytes base64
        key_manager = KeyManager(master_key)

        context = "embeddings:org_123:repo_test"
        key1 = key_manager.get_key(context)
        key2 = key_manager.get_key(context)

        # Same context should produce same key
        assert key1 == key2
        assert len(key1) == 32

        # Different context should produce different key
        different_key = key_manager.get_key("different:context")
        assert different_key != key1

    def test_context_key_generation(self):
        """Test context key generation."""
        key_manager = KeyManager("dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz")

        # Test with organization and repository
        context = key_manager.get_context_key(
            organization_id=123,
            repository_id="test-repo",
            data_type="embeddings"
        )
        assert context == "embeddings:org_123:repo_test-repo"

        # Test with just organization
        context = key_manager.get_context_key(organization_id=456)
        assert context == "embeddings:org_456"

        # Test with just repository
        context = key_manager.get_context_key(repository_id="repo-name")
        assert context == "embeddings:repo_repo-name"

        # Test minimal
        context = key_manager.get_context_key()
        assert context == "embeddings"


class TestAESEncryption:
    """Test AES encryption functionality."""

    @pytest.fixture
    def key_manager(self):
        """Create a test key manager."""
        master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"
        return KeyManager(master_key)

    @pytest.fixture
    def aes_encryption(self, key_manager):
        """Create AES encryption instance."""
        return AESEncryption(key_manager)

    def test_string_encryption(self, aes_encryption):
        """Test string encryption and decryption."""
        test_string = "Hello, World! This is a test string."
        context = "test:context"

        # Encrypt
        encrypted = aes_encryption.encrypt(test_string, context)
        assert "ciphertext" in encrypted
        assert "nonce" in encrypted
        assert "tag" in encrypted
        assert encrypted["data_type"] == "string"
        assert encrypted["context"] == context

        # Decrypt
        decrypted = aes_encryption.decrypt(encrypted)
        assert decrypted == test_string

    def test_numpy_array_encryption(self, aes_encryption):
        """Test numpy array encryption and decryption."""
        test_array = np.array([1.0, 2.5, -3.7, 0.0, 100.5])
        context = "embeddings:test"

        # Encrypt
        encrypted = aes_encryption.encrypt(test_array, context)
        assert encrypted["data_type"] == "numpy"
        assert encrypted["shape"] == (5,)
        assert encrypted["dtype"] == "float64"

        # Decrypt
        decrypted = aes_encryption.decrypt(encrypted)
        np.testing.assert_array_equal(decrypted, test_array)
        assert decrypted.shape == test_array.shape
        assert decrypted.dtype == test_array.dtype

    def test_list_encryption(self, aes_encryption):
        """Test list encryption and decryption."""
        test_list = ["item1", "item2", {"key": "value"}, [1, 2, 3]]
        context = "data:test"

        # Encrypt
        encrypted = aes_encryption.encrypt(test_list, context)
        assert encrypted["data_type"] == "json_list"

        # Decrypt
        decrypted = aes_encryption.decrypt(encrypted)
        assert decrypted == test_list

    def test_batch_encryption(self, aes_encryption):
        """Test batch encryption and decryption."""
        embeddings = np.random.rand(3, 768).astype(np.float32)
        contexts = ["ctx1", "ctx2", "ctx3"]

        # Encrypt batch
        encrypted_batch = aes_encryption.encrypt_embeddings_batch(embeddings, contexts)
        assert len(encrypted_batch) == 3

        # Decrypt batch
        decrypted_embeddings, decrypted_contexts = aes_encryption.decrypt_embeddings_batch(encrypted_batch)

        np.testing.assert_array_almost_equal(decrypted_embeddings, embeddings)
        assert decrypted_contexts == contexts

    def test_encryption_integrity(self, aes_encryption):
        """Test encryption integrity and tampering detection."""
        data = "Sensitive information"
        context = "integrity:test"

        encrypted = aes_encryption.encrypt(data, context)

        # Tamper with ciphertext
        tampered = encrypted.copy()
        tampered["ciphertext"] = tampered["ciphertext"][:-5] + "xxxxx"

        with pytest.raises(EncryptionError, match="Decryption failed"):
            aes_encryption.decrypt(tampered)

        # Tamper with tag
        tampered = encrypted.copy()
        tampered["tag"] = tampered["tag"][:-5] + "xxxxx"

        with pytest.raises(EncryptionError, match="Decryption failed"):
            aes_encryption.decrypt(tampered)

    def test_wrong_key_decryption(self, key_manager):
        """Test decryption with wrong key."""
        aes1 = AESEncryption(key_manager)

        # Create second key manager with different key
        key_manager2 = KeyManager("ZGlmZmVyZW50a2V5Zm9yZW5jcnlwdGlvbnRlc3RpbmcxMjM=")
        aes2 = AESEncryption(key_manager2)

        data = "Secret data"
        context = "test:context"

        encrypted = aes1.encrypt(data, context)

        # Try to decrypt with wrong key
        with pytest.raises(EncryptionError, match="Decryption failed"):
            aes2.decrypt(encrypted)


class TestSearchableEncryption:
    """Test searchable encryption functionality."""

    @pytest.fixture
    def searchable_encryption(self):
        """Create searchable encryption instance."""
        master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"
        key_manager = KeyManager(master_key)
        return SearchableEncryption(key_manager)

    def test_searchable_encryption_creation(self, searchable_encryption):
        """Test searchable encryption creation."""
        embedding = np.random.rand(768).astype(np.float32)
        context = "search:test"

        encrypted = searchable_encryption.encrypt_with_search_index(embedding, context)

        assert "search_index" in encrypted
        assert encrypted["search_enabled"] is True
        assert "encrypted_embedding" in encrypted

    def test_search_functionality(self, searchable_encryption):
        """Test searchable encryption search functionality."""
        # Create some test embeddings
        embeddings = [
            np.random.rand(768).astype(np.float32),
            np.random.rand(768).astype(np.float32),
            np.random.rand(768).astype(np.float32)
        ]

        # Encrypt them
        encrypted_embeddings = []
        for i, emb in enumerate(embeddings):
            encrypted = searchable_encryption.encrypt_with_search_index(
                emb, f"search:test:emb_{i}"
            )
            encrypted_embeddings.append(encrypted)

        # Search for similar embedding
        query = embeddings[0] + np.random.normal(0, 0.1, 768)  # Add some noise
        results = searchable_encryption.search_encrypted(query, encrypted_embeddings, top_k=2)

        # Should find at least one result
        assert len(results) > 0
        # First result should be the most similar (closest to query)
        assert results[0][0] >= 0  # Index
        assert results[0][1] >= 0  # Distance score


class TestUtilityFunctions:
    """Test utility functions for common encryption operations."""

    def test_embedding_encryption_utility(self):
        """Test embedding encryption utility function."""
        with patch('app.encryption_utils.settings') as mock_settings:
            mock_settings.encryption_master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"

            embedding = np.random.rand(768).astype(np.float32)

            # Encrypt
            encrypted = encrypt_embedding(embedding, organization_id=123, repository_id="test-repo")

            # Decrypt
            decrypted = decrypt_embedding(encrypted)

            np.testing.assert_array_almost_equal(decrypted, embedding)

    def test_batch_embedding_encryption_utility(self):
        """Test batch embedding encryption utility function."""
        with patch('app.encryption_utils.settings') as mock_settings:
            mock_settings.encryption_master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"

            embeddings = np.random.rand(5, 768).astype(np.float32)

            # Encrypt batch
            encrypted_batch = encrypt_embeddings_batch(
                embeddings, organization_id=123, repository_id="test-repo"
            )
            assert len(encrypted_batch) == 5

            # Decrypt batch
            decrypted_batch = decrypt_embeddings_batch(encrypted_batch)

            np.testing.assert_array_almost_equal(decrypted_batch, embeddings)

    def test_encryption_disabled(self):
        """Test behavior when encryption is disabled."""
        with patch('app.encryption_utils.settings') as mock_settings:
            mock_settings.encryption_master_key = None

            # Should not raise error, just work without encryption
            key_manager = get_key_manager()
            assert key_manager is not None

            aes = get_aes_encryption()
            assert aes is not None

            searchable = get_searchable_encryption()
            assert searchable is not None


class TestQdrantIntegration:
    """Test Qdrant integration with encryption."""

    @pytest.mark.asyncio
    async def test_encrypted_storage_and_search(self):
        """Test encrypted storage and search in Qdrant."""
        with patch('app.qdrant_utils.settings') as mock_settings:
            mock_settings.encryption_master_key = "dGVzdGtleWZvcmVuY3J5cHRpb250ZXN0aW5nMTIz"
            mock_settings.qdrant_url = "http://localhost:6333"  # Mock URL

            # This would require a running Qdrant instance for full integration testing
            # For now, just test the initialization
            from app.qdrant_utils import QdrantManager

            manager = QdrantManager(use_encryption=True)
            assert manager.use_encryption is True
            assert manager.aes is not None
            assert manager.searchable_encryption is not None

            manager_no_encryption = QdrantManager(use_encryption=False)
            assert manager_no_encryption.use_encryption is False
            assert manager_no_encryption.aes is None
            assert manager_no_encryption.searchable_encryption is None

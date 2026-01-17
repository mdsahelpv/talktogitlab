from typing import List, Dict, Any, Tuple
from pathlib import Path
import re
from .tree_sitter_utils import CodeParser

class CodeChunker:
    def __init__(self):
        self.parser = CodeParser()
        # Maximum chunk size in characters
        self.max_chunk_size = 1000
        # Overlap between chunks
        self.chunk_overlap = 200

    def chunk_file(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Break a code file into semantic chunks for embedding.

        Args:
            file_path: Path to the code file

        Returns:
            List of chunks with metadata
        """
        path = Path(file_path)
        if not path.exists():
            return []

        # Parse the file to get AST information
        parse_result = self.parser.parse_file(file_path)
        if "error" in parse_result:
            # Fallback to simple text chunking if parsing fails
            return self._chunk_text_file(file_path)

        # Extract semantic units (functions, classes)
        semantic_units = self._extract_semantic_units(parse_result)

        if semantic_units:
            return self._create_semantic_chunks(file_path, semantic_units, parse_result)
        else:
            # Fallback to text chunking
            return self._chunk_text_file(file_path)

    def _extract_semantic_units(self, parse_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract semantic units (functions, classes) from parse results."""
        units = []

        # Add classes
        for cls in parse_result.get("classes", []):
            units.append({
                "type": "class",
                "name": cls["name"],
                "start_line": cls["start_line"],
                "end_line": cls["end_line"],
                "content": f"class {cls['name']}"
            })

        # Add functions
        for func in parse_result.get("functions", []):
            units.append({
                "type": "function",
                "name": func["name"],
                "start_line": func["start_line"],
                "end_line": func["end_line"],
                "content": f"def {func['name']}"  # Generic, language-specific would be better
            })

        # Sort by line number
        units.sort(key=lambda x: x["start_line"])
        return units

    def _create_semantic_chunks(self, file_path: str, units: List[Dict[str, Any]],
                               parse_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create chunks based on semantic units."""
        chunks = []
        file_content = self._read_file_content(file_path)

        for i, unit in enumerate(units):
            # Get context around the unit
            start_line = max(0, unit["start_line"] - 5)  # 5 lines before
            end_line = min(len(file_content), unit["end_line"] + 5)  # 5 lines after

            context_lines = file_content[start_line:end_line]
            context = "\n".join(context_lines)

            # Create chunk
            chunk = {
                "file_path": file_path,
                "chunk_type": "semantic",
                "semantic_type": unit["type"],
                "name": unit["name"],
                "start_line": start_line,
                "end_line": end_line,
                "content": context,
                "language": parse_result.get("language", "unknown"),
                "metadata": {
                    "unit_type": unit["type"],
                    "unit_name": unit["name"],
                    "context_lines": len(context_lines)
                }
            }
            chunks.append(chunk)

        # If no semantic units found, fall back to text chunking
        if not chunks:
            return self._chunk_text_file(file_path)

        return chunks

    def _chunk_text_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Fallback text-based chunking when semantic parsing fails."""
        file_content = self._read_file_content(file_path)
        content = "\n".join(file_content)

        if len(content) <= self.max_chunk_size:
            return [{
                "file_path": file_path,
                "chunk_type": "text",
                "start_line": 0,
                "end_line": len(file_content),
                "content": content,
                "language": self._detect_language_from_path(file_path),
                "metadata": {
                    "chunk_size": len(content),
                    "total_lines": len(file_content)
                }
            }]

        # Split into overlapping chunks
        chunks = []
        start = 0

        while start < len(content):
            end = min(start + self.max_chunk_size, len(content))

            # Try to break at a reasonable boundary (newline)
            if end < len(content):
                # Look for a newline within the last 100 characters
                boundary_search = content[end-100:end].rfind('\n')
                if boundary_search != -1:
                    end = end - 100 + boundary_search

            chunk_content = content[start:end]
            start_line = self._calculate_start_line(file_content, start)
            end_line = self._calculate_end_line(file_content, end)

            chunks.append({
                "file_path": file_path,
                "chunk_type": "text",
                "start_line": start_line,
                "end_line": end_line,
                "content": chunk_content,
                "language": self._detect_language_from_path(file_path),
                "metadata": {
                    "chunk_size": len(chunk_content),
                    "overlap": self.chunk_overlap if start > 0 else 0
                }
            })

            # Move start position with overlap
            if end >= len(content):
                break
            start = max(start + 1, end - self.chunk_overlap)

        return chunks

    def _read_file_content(self, file_path: str) -> List[str]:
        """Read file content as list of lines."""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                return f.readlines()
        except Exception:
            return []

    def _detect_language_from_path(self, file_path: str) -> str:
        """Detect language from file extension."""
        path = Path(file_path)
        ext_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.java': 'java',
            '.cpp': 'cpp',
            '.c': 'c',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
            '.php': 'php'
        }
        return ext_map.get(path.suffix.lower(), 'unknown')

    def _calculate_start_line(self, file_lines: List[str], char_position: int) -> int:
        """Calculate line number from character position."""
        current_pos = 0
        for i, line in enumerate(file_lines):
            if current_pos + len(line) > char_position:
                return i
            current_pos += len(line)
        return len(file_lines)

    def _calculate_end_line(self, file_lines: List[str], char_position: int) -> int:
        """Calculate end line number from character position."""
        return self._calculate_start_line(file_lines, char_position)

    def chunk_repository(self, repo_path: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        Chunk all code files in a repository.

        Args:
            repo_path: Path to repository directory

        Returns:
            Dictionary mapping file paths to their chunks
        """
        results = {}
        path = Path(repo_path)

        # Supported extensions
        extensions = {'.py', '.js', '.ts', '.tsx', '.java', '.cpp', '.c', '.go', '.rs', '.rb', '.php'}

        for file_path in path.rglob('*'):
            if file_path.is_file() and file_path.suffix.lower() in extensions:
                try:
                    chunks = self.chunk_file(str(file_path))
                    if chunks:
                        results[str(file_path)] = chunks
                except Exception as e:
                    print(f"Error chunking {file_path}: {e}")
                    continue

        return results

    def filter_chunks_by_relevance(self, chunks: List[Dict[str, Any]],
                                  query: str = None) -> List[Dict[str, Any]]:
        """
        Filter and rank chunks by relevance to a query.
        Basic implementation - can be enhanced with ML models.
        """
        if not query:
            return chunks

        # Simple keyword matching for now
        query_lower = query.lower()
        scored_chunks = []

        for chunk in chunks:
            score = 0
            content_lower = chunk["content"].lower()

            # Exact matches get higher score
            if query_lower in content_lower:
                score += 10

            # Partial matches
            query_words = set(query_lower.split())
            content_words = set(content_lower.split())
            word_matches = len(query_words.intersection(content_words))
            score += word_matches * 2

            # Semantic type bonus
            if chunk.get("semantic_type") in ["function", "class"]:
                score += 1

            scored_chunks.append((score, chunk))

        # Sort by score descending
        scored_chunks.sort(key=lambda x: x[0], reverse=True)

        return [chunk for score, chunk in scored_chunks]

    def compute_chunk_diffs(self, old_chunks: List[Dict[str, Any]],
                           new_chunks: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Compute differences between old and new chunks for incremental updates.

        Args:
            old_chunks: Previously indexed chunks for a file
            new_chunks: Newly generated chunks for the same file

        Returns:
            Dictionary with added, modified, and removed chunks
        """
        # Create hash maps for comparison
        old_chunk_map = {}
        new_chunk_map = {}

        for chunk in old_chunks:
            # Create a unique identifier for each chunk based on content and position
            chunk_hash = self._compute_chunk_hash(chunk)
            old_chunk_map[chunk_hash] = chunk

        for chunk in new_chunks:
            chunk_hash = self._compute_chunk_hash(chunk)
            new_chunk_map[chunk_hash] = chunk

        # Find differences
        old_hashes = set(old_chunk_map.keys())
        new_hashes = set(new_chunk_map.keys())

        added_hashes = new_hashes - old_hashes
        removed_hashes = old_hashes - new_hashes
        common_hashes = old_hashes & new_hashes

        # Check for modifications (content changes in same position)
        modified_hashes = set()
        for chunk_hash in common_hashes:
            old_chunk = old_chunk_map[chunk_hash]
            new_chunk = new_chunk_map[chunk_hash]

            # Compare content and metadata (excluding embedding)
            if self._chunks_differ(old_chunk, new_chunk):
                modified_hashes.add(chunk_hash)

        return {
            "added": [new_chunk_map[h] for h in added_hashes],
            "removed": [old_chunk_map[h] for h in removed_hashes],
            "modified": [new_chunk_map[h] for h in modified_hashes],
            "unchanged": [old_chunk_map[h] for h in (common_hashes - modified_hashes)]
        }

    def _compute_chunk_hash(self, chunk: Dict[str, Any]) -> str:
        """
        Compute a hash for chunk comparison based on content and position.

        Args:
            chunk: Chunk dictionary

        Returns:
            Hash string for the chunk
        """
        import hashlib

        # Include file path, start/end lines, semantic type, and name for uniqueness
        key_parts = [
            chunk.get("file_path", ""),
            str(chunk.get("start_line", 0)),
            str(chunk.get("end_line", 0)),
            chunk.get("semantic_type", ""),
            chunk.get("name", "")
        ]

        key = "|".join(key_parts)
        return hashlib.md5(key.encode()).hexdigest()

    def _chunks_differ(self, old_chunk: Dict[str, Any], new_chunk: Dict[str, Any]) -> bool:
        """
        Check if two chunks with the same hash actually differ in content.

        Args:
            old_chunk: Old chunk
            new_chunk: New chunk

        Returns:
            True if chunks differ
        """
        # Compare content
        if old_chunk.get("content", "").strip() != new_chunk.get("content", "").strip():
            return True

        # Compare metadata (excluding embedding-related fields)
        old_metadata = {k: v for k, v in old_chunk.get("metadata", {}).items()
                       if k not in ["embedding_model"]}
        new_metadata = {k: v for k, v in new_chunk.get("metadata", {}).items()
                       if k not in ["embedding_model"]}

        if old_metadata != new_metadata:
            return True

        return False

    async def perform_incremental_chunk_update(self, repo_id: str, file_path: str,
                                             old_chunks: List[Dict[str, Any]],
                                             embedding_generator: Any,
                                             qdrant_manager: Any) -> Dict[str, Any]:
        """
        Perform incremental update of chunks for a file.

        Args:
            repo_id: Repository identifier
            file_path: Path to the file being updated
            old_chunks: Previously indexed chunks for this file
            embedding_generator: Embedding generator instance
            qdrant_manager: Qdrant manager instance

        Returns:
            Update statistics
        """
        try:
            # Generate new chunks for the file
            new_chunks = self.chunk_file(file_path)

            # Compute differences
            diffs = self.compute_chunk_diffs(old_chunks, new_chunks)

            # Generate embeddings for added and modified chunks
            chunks_to_embed = diffs["added"] + diffs["modified"]

            embedded_chunks = []
            for chunk in chunks_to_embed:
                embedding = await embedding_generator.generate_embedding(chunk["content"])
                if embedding:
                    chunk_copy = chunk.copy()
                    chunk_copy["embedding"] = embedding
                    chunk_copy["repo_id"] = repo_id
                    embedded_chunks.append(chunk_copy)

            # Update Qdrant database
            updated_count = 0
            added_count = 0
            removed_count = 0

            # Remove old chunks for modified and removed chunks
            chunks_to_remove = diffs["removed"] + diffs["modified"]
            for chunk in chunks_to_remove:
                # Find the chunk ID (this would need to be stored in metadata)
                chunk_id = chunk.get("chunk_id")
                if chunk_id:
                    # Remove by ID if we have it, otherwise remove by file and position
                    await qdrant_manager.delete_file_chunks(repo_id, file_path)
                    break  # Remove all chunks for the file and re-add

            # Add all current chunks (simplified approach)
            if embedded_chunks:
                chunk_ids = await qdrant_manager.store_embeddings(embedded_chunks, repo_id)
                updated_count = len(embedded_chunks)

            return {
                "file_path": file_path,
                "added_chunks": len(diffs["added"]),
                "modified_chunks": len(diffs["modified"]),
                "removed_chunks": len(diffs["removed"]),
                "unchanged_chunks": len(diffs["unchanged"]),
                "updated_embeddings": updated_count,
                "success": True
            }

        except Exception as e:
            return {
                "file_path": file_path,
                "error": str(e),
                "success": False
            }

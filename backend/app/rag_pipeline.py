from typing import List, Dict, Any, Optional, Tuple
from .embedding_utils import EmbeddingGenerator
from .qdrant_utils import QdrantManager
from .llm_providers import llm_manager, LLMResponse
from .chunking_utils import CodeChunker
import json
import re

class RAGPipeline:
    """Retrieval-Augmented Generation pipeline for code intelligence."""

    def __init__(self):
        self.embedding_generator = EmbeddingGenerator()
        self.qdrant_manager = QdrantManager()
        self.chunker = CodeChunker()

    async def initialize(self) -> bool:
        """Initialize the RAG pipeline components."""
        # Ensure Qdrant collection exists
        return await self.qdrant_manager.ensure_collection_exists()

    async def query_repository(self, query: str, repo_id: str,
                              top_k: int = 5, score_threshold: float = 0.0,
                              use_hybrid_search: bool = True) -> Dict[str, Any]:
        """
        Query a repository using RAG pipeline with optional hybrid search.

        Args:
            query: User's question
            repo_id: Repository identifier
            top_k: Number of top results to retrieve
            score_threshold: Minimum similarity score
            use_hybrid_search: Whether to use hybrid semantic + keyword search

        Returns:
            Dictionary containing answer and retrieved chunks
        """
        # Generate embedding for the query
        query_embedding = await self.embedding_generator.generate_embedding(query)
        if not query_embedding:
            return {
                "error": "Failed to generate query embedding",
                "answer": "I couldn't process your query. Please try again."
            }

        # Search for relevant chunks
        if use_hybrid_search:
            search_results = await self._hybrid_search(
                query_embedding=query_embedding,
                query_text=query,
                repo_id=repo_id,
                limit=top_k * 2,  # Get more candidates for reranking
                score_threshold=score_threshold
            )
        else:
            search_results = await self.qdrant_manager.search_similar(
                query_embedding=query_embedding,
                repo_id=repo_id,
                limit=top_k,
                score_threshold=score_threshold
            )

        if not search_results:
            return {
                "answer": "I couldn't find relevant information in the repository for your query.",
                "chunks": [],
                "metadata": {"total_chunks_found": 0}
            }

        # Prepare context from retrieved chunks with dynamic window management
        context, used_chunks = self._prepare_context_dynamic(search_results[:top_k], query, repo_id)

        # Analyze query type for specialized prompting
        query_type = self._analyze_query_type(query)

        # Generate answer using LLM with specialized prompting and citation tracking
        answer = await self._generate_answer_with_specialized_prompt(query, context, used_chunks, repo_id, query_type)

        citations = self._extract_citations_from_answer(answer, used_chunks) if hasattr(answer, 'content') else []

        # Calculate confidence score and validate answer
        confidence_score, validation_result = await self._calculate_confidence_and_validate(
            query, answer, search_results[:top_k], used_chunks, citations, query_type
        )

        return {
            "answer": answer.content if isinstance(answer, LLMResponse) else str(answer),
            "chunks": search_results[:top_k],
            "citations": citations,
            "confidence": {
                "score": confidence_score,
                "validation_result": validation_result,
                "threshold_met": confidence_score >= 0.6  # Configurable threshold
            },
            "metadata": {
                "total_chunks_found": len(search_results),
                "query_embedding_generated": query_embedding is not None,
                "llm_used": llm_manager.default_provider,
                "hybrid_search_used": use_hybrid_search,
                "context_used": len(used_chunks),
                "query_type": query_type
            }
        }

    async def _hybrid_search(self, query_embedding: List[float], query_text: str,
                            repo_id: str, limit: int = 10, score_threshold: float = 0.0) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining semantic similarity and keyword matching.

        Args:
            query_embedding: Query embedding vector
            query_text: Original query text for keyword extraction
            repo_id: Repository identifier
            limit: Maximum number of results
            score_threshold: Minimum similarity score

        Returns:
            Reranked list of chunks
        """
        # Extract keywords from query (simple approach: split and filter)
        keywords = self._extract_keywords(query_text)

        # Perform semantic search
        semantic_results = await self.qdrant_manager.search_similar(
            query_embedding=query_embedding,
            repo_id=repo_id,
            limit=limit,
            score_threshold=score_threshold
        )

        # Rerank based on keyword matches and cross-encoder scoring
        reranked_results = []
        for result in semantic_results:
            content = result.get("metadata", {}).get("content", "").lower()
            keyword_score = self._calculate_keyword_score(content, keywords)

            # Combine semantic score with keyword score
            # Normalize keyword score (max possible is len(keywords))
            combined_score = result["score"] + (keyword_score / max(len(keywords), 1)) * 0.1  # Weight keyword score

            result["combined_score"] = combined_score
            reranked_results.append(result)

        # Apply cross-encoder reranking on top candidates
        if reranked_results:
            await self._cross_encoder_rerank(query_text, reranked_results[:10])  # Rerank top 10

        # Sort by final combined score descending
        reranked_results.sort(key=lambda x: x.get("final_score", x["combined_score"]), reverse=True)

        return reranked_results

    def _extract_keywords(self, query_text: str) -> List[str]:
        """
        Extract keywords from query text.

        Args:
            query_text: Query string

        Returns:
            List of keywords
        """
        # Simple keyword extraction: split by spaces, remove common stop words, keep alphanumeric and underscore
        stop_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "will", "would", "could", "should", "may", "might", "must", "can", "shall"}

        words = re.findall(r'\b\w+\b', query_text.lower())
        keywords = [word for word in words if word not in stop_words and len(word) > 2]

        return keywords

    def _calculate_keyword_score(self, content: str, keywords: List[str]) -> float:
        """
        Calculate keyword matching score for content.

        Args:
            content: Text content to score
            keywords: List of keywords to match

        Returns:
            Keyword score (number of matches, weighted by frequency)
        """
        if not keywords:
            return 0.0

        score = 0.0
        content_lower = content.lower()

        for keyword in keywords:
            # Count occurrences (case-insensitive)
            count = len(re.findall(r'\b' + re.escape(keyword) + r'\b', content_lower))
            score += count

        return score

    def _build_conversation_context(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Build conversation context from message history.

        Args:
            messages: List of chat messages

        Returns:
            Dictionary with conversation summary and key information
        """
        if len(messages) <= 1:
            return {"summary": "", "previous_queries": []}

        # Extract user messages for context
        user_messages = [msg["content"] for msg in messages if msg["role"] == "user"]
        assistant_messages = [msg["content"] for msg in messages if msg["role"] == "assistant"]

        # Create a summary of the conversation
        conversation_text = ""
        for i, (user, assistant) in enumerate(zip(user_messages[:-1], assistant_messages)):
            conversation_text += f"User: {user}\nAssistant: {assistant}\n"

        summary = f"Previous conversation ({len(user_messages)-1} exchanges): {conversation_text[:500]}..."

        return {
            "summary": summary,
            "previous_queries": user_messages[:-1],  # All but current
            "total_exchanges": len(user_messages) - 1
        }

    async def _expand_query(self, query: str, conversation_context: Dict[str, Any],
                           repo_id: str) -> str:
        """
        Expand the query using conversation context and LLM.

        Args:
            query: Current user query
            conversation_context: Context from previous conversation
            repo_id: Repository identifier

        Returns:
            Expanded query string
        """
        if not conversation_context.get("previous_queries"):
            # No previous context, return original query
            return query

        # Use LLM to expand the query based on conversation
        expansion_prompt = f"""
Based on the following conversation history about repository {repo_id}, expand the current user query to be more specific and comprehensive for code search.

Conversation History:
{conversation_context['summary']}

Current Query: {query}

Instructions:
- Make the query more specific using context from the conversation
- Include relevant technical terms, function names, or concepts mentioned previously
- Keep the expanded query focused on code-related aspects
- If the query is already clear, enhance it with synonyms or related terms
- Return only the expanded query, no additional explanation

Expanded Query:
"""

        try:
            expansion_response = await llm_manager.generate(expansion_prompt)
            expanded_query = expansion_response.content.strip() if hasattr(expansion_response, 'content') else str(expansion_response).strip()

            # Fallback to original if expansion is too short or failed
            if len(expanded_query) < len(query) * 0.5:
                return query

            return expanded_query

        except Exception as e:
            # If expansion fails, return original query
            print(f"Query expansion failed: {e}")
            return query

    async def _cross_encoder_rerank(self, query: str, candidates: List[Dict[str, Any]]) -> None:
        """
        Rerank candidates using cross-encoder approach with LLM.

        Args:
            query: The search query
            candidates: List of candidate results to rerank (modified in-place)
        """
        for candidate in candidates:
            content = candidate.get("metadata", {}).get("content", "")

            # Use LLM to score relevance of query-document pair
            rerank_prompt = f"""
Rate the relevance of the following code snippet to the user's query on a scale of 0.0 to 1.0.

Query: {query}

Code Snippet:
{content[:1000]}  # Limit content length

Return only a numerical score between 0.0 and 1.0, where:
- 1.0 = Perfect match, directly answers the query
- 0.5 = Somewhat relevant, contains related concepts
- 0.0 = Not relevant at all

Score:
"""

            try:
                response = await llm_manager.generate(rerank_prompt)
                score_text = response.content.strip() if hasattr(response, 'content') else str(response).strip()

                # Extract numerical score
                import re
                score_match = re.search(r'(\d+\.?\d*)', score_text)
                if score_match:
                    cross_encoder_score = float(score_match.group(1))
                    cross_encoder_score = max(0.0, min(1.0, cross_encoder_score))  # Clamp to 0-1
                else:
                    cross_encoder_score = 0.5  # Default if parsing fails

                # Combine with existing combined_score
                existing_score = candidate.get("combined_score", candidate.get("score", 0.0))
                candidate["final_score"] = existing_score * 0.7 + cross_encoder_score * 0.3  # Weight cross-encoder

            except Exception as e:
                # If reranking fails, keep existing score
                print(f"Cross-encoder reranking failed for candidate: {e}")
                candidate["final_score"] = candidate.get("combined_score", candidate.get("score", 0.0))

    def _prepare_context(self, search_results: List[Dict[str, Any]],
                        max_context_length: int = 4000) -> str:
        """
        Prepare context from search results for LLM consumption.

        Args:
            search_results: Search results from vector database
            max_context_length: Maximum context length

        Returns:
            Formatted context string
        """
        context_parts = []
        current_length = 0

        for result in search_results:
            metadata = result.get("metadata", {})
            content = metadata.get("content", "")

            # Create a context entry
            context_entry = f"""
File: {metadata.get('file_path', 'Unknown')}
Type: {metadata.get('chunk_type', 'Unknown')}
Content:
{content}
---
"""
            # Check if adding this would exceed max length
            if current_length + len(context_entry) > max_context_length:
                break

            context_parts.append(context_entry)
            current_length += len(context_entry)

        return "\n".join(context_parts)

    def _prepare_context_dynamic(self, search_results: List[Dict[str, Any]],
                                query: str, repo_id: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Prepare context from search results with dynamic window management.

        Args:
            search_results: Search results from vector database
            query: The user's query
            repo_id: Repository identifier

        Returns:
            Formatted context string with optimal length
        """
        if not search_results:
            return ""

        # Analyze query complexity to determine context needs
        query_complexity = self._assess_query_complexity(query)

        # Calculate dynamic context window based on query and available content
        max_context_length = self._calculate_dynamic_context_window(
            search_results, query_complexity
        )

        # Prepare context with the calculated window
        context_parts = []
        used_chunks = []
        current_length = 0

        for result in search_results:
            metadata = result.get("metadata", {})
            content = metadata.get("content", "")
            score = result.get("final_score", result.get("combined_score", result.get("score", 0.0)))

            # Create a context entry with score information
            context_entry = f"""
File: {metadata.get('file_path', 'Unknown')}
Type: {metadata.get('chunk_type', 'Unknown')}
Relevance Score: {score:.3f}
Content:
{content}
---
"""
            # Check if adding this would exceed dynamic max length
            if current_length + len(context_entry) > max_context_length:
                break

            context_parts.append(context_entry)
            used_chunks.append(result)
            current_length += len(context_entry)

        context = "\n".join(context_parts)

        # If context is too short, try to add more with lower threshold
        if len(context) < 1000 and len(search_results) > len(context_parts):
            # Add one more chunk if available and space allows
            remaining_chunks = search_results[len(context_parts):]
            if remaining_chunks:
                next_result = remaining_chunks[0]
                metadata = next_result.get("metadata", {})
                content = metadata.get("content", "")
                score = next_result.get("final_score", next_result.get("combined_score", next_result.get("score", 0.0)))

                additional_entry = f"""
File: {metadata.get('file_path', 'Unknown')}
Type: {metadata.get('chunk_type', 'Unknown')}
Relevance Score: {score:.3f}
Content:
{content[:500]}...  # Truncated for space
---
"""
                if current_length + len(additional_entry) <= max_context_length * 1.2:  # Allow 20% overrun
                    context += additional_entry
                    used_chunks.append(next_result)

        return context, used_chunks

    def _assess_query_complexity(self, query: str) -> Dict[str, Any]:
        """
        Assess the complexity of a query to determine context needs.

        Args:
            query: The user's query

        Returns:
            Dictionary with complexity metrics
        """
        words = query.split()
        keywords = self._extract_keywords(query)

        # Calculate complexity metrics
        length = len(query)
        word_count = len(words)
        keyword_density = len(keywords) / max(word_count, 1)
        has_code_indicators = any(indicator in query.lower() for indicator in [
            'function', 'class', 'method', 'api', 'endpoint', 'database', 'sql',
            'algorithm', 'implementation', 'error', 'bug', 'fix', 'test'
        ])

        # Determine complexity level
        if length > 200 or keyword_density > 0.6 or has_code_indicators:
            complexity_level = "high"
            base_context = 6000
        elif length > 100 or keyword_density > 0.4:
            complexity_level = "medium"
            base_context = 4000
        else:
            complexity_level = "low"
            base_context = 2500

        return {
            "level": complexity_level,
            "base_context": base_context,
            "length": length,
            "word_count": word_count,
            "keyword_density": keyword_density,
            "has_code_indicators": has_code_indicators
        }

    def _calculate_dynamic_context_window(self, search_results: List[Dict[str, Any]],
                                        query_complexity: Dict[str, Any]) -> int:
        """
        Calculate the optimal context window size based on query complexity and content.

        Args:
            search_results: Available search results
            query_complexity: Query complexity assessment

        Returns:
            Maximum context length in characters
        """
        base_context = query_complexity["base_context"]

        # Adjust based on number of high-quality results
        high_quality_results = sum(1 for r in search_results[:5]
                                 if r.get("final_score", r.get("combined_score", r.get("score", 0.0))) > 0.7)

        # Scale context based on result quality and quantity
        if high_quality_results >= 3:
            # Many high-quality results, can be more selective
            context_multiplier = 0.8
        elif high_quality_results >= 1:
            # Some good results, standard context
            context_multiplier = 1.0
        else:
            # Few good results, need more context to find relevant information
            context_multiplier = 1.3

        # Adjust for total available content
        total_content_length = sum(len(r.get("metadata", {}).get("content", "")) for r in search_results[:10])

        # If we have lots of content, we can be more selective
        if total_content_length > 20000:
            content_multiplier = 0.9
        elif total_content_length < 5000:
            # Limited content, need to include more
            content_multiplier = 1.2
        else:
            content_multiplier = 1.0

        # Calculate final context window
        dynamic_context = int(base_context * context_multiplier * content_multiplier)

        # Clamp to reasonable bounds
        return max(1500, min(8000, dynamic_context))

    async def _generate_answer_with_citations(self, query: str, context: str,
                                            used_chunks: List[Dict[str, Any]], repo_id: str) -> LLMResponse:
        """
        Generate an answer using the LLM with citation tracking.

        Args:
            query: User's question
            context: Retrieved context from repository
            used_chunks: List of chunks actually used in context
            repo_id: Repository identifier

        Returns:
            LLM response with the answer
        """
        prompt = f"""
You are an expert code assistant analyzing a software repository. Use the following context from the repository to answer the user's question accurately and helpfully.

Repository: {repo_id}
Question: {query}

Context from repository:
{context}

Instructions:
- Provide accurate, technical answers based on the code context
- Reference specific files, functions, or classes when relevant
- If the context doesn't contain enough information, say so clearly
- Keep answers focused and actionable
- Use code examples when explaining implementation details
- When referencing specific code elements, include citations in brackets like [File: path/to/file.py, Lines: 10-15]

Answer:
"""

        try:
            response = await llm_manager.generate(prompt)
            return response
        except Exception as e:
            # Fallback response if LLM fails
            return LLMResponse(
                content=f"I encountered an error while processing your query: {str(e)}. Please try again.",
                usage={"error": "LLM generation failed"},
                finish_reason="error",
                metadata={"error_details": str(e)}
            )

    def _extract_citations_from_answer(self, answer: LLMResponse,
                                     used_chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Extract and validate citations from the LLM answer.

        Args:
            answer: LLM response containing the answer
            used_chunks: List of chunks that were available in context

        Returns:
            List of validated citations
        """
        if not hasattr(answer, 'content') or not answer.content:
            return []

        citations = []
        content = answer.content

        # Look for citation patterns in the answer
        # Pattern 1: [File: path/to/file.py, Lines: 10-15]
        citation_pattern = r'\[File:\s*([^,]+),\s*Lines:\s*([^\]]+)\]'
        matches = re.findall(citation_pattern, content)

        for file_path, lines in matches:
            file_path = file_path.strip()
            lines = lines.strip()

            # Validate that this file was actually in the context
            matching_chunk = None
            for chunk in used_chunks:
                metadata = chunk.get("metadata", {})
                if metadata.get("file_path", "").endswith(file_path):
                    matching_chunk = chunk
                    break

            if matching_chunk:
                citations.append({
                    "file_path": file_path,
                    "lines": lines,
                    "chunk_id": matching_chunk.get("id"),
                    "relevance_score": matching_chunk.get("final_score", matching_chunk.get("combined_score", matching_chunk.get("score", 0.0)))
                })

        # If no explicit citations found, create implicit citations for all used chunks
        if not citations:
            for chunk in used_chunks:
                metadata = chunk.get("metadata", {})
                citations.append({
                    "file_path": metadata.get("file_path", "Unknown"),
                    "lines": f"{metadata.get('start_line', 0)}-{metadata.get('end_line', 0)}",
                    "chunk_id": chunk.get("id"),
                    "relevance_score": chunk.get("final_score", chunk.get("combined_score", chunk.get("score", 0.0))),
                    "implicit": True
                })

        return citations

    def _analyze_query_type(self, query: str) -> str:
        """
        Analyze the query to determine its type for specialized prompting.

        Args:
            query: The user's query

        Returns:
            Query type classification
        """
        query_lower = query.lower()

        # Bug fix queries
        if any(word in query_lower for word in ['bug', 'error', 'fix', 'issue', 'problem', 'broken', 'crash', 'fail']):
            return "bug_fix"

        # Feature implementation queries
        if any(word in query_lower for word in ['implement', 'add', 'create', 'build', 'develop', 'feature', 'functionality']):
            return "feature_implementation"

        # API usage queries
        if any(word in query_lower for word in ['api', 'endpoint', 'request', 'response', 'call', 'integration']):
            return "api_usage"

        # Code explanation queries
        if any(word in query_lower for word in ['explain', 'understand', 'what does', 'how does', 'meaning']):
            return "code_explanation"

        # Testing queries
        if any(word in query_lower for word in ['test', 'testing', 'unit test', 'integration test', 'coverage']):
            return "testing"

        # Database queries
        if any(word in query_lower for word in ['database', 'sql', 'query', 'table', 'schema', 'migration']):
            return "database"

        # Configuration queries
        if any(word in query_lower for word in ['config', 'configuration', 'setting', 'environment', 'setup']):
            return "configuration"

        # Security queries
        if any(word in query_lower for word in ['security', 'auth', 'authentication', 'permission', 'access', 'vulnerability']):
            return "security"

        # Performance queries
        if any(word in query_lower for word in ['performance', 'optimize', 'speed', 'memory', 'efficiency', 'slow']):
            return "performance"

        # Default to general code assistance
        return "general"

    def _get_specialized_prompt(self, query_type: str, repo_id: str) -> str:
        """
        Get specialized prompt template based on query type.

        Args:
            query_type: The classified query type
            repo_id: Repository identifier

        Returns:
            Specialized prompt template
        """
        base_prompt = f"""You are an expert code assistant analyzing a software repository. Use the following context from the repository to answer the user's question accurately and helpfully.

Repository: {repo_id}
Question: {{query}}

Context from repository:
{{context}}

Instructions:
{{specialized_instructions}}
- Reference specific files, functions, or classes when relevant
- If the context doesn't contain enough information, say so clearly
- Use code examples when explaining implementation details
- When referencing specific code elements, include citations in brackets like [File: path/to/file.py, Lines: 10-15]

Answer:
"""

        specialized_instructions = {
            "bug_fix": """
- Focus on identifying the root cause of the bug
- Suggest specific code changes to fix the issue
- Explain why the fix addresses the problem
- Consider edge cases and potential side effects
- Provide test cases that would catch this bug""",

            "feature_implementation": """
- Provide step-by-step implementation guidance
- Suggest appropriate design patterns and architectural decisions
- Consider error handling, validation, and edge cases
- Include code examples with proper structure
- Mention any dependencies or prerequisites needed""",

            "api_usage": """
- Explain how to properly use the API endpoints
- Include request/response examples with correct formats
- Cover authentication, headers, and parameters
- Discuss error handling and status codes
- Mention rate limits and best practices""",

            "code_explanation": """
- Break down complex code into understandable parts
- Explain the purpose and logic of each component
- Clarify any non-obvious implementation decisions
- Use analogies or examples to aid understanding
- Connect the code to broader system architecture""",

            "testing": """
- Suggest appropriate testing strategies and frameworks
- Provide test case examples with assertions
- Cover unit tests, integration tests, and edge cases
- Explain test organization and naming conventions
- Discuss mocking, fixtures, and test data management""",

            "database": """
- Explain database schema design and relationships
- Cover query optimization and indexing strategies
- Discuss migration patterns and data integrity
- Include SQL examples with proper syntax
- Address performance considerations and best practices""",

            "configuration": """
- Explain configuration options and their effects
- Cover environment-specific settings
- Discuss configuration validation and error handling
- Include examples of configuration files
- Address security considerations for sensitive settings""",

            "security": """
- Focus on secure coding practices and vulnerability prevention
- Explain authentication and authorization mechanisms
- Cover input validation and sanitization
- Discuss encryption and secure communication
- Address common security pitfalls and their fixes""",

            "performance": """
- Identify performance bottlenecks and optimization opportunities
- Suggest algorithmic improvements and data structure choices
- Cover caching strategies and resource management
- Discuss profiling and monitoring approaches
- Address scalability considerations""",

            "general": """
- Provide accurate, technical answers based on the code context
- Keep answers focused and actionable
- Use clear, concise explanations"""
        }

        instructions = specialized_instructions.get(query_type, specialized_instructions["general"])
        return base_prompt.replace("{{specialized_instructions}}", instructions)

    async def _generate_answer_with_specialized_prompt(self, query: str, context: str,
                                                     used_chunks: List[Dict[str, Any]], repo_id: str,
                                                     query_type: str) -> LLMResponse:
        """
        Generate an answer using specialized prompting based on query type.

        Args:
            query: User's question
            context: Retrieved context from repository
            used_chunks: List of chunks actually used in context
            repo_id: Repository identifier
            query_type: Classified query type

        Returns:
            LLM response with the answer
        """
        # Get specialized prompt template
        prompt_template = self._get_specialized_prompt(query_type, repo_id)

        # Fill in the template
        prompt = prompt_template.replace("{{query}}", query).replace("{{context}}", context)

        try:
            response = await llm_manager.generate(prompt)
            return response
        except Exception as e:
            # Fallback response if LLM fails
            return LLMResponse(
                content=f"I encountered an error while processing your query: {str(e)}. Please try again.",
                usage={"error": "LLM generation failed"},
                finish_reason="error",
                metadata={"error_details": str(e), "query_type": query_type}
            )

    async def _calculate_confidence_and_validate(self, query: str, answer: LLMResponse,
                                                search_results: List[Dict[str, Any]],
                                                used_chunks: List[Dict[str, Any]],
                                                citations: List[Dict[str, Any]],
                                                query_type: str) -> Tuple[float, Dict[str, Any]]:
        """
        Calculate confidence score and validate the answer quality.

        Args:
            query: Original user query
            answer: LLM response
            search_results: All search results
            used_chunks: Chunks used in context
            citations: Extracted citations
            query_type: Classified query type

        Returns:
            Tuple of (confidence_score, validation_result)
        """
        if not hasattr(answer, 'content') or not answer.content:
            return 0.0, {"valid": False, "reason": "No answer content"}

        # Calculate various confidence metrics
        metrics = {}

        # 1. Retrieval quality score (average of top result scores)
        top_scores = [r.get("final_score", r.get("combined_score", r.get("score", 0.0)))
                     for r in search_results[:3]]
        metrics["retrieval_quality"] = sum(top_scores) / len(top_scores) if top_scores else 0.0

        # 2. Context utilization score (chunks used vs available)
        metrics["context_utilization"] = len(used_chunks) / len(search_results) if search_results else 0.0

        # 3. Citation quality score
        explicit_citations = [c for c in citations if not c.get("implicit", False)]
        metrics["citation_quality"] = len(explicit_citations) / max(len(used_chunks), 1)

        # 4. Answer length appropriateness (relative to query complexity)
        query_complexity = self._assess_query_complexity(query)
        answer_length = len(answer.content)
        expected_length = query_complexity["base_context"] * 0.1  # Rough estimate
        length_ratio = min(answer_length / expected_length, 2.0)  # Cap at 2x expected
        metrics["answer_appropriateness"] = 1.0 - abs(1.0 - length_ratio) * 0.5

        # 5. Answer specificity score (contains code elements, file references, etc.)
        specificity_indicators = 0
        content_lower = answer.content.lower()

        # Check for code-like content
        if re.search(r'\b(function|class|method|def|import|from)\b', content_lower):
            specificity_indicators += 0.3

        # Check for file references
        if any(c.get("file_path", "") != "Unknown" for c in citations):
            specificity_indicators += 0.3

        # Check for technical terms based on query type
        if query_type in ["bug_fix", "security", "performance"]:
            if any(term in content_lower for term in ["error", "fix", "security", "performance", "optimization"]):
                specificity_indicators += 0.4

        metrics["answer_specificity"] = min(specificity_indicators, 1.0)

        # 6. LLM self-confidence score (if available in response metadata)
        llm_confidence = getattr(answer, 'confidence', None)
        if llm_confidence is not None:
            metrics["llm_confidence"] = float(llm_confidence)
        else:
            # Estimate based on answer patterns
            if "i'm not sure" in content_lower or "unclear" in content_lower:
                metrics["llm_confidence"] = 0.3
            elif "based on the code" in content_lower or any(c.get("file_path") for c in citations):
                metrics["llm_confidence"] = 0.8
            else:
                metrics["llm_confidence"] = 0.5

        # Calculate weighted confidence score
        weights = {
            "retrieval_quality": 0.25,
            "context_utilization": 0.15,
            "citation_quality": 0.20,
            "answer_appropriateness": 0.15,
            "answer_specificity": 0.15,
            "llm_confidence": 0.10
        }

        confidence_score = sum(metrics[key] * weights[key] for key in weights)

        # Generate validation result
        validation_result = {
            "valid": confidence_score >= 0.6,
            "metrics": metrics,
            "recommendations": []
        }

        # Add recommendations based on low scores
        if metrics["retrieval_quality"] < 0.5:
            validation_result["recommendations"].append("Consider refining the search query for better results")
        if metrics["citation_quality"] < 0.3:
            validation_result["recommendations"].append("Answer lacks specific code references - consider adding more citations")
        if metrics["answer_specificity"] < 0.4:
            validation_result["recommendations"].append("Answer could be more specific with code examples or technical details")

        return confidence_score, validation_result

    async def _generate_answer(self, query: str, context: str, repo_id: str) -> LLMResponse:
        """
        Generate an answer using the LLM with retrieved context.

        Args:
            query: User's question
            context: Retrieved context from repository
            repo_id: Repository identifier

        Returns:
            LLM response with the answer
        """
        prompt = f"""
You are an expert code assistant analyzing a software repository. Use the following context from the repository to answer the user's question accurately and helpfully.

Repository: {repo_id}
Question: {query}

Context from repository:
{context}

Instructions:
- Provide accurate, technical answers based on the code context
- Reference specific files, functions, or classes when relevant
- If the context doesn't contain enough information, say so clearly
- Keep answers focused and actionable
- Use code examples when explaining implementation details

Answer:
"""

        try:
            response = await llm_manager.generate(prompt)
            return response
        except Exception as e:
            # Fallback response if LLM fails
            return LLMResponse(
                content=f"I encountered an error while processing your query: {str(e)}. Please try again.",
                usage={"error": "LLM generation failed"},
                finish_reason="error",
                metadata={"error_details": str(e)}
            )

    async def chat_with_repository(self, messages: List[Dict[str, str]],
                                  repo_id: str) -> Dict[str, Any]:
        """
        Maintain a multi-turn conversation about a repository with query expansion.

        Args:
            messages: List of chat messages [{"role": "user", "content": "..."}]
            repo_id: Repository identifier

        Returns:
            Chat response with answer and conversation context
        """
        user_messages = [msg for msg in messages if msg["role"] == "user"]
        if not user_messages:
            return {"error": "No user message found"}

        current_query = user_messages[-1]["content"]

        # Build conversation context for better understanding
        conversation_context = self._build_conversation_context(messages)

        # Expand the query using conversation history
        expanded_query = await self._expand_query(current_query, conversation_context, repo_id)

        # Use the expanded query in the pipeline
        result = await self.query_repository(expanded_query, repo_id, use_hybrid_search=True)

        # Include the expanded query in metadata
        result["metadata"]["expanded_query"] = expanded_query
        result["metadata"]["original_query"] = current_query

        # Add conversation context
        result["conversation"] = {
            "message_count": len(messages),
            "current_query": current_query,
            "expanded_query": expanded_query,
            "conversation_summary": conversation_context.get("summary", "")
        }

        return result

    async def explain_code(self, file_path: str, line_start: Optional[int] = None,
                          line_end: Optional[int] = None, repo_id: str = None) -> Dict[str, Any]:
        """
        Explain specific code sections.

        Args:
            file_path: Path to the file
            line_start: Starting line number
            line_end: Ending line number
            repo_id: Repository identifier

        Returns:
            Code explanation
        """
        # This would read the actual file and explain the code
        # For now, return a placeholder
        return {
            "explanation": "Code explanation feature coming soon",
            "file": file_path,
            "lines": f"{line_start}-{line_end}" if line_start and line_end else "full file"
        }

    async def find_similar_code(self, code_snippet: str, repo_id: str,
                               top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Find similar code snippets in the repository.

        Args:
            code_snippet: Code to find similarities for
            repo_id: Repository identifier
            top_k: Number of results to return

        Returns:
            List of similar code chunks
        """
        # Generate embedding for the code snippet
        code_embedding = await self.embedding_generator.generate_embedding(code_snippet)
        if not code_embedding:
            return []

        # Search for similar embeddings
        similar_chunks = await self.qdrant_manager.search_similar(
            query_embedding=code_embedding,
            repo_id=repo_id,
            limit=top_k
        )

        return similar_chunks

    def get_pipeline_stats(self) -> Dict[str, Any]:
        """Get statistics about the RAG pipeline."""
        # This would return stats about queries, cache hits, etc.
        return {
            "pipeline_status": "active",
            "supported_operations": [
                "repository_query",
                "code_explanation",
                "similarity_search",
                "chat_conversation"
            ],
            "features": [
                "semantic_search",
                "hybrid_search",
                "query_expansion",
                "multi_turn_conversation",
                "cross_encoder_reranking",
                "dynamic_context_window",
                "citation_tracking",
                "specialized_prompts",
                "confidence_thresholding"
            ]
        }

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from ..rag_pipeline import RAGPipeline
from ..repo_access_control import require_repo_permission, RepoPermission

router = APIRouter()
rag_pipeline = RAGPipeline()

class QueryRequest(BaseModel):
    query: str
    repo_id: str
    top_k: Optional[int] = 5
    score_threshold: Optional[float] = 0.0

class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    repo_id: str
    top_k: Optional[int] = 5

class ExplainCodeRequest(BaseModel):
    file_path: str
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    repo_id: Optional[str] = None

class SimilarCodeRequest(BaseModel):
    code_snippet: str
    repo_id: str
    top_k: Optional[int] = 5

@router.on_event("startup")
async def startup_event():
    """Initialize RAG pipeline on startup."""
    success = await rag_pipeline.initialize()
    if not success:
        print("Warning: Failed to initialize RAG pipeline")

@router.post("/query", response_model=Dict[str, Any])
@require_repo_permission(RepoPermission.QUERY)
async def query_repository(request: QueryRequest):
    """
    Query a repository using natural language.

    This endpoint uses RAG (Retrieval-Augmented Generation) to:
    1. Convert the query to embeddings
    2. Find relevant code chunks in the repository
    3. Generate an AI-powered answer using the retrieved context
    """
    try:
        result = await rag_pipeline.query_repository(
            query=request.query,
            repo_id=request.repo_id,
            top_k=request.top_k,
            score_threshold=request.score_threshold
        )

        return result

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Query failed: {str(e)}"
        )

@router.post("/chat", response_model=Dict[str, Any])
@require_repo_permission(RepoPermission.QUERY)
async def chat_with_repository(request: ChatRequest):
    """
    Maintain a conversation about a repository.

    This endpoint supports multi-turn conversations where the AI remembers
    the context of previous messages in the conversation.
    """
    try:
        # Convert Pydantic models to dictionaries for the pipeline
        messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]

        result = await rag_pipeline.chat_with_repository(
            messages=messages,
            repo_id=request.repo_id
        )

        return result

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Chat failed: {str(e)}"
        )

@router.post("/explain", response_model=Dict[str, Any])
@require_repo_permission(RepoPermission.QUERY)
async def explain_code(request: ExplainCodeRequest):
    """
    Explain specific code sections in a repository.

    This endpoint provides detailed explanations of code functionality,
    helping users understand complex implementations.
    """
    try:
        result = await rag_pipeline.explain_code(
            file_path=request.file_path,
            line_start=request.line_start,
            line_end=request.line_end,
            repo_id=request.repo_id
        )

        return result

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Code explanation failed: {str(e)}"
        )

@router.post("/similar", response_model=List[Dict[str, Any]])
@require_repo_permission(RepoPermission.QUERY)
async def find_similar_code(request: SimilarCodeRequest):
    """
    Find code snippets similar to the provided code.

    This helps users discover related implementations or patterns
    within their repository.
    """
    try:
        results = await rag_pipeline.find_similar_code(
            code_snippet=request.code_snippet,
            repo_id=request.repo_id,
            top_k=request.top_k
        )

        return results

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Similarity search failed: {str(e)}"
        )

@router.get("/repositories")
async def get_available_repositories():
    """
    Get list of repositories available for querying.

    In a full implementation, this would return repositories the user has access to.
    For now, returns a placeholder.
    """
    # TODO: Integrate with actual repository management
    return {
        "repositories": [
            {
                "id": "sample_repo",
                "name": "Sample Repository",
                "description": "A sample repository for testing",
                "indexed": True,
                "last_updated": "2024-01-01T00:00:00Z"
            }
        ],
        "total_count": 1
    }

@router.get("/stats")
async def get_pipeline_stats():
    """Get statistics about the query pipeline."""
    return rag_pipeline.get_pipeline_stats()

@router.get("/health")
async def check_query_health():
    """Health check for the query system."""
    try:
        # Quick health check
        stats = rag_pipeline.get_pipeline_stats()
        return {
            "status": "healthy",
            "pipeline": stats
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e)
        }

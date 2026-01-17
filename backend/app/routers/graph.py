from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from pydantic import BaseModel

from ..database import get_db
from ..graph_builder import GraphQueryEngine
from ..graph_structure import GraphManager, GraphNodeDB, GraphEdgeDB
from ..graph_search import GraphSearchManager

router = APIRouter()

class SubgraphRequest(BaseModel):
    node_ids: List[str]
    include_neighbors: bool = True

class DependenciesRequest(BaseModel):
    node_id: str
    max_depth: int = 3

class CallersRequest(BaseModel):
    node_id: str
    max_depth: int = 3

class SearchRequest(BaseModel):
    query: str
    node_types: Optional[List[str]] = None
    file_path: Optional[str] = None
    limit: int = 50

class RelatedNodesRequest(BaseModel):
    node_id: str
    relationship_types: Optional[List[str]] = None
    direction: str = "both"
    max_depth: int = 2

class ShortestPathRequest(BaseModel):
    start_node_id: str
    end_node_id: str
    max_depth: int = 10

class SuggestionsRequest(BaseModel):
    node_id: str
    limit: int = 5

@router.get("/repositories/{repo_id}/graph")
async def get_repository_graph(
    repo_id: str,
    node_type: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get graph data for a repository with optional filtering."""
    try:
        # Get nodes
        query = db.query(GraphNodeDB).filter(GraphNodeDB.repo_id == repo_id)

        if node_type:
            query = query.filter(GraphNodeDB.node_type == node_type)

        nodes = query.limit(limit).all()

        # Get corresponding edges
        node_ids = [node.id for node in nodes]
        edges = db.query(GraphEdgeDB).filter(
            GraphEdgeDB.repo_id == repo_id,
            GraphEdgeDB.source_id.in_(node_ids),
            GraphEdgeDB.target_id.in_(node_ids)
        ).all()

        # Transform to response format
        graph_data = {
            "nodes": [
                {
                    "id": node.id,
                    "type": node.node_type,
                    "name": node.name,
                    "properties": node.properties
                }
                for node in nodes
            ],
            "edges": [
                {
                    "id": edge.id,
                    "source": edge.source_id,
                    "target": edge.target_id,
                    "type": edge.edge_type,
                    "properties": edge.properties
                }
                for edge in edges
            ]
        }

        return graph_data

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve graph: {str(e)}")

@router.post("/graph/subgraph")
async def get_subgraph(request: SubgraphRequest, db: Session = Depends(get_db)):
    """Get subgraph for specified nodes."""
    try:
        query_engine = GraphQueryEngine()
        result = query_engine.get_subgraph(request.node_ids, request.include_neighbors)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get subgraph: {str(e)}")

@router.post("/graph/dependencies")
async def get_dependencies(request: DependenciesRequest, db: Session = Depends(get_db)):
    """Get dependencies of a node."""
    try:
        query_engine = GraphQueryEngine()
        result = query_engine.find_dependencies(request.node_id, request.max_depth)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dependencies: {str(e)}")

@router.post("/graph/callers")
async def get_callers(request: CallersRequest, db: Session = Depends(get_db)):
    """Get callers of a node."""
    try:
        query_engine = GraphQueryEngine()
        result = query_engine.find_callers(request.node_id, request.max_depth)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get callers: {str(e)}")

@router.get("/repositories/{repo_id}/graph/stats")
async def get_graph_stats(repo_id: str, db: Session = Depends(get_db)):
    """Get statistics about the repository's knowledge graph."""
    try:
        # Count nodes by type
        node_stats = db.query(
            GraphNodeDB.node_type,
            db.func.count(GraphNodeDB.id)
        ).filter(
            GraphNodeDB.repo_id == repo_id
        ).group_by(GraphNodeDB.node_type).all()

        # Count edges by type
        edge_stats = db.query(
            GraphEdgeDB.edge_type,
            db.func.count(GraphEdgeDB.id)
        ).filter(
            GraphEdgeDB.repo_id == repo_id
        ).group_by(GraphEdgeDB.edge_type).all()

        # Total counts
        total_nodes = sum(count for _, count in node_stats)
        total_edges = sum(count for _, count in edge_stats)

        return {
            "repository_id": repo_id,
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "node_types": dict(node_stats),
            "edge_types": dict(edge_stats)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get graph stats: {str(e)}")

@router.get("/repositories/{repo_id}/graph/node/{node_id}")
async def get_node_details(node_id: str, repo_id: str, db: Session = Depends(get_db)):
    """Get detailed information about a specific node."""
    try:
        graph_manager = GraphManager(db)
        node = graph_manager.get_node(node_id)

        if not node:
            raise HTTPException(status_code=404, detail="Node not found")

        # Get connected edges
        edges = graph_manager.get_edges_from_node(node_id)

        return {
            "node": {
                "id": node.id,
                "type": node.node_type.value,
                "name": node.name,
                "properties": node.properties,
                "repo_id": node.repo_id,
                "file_path": node.file_path,
                "start_line": node.start_line,
                "end_line": node.end_line
            },
            "connections": len(edges),
            "edge_types": list(set(edge.edge_type.value for edge in edges))
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get node details: {str(e)}")

@router.post("/repositories/{repo_id}/graph/search")
async def search_nodes(repo_id: str, request: SearchRequest):
    """Search for nodes in the repository graph."""
    try:
        result = GraphSearchManager.search_nodes(
            repo_id=repo_id,
            query=request.query,
            node_types=request.node_types,
            file_path=request.file_path,
            limit=request.limit
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to search nodes: {str(e)}")

@router.post("/graph/related")
async def find_related_nodes(request: RelatedNodesRequest):
    """Find nodes related to a given node."""
    try:
        result = GraphSearchManager.find_related_nodes(
            node_id=request.node_id,
            relationship_types=request.relationship_types,
            direction=request.direction,
            max_depth=request.max_depth
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to find related nodes: {str(e)}")

@router.post("/graph/path")
async def find_shortest_path(request: ShortestPathRequest):
    """Find the shortest path between two nodes."""
    try:
        result = GraphSearchManager.find_shortest_path(
            start_node_id=request.start_node_id,
            end_node_id=request.end_node_id,
            max_depth=request.max_depth
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to find path: {str(e)}")

@router.get("/repositories/{repo_id}/graph/analytics")
async def get_graph_analytics(repo_id: str):
    """Get comprehensive analytics about the repository's knowledge graph."""
    try:
        result = GraphSearchManager.get_graph_statistics(repo_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get analytics: {str(e)}")

@router.post("/graph/suggestions")
async def suggest_related_code(request: SuggestionsRequest):
    """Get suggestions for related code elements."""
    try:
        result = GraphSearchManager.suggest_related_code(
            node_id=request.node_id,
            limit=request.limit
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get suggestions: {str(e)}")

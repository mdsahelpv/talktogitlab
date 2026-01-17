from typing import List, Dict, Any, Optional, Set
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func
import re

from .database import get_db, GraphNodeDB, GraphEdgeDB
from .graph_structure import NodeType, EdgeType


class GraphSearchEngine:
    """Advanced search and traversal capabilities for the knowledge graph."""

    def __init__(self, db_session: Session):
        self.db = db_session

    def search_nodes(
        self,
        repo_id: str,
        query: str,
        node_types: Optional[List[str]] = None,
        file_path: Optional[str] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """Search for nodes by name/content with fuzzy matching."""
        try:
            # Build base query
            q = self.db.query(GraphNodeDB).filter(GraphNodeDB.repo_id == repo_id)

            # Add node type filter
            if node_types:
                q = q.filter(GraphNodeDB.node_type.in_(node_types))

            # Add file path filter
            if file_path:
                q = q.filter(GraphNodeDB.file_path == file_path)

            # Add text search
            if query:
                # Simple fuzzy search using LIKE
                search_term = f"%{query.lower()}%"
                q = q.filter(func.lower(GraphNodeDB.name).like(search_term))

            nodes = q.limit(limit).all()

            # Transform to response format
            results = []
            for node in nodes:
                results.append({
                    "id": node.id,
                    "name": node.name,
                    "type": node.node_type,
                    "file_path": node.file_path,
                    "start_line": node.start_line,
                    "end_line": node.end_line,
                    "properties": node.properties
                })

            return {
                "query": query,
                "total_results": len(results),
                "nodes": results
            }

        except Exception as e:
            return {"error": str(e), "nodes": []}

    def find_related_nodes(
        self,
        node_id: str,
        relationship_types: Optional[List[str]] = None,
        direction: str = "both",  # "outgoing", "incoming", "both"
        max_depth: int = 2
    ) -> Dict[str, Any]:
        """Find nodes related to a given node through graph traversal."""
        try:
            if direction in ["outgoing", "both"]:
                outgoing = self._find_related_nodes_direction(
                    node_id, relationship_types, "outgoing", max_depth
                )
            else:
                outgoing = []

            if direction in ["incoming", "both"]:
                incoming = self._find_related_nodes_direction(
                    node_id, relationship_types, "incoming", max_depth
                )
            else:
                incoming = []

            return {
                "source_node": node_id,
                "outgoing_relationships": outgoing,
                "incoming_relationships": incoming,
                "total_related": len(outgoing) + len(incoming)
            }

        except Exception as e:
            return {"error": str(e), "outgoing_relationships": [], "incoming_relationships": []}

    def _find_related_nodes_direction(
        self,
        node_id: str,
        relationship_types: Optional[List[str]],
        direction: str,
        max_depth: int
    ) -> List[Dict[str, Any]]:
        """Find related nodes in a specific direction using recursive traversal."""
        try:
            # Use recursive CTE for graph traversal
            if direction == "outgoing":
                source_col = GraphEdgeDB.source_id
                target_col = GraphEdgeDB.target_id
            else:  # incoming
                source_col = GraphEdgeDB.target_id
                target_col = GraphEdgeDB.source_id

            # Build the recursive query
            cte_query = self.db.query(
                GraphEdgeDB.target_id if direction == "outgoing" else GraphEdgeDB.source_id,
                GraphEdgeDB.edge_type,
                GraphEdgeDB.properties,
                func.cast(1, func.Integer).label('depth')
            ).filter(source_col == node_id)

            if relationship_types:
                cte_query = cte_query.filter(GraphEdgeDB.edge_type.in_(relationship_types))

            # Create recursive CTE
            from sqlalchemy import text
            recursive_query = text(f"""
                WITH RECURSIVE related_nodes AS (
                    SELECT
                        {"target_id" if direction == "outgoing" else "source_id"} as related_node_id,
                        edge_type,
                        properties,
                        1 as depth
                    FROM graph_edges
                    WHERE {"source_id" if direction == "outgoing" else "target_id"} = :node_id
                    {"AND edge_type IN :rel_types" if relationship_types else ""}

                    UNION ALL

                    SELECT
                        ge.{"target_id" if direction == "outgoing" else "source_id"},
                        ge.edge_type,
                        ge.properties,
                        rn.depth + 1
                    FROM graph_edges ge
                    JOIN related_nodes rn ON ge.{"source_id" if direction == "outgoing" else "target_id"} = rn.related_node_id
                    WHERE rn.depth < :max_depth
                )
                SELECT DISTINCT related_node_id, edge_type, properties, depth
                FROM related_nodes
                ORDER BY depth, related_node_id
            """)

            params = {"node_id": node_id, "max_depth": max_depth}
            if relationship_types:
                params["rel_types"] = tuple(relationship_types)

            results = self.db.execute(recursive_query, params).fetchall()

            # Get node details for each related node
            related_nodes = []
            seen_ids = set()

            for row in results:
                node_id_result = row[0]
                if node_id_result not in seen_ids:
                    seen_ids.add(node_id_result)

                    node = self.db.query(GraphNodeDB).filter(GraphNodeDB.id == node_id_result).first()
                    if node:
                        related_nodes.append({
                            "node": {
                                "id": node.id,
                                "name": node.name,
                                "type": node.node_type,
                                "file_path": node.file_path,
                                "properties": node.properties
                            },
                            "relationship": {
                                "type": row[1],
                                "properties": row[2],
                                "depth": row[3]
                            }
                        })

            return related_nodes

        except Exception as e:
            print(f"Error in _find_related_nodes_direction: {e}")
            return []

    def find_shortest_path(
        self,
        start_node_id: str,
        end_node_id: str,
        max_depth: int = 10
    ) -> Dict[str, Any]:
        """Find the shortest path between two nodes."""
        try:
            # Use BFS-style query to find shortest path
            path_query = text("""
                WITH RECURSIVE path_finder AS (
                    SELECT
                        source_id,
                        target_id,
                        edge_type,
                        properties,
                        ARRAY[source_id] as path,
                        1 as depth
                    FROM graph_edges
                    WHERE source_id = :start_id

                    UNION ALL

                    SELECT
                        ge.source_id,
                        ge.target_id,
                        ge.edge_type,
                        ge.properties,
                        pf.path || ge.source_id,
                        pf.depth + 1
                    FROM graph_edges ge
                    JOIN path_finder pf ON ge.source_id = pf.target_id
                    WHERE pf.depth < :max_depth
                      AND ge.target_id != ALL(pf.path)  -- Avoid cycles
                )
                SELECT * FROM path_finder
                WHERE target_id = :end_id
                ORDER BY depth
                LIMIT 1
            """)

            result = self.db.execute(
                path_query,
                {"start_id": start_node_id, "end_id": end_node_id, "max_depth": max_depth}
            ).first()

            if result:
                # Build path details
                path = result[4] + [result[1]]  # Add target to path
                path_edges = []

                for i in range(len(path) - 1):
                    edge = self.db.query(GraphEdgeDB).filter(
                        and_(
                            GraphEdgeDB.source_id == path[i],
                            GraphEdgeDB.target_id == path[i + 1]
                        )
                    ).first()
                    if edge:
                        path_edges.append({
                            "source": edge.source_id,
                            "target": edge.target_id,
                            "type": edge.edge_type,
                            "properties": edge.properties
                        })

                # Get node details
                path_nodes = []
                for node_id in path:
                    node = self.db.query(GraphNodeDB).filter(GraphNodeDB.id == node_id).first()
                    if node:
                        path_nodes.append({
                            "id": node.id,
                            "name": node.name,
                            "type": node.node_type,
                            "file_path": node.file_path
                        })

                return {
                    "path_found": True,
                    "start_node": start_node_id,
                    "end_node": end_node_id,
                    "path_length": len(path) - 1,
                    "nodes": path_nodes,
                    "edges": path_edges
                }
            else:
                return {
                    "path_found": False,
                    "start_node": start_node_id,
                    "end_node": end_node_id,
                    "message": "No path found within maximum depth"
                }

        except Exception as e:
            return {
                "error": str(e),
                "path_found": False
            }

    def get_graph_statistics(self, repo_id: str) -> Dict[str, Any]:
        """Get comprehensive statistics about the repository's knowledge graph."""
        try:
            # Node statistics
            node_stats = self.db.query(
                GraphNodeDB.node_type,
                func.count(GraphNodeDB.id)
            ).filter(GraphNodeDB.repo_id == repo_id).group_by(GraphNodeDB.node_type).all()

            # Edge statistics
            edge_stats = self.db.query(
                GraphEdgeDB.edge_type,
                func.count(GraphEdgeDB.id)
            ).filter(GraphEdgeDB.repo_id == repo_id).group_by(GraphEdgeDB.edge_type).all()

            # File statistics
            files_with_nodes = self.db.query(
                GraphNodeDB.file_path,
                func.count(GraphNodeDB.id)
            ).filter(
                and_(
                    GraphNodeDB.repo_id == repo_id,
                    GraphNodeDB.file_path.isnot(None)
                )
            ).group_by(GraphNodeDB.file_path).all()

            # Most connected nodes
            connected_nodes = self.db.query(
                GraphEdgeDB.source_id,
                func.count(GraphEdgeDB.id).label('connections')
            ).filter(GraphEdgeDB.repo_id == repo_id).group_by(GraphEdgeDB.source_id).order_by(
                func.count(GraphEdgeDB.id).desc()
            ).limit(10).all()

            # Get node details for most connected
            top_connected = []
            for node_id, count in connected_nodes:
                node = self.db.query(GraphNodeDB).filter(GraphNodeDB.id == node_id).first()
                if node:
                    top_connected.append({
                        "node": {
                            "id": node.id,
                            "name": node.name,
                            "type": node.node_type,
                            "file_path": node.file_path
                        },
                        "connection_count": count
                    })

            return {
                "repository_id": repo_id,
                "node_statistics": dict(node_stats),
                "edge_statistics": dict(edge_stats),
                "total_nodes": sum(count for _, count in node_stats),
                "total_edges": sum(count for _, count in edge_stats),
                "files_analyzed": len(files_with_nodes),
                "most_connected_nodes": top_connected
            }

        except Exception as e:
            return {"error": str(e)}

    def suggest_related_code(self, node_id: str, limit: int = 5) -> Dict[str, Any]:
        """Suggest related code elements based on graph connections."""
        try:
            # Find nodes connected through multiple relationship types
            related = self.find_related_nodes(node_id, max_depth=3)

            # Score suggestions based on relationship strength and type
            suggestions = []

            for rel in related.get("outgoing_relationships", []) + related.get("incoming_relationships", []):
                node = rel["node"]
                relationship = rel["relationship"]

                # Calculate relevance score
                score = self._calculate_relevance_score(relationship)

                suggestions.append({
                    "node": node,
                    "relationship": relationship,
                    "relevance_score": score
                })

            # Sort by score and return top suggestions
            suggestions.sort(key=lambda x: x["relevance_score"], reverse=True)
            top_suggestions = suggestions[:limit]

            return {
                "source_node": node_id,
                "suggestions": top_suggestions,
                "total_suggestions": len(suggestions)
            }

        except Exception as e:
            return {"error": str(e), "suggestions": []}

    def _calculate_relevance_score(self, relationship: Dict[str, Any]) -> float:
        """Calculate relevance score for a relationship."""
        base_scores = {
            "calls": 1.0,
            "imports": 0.9,
            "inherits": 0.8,
            "implements": 0.8,
            "uses": 0.7,
            "contains": 0.6,
            "references": 0.5
        }

        rel_type = relationship.get("type", "")
        depth = relationship.get("depth", 1)

        # Base score from relationship type
        base_score = base_scores.get(rel_type, 0.3)

        # Depth penalty (closer relationships are more relevant)
        depth_penalty = 1.0 / depth

        return base_score * depth_penalty


class GraphSearchManager:
    """High-level manager for graph search operations."""

    @staticmethod
    def search_nodes(repo_id: str, query: str, **kwargs) -> Dict[str, Any]:
        """Search nodes with automatic session management."""
        db = get_db()
        try:
            engine = GraphSearchEngine(db)
            return engine.search_nodes(repo_id, query, **kwargs)
        finally:
            db.close()

    @staticmethod
    def find_related_nodes(node_id: str, **kwargs) -> Dict[str, Any]:
        """Find related nodes with automatic session management."""
        db = get_db()
        try:
            engine = GraphSearchEngine(db)
            return engine.find_related_nodes(node_id, **kwargs)
        finally:
            db.close()

    @staticmethod
    def find_shortest_path(start_node_id: str, end_node_id: str, **kwargs) -> Dict[str, Any]:
        """Find shortest path with automatic session management."""
        db = get_db()
        try:
            engine = GraphSearchEngine(db)
            return engine.find_shortest_path(start_node_id, end_node_id, **kwargs)
        finally:
            db.close()

    @staticmethod
    def get_graph_statistics(repo_id: str) -> Dict[str, Any]:
        """Get graph statistics with automatic session management."""
        db = get_db()
        try:
            engine = GraphSearchEngine(db)
            return engine.get_graph_statistics(repo_id)
        finally:
            db.close()

    @staticmethod
    def suggest_related_code(node_id: str, **kwargs) -> Dict[str, Any]:
        """Suggest related code with automatic session management."""
        db = get_db()
        try:
            engine = GraphSearchEngine(db)
            return engine.suggest_related_code(node_id, **kwargs)
        finally:
            db.close()

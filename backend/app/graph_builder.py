from typing import Dict, List, Optional, Set, Any
from pathlib import Path
import uuid

from .graph_structure import NodeType, EdgeType, GraphNode, GraphEdge, GraphManager
from .tree_sitter_utils import CodeParser
from .language_framework_detection import LanguageFrameworkDetector
from .database import get_db


class GraphBuilder:
    """Builds code relationship graphs from repository analysis."""

    def __init__(self):
        self.code_parser = CodeParser()
        self.lang_detector = LanguageFrameworkDetector()

    def build_repository_graph(self, repo_path: str, repo_id: str) -> Dict[str, Any]:
        """Build complete code relationship graph for a repository."""
        db = get_db()
        graph_manager = GraphManager(db)

        try:
            # Detect languages and frameworks
            lang_info = self.lang_detector.detect_languages_and_frameworks(repo_path, repo_id)

            # Build graph from source files
            nodes_created = 0
            edges_created = 0

            for root, dirs, files in Path(repo_path).walk():
                for file_path in files:
                    full_path = root / file_path
                    relative_path = str(full_path.relative_to(repo_path))

                    # Check if it's a source file
                    if self._is_source_file(relative_path, lang_info):
                        file_nodes, file_edges = self._build_file_graph(
                            str(full_path), relative_path, repo_id
                        )
                        for node in file_nodes:
                            graph_manager.create_node(node)
                            nodes_created += 1
                        for edge in file_edges:
                            graph_manager.create_edge(edge)
                            edges_created += 1

            # Build inter-file relationships
            inter_edges = self._build_inter_file_relationships(repo_id)
            for edge in inter_edges:
                graph_manager.create_edge(edge)
                edges_created += 1

            db.commit()

            return {
                "nodes_created": nodes_created,
                "edges_created": edges_created,
                "status": "success"
            }

        except Exception as e:
            db.rollback()
            return {
                "error": str(e),
                "status": "failed"
            }
        finally:
            db.close()

    def _is_source_file(self, file_path: str, lang_info: Dict[str, Any]) -> bool:
        """Check if file is a source file that should be analyzed."""
        source_extensions = set()
        for lang_data in lang_info.get("languages", []):
            lang = lang_data.get("language", "").lower()
            if lang == "python":
                source_extensions.update({".py", ".pyi"})
            elif lang in ["javascript", "typescript"]:
                source_extensions.update({".js", ".ts", ".jsx", ".tsx"})
            elif lang == "java":
                source_extensions.update({".java"})
            elif lang == "c++":
                source_extensions.update({".cpp", ".cc", ".cxx", ".hpp", ".hxx"})
            elif lang == "c":
                source_extensions.update({".c", ".h"})
            elif lang == "go":
                source_extensions.update({".go"})
            elif lang == "rust":
                source_extensions.update({".rs"})
            # Add more languages as needed

        return any(file_path.endswith(ext) for ext in source_extensions)

    def _build_file_graph(self, full_path: str, relative_path: str, repo_id: str) -> tuple[List[GraphNode], List[GraphEdge]]:
        """Build graph for a single file."""
        nodes = []
        edges = []

        # Parse the file
        parse_result = self.code_parser.parse_file(full_path)
        if not parse_result or "error" in parse_result:
            return nodes, edges

        # Create file node
        file_node = GraphNode(
            id=f"{repo_id}:file:{relative_path}",
            node_type=NodeType.FILE,
            properties={
                "path": relative_path,
                "language": parse_result.get("language", "unknown"),
                "size": Path(full_path).stat().st_size
            },
            repo_id=repo_id,
            file_path=relative_path,
            name=Path(relative_path).name
        )
        nodes.append(file_node)

        # Process functions
        functions = parse_result.get("functions", [])
        for func in functions:
            func_node = GraphNode(
                id=f"{repo_id}:function:{relative_path}:{func['name']}:{func['start_line']}",
                node_type=NodeType.FUNCTION,
                properties={},
                repo_id=repo_id,
                file_path=relative_path,
                name=func['name'],
                start_line=func['start_line'],
                end_line=func['end_line']
            )
            nodes.append(func_node)

            # Create contains edge
            edges.append(GraphEdge(
                id=f"{file_node.id}:contains:{func_node.id}",
                source_id=file_node.id,
                target_id=func_node.id,
                edge_type=EdgeType.CONTAINS,
                properties={},
                repo_id=repo_id
            ))

        # Process classes
        classes = parse_result.get("classes", [])
        for cls in classes:
            class_node = GraphNode(
                id=f"{repo_id}:class:{relative_path}:{cls['name']}:{cls['start_line']}",
                node_type=NodeType.CLASS,
                properties={},
                repo_id=repo_id,
                file_path=relative_path,
                name=cls['name'],
                start_line=cls['start_line'],
                end_line=cls['end_line']
            )
            nodes.append(class_node)

            # Create contains edge
            edges.append(GraphEdge(
                id=f"{file_node.id}:contains:{class_node.id}",
                source_id=file_node.id,
                target_id=class_node.id,
                edge_type=EdgeType.CONTAINS,
                properties={},
                repo_id=repo_id
            ))

        # Process imports (create import edges)
        imports = parse_result.get("imports", [])
        for imp in imports:
            # For now, create a reference to the imported module
            # In a full implementation, we'd resolve these to actual nodes
            import_target = imp['module']
            import_node = GraphNode(
                id=f"{repo_id}:module:{import_target}",
                node_type=NodeType.MODULE,
                properties={"imported_from": relative_path},
                repo_id=repo_id,
                file_path=None,
                name=import_target
            )
            nodes.append(import_node)

            # Create import edge
            edges.append(GraphEdge(
                id=f"{file_node.id}:imports:{import_node.id}",
                source_id=file_node.id,
                target_id=import_node.id,
                edge_type=EdgeType.IMPORTS,
                properties={},
                repo_id=repo_id
            ))

        return nodes, edges

    def _create_ast_node(self, ast_node: Dict[str, Any], file_path: str, repo_id: str) -> tuple[str, Optional[GraphNode]]:
        """Create a graph node from AST node."""
        node_type = ast_node.get("type")
        name = ast_node.get("name", "")
        start_line = ast_node.get("start_line")
        end_line = ast_node.get("end_line")

        if not name:
            return "", None

        # Map AST type to NodeType
        graph_node_type = self._map_ast_type(node_type)
        if not graph_node_type:
            return "", None

        node_id = f"{repo_id}:{graph_node_type.value}:{file_path}:{name}:{start_line}"

        node = GraphNode(
            id=node_id,
            node_type=graph_node_type,
            properties={
                "ast_type": node_type,
                "signature": ast_node.get("signature", ""),
                "docstring": ast_node.get("docstring", "")
            },
            repo_id=repo_id,
            file_path=file_path,
            name=name,
            start_line=start_line,
            end_line=end_line
        )

        return node_id, node

    def _map_ast_type(self, ast_type: str) -> Optional[NodeType]:
        """Map AST node type to graph NodeType."""
        type_mapping = {
            "function": NodeType.FUNCTION,
            "method": NodeType.METHOD,
            "class": NodeType.CLASS,
            "interface": NodeType.INTERFACE,
            "variable": NodeType.VARIABLE,
            "constant": NodeType.CONSTANT,
            "type": NodeType.TYPE,
        }
        return type_mapping.get(ast_type.lower())

    def _map_relationship_type(self, rel_type: str) -> Optional[EdgeType]:
        """Map relationship type to EdgeType."""
        rel_mapping = {
            "calls": EdgeType.CALLS,
            "inherits": EdgeType.INHERITS,
            "implements": EdgeType.IMPLEMENTS,
            "imports": EdgeType.IMPORTS,
            "uses": EdgeType.USES,
            "defines": EdgeType.DEFINES,
            "references": EdgeType.REFERENCES,
        }
        return rel_mapping.get(rel_type.lower())

    def _build_inter_file_relationships(self, repo_id: str) -> List[GraphEdge]:
        """Build relationships between files (imports, etc.)."""
        edges = []
        db = get_db()

        try:
            # Get all import relationships
            import_nodes = db.query(GraphNodeDB).filter(
                GraphNodeDB.repo_id == repo_id,
                GraphNodeDB.node_type == NodeType.FUNCTION.value  # Actually, we need to find import statements
            ).all()

            # This is simplified - in practice, we'd need to analyze import statements
            # and match them to exported symbols across files

            # For now, return empty list - inter-file relationships would require
            # more sophisticated analysis of import/export patterns

        finally:
            db.close()

        return edges


class GraphQueryEngine:
    """Query engine for graph traversal and analysis."""

    def __init__(self):
        pass

    def find_dependencies(self, node_id: str, max_depth: int = 3) -> Dict[str, Any]:
        """Find all dependencies of a node using graph traversal."""
        db = get_db()

        try:
            # Use recursive CTE to find all reachable nodes
            # This is a simplified implementation
            result = db.execute("""
                WITH RECURSIVE dependency_tree AS (
                    SELECT target_id, 1 as depth
                    FROM graph_edges
                    WHERE source_id = :node_id
                      AND edge_type IN ('calls', 'uses', 'imports')

                    UNION ALL

                    SELECT ge.target_id, dt.depth + 1
                    FROM graph_edges ge
                    JOIN dependency_tree dt ON ge.source_id = dt.target_id
                    WHERE dt.depth < :max_depth
                )
                SELECT DISTINCT target_id, depth
                FROM dependency_tree
                ORDER BY depth, target_id
            """, {"node_id": node_id, "max_depth": max_depth}).fetchall()

            dependencies = []
            for row in result:
                dependencies.append({
                    "node_id": row[0],
                    "depth": row[1]
                })

            return {"dependencies": dependencies}

        finally:
            db.close()

    def find_callers(self, node_id: str, max_depth: int = 3) -> Dict[str, Any]:
        """Find all nodes that call/use this node."""
        db = get_db()

        try:
            result = db.execute("""
                WITH RECURSIVE caller_tree AS (
                    SELECT source_id, 1 as depth
                    FROM graph_edges
                    WHERE target_id = :node_id
                      AND edge_type IN ('calls', 'uses', 'references')

                    UNION ALL

                    SELECT ge.source_id, ct.depth + 1
                    FROM graph_edges ge
                    JOIN caller_tree ct ON ge.target_id = ct.source_id
                    WHERE ct.depth < :max_depth
                )
                SELECT DISTINCT source_id, depth
                FROM caller_tree
                ORDER BY depth, source_id
            """, {"node_id": node_id, "max_depth": max_depth}).fetchall()

            callers = []
            for row in result:
                callers.append({
                    "node_id": row[0],
                    "depth": row[1]
                })

            return {"callers": callers}

        finally:
            db.close()

    def get_subgraph(self, node_ids: List[str], include_neighbors: bool = True) -> Dict[str, Any]:
        """Get subgraph containing specified nodes and optionally their neighbors."""
        db = get_db()

        try:
            # Get nodes
            nodes_query = db.query(GraphNodeDB).filter(GraphNodeDB.id.in_(node_ids))
            nodes = []
            for node in nodes_query:
                nodes.append({
                    "id": node.id,
                    "type": node.node_type,
                    "name": node.name,
                    "properties": node.properties
                })

            # Get edges between these nodes
            edges_query = db.query(GraphEdgeDB).filter(
                GraphEdgeDB.source_id.in_(node_ids),
                GraphEdgeDB.target_id.in_(node_ids)
            )
            edges = []
            for edge in edges_query:
                edges.append({
                    "id": edge.id,
                    "source": edge.source_id,
                    "target": edge.target_id,
                    "type": edge.edge_type,
                    "properties": edge.properties
                })

            if include_neighbors:
                # Add neighbor nodes and edges
                neighbor_ids = set()
                for edge in edges:
                    neighbor_ids.add(edge["source"])
                    neighbor_ids.add(edge["target"])

                # Get edges to/from neighbors
                neighbor_edges = db.query(GraphEdgeDB).filter(
                    (GraphEdgeDB.source_id.in_(list(neighbor_ids))) |
                    (GraphEdgeDB.target_id.in_(list(neighbor_ids)))
                ).limit(100)  # Limit for performance

                for edge in neighbor_edges:
                    if edge.id not in [e["id"] for e in edges]:
                        edges.append({
                            "id": edge.id,
                            "source": edge.source_id,
                            "target": edge.target_id,
                            "type": edge.edge_type,
                            "properties": edge.properties
                        })

                # Add neighbor nodes
                for nid in neighbor_ids:
                    if nid not in [n["id"] for n in nodes]:
                        n = db.query(GraphNodeDB).filter(GraphNodeDB.id == nid).first()
                        if n:
                            nodes.append({
                                "id": n.id,
                                "type": n.node_type,
                                "name": n.name,
                                "properties": n.properties
                            })

            return {"nodes": nodes, "edges": edges}

        finally:
            db.close()

from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, Text, ForeignKey, JSON, Index
from sqlalchemy.orm import relationship

from .database import Base


class NodeType(str, Enum):
    """Types of nodes in the code relationship graph."""
    FILE = "file"
    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    VARIABLE = "variable"
    CONSTANT = "constant"
    TYPE = "type"
    INTERFACE = "interface"


class EdgeType(str, Enum):
    """Types of relationships between nodes."""
    CONTAINS = "contains"  # e.g., file contains class
    CALLS = "calls"  # function calls function
    INHERITS = "inherits"  # class inherits from class
    IMPLEMENTS = "implements"  # class implements interface
    IMPORTS = "imports"  # module imports module/symbol
    USES = "uses"  # uses variable/type
    DEFINES = "defines"  # defines variable/function
    REFERENCES = "references"  # general reference


class GraphNode(BaseModel):
    """Pydantic model for graph nodes."""
    id: str
    node_type: NodeType
    properties: Dict[str, Any]
    repo_id: str
    file_path: Optional[str] = None
    name: str
    start_line: Optional[int] = None
    end_line: Optional[int] = None


class GraphEdge(BaseModel):
    """Pydantic model for graph edges."""
    id: str
    source_id: str
    target_id: str
    edge_type: EdgeType
    properties: Dict[str, Any]
    repo_id: str


class GraphNodeDB(Base):
    """SQLAlchemy model for storing graph nodes in PostgreSQL."""
    __tablename__ = "graph_nodes"

    id = Column(String, primary_key=True)
    node_type = Column(String, nullable=False)  # Store enum as string
    properties = Column(JSON, nullable=False, default=dict)
    repo_id = Column(String, nullable=False)
    file_path = Column(String)
    name = Column(String, nullable=False)
    start_line = Column(Integer)
    end_line = Column(Integer)

    # Indexes for performance
    __table_args__ = (
        Index('idx_graph_nodes_repo_type', 'repo_id', 'node_type'),
        Index('idx_graph_nodes_file_path', 'file_path'),
        Index('idx_graph_nodes_name', 'name'),
    )


class GraphEdgeDB(Base):
    """SQLAlchemy model for storing graph edges in PostgreSQL."""
    __tablename__ = "graph_edges"

    id = Column(String, primary_key=True)
    source_id = Column(String, ForeignKey('graph_nodes.id'), nullable=False)
    target_id = Column(String, ForeignKey('graph_nodes.id'), nullable=False)
    edge_type = Column(String, nullable=False)  # Store enum as string
    properties = Column(JSON, nullable=False, default=dict)
    repo_id = Column(String, nullable=False)

    # Relationships
    source_node = relationship("GraphNodeDB", foreign_keys=[source_id])
    target_node = relationship("GraphNodeDB", foreign_keys=[target_id])

    # Indexes for performance
    __table_args__ = (
        Index('idx_graph_edges_repo_type', 'repo_id', 'edge_type'),
        Index('idx_graph_edges_source', 'source_id'),
        Index('idx_graph_edges_target', 'target_id'),
        Index('idx_graph_edges_source_target', 'source_id', 'target_id'),
    )


class GraphManager:
    """Manager for graph operations using PostgreSQL storage."""

    def __init__(self, db_session):
        self.db = db_session

    def create_node(self, node: GraphNode) -> GraphNode:
        """Create a new node in the graph."""
        db_node = GraphNodeDB(
            id=node.id,
            node_type=node.node_type.value,
            properties=node.properties,
            repo_id=node.repo_id,
            file_path=node.file_path,
            name=node.name,
            start_line=node.start_line,
            end_line=node.end_line
        )
        self.db.add(db_node)
        self.db.commit()
        self.db.refresh(db_node)
        return node

    def create_edge(self, edge: GraphEdge) -> GraphEdge:
        """Create a new edge in the graph."""
        db_edge = GraphEdgeDB(
            id=edge.id,
            source_id=edge.source_id,
            target_id=edge.target_id,
            edge_type=edge.edge_type.value,
            properties=edge.properties,
            repo_id=edge.repo_id
        )
        self.db.add(db_edge)
        self.db.commit()
        self.db.refresh(db_edge)
        return edge

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Retrieve a node by ID."""
        db_node = self.db.query(GraphNodeDB).filter(GraphNodeDB.id == node_id).first()
        if not db_node:
            return None
        return GraphNode(
            id=db_node.id,
            node_type=NodeType(db_node.node_type),
            properties=db_node.properties,
            repo_id=db_node.repo_id,
            file_path=db_node.file_path,
            name=db_node.name,
            start_line=db_node.start_line,
            end_line=db_node.end_line
        )

    def get_edges_from_node(self, node_id: str, edge_type: Optional[EdgeType] = None) -> list[GraphEdge]:
        """Get all edges originating from a node."""
        query = self.db.query(GraphEdgeDB).filter(GraphEdgeDB.source_id == node_id)
        if edge_type:
            query = query.filter(GraphEdgeDB.edge_type == edge_type.value)
        db_edges = query.all()
        return [
            GraphEdge(
                id=edge.id,
                source_id=edge.source_id,
                target_id=edge.target_id,
                edge_type=EdgeType(edge.edge_type),
                properties=edge.properties,
                repo_id=edge.repo_id
            )
            for edge in db_edges
        ]

    def delete_repository_graph(self, repo_id: str) -> bool:
        """Delete all nodes and edges for a repository."""
        try:
            # Delete edges first due to foreign key constraints
            self.db.query(GraphEdgeDB).filter(GraphEdgeDB.repo_id == repo_id).delete()
            self.db.query(GraphNodeDB).filter(GraphNodeDB.repo_id == repo_id).delete()
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            return False

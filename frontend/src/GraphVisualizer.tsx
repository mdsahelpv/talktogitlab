import React, { useCallback, useMemo, useState, useEffect } from 'react';
import ReactFlow, {
  Node,
  Edge,
  addEdge,
  Connection,
  useNodesState,
  useEdgesState,
  Controls,
  Background,
  MiniMap,
} from 'reactflow';
import 'reactflow/dist/style.css';

interface GraphData {
  nodes: Array<{
    id: string;
    type: string;
    name: string;
    properties: Record<string, any>;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    type: string;
    properties: Record<string, any>;
  }>;
}

interface GraphVisualizerProps {
  graphData: GraphData;
  repoId: string;
  onNodeClick?: (nodeId: string) => void;
}

const GraphVisualizer: React.FC<GraphVisualizerProps> = ({ graphData, onNodeClick }) => {
  // Transform backend data to ReactFlow format
  const initialNodes: Node[] = useMemo(() =>
    graphData.nodes.map((node, index) => ({
      id: node.id,
      type: 'default',
      position: {
        x: Math.random() * 500,
        y: Math.random() * 500
      },
      data: {
        label: `${node.type}: ${node.name}`,
        nodeType: node.type,
        properties: node.properties
      },
      style: {
        background: getNodeColor(node.type),
        color: 'white',
        border: '1px solid #222',
        borderRadius: '5px',
        padding: '10px',
      },
    })), [graphData.nodes]
  );

  const initialEdges: Edge[] = useMemo(() =>
    graphData.edges.map(edge => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: 'default',
      label: edge.type,
      style: { stroke: getEdgeColor(edge.type) },
    })), [graphData.edges]
  );

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  const onConnect = useCallback(
    (params: Connection) => setEdges((eds) => addEdge(params, eds)),
    [setEdges]
  );

  const handleNodeClick = useCallback((event: React.MouseEvent, node: Node) => {
    if (onNodeClick) {
      onNodeClick(node.id);
    }
  }, [onNodeClick]);

  return (
    <div style={{ width: '100%', height: '600px' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onNodeClick={handleNodeClick}
        fitView
      >
        <Controls />
        <MiniMap />
        <Background color="#aaa" gap={16} />
      </ReactFlow>
    </div>
  );
};

// Helper functions for styling
function getNodeColor(nodeType: string): string {
  const colors: Record<string, string> = {
    file: '#4CAF50',
    function: '#2196F3',
    class: '#FF9800',
    method: '#9C27B0',
    variable: '#607D8B',
    module: '#795548',
    interface: '#00BCD4',
    type: '#8BC34A',
    constant: '#FF5722',
  };
  return colors[nodeType] || '#9E9E9E';
}

function getEdgeColor(edgeType: string): string {
  const colors: Record<string, string> = {
    contains: '#4CAF50',
    calls: '#2196F3',
    imports: '#FF9800',
    uses: '#9C27B0',
    inherits: '#FF5722',
    implements: '#00BCD4',
    references: '#607D8B',
  };
  return colors[edgeType] || '#9E9E9E';
}

export default GraphVisualizer;

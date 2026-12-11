/**
 * AOS Production Dashboard — React + React Flow.
 *
 * Shows the agent orchestration graph visually with real-time updates.
 */

import React, { useCallback, useMemo } from 'react';
import {
  ReactFlow,
  Node,
  Edge,
  Background,
  Controls,
  MiniMap,
  Position,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';

// Agent graph nodes
const initialNodes: Node[] = [
  {
    id: 'gateway',
    position: { x: 50, y: 200 },
    data: { label: '🌐 Gateway (Rust/Axum)' },
    type: 'input',
    sourcePosition: Position.Right,
  },
  {
    id: 'nats',
    position: { x: 300, y: 200 },
    data: { label: '📨 NATS JetStream' },
    sourcePosition: Position.Right,
    targetPosition: Position.Left,
  },
  {
    id: 'sidecar',
    position: { x: 550, y: 200 },
    data: { label: '⚙️ Sidecar (Rust)' },
    sourcePosition: Position.Right,
    targetPosition: Position.Left,
  },
  {
    id: 'supervisor',
    position: { x: 800, y: 200 },
    data: { label: '🧠 Supervisor' },
    sourcePosition: Position.Right,
    targetPosition: Position.Left,
  },
  {
    id: 'researcher',
    position: { x: 1050, y: 50 },
    data: { label: '🔍 Researcher' },
    targetPosition: Position.Left,
    sourcePosition: Position.Right,
  },
  {
    id: 'coder',
    position: { x: 1050, y: 200 },
    data: { label: '💻 Coder' },
    targetPosition: Position.Left,
    sourcePosition: Position.Right,
  },
  {
    id: 'writer',
    position: { x: 1050, y: 350 },
    data: { label: '✍️ Writer' },
    targetPosition: Position.Left,
    sourcePosition: Position.Right,
  },
  {
    id: 'reviewer',
    position: { x: 1300, y: 200 },
    data: { label: '📋 Reviewer' },
    targetPosition: Position.Left,
    sourcePosition: Position.Left,
  },
];

const initialEdges: Edge[] = [
  { id: 'e1', source: 'gateway', target: 'nats', animated: true, label: 'publish' },
  { id: 'e2', source: 'nats', target: 'sidecar', animated: true, label: 'pull' },
  { id: 'e3', source: 'sidecar', target: 'supervisor', animated: true, label: 'IPC' },
  { id: 'e4', source: 'supervisor', target: 'researcher', label: 'assign' },
  { id: 'e5', source: 'supervisor', target: 'coder', label: 'assign' },
  { id: 'e6', source: 'supervisor', target: 'writer', label: 'assign' },
  { id: 'e7', source: 'researcher', target: 'reviewer', label: 'result' },
  { id: 'e8', source: 'coder', target: 'reviewer', label: 'result' },
  { id: 'e9', source: 'writer', target: 'reviewer', label: 'result' },
  { id: 'e10', source: 'reviewer', target: 'supervisor', animated: true, label: 'feedback', style: { stroke: '#ff6b6b' } },
];

export default function App() {
  return (
    <div style={{ width: '100vw', height: '100vh' }}>
      <div style={{ padding: '16px', background: '#1a1a2e', color: 'white' }}>
        <h1 style={{ margin: 0, fontSize: '1.5rem' }}>
          🤖 AOS — Agent Orchestration System
        </h1>
        <p style={{ margin: '4px 0 0', opacity: 0.7, fontSize: '0.9rem' }}>
          Multi-agent pipeline with real-time flow visualization
        </p>
      </div>
      <div style={{ width: '100%', height: 'calc(100vh - 80px)' }}>
        <ReactFlow
          nodes={initialNodes}
          edges={initialEdges}
          fitView
          attributionPosition="bottom-left"
        >
          <Background />
          <Controls />
          <MiniMap />
        </ReactFlow>
      </div>
    </div>
  );
}

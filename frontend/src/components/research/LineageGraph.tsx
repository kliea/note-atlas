import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type ColorMode,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { LeadItem, StudyDetail, StudyState } from "../../types";

// Ancestor → Parent → this paper, left to right. Siblings sit beside the paper.
const ROW = 118;
const GENERATION = 320;
const BESIDE = 280;
const SIBLINGS_BESIDE = 8;

type StudyNodeData = { title: string; year: number | null; state: StudyState; role: string; focus: boolean };

function StudyNode({ data }: NodeProps<Node<StudyNodeData>>) {
  return (
    <div className={`research-node surface research-node-${data.state} ${data.focus ? "focus" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <div className="research-node-role">{data.role}</div>
      <div className="research-node-title">{data.title}</div>
      <div className="research-muted">
        {data.year ?? "—"} · {data.state === "paper" ? "Paper" : "Lead"}
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { study: StudyNode };

type Card = {
  id: number;
  title: string;
  year: number | null;
  state: StudyState;
  role: string;
};

function cardOf(item: { study_id: number; title: string; year: number | null; state: StudyState }, role: string): Card {
  return { id: item.study_id, title: item.title, year: item.year, state: item.state, role };
}

function buildLineage(detail: StudyDetail): { nodes: Node<StudyNodeData>[]; edges: Edge[]; byId: Map<number, Card> } {
  const parents = detail.parents
    .filter((parent) => parent.is_parent)
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0) || a.study_id - b.study_id);
  const parentIds = new Set(parents.map((parent) => parent.study_id));
  const hop1 = detail.ancestors.filter(
    (ancestor) =>
      ancestor.hop === 1 &&
      ancestor.study_id !== detail.id &&
      !parentIds.has(ancestor.study_id) &&
      ancestor.via.some((id) => parentIds.has(id)),
  );
  const hop1Ids = new Set(hop1.map((ancestor) => ancestor.study_id));
  const hop2 = detail.ancestors.filter(
    (ancestor) =>
      ancestor.hop === 2 &&
      ancestor.study_id !== detail.id &&
      !parentIds.has(ancestor.study_id) &&
      !hop1Ids.has(ancestor.study_id) &&
      ancestor.via.some((id) => hop1Ids.has(id)),
  );
  const siblings = detail.siblings.filter((sibling) => sibling.study_id !== detail.id).slice(0, SIBLINGS_BESIDE);

  const under = (items: LeadItem[], hosts: Set<number>) => {
    const grouped = new Map<number, LeadItem[]>();
    for (const item of items) {
      const via = item.via.find((id) => hosts.has(id));
      if (via === undefined || grouped.get(via)?.some((kept) => kept.study_id === item.study_id)) continue;
      grouped.set(via, [...(grouped.get(via) ?? []), item]);
    }
    return grouped;
  };
  const hop1Under = under(hop1, parentIds);
  const hop2Under = under(hop2, hop1Ids);

  const placed = new Map<number, { x: number; y: number; card: Card }>();
  const xHop2 = 0;
  const xHop1 = GENERATION;
  const xParent = GENERATION * 2;
  const xPaper = GENERATION * 3;
  const xSibling = xPaper + BESIDE;

  const put = (id: number, x: number, y: number, card: Card) => {
    if (!placed.has(id)) placed.set(id, { x, y, card });
  };

  let cursor = 0;
  for (const parent of parents) {
    const attached = hop1Under.get(parent.study_id) ?? [];
    const top = cursor;
    let height = 0;
    if (attached.length === 0) {
      height = ROW;
    } else {
      for (const ancestor of attached) {
        const older = hop2Under.get(ancestor.study_id) ?? [];
        const band = Math.max(older.length, 1) * ROW;
        if (older.length === 0) {
          put(ancestor.study_id, xHop1, top + height, cardOf(ancestor, "Ancestor"));
        } else {
          older.forEach((item, index) => {
            put(item.study_id, xHop2, top + height + index * ROW, cardOf(item, "Ancestor · 2 hops"));
          });
          put(
            ancestor.study_id,
            xHop1,
            top + height + ((older.length - 1) * ROW) / 2,
            cardOf(ancestor, "Ancestor"),
          );
        }
        height += band;
      }
    }
    put(parent.study_id, xParent, top + (height - ROW) / 2, cardOf(parent, "Parent"));
    cursor += height;
  }

  const parentYs = parents.map((parent) => placed.get(parent.study_id)?.y).filter((y): y is number => y !== undefined);
  const paperY = parentYs.length === 0 ? 0 : parentYs.reduce((sum, y) => sum + y, 0) / parentYs.length;
  put(detail.id, xPaper, paperY, {
    id: detail.id,
    title: detail.title,
    year: detail.year,
    state: detail.state,
    role: "This paper",
  });
  siblings.forEach((sibling, index) => {
    put(
      sibling.study_id,
      xSibling,
      paperY + (index - (siblings.length - 1) / 2) * ROW,
      cardOf(sibling, "Sibling"),
    );
  });

  const nodes: Node<StudyNodeData>[] = [...placed.values()].map(({ x, y, card }) => ({
    id: String(card.id),
    type: "study",
    position: { x, y },
    data: { title: card.title, year: card.year, state: card.state, role: card.role, focus: card.id === detail.id },
  }));

  const edges: Edge[] = [];
  const arrow = (from: number, to: number, mentions = 0) => {
    if (!placed.has(from) || !placed.has(to) || from === to) return;
    edges.push({
      id: `${from}-${to}`,
      source: String(from),
      target: String(to),
      type: "smoothstep",
      markerEnd: { type: MarkerType.ArrowClosed },
      label: mentions > 3 ? `${mentions}×` : undefined,
      style: { strokeWidth: Math.min(1 + mentions / 2, 4) },
    });
  };
  for (const ancestor of hop2) {
    for (const via of ancestor.via) arrow(ancestor.study_id, via);
  }
  for (const ancestor of hop1) {
    for (const via of ancestor.via) arrow(ancestor.study_id, via);
  }
  for (const parent of parents) arrow(parent.study_id, detail.id, parent.mention_count);
  for (const sibling of siblings) {
    if (!placed.has(sibling.study_id)) continue;
    edges.push({
      id: `beside-${detail.id}-${sibling.study_id}`,
      source: String(detail.id),
      target: String(sibling.study_id),
      type: "smoothstep",
      style: { strokeDasharray: "4 4", strokeWidth: 1 },
    });
  }

  return { nodes, edges, byId: new Map([...placed.values()].map(({ card }) => [card.id, card])) };
}

function LineageCanvas({
  nodes,
  edges,
  colorMode,
  onPick,
  onOpen,
}: {
  nodes: Node[];
  edges: Edge[];
  colorMode: ColorMode;
  onPick: (studyId: number | null) => void;
  onOpen: (studyId: number) => void;
}) {
  const { fitView } = useReactFlow();
  useEffect(() => {
    const frame = requestAnimationFrame(() => fitView({ padding: 0.16, duration: 0 }));
    return () => cancelAnimationFrame(frame);
  }, [nodes, edges, fitView]);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      colorMode={colorMode}
      fitView
      minZoom={0.12}
      nodesConnectable={false}
      nodesDraggable={false}
      onNodeClick={(_, node) => onPick(Number(node.id))}
      onNodeDoubleClick={(_, node) => {
        onPick(null);
        onOpen(Number(node.id));
      }}
    >
      <Background />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

type LineageGraphProps = {
  detail: StudyDetail;
  colorMode: ColorMode;
  onOpen: (studyId: number) => void;
};

export function LineageGraph({ detail, colorMode, onOpen }: LineageGraphProps) {
  const [picked, setPicked] = useState<number | null>(null);

  const { nodes, edges, byId } = useMemo(() => buildLineage(detail), [detail]);

  if (detail.state !== "paper") {
    return <p className="research-muted">A Lead has no Lineage of its own. Upload its PDF to trace it.</p>;
  }
  const chosen = picked === null ? null : byId.get(picked);

  return (
    <div className="research-lineage">
      <div className="research-lineage-canvas">
        <ReactFlowProvider>
          <LineageCanvas
            nodes={nodes}
            edges={edges}
            colorMode={colorMode}
            onPick={setPicked}
            onOpen={onOpen}
          />
        </ReactFlowProvider>
      </div>
      <p className="research-muted research-lineage-hint">
        Ancestor → Parent → this paper. Siblings sit beside it. Click a Study · double-click to re-centre · dashed card = Lead
      </p>
      {chosen && (
        <div className="research-callout">
          <span>
            <strong>{chosen.title}</strong> {chosen.year ? `(${chosen.year})` : ""} · {chosen.role}
          </span>
          <button type="button" className="nav-btn" onClick={() => onOpen(chosen.id)}>
            Open
          </button>
        </div>
      )}
    </div>
  );
}

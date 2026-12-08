import type { TaskOut } from '@/types/api';

export interface PlanNode {
  task: TaskOut;
  children: PlanNode[];
}

export interface PlanRowView {
  node: PlanNode;
  /** 0 for epics. */
  depth: number;
}

function byPosition(a: TaskOut, b: TaskOut): number {
  return a.position - b.position;
}

/** Nests the flat list by `parent_id`, siblings ordered by `position`. */
export function buildPlanTree(tasks: readonly TaskOut[]): PlanNode[] {
  const childrenOf = (parentId: string | null): PlanNode[] =>
    tasks
      .filter((task) => task.parent_id === parentId)
      .sort(byPosition)
      .map((task) => ({ task, children: childrenOf(task.id) }));
  return childrenOf(null);
}

export function descendantCount(node: PlanNode): number {
  return node.children.reduce((count, child) => count + 1 + descendantCount(child), 0);
}

export function findNode(roots: readonly PlanNode[], id: string): PlanNode | undefined {
  for (const node of roots) {
    if (node.task.id === id) return node;
    const found = findNode(node.children, id);
    if (found) return found;
  }
  return undefined;
}

/** Every node, depth-first. */
export function allNodes(roots: readonly PlanNode[]): PlanNode[] {
  return roots.flatMap((node) => [node, ...allNodes(node.children)]);
}

/** The rows on screen: each node, plus its children while it's open. */
export function visibleRows(roots: readonly PlanNode[], open: ReadonlySet<string>, depth = 0): PlanRowView[] {
  return roots.flatMap((node) => [
    { node, depth },
    ...(open.has(node.task.id) ? visibleRows(node.children, open, depth + 1) : []),
  ]);
}

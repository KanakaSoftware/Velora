import { STORY_POINT_DECIMALS } from '../constants';
import { allNodes, type PlanNode } from './planTree';

const POINTS_SCALE = 10 ** STORY_POINT_DECIMALS;

/** Points rounded to one decimal place, so sums like 0.1 + 0.2 show as 0.3. */
export function roundPoints(points: number): number {
  return Math.round(points * POINTS_SCALE) / POINTS_SCALE;
}

/** An item's story points: its own estimate when it has no children, else the sum of its children. */
export function storyPoints(node: PlanNode): number {
  if (node.children.length === 0) return node.task.estimate ?? 0;
  return roundPoints(node.children.reduce((total, child) => total + storyPoints(child), 0));
}

/** The plan's total: the sum of the epic totals. */
export function planTotal(roots: readonly PlanNode[]): number {
  return roundPoints(roots.reduce((total, node) => total + storyPoints(node), 0));
}

/** Rolled-up points of every item, by id. */
export function pointsById(roots: readonly PlanNode[]): Map<string, number> {
  return new Map(allNodes(roots).map((node) => [node.task.id, storyPoints(node)]));
}

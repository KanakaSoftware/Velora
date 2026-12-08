import type { Priority, TaskType } from '@/types/api';

/** The item drawer's edit form; empty text stands for `null`. */
export interface ItemEditValues {
  title: string;
  /** Points as typed; `null` for an item with children, whose points are rolled up. */
  points: string | null;
  description: string;
  acceptanceCriteria: string[];
  type: TaskType | null;
  priority: Priority | null;
  persona: string;
  narrative: string;
  linkedBr: string;
}

export type ItemEditField = keyof ItemEditValues;
export type ItemEditErrors = Partial<Record<ItemEditField, string>>;

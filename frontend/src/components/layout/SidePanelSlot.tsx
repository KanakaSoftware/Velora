import { createContext, useContext, type ReactNode } from 'react';
import { createPortal } from 'react-dom';

const SidePanelSlotContext = createContext<HTMLElement | null>(null);

export const SidePanelSlotProvider = SidePanelSlotContext.Provider;

/** Renders a page's side panel as the shell's full-height third column, beside the scrolling content. */
export function SidePanelPortal({ children }: { children: ReactNode }) {
  const slot = useContext(SidePanelSlotContext);
  return slot ? createPortal(children, slot) : null;
}

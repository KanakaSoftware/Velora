// Workaround for a Mermaid bug (12.2.0 and 12.3.0, upstream mermaid#8472): inside a state's braces, a line that
// mentions that state (or a state enclosing it) makes Mermaid loop forever, for example:
//
//   state Pending {
//     note right of Pending : …   ← hangs
//     Packing --> Pending         ← hangs
//   }
//   Start --> Pending             ← fine: outside the braces
//
// `mermaid.parse` accepts it and `render` never throws, so the tab freezes with no error fallback.
// Diagrams matching this are skipped before render.

const LINE_BREAK = /\r?\n/;
const COMMENT = /%%.*$/;
/** `state X {` or `state "Label" as X {`; group 1 is the id. */
const COMPOSITE_OPEN = /^state\s+(?:"[^"]*"\s+as\s+)?([^\s{"]+)\s*\{$/;
const COMPOSITE_CLOSE = /^\}$/;
/** `note left of X` / `note right of X`, with or without `: text`; group 1 is the target. */
const NOTE = /^note\s+(?:left|right)\s+of\s+([^\s:]+)/;
/** `A --> B`, with or without `: label`; groups 1 and 2 are the endpoints. */
const TRANSITION = /^([^\s:]+?)\s*-->\s*([^\s:]+)/;

/** State ids a line points at: a note's target or a transition's endpoints. */
function referencedIds(line: string) {
  const note = NOTE.exec(line);
  if (note) return [note[1]];
  const transition = TRANSITION.exec(line);
  return transition ? [transition[1], transition[2]] : [];
}

/** Whether a note or transition inside a composite state names that state or one enclosing it. */
export function referencesEnclosingComposite(source: string) {
  const openComposites: string[] = [];
  for (const rawLine of source.split(LINE_BREAK)) {
    const line = rawLine.replace(COMMENT, '').trim();
    const opened = COMPOSITE_OPEN.exec(line)?.[1];
    if (opened) {
      openComposites.push(opened);
      continue;
    }
    if (COMPOSITE_CLOSE.test(line)) {
      openComposites.pop();
      continue;
    }
    if (referencedIds(line).some((id) => openComposites.includes(id))) return true;
  }
  return false;
}

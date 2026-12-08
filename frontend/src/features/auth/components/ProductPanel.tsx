import {
  PANEL_EYEBROW,
  PANEL_FOOTER_ITEMS,
  PANEL_HEADLINE,
  PANEL_ROWS,
} from '../constants';

export function ProductPanel() {
  return (
    <aside className="relative flex flex-1 flex-col justify-between gap-10 overflow-hidden rounded-panel bg-panel px-12 pt-14 pb-11 text-panel-foreground">
      <div className="pointer-events-none absolute -top-24 -right-24 size-96 rounded-full bg-panel-glow blur-3xl" />

      <div className="relative flex flex-col gap-5">
        <p className="flex items-center gap-2.5 font-mono text-xs tracking-widest text-panel-accent">
          <span aria-hidden className="h-px w-4.5 bg-panel-accent" />
          {PANEL_EYEBROW}
        </p>
        <h2 className="text-4xl leading-[1.08] font-medium tracking-tight text-balance">
          {PANEL_HEADLINE}
        </h2>
      </div>

      <ol className="relative flex flex-col">
        {PANEL_ROWS.map((row, index) => (
          <li
            key={row.stage}
            className="grid grid-cols-[1.75rem_7.5rem_minmax(0,1fr)] items-baseline gap-4 border-t border-panel-line py-4"
          >
            <span className="font-mono text-xs text-panel-muted">
              {String(index + 1).padStart(2, '0')}
            </span>
            <span className="text-sm text-panel-muted">{row.stage}</span>
            <div className="flex flex-col gap-0.5">
              <span className="text-xs font-light text-panel-muted line-through decoration-panel-line">
                {row.oldWay}
              </span>
              <span className="text-[15px] font-medium">{row.newWay}</span>
            </div>
          </li>
        ))}
      </ol>

      <ul className="relative flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-panel-line pt-4 text-xs text-panel-muted">
        {PANEL_FOOTER_ITEMS.map((item) => (
          <li key={item} className="flex items-center gap-2">
            <span aria-hidden className="size-1.5 rounded-full bg-panel-accent" />
            {item}
          </li>
        ))}
      </ul>
    </aside>
  );
}

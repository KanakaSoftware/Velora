import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import mermaid from 'mermaid';
import { DIAGRAM_ZOOM, SPECS_COPY } from '../constants';
import { SpecMarkdown } from './SpecMarkdown';

// jsdom can't lay out SVG, so Mermaid itself is mocked; `MermaidBlock` runs for real.
vi.mock('mermaid', () => ({ default: { initialize: vi.fn(), parse: vi.fn(), render: vi.fn() } }));

const parse = vi.mocked(mermaid.parse);
const renderDiagram = vi.mocked(mermaid.render);

const DIAGRAM_SVG = '<svg data-testid="diagram" viewBox="0 0 800 400"></svg>';

const TOC = `
- [9. Open Questions](#9-open-questions)
- [6.2 Availability & Fault Tolerance](#62-availability--fault-tolerance)
- [8. Decision Records (ADRs)](#8-decision-records-adrs)
- [Notes, again](#notes-1)

## 9. Open Questions

## 6.2 Availability & Fault Tolerance

## 8. Decision Records (ADRs)

## Notes

## Notes
`;

const MERMAID_BLOCK = '```mermaid\nflowchart TD\n  A --> B\n```';

async function expandDiagram() {
  const user = userEvent.setup();
  render(<SpecMarkdown markdown={MERMAID_BLOCK} />);
  await user.click(await screen.findByRole('button', { name: SPECS_COPY.expandDiagram }));
  const dialog = await screen.findByRole('dialog');
  return { user, dialog, diagram: await within(dialog).findByTestId('diagram') };
}

/** Clicks a zoom button and waits out the animation; the rounded label reads the target a few frames early. */
async function clickZoom(user: ReturnType<typeof userEvent.setup>, button: HTMLElement) {
  await user.click(button);
  await act(() => new Promise((resolve) => setTimeout(resolve, DIAGRAM_ZOOM.animationTime)));
}

describe('SpecMarkdown', () => {
  beforeEach(() => {
    parse.mockReset().mockResolvedValue({ diagramType: 'flowchart-v2', config: {} });
    renderDiagram.mockReset().mockResolvedValue({ svg: DIAGRAM_SVG, diagramType: 'flowchart-v2' });
  });

  afterEach(() => {
    window.history.replaceState(null, '', window.location.pathname);
    vi.restoreAllMocks();
  });

  it('renders raw HTML line breaks in table cells', () => {
    render(<SpecMarkdown markdown={'| Criteria |\n|---|\n| a<br/>b |'} />);
    const cell = screen.getByRole('cell');

    expect(cell.querySelector('br')).not.toBeNull();
    expect(cell).not.toHaveTextContent('<br');
  });

  it('removes unsafe HTML', () => {
    const { container } = render(
      <SpecMarkdown markdown={'<script>alert(1)</script>\n\n<img src="x.png" onerror="alert(1)">\n\n[x](javascript:alert(1))'} />,
    );

    expect(container.innerHTML).not.toMatch(/<script|onerror|javascript:/);
  });

  it('gives every TOC link a heading to jump to', () => {
    const { container } = render(<SpecMarkdown markdown={TOC} />);
    const targets = Array.from(container.querySelectorAll('a[href^="#"]')).map((link) =>
      link.getAttribute('href')!.slice(1),
    );

    expect(targets).toHaveLength(4);
    targets.forEach((id) => expect(document.getElementById(id)).not.toBeNull());
  });

  it('renders Mermaid blocks as diagrams and other code blocks as code', async () => {
    const { container } = render(<SpecMarkdown markdown={`${MERMAID_BLOCK}\n\n\`\`\`ts\nconst a = 1;\n\`\`\``} />);

    expect(await screen.findByTestId('diagram')).toBeInTheDocument();
    expect(container.querySelector('pre code.language-ts')).toHaveTextContent('const a = 1;');
    expect(container.querySelector('code.language-mermaid')).toBeNull();
  });

  it('shows the source and an error note for an invalid diagram', async () => {
    parse.mockRejectedValue(new Error('Parse error'));
    const { container } = render(<SpecMarkdown markdown={MERMAID_BLOCK} />);

    expect(await screen.findByText(SPECS_COPY.diagramFailed)).toBeInTheDocument();
    expect(container.querySelector('code.language-mermaid')).toHaveTextContent('A --> B');
    expect(renderDiagram).not.toHaveBeenCalled();
  });

  it('scrolls to the heading in the URL hash', () => {
    const scrollIntoView = vi.spyOn(Element.prototype, 'scrollIntoView');
    window.history.replaceState(null, '', '#9-open-questions');
    render(<SpecMarkdown markdown={TOC} />);

    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(scrollIntoView.mock.contexts[0]).toBe(screen.getByRole('heading', { name: '9. Open Questions' }));
  });

  it('expands a diagram to its natural size in a dialog', async () => {
    const { dialog, diagram } = await expandDiagram();

    expect(diagram.closest('.react-transform-component')).toHaveStyle({ width: '800px' });
    expect(within(dialog).getByText(SPECS_COPY.zoomLevel(1))).toBeInTheDocument();
    expect(renderDiagram).toHaveBeenLastCalledWith(expect.stringMatching(/-expanded$/), expect.any(String));
  });

  // Wheel, pinch and drag can't be simulated in jsdom; they're checked in the app.
  it('zooms the expanded diagram with the buttons, within its limits', async () => {
    const { user, dialog } = await expandDiagram();
    const zoomOut = within(dialog).getByRole('button', { name: SPECS_COPY.zoomOut });

    await clickZoom(user, within(dialog).getByRole('button', { name: SPECS_COPY.zoomIn }));
    expect(within(dialog).getByText(SPECS_COPY.zoomLevel(1.25))).toBeInTheDocument();

    await clickZoom(user, within(dialog).getByRole('button', { name: SPECS_COPY.resetZoom }));
    expect(within(dialog).getByText(SPECS_COPY.zoomLevel(1))).toBeInTheDocument();

    await clickZoom(user, zoomOut);
    await clickZoom(user, zoomOut);
    expect(within(dialog).getByText(SPECS_COPY.zoomLevel(0.5))).toBeInTheDocument();
    // The label rounds, so it can read 50% before the animation's last frame lands on the minimum.
    await waitFor(() => expect(zoomOut).toBeDisabled());
  });

  // jsdom has no layout, so the scrolling itself is checked in the app.
  it('puts tables in a container that scrolls sideways', () => {
    render(<SpecMarkdown markdown={'| a | b |\n|---|---|\n| 1 | 2 |'} />);

    expect(screen.getByRole('table').parentElement).toHaveClass('overflow-x-auto');
  });
});

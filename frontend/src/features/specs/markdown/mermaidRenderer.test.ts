import { renderDiagram } from './mermaidRenderer';

const loads = vi.hoisted(() => ({ count: 0 }));
const render = vi.hoisted(() => vi.fn().mockResolvedValue({ svg: '<svg></svg>' }));

// The first import of the Mermaid chunk fails, like a dropped connection; later imports succeed.
vi.mock('mermaid', () => {
  loads.count += 1;
  if (loads.count === 1) throw new Error('Failed to fetch dynamically imported module');
  return {
    default: {
      initialize: vi.fn(),
      parse: vi.fn().mockResolvedValue({}),
      render,
    },
  };
});

describe('renderDiagram', () => {
  it('loads Mermaid again after a failed load', async () => {
    await expect(renderDiagram('mermaid-a', 'flowchart TD')).rejects.toThrow();
    await expect(renderDiagram('mermaid-b', 'flowchart TD')).resolves.toBe('<svg></svg>');
  });

  it('rejects a diagram that would hang Mermaid without rendering it', async () => {
    render.mockClear();
    const source = 'stateDiagram-v2\nstate A {\nnote right of A : x\n}';
    await expect(renderDiagram('mermaid-c', source)).rejects.toThrow();
    expect(render).not.toHaveBeenCalled();
  });
});

import { referencesEnclosingComposite } from './mermaidHazards';

const lines = (...rows: string[]) => rows.join('\n');

describe('referencesEnclosingComposite', () => {
  it.each([
    [
      'a note on its own composite',
      lines('stateDiagram-v2', '  [*] --> A', '  state A {', '    note right of A : x', '  }'),
    ],
    [
      'the generated LLD diagram',
      lines(
        'stateDiagram-v2',
        '    direction LR',
        '    [*] --> Pending : Order Created',
        '    Pending --> Cancelled : Payment Failed / Customer Cancellation',
        '    Cancelled --> [*]',
        '',
        '    state Pending {',
        '        note right of Pending : Initial state after order creation. Stock reserved.',
        '    }',
        '    state Cancelled {',
        '        note right of Cancelled : Order terminated. Stock released.',
        '    }',
      ),
    ],
    [
      'a quoted composite label',
      lines(
        'stateDiagram-v2',
        'state "Order pending" as Pending {',
        'note left of Pending',
        'end note',
        '}',
      ),
    ],
    [
      'a note on an enclosing composite',
      lines('stateDiagram-v2', 'state A {', '  state C {', '    note right of A : x', '  }', '}'),
    ],
    ['Windows line endings', 'stateDiagram-v2\r\nstate A {\r\nnote right of A : x\r\n}'],
    [
      'a transition from a child to its composite',
      lines('stateDiagram-v2', 'state A {', '  [*] --> B', '  B --> A', '}'),
    ],
    [
      'a transition from a composite to its child',
      lines('stateDiagram-v2', 'state A {', '  A --> B : go', '}'),
    ],
    ['a transition without spaces', lines('stateDiagram-v2', 'state A {', '  B-->A', '}')],
    [
      'a transition to an enclosing composite',
      lines('stateDiagram-v2', 'state A {', '  state C {', '    D --> A', '  }', '}'),
    ],
  ])('flags %s', (_name, source) => {
    expect(referencesEnclosingComposite(source)).toBe(true);
  });

  it.each([
    [
      'a note outside the composite',
      lines('stateDiagram-v2', 'state A {', '  [*] --> B', '}', 'note right of A : x'),
    ],
    [
      'a note on a child state',
      lines('stateDiagram-v2', 'state A {', '  [*] --> B', '  note right of B : x', '}'),
    ],
    [
      'a commented-out note',
      lines('stateDiagram-v2', 'state A {', '  %% note right of A : x', '}'),
    ],
    [
      'a transition to the composite from outside',
      lines('stateDiagram-v2', 'state A {', '  [*] --> B', '}', 'C --> A'),
    ],
    [
      'transitions between children',
      lines('stateDiagram-v2', 'state A {', '  [*] --> B', '  B --> C', '}'),
    ],
    ['a sequence diagram note', lines('sequenceDiagram', 'A->>B: hi', 'note right of A : x')],
    ['a class body', lines('classDiagram', 'class A {', '  note right of A', '}')],
  ])('allows %s', (_name, source) => {
    expect(referencesEnclosingComposite(source)).toBe(false);
  });
});

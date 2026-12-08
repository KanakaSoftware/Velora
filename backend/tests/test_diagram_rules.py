"""Diagram and table syntax rules: the agent prompts state them, and generated documents follow them."""
import re
import textwrap
from collections import Counter

import pytest

from app.orchestrator.planner import AGENT_REGISTRY
from tests.support import requires_gemini
from tests.test_interface_contract import flat
from tests.test_source_fidelity import agent_input, run_agent

MERMAID = re.compile(r"```mermaid[^\n]*\n(.*?)```", re.S)
FENCE = re.compile(r"^[ \t]*```([^\n`]*)\n(.*?)^[ \t]*```", re.S | re.M)
BOX_DRAWING = re.compile(r"[\u2500-\u257f\u25b2-\u25bc]")
ASCII_ARROW_LINE = re.compile(r"^\s*(v|\||\u25bc|\u2193)\s*$", re.M)
DRAWING_AGENTS = ("design_patterns", "ui_design", "infra")
TESTING_AGENTS = ("backend_testing", "frontend_testing")
QUOTED = re.compile(r'"[^"]*"')
BR = re.compile(r"<br\s*/?>", re.I)

SEQ_OPENERS = ("alt ", "opt ", "loop ", "par ", "critical ", "break ", "rect ", "box ")
SEQ_MESSAGE = re.compile(r"^(\w+)\s*(?:--?(?:>>|>|x|\)))\s*([+-]?)\s*(\w+)\s*:")
SEQ_LIFECYCLE = re.compile(r"^(activate|deactivate)\s+(\w+)$")

STATE_OPEN = re.compile(r'^state\s+(?:"[^"]*"\s+as\s+)?(\w+)\s*\{$')
STATE_NOTE = re.compile(r"^note\s+(?:left|right)\s+of\s+(\w+)")
STATE_TRANSITION = re.compile(r"^(\S+)\s*-->\s*([^\s:]+)")

ER_ENTITY = re.compile(r"^[\w-]+\s*\{$")
ER_RELATION = re.compile(r"^[\w-]+\s+[|}o]{2}(?:--|\.\.)[|{o]{2}\s+[\w-]+\s*:\s*(.+)$")
ER_ATTRIBUTE = re.compile(r"^\S+\s+\S+(.*)$")
ER_KEYS = re.compile(r"((PK|FK|UK)(\s*,\s*(PK|FK|UK))*)?")

FLOW_NODE = re.compile(r"(?<![\w|])(\w+)\s*(\[\[|\[\(|\(\(|\(\[|\[/|\[\\|\{\{|\[|\(|\{)")
FLOW_ARROW = re.compile(r"<?[-=.]{2,}>*")
FLOW_ARROWS = {"-->", "-.->", "==>"}
FLOW_COLON_LABEL = re.compile(r"(?:-->|-\.->|==>)\s*\w+\s*:")
FLOW_STYLE_PROPS = re.compile(r"^\w+\s*:\s*(fill|stroke|color)\b")
FLOW_STYLE = re.compile(r"^style\s+(\S+)\s+(.*)$")
FLOW_SKIP = ("style ", "classDef ", "class ", "linkStyle ", "click ")


# ── helpers ───────────────────────────────────────────────────────────────────

def mermaid_blocks(text: str) -> list[str]:
    """The body of every fenced `mermaid` block, dedented."""
    return [textwrap.dedent(block) for block in MERMAID.findall(text)]


def statements(block: str) -> list[str]:
    """Stripped lines after the diagram-type line, without blank and `%%` comment lines."""
    lines = [line.strip() for line in block.strip().splitlines()[1:]]
    return [line for line in lines if line and not line.startswith("%%")]


def trailing_comments(block: str) -> list[str]:
    """Lines where `%%` follows a statement."""
    return [f"trailing %%: {line.strip()}" for line in block.splitlines()
            if "%%" in line and not line.strip().startswith("%%")]


def sequence_problems(block: str) -> list[str]:
    """Shorthand activation, unpaired or branch-level activate/deactivate, trailing comments."""
    problems, active, depth = trailing_comments(block), Counter(), 0
    for line in statements(block):
        if line.startswith(SEQ_OPENERS):
            depth += 1
            continue
        if line == "end":
            depth -= 1
            continue
        changes = []
        if lifecycle := SEQ_LIFECYCLE.match(line):
            if depth:
                problems.append(f"{lifecycle[1]} inside a branch: {line}")
            changes.append((lifecycle[1] == "activate", lifecycle[2]))
        elif (message := SEQ_MESSAGE.match(line)) and message[2]:
            problems.append(f"shorthand activation: {line}")
            changes.append((message[2] == "+", message[3] if message[2] == "+" else message[1]))
        for activate, name in changes:
            if activate:
                active[name] += 1
            elif active[name]:
                active[name] -= 1
            else:
                problems.append(f"deactivate {name} while not active")
    problems += [f"{name} never deactivated" for name, count in active.items() if count]
    return problems


def state_problems(block: str) -> list[str]:
    """Notes or transitions inside a composite state that mention it or a state enclosing it."""
    problems, enclosing = trailing_comments(block), []
    for line in statements(block):
        if opened := STATE_OPEN.match(line):
            enclosing.append(opened[1])
            continue
        if line == "}":
            enclosing.pop()
            continue
        note, transition = STATE_NOTE.match(line), STATE_TRANSITION.match(line)
        mentioned = {note[1]} if note else set(transition.groups()) if transition else set()
        if mentioned & set(enclosing):
            problems.append(f"mentions an enclosing state inside its braces: {line}")
    return problems


def er_problems(block: str) -> list[str]:
    """Anything but key markers after an attribute name, and unquoted relationship labels."""
    problems, in_entity = trailing_comments(block), False
    for line in statements(block):
        if ER_ENTITY.match(line):
            in_entity = True
        elif line == "}":
            in_entity = False
        elif in_entity and (attribute := ER_ATTRIBUTE.match(line)):
            keys = re.sub(r'"[^"]*"\s*$', "", attribute[1]).strip()
            if not ER_KEYS.fullmatch(keys):
                problems.append(f"not a key marker after the name: {line}")
        elif (relation := ER_RELATION.match(line)) and not QUOTED.fullmatch(relation[1].strip()):
            problems.append(f"unquoted relationship label: {line}")
    return problems


def flowchart_problems(block: str) -> list[str]:
    """Flowchart lines that break the ID, label, style, arrow and comment rules."""
    problems, defined = trailing_comments(block), Counter()
    for line in statements(block):
        clean = QUOTED.sub('""', line)
        if FLOW_STYLE_PROPS.match(clean):
            problems.append(f"style without a style statement: {line}")
            continue
        if style := FLOW_STYLE.match(clean):
            if not re.fullmatch(r"\w+", style[1]) or not re.match(r"[a-z-]+:", style[2]):
                problems.append(f"style not by ID: {line}")
            continue
        if clean.startswith(FLOW_SKIP) or clean == "end":
            continue
        if clean.startswith("subgraph") and not re.fullmatch(r'subgraph\s+\w+(\s*\[""\])?', clean):
            problems.append(f"subgraph without an ID and quoted title: {line}")
        if re.search(r"\bend\b", clean):
            problems.append(f"`end` used as an ID: {line}")
        for node in FLOW_NODE.finditer(clean):
            defined[node[1]] += 1
            if not clean[node.end():].startswith('"'):
                problems.append(f"unquoted label: {line}")
        if any(label != '""' for label in re.findall(r"\|([^|]*)\|", clean)):
            problems.append(f"unquoted edge label: {line}")
        if FLOW_COLON_LABEL.search(clean):
            problems.append(f"edge label after a colon: {line}")
        unlabelled = re.sub(r"\|[^|]*\|", "", clean)
        problems += [f"arrow {arrow} not allowed: {line}" for arrow in FLOW_ARROW.findall(unlabelled)
                     if arrow not in FLOW_ARROWS]
    problems += [f"node {node} defined {count} times" for node, count in defined.items() if count > 1]
    return problems


CHECKERS = {
    "sequenceDiagram": sequence_problems,
    "stateDiagram": state_problems,
    "erDiagram": er_problems,
    "flowchart": flowchart_problems,
    "graph": flowchart_problems,
}


def diagram_problems(text: str) -> list[str]:
    """Problems in every mermaid block of a document, each checked by its diagram type."""
    problems = []
    for block in mermaid_blocks(text):
        kind = block.strip().split(maxsplit=1)[0] if block.strip() else ""
        checker = next((fn for prefix, fn in CHECKERS.items() if kind.startswith(prefix)), None)
        problems += checker(block) if checker else []
    return problems


def table_problems(text: str) -> list[str]:
    """Table cells with a list marker at the start or right after a `<br>`."""
    problems = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        for cell in line.strip().strip("|").split("|"):
            if any(part.strip().startswith(("* ", "- ")) for part in BR.split(cell)):
                problems.append(f"list marker in a cell: {line.strip()}")
                break
    return problems


def fences(text: str) -> list[tuple[str, str]]:
    """(language tag, body) of every fenced code block."""
    return [(lang.strip(), body) for lang, body in FENCE.findall(text)]


def non_flowchart_blocks(text: str) -> list[str]:
    """Mermaid blocks that are not flowcharts, by their first word."""
    kinds = [block.strip().split(maxsplit=1)[0] if block.strip() else "" for block in mermaid_blocks(text)]
    return [kind for kind in kinds if kind not in ("flowchart", "graph")]


def ascii_art_problems(text: str) -> list[str]:
    """Fenced blocks not tagged `mermaid` that draw boxes and arrows in text."""
    problems = []
    for lang, body in fences(text):
        if lang == "mermaid":
            continue
        if "+--" in body or "-->" in body or BOX_DRAWING.search(body) or ASCII_ARROW_LINE.search(body):
            problems.append(f"ASCII art in a `{lang or 'plain'}` block: {body.strip().splitlines()[0][:80]}")
    return problems


def fenced_table_rows(text: str) -> list[str]:
    """Table rows (a line starting with `|` and holding at least two) inside a fenced block of any language."""
    return [line.strip() for _, body in fences(text) for line in body.splitlines()
            if line.strip().startswith("|") and line.count("|") >= 2]


def markdown_table_problems(section: str) -> list[str]:
    """Tables in `section` without a separator row or with rows of a different width."""
    problems, lines, i = [], section.splitlines(), 0
    while i < len(lines):
        if not lines[i].strip().startswith("|"):
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j].strip().startswith("|"):
            j += 1
        rows = [line.strip().strip("|").split("|") for line in lines[i:j]]
        if len(rows) < 2 or not re.fullmatch(r"[\s:|-]+", lines[i + 1]):
            problems.append(f"no separator row: {lines[i].strip()[:80]}")
        problems += [f"{len(row)} cells, header has {len(rows[0])}: {lines[i + k].strip()[:80]}"
                     for k, row in enumerate(rows) if len(row) != len(rows[0])]
        i = j
    return problems


def section(doc: str, number: int) -> str:
    """The text of the `## <number>.` section, up to the next `## ` heading."""
    after = re.split(rf"^##\s+{number}\.", doc, maxsplit=1, flags=re.M)[1]
    return re.split(r"^##\s", after, maxsplit=1, flags=re.M)[0]


def flowcharts_block(instruction: str) -> str:
    """The `**Flowcharts:**` rule block: from that line to the next blank line."""
    lines = instruction.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "**Flowcharts:**")
    end = next(i for i in range(start, len(lines)) if not lines[i].strip())
    return "\n".join(lines[start:end])


# ── prompts ───────────────────────────────────────────────────────────────────

LLD = AGENT_REGISTRY["lld"].instruction
HLD = AGENT_REGISTRY["hld"].instruction


def test_lld_states_the_syntax_rules():
    lld = flat(LLD)
    for phrase in (
        "no `+` / `-` shorthand", "Every `activate X` has exactly one `deactivate X`",
        "`%%` comments go on their own line", "put the display name after `as`",
        "level where its state is declared", "never mention X", "A note alone is not a reason for braces",
        "Only `PK`, `FK` or `UK`", "Quote every relationship label", "quoted verb phrases",
        "**Tables:**", "without list markers", "Syntax example only",
    ):
        assert phrase in lld, phrase


def test_lld_flow_example_follows_the_rules():
    example = mermaid_blocks(LLD)[0]
    assert example.strip().startswith("sequenceDiagram")
    assert sequence_problems(example) == []
    assert "activate" in example


def test_lld_drops_the_old_er_line():
    assert "PK and FK annotated in field comments" not in LLD


def test_hld_states_the_syntax_rules():
    hld = flat(HLD)
    for phrase in (
        "**Flowcharts:**", "**Tables:**", "Define each node once", "Always quote labels", "between pipes",
        "never the word `end`", "For two-way traffic draw two arrows", "without list markers",
        "`(( ))` circle", "style L1 fill:#fff9db,stroke:#e67700", "IDs `L1`–`L5`",
    ):
        assert phrase in hld, phrase
    assert "stadium shape" not in hld


@pytest.mark.parametrize("agent", DRAWING_AGENTS)
def test_drawing_agents_share_the_hld_flowcharts_block(agent):
    assert flowcharts_block(AGENT_REGISTRY[agent].instruction) == flowcharts_block(HLD)


@pytest.mark.parametrize("agent", DRAWING_AGENTS)
def test_drawing_agents_draw_only_flowcharts(agent):
    instruction = flat(AGENT_REGISTRY[agent].instruction)
    assert "Draw every diagram as a Mermaid flowchart" in instruction
    assert ("never as ASCII art" in instruction) == (agent == "infra")


@pytest.mark.parametrize("agent", TESTING_AGENTS)
def test_testing_layout_is_never_fenced(agent):
    layout = flat(AGENT_REGISTRY[agent].instruction).split("## 8. Output Structure", 1)[1]
    assert "never inside a code fence" in layout


def test_hld_names_no_endpoints_anywhere():
    hld = flat(HLD)
    assert "never by its method or path" in hld and "Do not list endpoints" not in hld


# ── checkers ──────────────────────────────────────────────────────────────────

SEQ = "sequenceDiagram\n"
STATE = "stateDiagram-v2\n"
ER = "erDiagram\n"
FLOW = "flowchart BT\n"

CASES = {
    "double deactivate": (
        sequence_problems,
        SEQ + "A->>B: borrow\nactivate B\nB-->>A: ok\ndeactivate B\ndeactivate B",
        SEQ + "A->>B: borrow\nactivate B\nB-->>A: ok\ndeactivate B",
    ),
    "deactivate inside a branch": (
        sequence_problems,
        SEQ + "A->>B: borrow\nactivate B\nalt ok\n  B-->>A: loan\n  deactivate B\nelse taken\n  B-->>A: 409\n"
              "  deactivate B\nend",
        SEQ + "A->>B: borrow\nactivate B\nalt ok\n  B-->>A: loan\nelse taken\n  B-->>A: 409\nend\ndeactivate B",
    ),
    "double deactivate through shorthand": (
        sequence_problems,
        SEQ + "A->>+B: book slot\nB-->>-A: booked\nB-->>-A: reminder",
        SEQ + "A->>B: book slot\nactivate B\nB-->>A: booked\ndeactivate B",
    ),
    "shorthand at all": (
        sequence_problems,
        SEQ + "A->>+B: book slot\nB-->>-A: booked",
        SEQ + "A->>B: book slot\nactivate B\nB-->>A: booked\ndeactivate B",
    ),
    "trailing comment": (
        sequence_problems,
        SEQ + "A->>W: run\nactivate W\ndeactivate W %% worker done",
        SEQ + "A->>W: run\nactivate W\n%% worker done\ndeactivate W",
    ),
    "note inside its own composite state": (
        state_problems,
        STATE + "[*] --> Pending\nstate Pending {\n  [*] --> Waiting\n  note right of Pending : emails the patient\n}",
        STATE + "[*] --> Pending\nstate Pending {\n  [*] --> Waiting\n}\nnote right of Pending : emails the patient",
    ),
    "transition to an enclosing state inside its braces": (
        state_problems,
        STATE + "state Active {\n  state Paid {\n    [*] --> Packed\n    Packed --> Active\n  }\n}",
        STATE + "state Active {\n  state Paid {\n    [*] --> Packed\n  }\n}\nActive --> Closed",
    ),
    "attribute flag after the name": (
        er_problems,
        ER + "PRODUCT {\n  VARCHAR image_url NULLABLE\n}",
        ER + 'PRODUCT {\n  INT id PK\n  INT owner_id FK, UK "owner"\n  VARCHAR image_url "nullable"\n}',
    ),
    "unquoted relationship label": (
        er_problems,
        ER + "CUSTOMER ||--o{ ORDER : places many",
        ER + 'CUSTOMER ||--o{ ORDER : "places many"',
    ),
    "style properties without a style statement": (
        flowchart_problems,
        FLOW + 'subgraph L1["Layer 1"]\nend\nL1Style: fill:#fff9db',
        FLOW + 'subgraph L1["Layer 1"]\nend\nstyle L1 fill:#fff9db',
    ),
    "style by title": (
        flowchart_problems,
        FLOW + "subgraph Layer 5: Users & Channels\nend\nstyle Layer 5: Users & Channels",
        FLOW + 'subgraph L5["Layer 5: Users & Channels"]\nend\nstyle L5 fill:#f3d9fa,stroke:#862e9c',
    ),
    "edge label after a colon": (
        flowchart_problems,
        FLOW + "L4 --> L3 : HTTPS/REST",
        FLOW + 'L4 -->|"HTTPS/REST"| L3',
    ),
    "unquoted node label": (
        flowchart_problems,
        FLOW + "CDN[AWS CloudFront (CDN)]",
        FLOW + 'CDN["AWS CloudFront (CDN)"]',
    ),
    "unquoted edge label": (
        flowchart_problems,
        FLOW + "A -->|HTTPS| B",
        FLOW + 'A -->|"HTTPS"| B',
    ),
    "node defined twice": (
        flowchart_problems,
        FLOW + 'CO("AWS Cognito")\nAPI["API"]\nAPI --> CO[["AWS Cognito"]]',
        FLOW + 'CO[["AWS Cognito"]]\nAPI["API"]\nAPI --> CO',
    ),
    "sequence arrow in a flowchart": (
        flowchart_problems,
        FLOW + 'A["Facade"] -->> B["Route"]',
        FLOW + 'A["Facade"] --> B["Route"]',
    ),
    "two-way arrow": (
        flowchart_problems,
        FLOW + "A <-.-> B",
        FLOW + "A -.-> B\nB -.-> A",
    ),
    "end as a node ID": (
        flowchart_problems,
        FLOW + 'A["Checkout"] --> end',
        FLOW + 'A["Checkout"] --> DONE["end of checkout"]',
    ),
    "list marker at the start of a cell": (
        table_problems,
        "| Component | Notes |\n|---|---|\n| API | * auth<br/>* routing |",
        "| Component | Notes |\n|---|---|\n| API | auth<br>routing |",
    ),
    "list marker after a br": (
        table_problems,
        "| Component | Notes |\n|---|---|\n| API | auth<br>- routing |",
        "| Component | Notes |\n|---|---|\n| API | - |",
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_checker_flags_the_failing_form_and_passes_the_fixed_one(case):
    checker, bad, good = CASES[case]
    assert checker(bad)
    assert checker(good) == []


def test_note_about_a_sub_state_inside_its_parent_passes():
    block = STATE + "state Pending {\n  [*] --> Waiting\n  note right of Waiting : emails the patient\n}"
    assert state_problems(block) == []


def test_diagram_problems_checks_each_block_by_type():
    doc = f"```mermaid\n{CASES['double deactivate'][1]}\n```\n\n```mermaid\n{CASES['two-way arrow'][1]}\n```"
    problems = diagram_problems(doc)
    assert any("deactivate B" in p for p in problems) and any("<-.->" in p for p in problems)


# ── with Gemini ───────────────────────────────────────────────────────────────

DOMAINS = {
    "library": {
        "request": "Build a library lending app. Members borrow, renew and return books; overdue loans are flagged.",
        "spec": (
            "# Technical Specifications: Library Lending\n"
            "## 5. Functional Requirements\n"
            "FR-001: A member borrows an available book; the loan is Active for 14 days.\n"
            "FR-002: A member renews an Active loan once.\n"
            "FR-003: A loan past its due date becomes Overdue; returning it closes it as Returned.\n"
            "FR-004: Members log in with email and password.\n"
        ),
        "hld": (
            "# High-Level Design: Library Lending\n"
            "## 3. Component Architecture\n"
            "Web app -> API gateway -> Loan service -> PostgreSQL. A nightly worker marks overdue loans "
            "and emails members through an email provider.\n"
        ),
    },
    "clinic": {
        "request": "Build a clinic appointment app. Patients book, reschedule and cancel; no-shows are recorded.",
        "spec": (
            "# Technical Specifications: Clinic Appointments\n"
            "## 5. Functional Requirements\n"
            "FR-001: A patient books a free slot; the appointment is Requested until a receptionist confirms it.\n"
            "FR-002: A Confirmed appointment can be rescheduled or cancelled up to 24 hours before it starts.\n"
            "FR-003: An appointment is Completed after the visit, or NoShow if the patient does not arrive.\n"
            "FR-004: Patients get SMS reminders the day before.\n"
        ),
        "hld": (
            "# High-Level Design: Clinic Appointments\n"
            "## 3. Component Architecture\n"
            "Mobile app -> API gateway -> Appointment service -> MySQL. A message queue feeds a reminder "
            "worker that sends SMS through an SMS provider.\n"
        ),
    },
}
_generated: dict[tuple[str, str], str] = {}


async def generated(agent: str, domain: str) -> str:
    """One real HLD or LLD for `domain`, generated once per test session."""
    if (agent, domain) not in _generated:
        case = DOMAINS[domain]
        state = {"specification_output": case["spec"]} | ({"hld_output": case["hld"]} if agent == "lld" else {})
        _generated[agent, domain] = await run_agent(AGENT_REGISTRY[agent], agent_input(case["request"], []), state)
    return _generated[agent, domain]


def section_diagram(doc: str, number: int) -> str:
    """The first mermaid block after the `## <number>.` heading."""
    after = re.split(rf"^##\s+{number}\.", doc, maxsplit=1, flags=re.M)[1]
    return mermaid_blocks(after)[0]


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_generated_lld_diagrams_follow_the_rules(domain):
    lld = await generated("lld", domain)
    assert mermaid_blocks(lld)
    assert diagram_problems(lld) == []


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_generated_hld_diagrams_follow_the_rules(domain):
    hld = await generated("hld", domain)
    assert diagram_problems(hld) == []
    components = section_diagram(hld, 3)
    subgraphs = re.findall(r"^\s*subgraph\s+(\w+)", components, re.M)
    assert {f"L{n}" for n in range(1, 6)} <= set(subgraphs)
    for layer in subgraphs:
        if re.fullmatch(r"L\d", layer):
            assert re.search(rf"^\s*style\s+{layer}\s", components, re.M), layer


@requires_gemini
@pytest.mark.parametrize("agent", ["hld", "lld"])
@pytest.mark.parametrize("domain", DOMAINS)
async def test_generated_tables_have_no_list_markers(agent, domain):
    assert table_problems(await generated(agent, domain)) == []


def test_ascii_art_and_fenced_tables_are_found():
    doc = (
        "```\n[ Web ]\n   |\n   v\n[ API ]\n```\n\n```hcl\nresource \"aws_s3_bucket\" \"docs\" {}\n```\n\n"
        "```markdown\n| ID | Scenario |\n|---|---|\n| TC-1 | Login |\n```"
    )
    assert len(ascii_art_problems(doc)) == 1
    assert fenced_table_rows(doc) == ["| ID | Scenario |", "|---|---|", "| TC-1 | Login |"]
    assert markdown_table_problems("| A | B |\n|---|---|\n| 1 | 2 |") == []
    assert markdown_table_problems("| A | B |\n| 1 | 2 |")


async def generated_from_lld(agent: str, domain: str) -> str:
    """A real `agent` document for `domain`, from its spec and HLD fixtures and the generated LLD."""
    case = DOMAINS[domain]
    state = {"specification_output": case["spec"], "hld_output": case["hld"],
             "lld_output": await generated("lld", domain)}
    return await run_agent(AGENT_REGISTRY[agent], agent_input(case["request"], []), state)


@requires_gemini
@pytest.mark.parametrize("agent", DRAWING_AGENTS)
@pytest.mark.parametrize("domain", DOMAINS)
async def test_generated_diagrams_of_other_agents_are_valid_flowcharts(agent, domain):
    doc = await generated_from_lld(agent, domain)
    assert non_flowchart_blocks(doc) == []
    assert diagram_problems(doc) == []
    if agent == "infra":
        assert ascii_art_problems(doc) == []


@requires_gemini
@pytest.mark.parametrize("agent", TESTING_AGENTS)
@pytest.mark.parametrize("domain", DOMAINS)
async def test_generated_testing_layout_tables_render(agent, domain):
    doc = await generated_from_lld(agent, domain)
    assert fenced_table_rows(doc) == []
    layout = section(doc, 8)
    assert "|" in layout
    assert markdown_table_problems(layout) == []

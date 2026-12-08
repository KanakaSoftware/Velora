import { makeTask } from '@/test/tasks';
import { DELIVERY_COPY } from '../constants';
import type { ItemEditValues } from '../types';
import { changedFields, itemEditValues, validateItemEdit } from './itemEdit';

const story = makeTask('US-01', 'story', 'EP-01', 0, {
  description: 'Show suggestions',
  acceptance_criteria: ['Within 150 ms'],
  persona: 'Buyer',
  priority: 'high',
});
const task = makeTask('T-01', 'task', 'US-01', 0, { type: 'api' });
const leaf = makeTask('ST-01', 'subtask', 'T-01', 0, { estimate: 3 });

function valuesOf(overrides: Partial<ItemEditValues>, base = story, pointsEditable = false): ItemEditValues {
  return { ...itemEditValues(base, pointsEditable), ...overrides };
}

describe('itemEditValues', () => {
  it('turns null fields into empty text, with no points for an item with children', () => {
    expect(itemEditValues(story, false)).toEqual({
      title: 'US-01',
      points: null,
      description: 'Show suggestions',
      acceptanceCriteria: ['Within 150 ms'],
      type: null,
      priority: 'high',
      persona: 'Buyer',
      narrative: '',
      linkedBr: '',
    });
  });

  it('gives points as text for an item with no children, 0 when unset', () => {
    expect(itemEditValues(leaf, true).points).toBe('3');
    expect(itemEditValues(task, true).points).toBe('0');
  });
});

describe('changedFields', () => {
  it('is empty when nothing changed', () => {
    expect(changedFields(story, itemEditValues(story, false))).toEqual({});
    expect(changedFields(leaf, itemEditValues(leaf, true))).toEqual({});
  });

  it('sends a trimmed title and points as a number', () => {
    expect(changedFields(leaf, valuesOf({ title: ' Debounce ', points: ' 5.5 ' }, leaf, true))).toEqual({
      title: 'Debounce',
      estimate: 5.5,
    });
  });

  it("sends only the fields an epic takes: title, description and priority", () => {
    const epic = makeTask('EP-01', 'epic', null, 0);
    const values = valuesOf({ title: 'Discovery', priority: 'high', acceptanceCriteria: ['Fast'], persona: 'Buyer' }, epic);

    expect(changedFields(epic, values)).toEqual({ title: 'Discovery', priority: 'high' });
  });

  it('never sends points for an item with children', () => {
    expect(changedFields(story, valuesOf({ points: null }))).toEqual({});
  });

  it('sends only the changed fields, trimmed, with emptied text as null', () => {
    const values = valuesOf({ description: '  New text  ', persona: ' ', narrative: 'As a buyer' });

    expect(changedFields(story, values)).toEqual({ description: 'New text', persona: null, narrative: 'As a buyer' });
  });

  it('sends a cleared priority as null', () => {
    expect(changedFields(story, valuesOf({ priority: null }))).toEqual({ priority: null });
  });

  it('drops blank criteria and trims the rest', () => {
    const values = valuesOf({ acceptanceCriteria: [' Within 150 ms ', '', 'Keyboard works'] });

    expect(changedFields(story, values)).toEqual({ acceptance_criteria: ['Within 150 ms', 'Keyboard works'] });
  });

  it('ignores whitespace-only changes', () => {
    expect(changedFields(story, valuesOf({ description: 'Show suggestions ', acceptanceCriteria: ['Within 150 ms', ' '] }))).toEqual({});
  });

  it('sends type only for tasks and sub-tasks, and story fields only for stories', () => {
    expect(changedFields(story, valuesOf({ type: 'qa' }))).toEqual({});
    expect(changedFields(task, valuesOf({ type: 'qa', persona: 'Admin' }, task))).toEqual({ type: 'qa' });
  });
});

describe('validateItemEdit', () => {
  it('accepts values within the limits', () => {
    expect(validateItemEdit(story, valuesOf({ persona: 'x'.repeat(200), linkedBr: 'x'.repeat(32) }))).toEqual({});
  });

  it('flags an empty title and points with more than one decimal place', () => {
    expect(validateItemEdit(leaf, valuesOf({ title: '  ', points: '2.55' }, leaf, true))).toEqual({
      title: DELIVERY_COPY.titleError,
      points: DELIVERY_COPY.pointsError,
    });
  });

  it('flags each field over its limit', () => {
    const errors = validateItemEdit(
      story,
      valuesOf({
        description: 'x'.repeat(10_001),
        persona: 'x'.repeat(201),
        linkedBr: 'x'.repeat(33),
        acceptanceCriteria: Array.from({ length: 51 }, (_, n) => `Criterion ${n}`),
      }),
    );

    expect(errors).toEqual({
      description: DELIVERY_COPY.tooLong(10_000),
      persona: DELIVERY_COPY.tooLong(200),
      linkedBr: DELIVERY_COPY.tooLong(32),
      acceptanceCriteria: DELIVERY_COPY.tooManyCriteria(50),
    });
  });

  it('counts only non-blank criteria and measures trimmed text', () => {
    const criteria = [...Array.from({ length: 50 }, (_, n) => `Criterion ${n}`), '  '];

    expect(validateItemEdit(story, valuesOf({ acceptanceCriteria: criteria, linkedBr: ` ${'x'.repeat(32)} ` }))).toEqual({});
  });

  it("ignores fields the item's level doesn't edit, which the form doesn't show", () => {
    const epic = makeTask('EP-01', 'epic', null, 0);

    expect(validateItemEdit(epic, valuesOf({ persona: 'x'.repeat(201), linkedBr: 'x'.repeat(33) }, epic))).toEqual({});
  });
});

import { formatDate, formatDateRange, formatDuration, formatTimestamp, fromIsoDate, toIsoDate } from './dates';

describe('formatDate', () => {
  it('formats as MMM d, yyyy', () => {
    expect(formatDate('2026-10-08')).toBe('Oct 8, 2026');
  });

  it('throws on an invalid ISO string', () => {
    expect(() => formatDate('not-a-date')).toThrow('Invalid ISO date: "not-a-date"');
  });
});

describe('formatDateRange', () => {
  it('joins both dates with an en dash', () => {
    expect(formatDateRange('2026-10-16', '2027-01-16')).toBe('Oct 16, 2026 – Jan 16, 2027');
  });
});

describe('formatTimestamp', () => {
  it('formats as MMM d, yyyy at HH:mm', () => {
    expect(formatTimestamp('2026-10-08T11:02:00')).toBe('Oct 8, 2026 at 11:02');
  });
});

describe('formatDuration', () => {
  it.each([
    ['2026-10-01', '2026-10-10', 'About 9 days'],
    ['2026-10-01', '2026-10-02', 'About 1 day'],
    ['2026-10-01', '2026-10-11', 'About 1 week'],
    ['2026-10-01', '2026-10-15', 'About 2 weeks'],
    ['2026-10-01', '2026-11-14', 'About 6 weeks'],
    ['2026-10-01', '2026-11-15', 'About 2 months'],
    ['2026-10-01', '2027-01-01', 'About 3 months'],
  ])('%s → %s gives %s', (start, end, expected) => {
    expect(formatDuration(start, end)).toBe(expected);
  });

  it('throws when the end is before the start', () => {
    expect(() => formatDuration('2026-10-10', '2026-10-01')).toThrow(
      'End date "2026-10-01" is before start date "2026-10-10"',
    );
  });
});

describe('toIsoDate / fromIsoDate', () => {
  it('round-trips a calendar day without a timezone shift', () => {
    expect(toIsoDate(fromIsoDate('2026-10-08'))).toBe('2026-10-08');
  });
});

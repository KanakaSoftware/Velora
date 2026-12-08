import type { SetupOut } from '@/types/api';
import { CONNECTION_ERROR, MANAGED, NO_MODEL, READY_SETTINGS, SAVED_OPENAI, SAVED_S3 } from '../test/fixtures';
import { RUN_BLOCK_COPY } from '../constants';
import { NOT_BLOCKED, runBlockReason, runRequirement } from './runRequirements';

const READY: SetupOut = { state: 'ready' };
const DATABASE_REQUIRED: SetupOut = { state: 'database_required' };
const UNREACHABLE: SetupOut = { state: 'database_unreachable', detail: CONNECTION_ERROR };

describe('runBlockReason', () => {
  it('checks the database, then the model, then the storage key', () => {
    expect(runBlockReason(DATABASE_REQUIRED, { ...READY_SETTINGS, model: NO_MODEL })).toBe(RUN_BLOCK_COPY.databaseRequired);
    expect(runBlockReason(UNREACHABLE, { ...READY_SETTINGS, model: NO_MODEL })).toBe(CONNECTION_ERROR);
    expect(runBlockReason(READY, { ...READY_SETTINGS, model: NO_MODEL })).toBe(RUN_BLOCK_COPY.modelNotSet);
    expect(runBlockReason(READY, { ...READY_SETTINGS, model: { ...SAVED_OPENAI, readable: false } })).toBe(
      RUN_BLOCK_COPY.modelKeyUnreadable,
    );
    expect(runBlockReason(READY, { ...READY_SETTINGS, storage: { ...SAVED_S3, readable: false } })).toBe(
      RUN_BLOCK_COPY.storageKeyUnreadable,
    );
  });

  it('falls back to its own message when an unreachable database comes without a detail', () => {
    expect(runBlockReason({ state: 'database_unreachable' }, READY_SETTINGS)).toBe(RUN_BLOCK_COPY.databaseUnreachable);
  });

  it('counts a section set in .env as set, and a missing readable as readable', () => {
    expect(runBlockReason(READY, { ...READY_SETTINGS, model: MANAGED, storage: MANAGED })).toBeNull();
    expect(runBlockReason(READY, READY_SETTINGS)).toBeNull();
  });
});

describe('runRequirement', () => {
  it('blocks without a reason while loading, and blocks nothing when a query failed', () => {
    expect(runRequirement({ failed: false })).toEqual({ blocked: true, reason: null });
    expect(runRequirement({ setup: DATABASE_REQUIRED, failed: true })).toBe(NOT_BLOCKED);
  });

  it('blocks with the reason, or not at all', () => {
    expect(runRequirement({ setup: READY, settings: { ...READY_SETTINGS, model: NO_MODEL }, failed: false })).toEqual({
      blocked: true,
      reason: RUN_BLOCK_COPY.modelNotSet,
    });
    expect(runRequirement({ setup: READY, settings: READY_SETTINGS, failed: false })).toBe(NOT_BLOCKED);
  });
});

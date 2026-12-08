import type { ReactNode } from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import { routes } from '@/routes/paths';
import type { RunStage } from '@/types/api';
import { useRunOutlet } from '../hooks/useRunOutlet';
import { deliveryView } from '../lib/deliveryView';
import { firstOpenStage } from '../lib/runStages';

/** `/runs/:runId` opens the run's first open stage. */
export function RunRedirect() {
  const { run, stages } = useRunOutlet();
  return <Navigate to={routes.runStage(run.project_id, run.run_id, firstOpenStage(stages))} replace />;
}

interface StageGuardProps {
  stage: RunStage;
  /** Defaults to the nested routes, which keep the run's outlet context. */
  children?: ReactNode;
}

/** A direct visit to a locked stage redirects to the run's first open stage. */
export function StageGuard({ stage, children }: StageGuardProps) {
  const context = useRunOutlet();
  const locked = context.stages.some((view) => view.stage === stage && view.lockReason !== null);
  if (locked) return <RunRedirect />;
  return children ?? <Outlet context={context} />;
}

/** `…/delivery` opens Plan review or the Board. */
export function DeliveryRedirect() {
  const { run } = useRunOutlet();
  return <Navigate to={routes.deliveryView(run.project_id, run.run_id, deliveryView(run))} replace />;
}

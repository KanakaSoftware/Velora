import type { ReactElement } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import SignInPage from '@/features/auth/pages/SignInPage';
import AuthCompletePage from '@/features/auth/pages/AuthCompletePage';
import ProjectPage from '@/features/projects/pages/ProjectPage';
import ProjectsPage from '@/features/projects/pages/ProjectsPage';
import NewRunPage from '@/features/projects/pages/NewRunPage';
import SetupPage from '@/features/setup/pages/SetupPage';
import QuestionsPage from '@/features/questions/pages/QuestionsPage';
import SpecsPage from '@/features/specs/pages/SpecsPage';
import PlanReviewPage from '@/features/delivery/pages/PlanReviewPage';
import BoardPage from '@/features/delivery/pages/BoardPage';
import StartPage from '@/features/start/pages/StartPage';
import SettingsPage from '@/features/settings/pages/SettingsPage';
import { RunLayout } from '@/features/runs/components/RunLayout';
import { DeliveryRedirect, RunRedirect, StageGuard } from '@/features/runs/components/RunRedirects';
import ProtectedRoute from '@/components/ProtectedRoute';
import { AppLayout } from '@/components/layout/AppLayout';
import type { RunStage } from '@/types/api';
import { DELIVERY_VIEWS, ROUTE_PATTERNS, routes, type DeliveryView } from './paths';

const PAGE_STAGES = ['setup', 'questions', 'specs'] as const satisfies readonly RunStage[];
const STAGE_PAGES: Record<(typeof PAGE_STAGES)[number], ReactElement> = {
  setup: <SetupPage />,
  questions: <QuestionsPage />,
  specs: <SpecsPage />,
};
const DELIVERY_STAGE: RunStage = 'delivery';
const DELIVERY_PAGES: Record<DeliveryView, ReactElement> = {
  plan: <PlanReviewPage />,
  board: <BoardPage />,
};

/** Every route of the app. The router itself is provided by `App` (or `MemoryRouter` in tests). */
export default function AppRoutes() {
  return (
    <Routes>
      <Route path={ROUTE_PATTERNS.root} element={<Navigate to={routes.signIn()} replace />} />
      <Route path={ROUTE_PATTERNS.signIn} element={<SignInPage />} />
      <Route path={ROUTE_PATTERNS.authComplete} element={<AuthCompletePage />} />

      <Route
        path={ROUTE_PATTERNS.home}
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<StartPage />} />
        <Route path={ROUTE_PATTERNS.projects} element={<ProjectsPage />} />
        <Route path={ROUTE_PATTERNS.project} element={<ProjectPage />} />
        <Route path={ROUTE_PATTERNS.newRun} element={<NewRunPage />} />
        <Route path={ROUTE_PATTERNS.settings} element={<SettingsPage />} />
        <Route path={ROUTE_PATTERNS.run} element={<RunLayout />}>
          <Route index element={<RunRedirect />} />
          {PAGE_STAGES.map((stage) => (
            <Route
              key={stage}
              path={stage}
              element={
                <StageGuard stage={stage}>
                  {STAGE_PAGES[stage]}
                </StageGuard>
              }
            />
          ))}
          <Route path={DELIVERY_STAGE} element={<StageGuard stage={DELIVERY_STAGE} />}>
            <Route index element={<DeliveryRedirect />} />
            {DELIVERY_VIEWS.map((view) => (
              <Route key={view} path={view} element={DELIVERY_PAGES[view]} />
            ))}
          </Route>
          <Route path="*" element={<RunRedirect />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to={routes.root()} replace />} />
    </Routes>
  );
}

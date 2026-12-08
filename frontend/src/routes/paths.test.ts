import { ROUTE_PATTERNS, routes } from './paths';

describe('routes', () => {
  it('builds the app paths', () => {
    expect(routes.home()).toBe('/app');
    expect(routes.projects()).toBe('/app/projects');
    expect(routes.project('rapid-cart')).toBe('/app/projects/rapid-cart');
    expect(routes.newRun('rapid-cart')).toBe('/app/projects/rapid-cart/runs/new');
    expect(routes.run('rapid-cart', 'run-2')).toBe('/app/projects/rapid-cart/runs/run-2');
    expect(routes.signIn()).toBe('/sign-in');
    expect(routes.signIn('cancelled')).toBe('/sign-in?error=cancelled');
    expect(routes.authComplete()).toBe('/auth/complete');
  });

  it('builds a stage path for every stage', () => {
    expect(routes.runStage('p', 'r', 'setup')).toBe('/app/projects/p/runs/r/setup');
    expect(routes.runStage('p', 'r', 'questions')).toBe('/app/projects/p/runs/r/questions');
    expect(routes.runStage('p', 'r', 'specs')).toBe('/app/projects/p/runs/r/specs');
    expect(routes.runStage('p', 'r', 'delivery')).toBe('/app/projects/p/runs/r/delivery');
  });

  it('builds the delivery views', () => {
    expect(routes.deliveryView('p', 'r', 'plan')).toBe('/app/projects/p/runs/r/delivery/plan');
    expect(routes.deliveryView('p', 'r', 'board')).toBe('/app/projects/p/runs/r/delivery/board');
  });

  it('encodes ids', () => {
    expect(routes.project('a/b')).toBe('/app/projects/a%2Fb');
  });

  it('keeps the patterns in step with the builders', () => {
    expect(ROUTE_PATTERNS.run).toBe('/app/projects/:projectId/runs/:runId');
    expect(ROUTE_PATTERNS.project).toBe('/app/projects/:projectId');
  });
});

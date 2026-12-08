import { type ReactElement, type ReactNode } from 'react';
import { render, type RenderOptions } from '@testing-library/react';
import { Provider } from 'react-redux';
import { MemoryRouter, useLocation, type MemoryRouterProps } from 'react-router-dom';
import { TooltipProvider } from '@/components/ui/tooltip';
import { ROUTER_FUTURE_FLAGS } from '@/routes/routerFuture';
import { setAuthInitialized, setUser } from '@/store/authSlice';
import { makeStore, type AppStore } from '@/store/store';

export const TEST_EMAIL = 'dana.kessler@northwind.io';

/** A fresh store with a signed-in user, for screens behind `ProtectedRoute`. */
export function makeSignedInStore(email = TEST_EMAIL): AppStore {
  const store = makeStore();
  store.dispatch(setUser({ email }));
  store.dispatch(setAuthInitialized());
  return store;
}

/** Renders the current pathname, so tests can assert redirects. */
export function CurrentPath() {
  return <output data-testid="current-path">{useLocation().pathname}</output>;
}

interface Options extends Omit<RenderOptions, 'wrapper'> {
  store?: AppStore;
  initialEntries?: MemoryRouterProps['initialEntries'];
}

/** Renders inside a router and a fresh store, so RTK Query's cache can't leak between tests. */
export function renderWithProviders(
  ui: ReactElement,
  { store = makeStore(), initialEntries = ['/'], ...options }: Options = {},
) {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <Provider store={store}>
        <TooltipProvider>
          <MemoryRouter initialEntries={initialEntries} future={ROUTER_FUTURE_FLAGS}>
            {children}
          </MemoryRouter>
        </TooltipProvider>
      </Provider>
    );
  }
  return { store, ...render(ui, { wrapper: Wrapper, ...options }) };
}

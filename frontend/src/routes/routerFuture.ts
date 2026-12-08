import type { FutureConfig } from 'react-router-dom';

/** Opts into React Router v7 behaviour early; shared by the app and test routers. */
export const ROUTER_FUTURE_FLAGS: Partial<FutureConfig> = {
  v7_startTransition: true,
  v7_relativeSplatPath: true,
};

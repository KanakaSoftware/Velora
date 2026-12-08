import { useCallback, useEffect, useState } from 'react';
import { authService } from '@/services/authService';
import type { AuthConfigOut } from '@/types/api';

export type AuthConfigState =
  | { status: 'loading' }
  | { status: 'ready'; config: AuthConfigOut }
  | { status: 'failed' };

/** The backend's sign-in config, loaded on mount; `retry` loads it again after a failure. */
export function useAuthConfig(): AuthConfigState & { retry: () => void } {
  const [state, setState] = useState<AuthConfigState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let isCurrent = true;
    authService.getConfig().then(
      (config) => isCurrent && setState({ status: 'ready', config }),
      () => isCurrent && setState({ status: 'failed' }),
    );
    return () => {
      isCurrent = false;
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setState({ status: 'loading' });
    setAttempt((count) => count + 1);
  }, []);

  return { ...state, retry };
}

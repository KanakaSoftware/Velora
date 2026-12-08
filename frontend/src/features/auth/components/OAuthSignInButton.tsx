import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { authService } from '@/services/authService';
import { AUTH_COPY } from '../constants';

interface OAuthSignInButtonProps {
  /** The admin's name for the provider, e.g. "Google"; `null` for the generic label. Rendered as text only. */
  providerName: string | null;
}

/** The provider sign-in button, for a backend running the `oauth` provider. */
export function OAuthSignInButton({ providerName }: OAuthSignInButtonProps) {
  const [isRedirecting, setIsRedirecting] = useState(false);
  const label = providerName ? AUTH_COPY.signIn.continueWith(providerName) : AUTH_COPY.signIn.continueWithSso;

  useEffect(() => {
    // Back from the provider can restore this page from the back/forward cache with "Redirecting…" still set.
    const resetOnRestore = (event: PageTransitionEvent) => {
      if (event.persisted) setIsRedirecting(false);
    };
    window.addEventListener('pageshow', resetOnRestore);
    return () => window.removeEventListener('pageshow', resetOnRestore);
  }, []);

  function startSignIn() {
    setIsRedirecting(true);
    authService.startOAuth();
  }

  return (
    <Button type="button" size="auth" disabled={isRedirecting} onClick={startSignIn}>
      {isRedirecting ? AUTH_COPY.signIn.redirecting : label}
    </Button>
  );
}

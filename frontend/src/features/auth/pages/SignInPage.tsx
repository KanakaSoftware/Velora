import { useState } from 'react';
import { Navigate } from 'react-router-dom';
import { BusyLabel } from '@/components/common/BusyLabel';
import { Button } from '@/components/ui/button';
import { LOADING_LABEL } from '@/constants/app';
import { routes } from '@/routes/paths';
import { useAppSelector } from '@/store/hooks';
import { AuthErrorBanner } from '../components/AuthErrorBanner';
import { AuthHeading } from '../components/AuthHeading';
import { AuthLayout } from '../components/AuthLayout';
import { OAuthSignInButton } from '../components/OAuthSignInButton';
import { SingleSignInForm } from '../components/SingleSignInForm';
import { AUTH_COPY } from '../constants';
import { useAuthConfig, type AuthConfigState } from '../hooks/useAuthConfig';
import { useCallbackError } from '../hooks/useCallbackError';

interface SignInMethodProps {
  authConfig: AuthConfigState & { retry: () => void };
  isSessionChecked: boolean;
  onError: (message: string | null) => void;
}

/** The form area: a spinner until the session and config are known, then the provider's sign-in. */
function SignInMethod({ authConfig, isSessionChecked, onError }: SignInMethodProps) {
  if (!isSessionChecked || authConfig.status === 'loading') {
    return (
      <div className="flex justify-center">
        <BusyLabel label={LOADING_LABEL} />
      </div>
    );
  }
  if (authConfig.status === 'failed') {
    return (
      <Button type="button" variant="outline" size="auth" onClick={authConfig.retry}>
        {AUTH_COPY.signIn.tryAgain}
      </Button>
    );
  }
  if (authConfig.config.provider === 'oauth') {
    return <OAuthSignInButton providerName={authConfig.config.provider_name} />;
  }
  return <SingleSignInForm onError={onError} />;
}

/** `/sign-in`: the form or the provider button, as the backend's config says. */
export default function SignInPage() {
  const { isAuthenticated, authInitialized } = useAppSelector((state) => state.auth);
  const authConfig = useAuthConfig();
  const callbackError = useCallbackError();
  const [errorMessage, setErrorMessage] = useState(callbackError);

  if (isAuthenticated) return <Navigate to={routes.home()} replace />;

  const bannerMessage = authConfig.status === 'failed' ? AUTH_COPY.signIn.configLoadFailed : errorMessage;

  return (
    <AuthLayout>
      <AuthHeading
        eyebrow={AUTH_COPY.signIn.eyebrow}
        title={AUTH_COPY.signIn.title}
        subline={AUTH_COPY.signIn.subline}
      />
      <div className="flex flex-col gap-5">
        <AuthErrorBanner message={bannerMessage} />
        <SignInMethod authConfig={authConfig} isSessionChecked={authInitialized} onError={setErrorMessage} />
      </div>
    </AuthLayout>
  );
}

import { type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { LOADING_LABEL } from '@/constants/app';
import { routes } from '@/routes/paths';
import { useAppSelector } from '@/store/hooks';

interface Props {
  children: ReactNode;
}

export default function ProtectedRoute({ children }: Props) {
  const { isAuthenticated, authInitialized } = useAppSelector((s) => s.auth);

  if (!authInitialized) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div
          role="status"
          aria-label={LOADING_LABEL}
          className="h-8 w-8 rounded-full border-2 border-primary border-t-transparent animate-spin"
        />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to={routes.signIn()} replace />;
  }

  return <>{children}</>;
}

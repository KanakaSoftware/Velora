import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Button } from '@/components/ui/button';
import { AuthError } from '@/services/authError';
import { authService } from '@/services/authService';
import { setUser } from '@/store/authSlice';
import { useAppDispatch } from '@/store/hooks';
import { AUTH_COPY, SIGN_IN_FALLBACK_ERROR, SIGN_IN_STATUS_ERRORS } from '../constants';
import { signInSchema, type SignInValues } from '../schemas';
import { AuthTextField } from './AuthTextField';
import { PasswordField } from './PasswordField';

function signInErrorMessage(error: unknown): string {
  if (!(error instanceof AuthError)) return SIGN_IN_FALLBACK_ERROR;
  return SIGN_IN_STATUS_ERRORS[error.status] ?? SIGN_IN_FALLBACK_ERROR;
}

interface SingleSignInFormProps {
  /** The banner text for a failed sign-in; `null` clears it when a new attempt starts. */
  onError: (message: string | null) => void;
}

/** Email and password sign-in, for a backend running the `single` provider. */
export function SingleSignInForm({ onError }: SingleSignInFormProps) {
  const dispatch = useAppDispatch();
  const [isPasswordVisible, setIsPasswordVisible] = useState(false);

  const {
    control,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    mode: 'onSubmit',
    reValidateMode: 'onChange',
    defaultValues: { email: '', password: '' },
  });

  const onSubmit = async ({ email, password }: SignInValues) => {
    onError(null);
    try {
      // SignInPage's `isAuthenticated` redirect then takes the user to /app.
      dispatch(setUser(await authService.signIn(email, password)));
    } catch (error) {
      onError(signInErrorMessage(error));
    }
  };

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5">
      <AuthTextField
        control={control}
        name="email"
        label={AUTH_COPY.emailLabel}
        type="email"
        autoComplete="email"
      />
      <PasswordField
        control={control}
        name="password"
        label={AUTH_COPY.passwordLabel}
        autoComplete="current-password"
        isVisible={isPasswordVisible}
        onToggleVisible={() => setIsPasswordVisible((visible) => !visible)}
      />
      <Button type="submit" size="auth" disabled={isSubmitting}>
        {isSubmitting ? AUTH_COPY.signIn.submitting : AUTH_COPY.signIn.submit}
      </Button>
    </form>
  );
}

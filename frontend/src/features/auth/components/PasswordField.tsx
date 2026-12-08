import type { ComponentProps } from 'react';
import type { FieldValues } from 'react-hook-form';
import { AuthTextField } from './AuthTextField';

type PasswordFieldProps<T extends FieldValues> = Omit<
  ComponentProps<typeof AuthTextField<T>>,
  'type' | 'endAdornment'
> & {
  isVisible: boolean;
  onToggleVisible: () => void;
};

export function PasswordField<T extends FieldValues>({
  isVisible,
  onToggleVisible,
  ...fieldProps
}: PasswordFieldProps<T>) {
  const action = isVisible ? 'Hide' : 'Show';

  return (
    <AuthTextField
      {...fieldProps}
      type={isVisible ? 'text' : 'password'}
      endAdornment={
        <>
          <button
            type="button"
            onClick={onToggleVisible}
            aria-label={`${action} password`}
            className="text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            {action}
          </button>
        </>
      }
    />
  );
}

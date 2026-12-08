import type { ComponentProps, ReactNode } from 'react';
import { Controller, type Control, type FieldPath, type FieldValues } from 'react-hook-form';
import { Field, FieldError, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

interface AuthTextFieldProps<T extends FieldValues>
  extends Omit<ComponentProps<typeof Input>, 'name' | 'defaultValue' | 'value' | 'onChange'> {
  control: Control<T>;
  name: FieldPath<T>;
  label: string;
  /** Sits inside the right edge of the input. */
  endAdornment?: ReactNode;
}

export function AuthTextField<T extends FieldValues>({
  control,
  name,
  label,
  endAdornment,
  className,
  ...inputProps
}: AuthTextFieldProps<T>) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => {
        const message = fieldState.error?.message;
        const isInvalid = Boolean(message);
        const errorId = `${field.name}-error`;

        return (
          <Field data-invalid={isInvalid} className="gap-1.5 data-[invalid=true]:text-danger-text">
            <FieldLabel htmlFor={field.name}>{label}</FieldLabel>
            <div className="relative">
              <Input
                {...field}
                {...inputProps}
                id={field.name}
                aria-invalid={isInvalid}
                aria-describedby={isInvalid ? errorId : undefined}
                className={cn('h-11.5 rounded-control', endAdornment && 'pr-20', className)}
              />
              {endAdornment && (
                <div className="absolute inset-y-0 right-3 flex items-center gap-2">
                  {endAdornment}
                </div>
              )}
            </div>
            {isInvalid && <FieldError id={errorId}>{message}</FieldError>}
          </Field>
        );
      }}
    />
  );
}

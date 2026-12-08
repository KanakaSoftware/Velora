import { z } from 'zod';

/** RFC 5321 limit for the whole address. */
export const EMAIL_MAX_LENGTH = 254;

export const AUTH_MESSAGES = {
  emailRequired: 'Enter your email.',
  emailInvalid: 'Enter a valid email address.',
  emailTooLong: `Enter a valid email address (max ${EMAIL_MAX_LENGTH} characters).`,
  passwordRequired: 'Enter your password.',
} as const;

const emailField = z
  .string()
  .trim()
  .min(1, AUTH_MESSAGES.emailRequired)
  .max(EMAIL_MAX_LENGTH, AUTH_MESSAGES.emailTooLong)
  .pipe(z.email(AUTH_MESSAGES.emailInvalid));

export const signInSchema = z.object({
  email: emailField,
  password: z.string().min(1, AUTH_MESSAGES.passwordRequired),
});

export type SignInValues = z.infer<typeof signInSchema>;

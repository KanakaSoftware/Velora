import { Alert, AlertDescription } from '@/components/ui/alert';

export function AuthErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;

  return (
    <Alert variant="destructive" className="rounded-banner border-danger-text/20 bg-danger-tint">
      <AlertDescription className="text-danger-foreground">{message}</AlertDescription>
    </Alert>
  );
}

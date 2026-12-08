import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { routes } from '@/routes/paths';
import { SETTINGS_COPY } from '../constants';

/** **Open Settings**, next to a message that a setting would fix. */
export function OpenSettingsLink() {
  return (
    <Button asChild variant="outline">
      <Link to={routes.settings()}>{SETTINGS_COPY.openSettings}</Link>
    </Button>
  );
}

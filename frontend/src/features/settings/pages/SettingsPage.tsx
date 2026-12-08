import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { SETTINGS_MAX_WIDTH } from '@/constants/layout';
import { SETTINGS_SECTIONS, type SettingsSectionName } from '@/types/api';
import { useGetSettingsQuery, useGetSetupQuery } from '../api/settingsApi';
import { SettingsCard } from '../components/SettingsCard';
import { SettingsSection } from '../components/SettingsSection';
import { SETTINGS_COPY } from '../constants';
import { SECTION_SPECS } from '../sectionSpecs';

/** A card's header with a skeleton body, while the settings load. */
function LoadingCard({ name }: { name: SettingsSectionName }) {
  return (
    <SettingsCard id={`settings-${name}`} title={SECTION_SPECS[name].title}>
      <div className="flex flex-col gap-3 p-5" aria-busy>
        <Skeleton className="h-3 w-20" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-3/5" />
      </div>
    </SettingsCard>
  );
}

function SettingsBody() {
  const settings = useGetSettingsQuery();

  if (settings.isError && !settings.currentData) {
    return (
      <ErrorBanner
        message={SETTINGS_COPY.loadFailed}
        action={
          <Button type="button" variant="outline" onClick={() => void settings.refetch()}>
            {SETTINGS_COPY.retry}
          </Button>
        }
      />
    );
  }
  const data = settings.currentData;
  if (!data) return SETTINGS_SECTIONS.map((name) => <LoadingCard key={name} name={name} />);
  return SETTINGS_SECTIONS.map((name) => <SettingsSection key={name} name={name} section={data[name]} />);
}

/** Settings (`/app/settings`): the database, AI model and storage cards. */
export default function SettingsPage() {
  const setupState = useGetSetupQuery().data?.state;

  return (
    <div className="mx-auto flex w-full flex-col gap-5 px-9 pt-10 pb-16" style={{ maxWidth: SETTINGS_MAX_WIDTH }}>
      <div className="flex flex-col gap-1">
        <h1 className="text-3xl font-semibold tracking-tight">{SETTINGS_COPY.title}</h1>
        {setupState === 'database_required' && <p className="text-pretty text-muted-foreground">{SETTINGS_COPY.intro}</p>}
      </div>
      <SettingsBody />
    </div>
  );
}

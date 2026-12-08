import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { useLocalStorage } from 'usehooks-ts';
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar';
import { APP_MIN_WIDTH, SIDEBAR_WIDTH, SIDEBAR_WIDTH_ICON } from '@/constants/layout';
import { SIDEBAR_STORAGE_KEY } from '@/constants/storage';
import { DatabaseUnreachableBanner } from '@/features/settings/components/DatabaseUnreachableBanner';
import { useSetupState } from '@/features/settings/hooks/useSetupState';
import { useAppSelector } from '@/store/hooks';
import { AppSidebar } from './AppSidebar';
import { SidePanelSlotProvider } from './SidePanelSlot';

const SIDEBAR_DEFAULT_OPEN = true;

/**
 * The app shell: sidebar, a scrolling content area that keeps `APP_MIN_WIDTH` overall, and a slot for a side panel.
 * While the chat panel is open the minimum is lifted, so the content column shrinks.
 * It also follows the user's setup state, with a banner while their database can't be used.
 */
export function AppLayout() {
  const setup = useSetupState();
  const [open, setOpen] = useLocalStorage(SIDEBAR_STORAGE_KEY, SIDEBAR_DEFAULT_OPEN);
  const chatPanelOpen = useAppSelector((state) => state.ui.chatPanelOpen);
  const [sidePanelSlot, setSidePanelSlot] = useState<HTMLDivElement | null>(null);
  const sidebarWidth = open ? SIDEBAR_WIDTH : SIDEBAR_WIDTH_ICON;
  const minWidth = chatPanelOpen ? undefined : `calc(${APP_MIN_WIDTH} - ${sidebarWidth})`;

  return (
    <SidebarProvider open={open} onOpenChange={setOpen} className="h-svh overflow-hidden">
      <SidePanelSlotProvider value={sidePanelSlot}>
        <AppSidebar />
        <SidebarInset className="min-w-0 overflow-auto">
          {/* `shrink-0`: `SidebarInset` is a fixed-height flex column, so a tall page would otherwise squash the header. */}
          <div className="flex min-h-full shrink-0 flex-col" style={{ minWidth }}>
            {setup?.state === 'database_unreachable' && <DatabaseUnreachableBanner detail={setup.detail} />}
            <Outlet />
          </div>
        </SidebarInset>
        <div ref={setSidePanelSlot} className="contents" />
      </SidePanelSlotProvider>
    </SidebarProvider>
  );
}

import { useNavigate } from 'react-router-dom';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem, useSidebar } from '@/components/ui/sidebar';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { initials } from '@/lib/initials';
import { routes } from '@/routes/paths';
import { authService } from '@/services/authService';
import { setUser } from '@/store/authSlice';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { ACCOUNT_MENU_COPY } from './constants';

/** The sidebar's user block, opening a menu with the email, Settings and Sign out. */
export function AccountMenu() {
  const email = useAppSelector((state) => state.auth.user?.email ?? '');
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { state, isMobile } = useSidebar();

  // AuthListener resets the RTK Query cache when the email changes.
  async function signOut() {
    await authService.signOut();
    dispatch(setUser(null));
    navigate(routes.signIn(), { replace: true });
  }

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton size="lg">
                  {email.trim() && (
                    <Avatar size="sm">
                      <AvatarFallback className="bg-primary-soft text-xs font-semibold text-primary-soft-foreground">
                        {initials(email)}
                      </AvatarFallback>
                    </Avatar>
                  )}
                  <span className="truncate text-xs" title={email}>
                    {email}
                  </span>
                </SidebarMenuButton>
              </DropdownMenuTrigger>
            </TooltipTrigger>
            <TooltipContent side="right" hidden={state !== 'collapsed' || isMobile}>
              {email}
            </TooltipContent>
          </Tooltip>
          <DropdownMenuContent side="top" align="start" className="max-w-72 min-w-56 rounded-card shadow-menu">
            <DropdownMenuLabel className="font-normal wrap-anywhere text-muted-foreground">{email}</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => navigate(routes.settings())}>{ACCOUNT_MENU_COPY.settings}</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => void signOut()}>{ACCOUNT_MENU_COPY.signOut}</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}

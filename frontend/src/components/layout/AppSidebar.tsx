import { ChevronsLeft, ChevronsRight, List, Plus } from 'lucide-react';
import { Link, useMatch } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  useSidebar,
} from '@/components/ui/sidebar';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { APP_NAME, BRAND_LOGO_SRC, BRAND_MARK_SRC } from '@/constants/app';
import { SHELL_HEADER_HEIGHT } from '@/constants/layout';
import { useGetProjectsQuery } from '@/features/projects/api/projectsApi';
import { useDatabaseReady } from '@/features/settings/hooks/useDatabaseReady';
import { initials } from '@/lib/initials';
import { ROUTE_PATTERNS, routes } from '@/routes/paths';
import type { ProjectOut } from '@/types/api';
import { AccountMenu } from './AccountMenu';
import { SIDEBAR_COPY, SIDEBAR_SKELETON_ROWS } from './constants';

const SELECTED_CLASSES = 'data-active:bg-selected data-active:text-foreground';
const HIDDEN_IN_RAIL = 'group-data-[collapsible=icon]:hidden';
const SHOWN_IN_RAIL = 'hidden group-data-[collapsible=icon]:inline';

function SidebarBrand() {
  const { state, toggleSidebar } = useSidebar();
  return (
    <SidebarHeader className="flex-row items-center gap-2 border-b px-3.5" style={{ height: SHELL_HEADER_HEIGHT }}>
      <img src={BRAND_MARK_SRC} alt={APP_NAME} className={`size-6 shrink-0 ${SHOWN_IN_RAIL}`} />
      <div className={`flex-1 ${HIDDEN_IN_RAIL}`}>
        <img src={BRAND_LOGO_SRC} alt={APP_NAME} className="h-6 w-auto" />
      </div>
      {state === 'expanded' && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={SIDEBAR_COPY.collapse} onClick={toggleSidebar}>
              <ChevronsLeft />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{SIDEBAR_COPY.collapse}</TooltipContent>
        </Tooltip>
      )}
    </SidebarHeader>
  );
}

function ExpandButton() {
  const { state, toggleSidebar } = useSidebar();
  if (state !== 'collapsed') return null;
  return (
    <SidebarMenuItem>
      <SidebarMenuButton tooltip={SIDEBAR_COPY.expand} aria-label={SIDEBAR_COPY.expand} onClick={toggleSidebar}>
        <ChevronsRight />
      </SidebarMenuButton>
    </SidebarMenuItem>
  );
}

function ProjectItems({ projects, activeProjectId }: { projects: ProjectOut[]; activeProjectId?: string }) {
  return projects.map((project) => (
    <SidebarMenuItem key={project.id}>
      <SidebarMenuButton
        asChild
        isActive={project.id === activeProjectId}
        tooltip={project.name}
        className={`pl-7.5 ${SELECTED_CLASSES}`}
      >
        <Link to={routes.project(project.id)}>
          <span aria-hidden className={`text-xs font-semibold ${SHOWN_IN_RAIL}`}>
            {initials(project.name)}
          </span>
          <span className={HIDDEN_IN_RAIL} title={project.name}>
            {project.name}
          </span>
        </Link>
      </SidebarMenuButton>
    </SidebarMenuItem>
  ));
}

/** App sidebar, expanded or as an icon rail. */
export function AppSidebar() {
  const databaseReady = useDatabaseReady();
  // In setup mode the list would only answer 503.
  const { data, isLoading, isError } = useGetProjectsQuery(undefined, { skip: databaseReady !== true });
  const isHome = useMatch(ROUTE_PATTERNS.home) !== null;
  const isProjects = useMatch(ROUTE_PATTERNS.projects) !== null;
  const activeProjectId = useMatch(`${ROUTE_PATTERNS.project}/*`)?.params.projectId;
  const projects = data?.projects ?? [];

  return (
    <Sidebar collapsible="icon">
      <SidebarBrand />
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu>
            <ExpandButton />
            <SidebarMenuItem>
              <SidebarMenuButton
                asChild
                isActive={isHome}
                tooltip={SIDEBAR_COPY.newProject}
                className={`font-medium text-primary-soft-foreground hover:bg-selected ${SELECTED_CLASSES}`}
              >
                <Link to={routes.home()}>
                  <Plus />
                  <span>{SIDEBAR_COPY.newProject}</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
            <SidebarMenuItem>
              <SidebarMenuButton asChild isActive={isProjects} tooltip={SIDEBAR_COPY.allProjects} className={`font-medium ${SELECTED_CLASSES}`}>
                <Link to={routes.projects()}>
                  <List />
                  <span>{SIDEBAR_COPY.allProjects}</span>
                </Link>
              </SidebarMenuButton>
              {data && <SidebarMenuBadge className="font-mono text-muted-foreground">{projects.length}</SidebarMenuBadge>}
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarGroup>
        {!isError && (
          <SidebarGroup>
            <SidebarGroupLabel>{SIDEBAR_COPY.projects}</SidebarGroupLabel>
            <SidebarMenu>
              {/* The list query is skipped until the setup state loads, so `isLoading` alone would show an empty list. */}
              {isLoading || databaseReady === undefined
                ? Array.from({ length: SIDEBAR_SKELETON_ROWS }, (_, index) => (
                    <SidebarMenuItem key={index}>
                      <SidebarMenuSkeleton />
                    </SidebarMenuItem>
                  ))
                : <ProjectItems projects={projects} activeProjectId={activeProjectId} />}
            </SidebarMenu>
          </SidebarGroup>
        )}
      </SidebarContent>
      <SidebarFooter className="border-t">
        <AccountMenu />
      </SidebarFooter>
    </Sidebar>
  );
}

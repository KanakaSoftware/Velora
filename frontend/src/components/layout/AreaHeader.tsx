import { Fragment, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb';
import { SHELL_HEADER_HEIGHT, STEPPER_MAX_WIDTH } from '@/constants/layout';

export interface Crumb {
  label: string;
  /** Omitted for the current page. */
  to?: string;
  /** A user-named crumb, like a project name, that gives way first when space runs out; others never shrink. */
  shrinks?: boolean;
}

interface Props {
  crumbs: Crumb[];
  /** Shown under the breadcrumbs, e.g. the run stepper. */
  children?: ReactNode;
}

/** Sticky area header with breadcrumbs. There is no app top bar. */
export function AreaHeader({ crumbs, children }: Props) {
  return (
    <header
      className="sticky top-0 z-10 flex flex-col justify-center border-b bg-card px-9 pt-3.5"
      style={{ minHeight: SHELL_HEADER_HEIGHT }}
    >
      <Breadcrumb className="mx-auto w-full" style={{ maxWidth: STEPPER_MAX_WIDTH }}>
        {/* Long labels shrink with an ellipsis instead of widening the page. */}
        <BreadcrumbList className="flex-nowrap">
          {crumbs.map((crumb, index) => (
            <Fragment key={`${index}-${crumb.label}`}>
              {index > 0 && <BreadcrumbSeparator className="shrink-0">/</BreadcrumbSeparator>}
              <BreadcrumbItem className={crumb.shrinks ? 'min-w-0' : 'shrink-0'}>
                {crumb.to ? (
                  <BreadcrumbLink asChild className="truncate" title={crumb.label}>
                    <Link to={crumb.to}>{crumb.label}</Link>
                  </BreadcrumbLink>
                ) : (
                  <BreadcrumbPage className="truncate font-medium" title={crumb.label}>
                    {crumb.label}
                  </BreadcrumbPage>
                )}
              </BreadcrumbItem>
            </Fragment>
          ))}
        </BreadcrumbList>
      </Breadcrumb>
      <div className="mt-3">{children}</div>
    </header>
  );
}

import type { ReactNode } from 'react';
import { APP_NAME, BRAND_LOGO_SRC } from '@/constants/app';
import {
  AUTH_FORM_COLUMN_BASIS,
  AUTH_FORM_MAX_WIDTH,
  AUTH_PANEL_COLUMN_BASIS,
} from '@/constants/layout';
import { ProductPanel } from './ProductPanel';

interface AuthLayoutProps {
  children: ReactNode;
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="flex min-h-svh flex-wrap bg-background">
      <div
        className="flex grow flex-col gap-8 p-8"
        style={{ flexBasis: AUTH_FORM_COLUMN_BASIS }}
      >
        <header className="flex items-center justify-between gap-4">
          <img src={BRAND_LOGO_SRC} alt={APP_NAME} className="h-8 w-auto" />
        </header>

        <main className="flex flex-1 items-center justify-center">
          <div className="w-full" style={{ maxWidth: AUTH_FORM_MAX_WIDTH }}>
            {children}
          </div>
        </main>
      </div>

      {/* Panel never grows past its basis; the form column absorbs extra width. */}
      <div className="flex p-4" style={{ flexBasis: AUTH_PANEL_COLUMN_BASIS }}>
        <ProductPanel />
      </div>
    </div>
  );
}

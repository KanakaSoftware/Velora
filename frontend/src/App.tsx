import { BrowserRouter } from 'react-router-dom';
import { Toaster } from 'sonner';
import AppRoutes from '@/routes/AppRoutes';
import { ROUTER_FUTURE_FLAGS } from '@/routes/routerFuture';
import AuthListener from '@/components/AuthListener';
import { TooltipProvider } from '@/components/ui/tooltip';

export default function App() {
  return (
    <TooltipProvider>
      <AuthListener />
      <BrowserRouter future={ROUTER_FUTURE_FLAGS}>
        <AppRoutes />
      </BrowserRouter>
      <Toaster
        position="top-right"
        richColors
        closeButton
        toastOptions={{ duration: 4000 }}
      />
    </TooltipProvider>
  );
}

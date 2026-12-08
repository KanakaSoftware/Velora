import { useNavigate } from 'react-router-dom';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { DELIVERY_VIEWS, routes, type DeliveryView } from '@/routes/paths';
import type { RunOut } from '@/types/api';
import { DELIVERY_COPY } from '../constants';

const VIEW_LABELS: Record<DeliveryView, string> = { plan: DELIVERY_COPY.planTab, board: DELIVERY_COPY.boardTab };

interface Props {
  run: RunOut;
  view: DeliveryView;
  title: string;
  subtitle: string;
}

function isDeliveryView(value: string): value is DeliveryView {
  return DELIVERY_VIEWS.some((view) => view === value);
}

/** The view's title and subtitle, with the Plan / Board switch under them. */
export function DeliveryHeader({ run, view, title, subtitle }: Props) {
  const navigate = useNavigate();
  const boardEnabled = run.final_list_no !== null;
  const boardTab = (
    <TabsTrigger value="board" disabled={!boardEnabled}>
      {VIEW_LABELS.board}
    </TabsTrigger>
  );

  return (
    <div>
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-1 text-muted-foreground">{subtitle}</p>
      <Tabs
        className="mt-4"
        value={view}
        onValueChange={(next) => {
          if (isDeliveryView(next)) navigate(routes.deliveryView(run.project_id, run.run_id, next));
        }}
      >
        <TabsList>
          <TabsTrigger value="plan">{VIEW_LABELS.plan}</TabsTrigger>
          {boardEnabled ? (
            boardTab
          ) : (
            <Tooltip>
              <TooltipTrigger asChild>
                <span tabIndex={0}>{boardTab}</span>
              </TooltipTrigger>
              <TooltipContent>{DELIVERY_COPY.boardLocked}</TooltipContent>
            </Tooltip>
          )}
        </TabsList>
      </Tabs>
    </div>
  );
}

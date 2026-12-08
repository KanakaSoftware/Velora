import type { CSSProperties, ReactNode } from 'react';
import { RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import {
  TransformComponent,
  TransformWrapper,
  useControls,
  useTransformComponent,
  type ReactZoomPanPinchContextState,
} from 'react-zoom-pan-pinch';
import { CloseIconButton } from '@/components/common/CloseIconButton';
import { Button } from '@/components/ui/button';
import { Dialog, DialogClose, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { DIAGRAM_DIALOG_HEIGHT, DIAGRAM_DIALOG_WIDTH } from '@/constants/layout';
import { DIAGRAM_ZOOM, SPECS_COPY } from '../constants';
import { DiagramSvg } from './DiagramSvg';
import { useDiagram } from './useDiagram';

/** Mermaid scopes styles and arrow markers by SVG id, so the expanded copy needs its own. */
const EXPANDED_ID_SUFFIX = '-expanded';
const DIALOG_STYLE: CSSProperties = { width: DIAGRAM_DIALOG_WIDTH, height: DIAGRAM_DIALOG_HEIGHT };
const VIEWPORT_STYLE: CSSProperties = { width: '100%', height: '100%' };
const WHEEL_OPTIONS = { step: DIAGRAM_ZOOM.wheelStep };
/** The root `<svg>` tag's `viewBox`; markers inside the SVG have their own. */
const ROOT_VIEW_BOX = /<svg\b[^>]*?\bviewBox="([^"]*)"/;
const VIEW_BOX_SEPARATOR = /[\s,]+/;
/** `viewBox` is "min-x min-y width height". */
const VIEW_BOX_WIDTH_INDEX = 2;

/** Natural width from the root `viewBox` in SVG markup, or `undefined` when it has none. */
function viewBoxWidth(svg: string) {
  const width = Number(ROOT_VIEW_BOX.exec(svg)?.[1].trim().split(VIEW_BOX_SEPARATOR)[VIEW_BOX_WIDTH_INDEX]);
  return width > 0 ? width : undefined;
}

const selectScale = ({ state }: ReactZoomPanPinchContextState) => state.scale;

function ZoomControls() {
  const scale = useTransformComponent(selectScale);
  const { zoomIn, zoomOut, centerView } = useControls();
  return (
    <div className="flex items-center gap-1">
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={SPECS_COPY.zoomOut}
        disabled={scale <= DIAGRAM_ZOOM.min}
        onClick={() => void zoomOut(DIAGRAM_ZOOM.step, DIAGRAM_ZOOM.animationTime)}
      >
        <ZoomOut />
      </Button>
      <span className="w-12 text-center font-mono text-xs tabular-nums">{SPECS_COPY.zoomLevel(scale)}</span>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={SPECS_COPY.zoomIn}
        disabled={scale >= DIAGRAM_ZOOM.max}
        onClick={() => void zoomIn(DIAGRAM_ZOOM.step, DIAGRAM_ZOOM.animationTime)}
      >
        <ZoomIn />
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={SPECS_COPY.resetZoom}
        onClick={() => void centerView(DIAGRAM_ZOOM.initial, DIAGRAM_ZOOM.animationTime)}
      >
        <RotateCcw />
      </Button>
    </div>
  );
}

/** Title, then any controls and the close button in one row; replaces the dialog's corner close button. */
function DiagramHeader({ children }: { children?: ReactNode }) {
  return (
    <DialogHeader className="flex-row items-center justify-between">
      <DialogTitle>{SPECS_COPY.diagramTitle}</DialogTitle>
      <div className="flex items-center gap-1">
        {children}
        <DialogClose asChild>
          <CloseIconButton />
        </DialogClose>
      </div>
    </DialogHeader>
  );
}

/** Wheel and pinch zoom, drag to pan; starts centred at natural size. */
function ZoomableDiagram({ svg }: { svg: string }) {
  const width = viewBoxWidth(svg);
  return (
    <TransformWrapper
      initialScale={DIAGRAM_ZOOM.initial}
      minScale={DIAGRAM_ZOOM.min}
      maxScale={DIAGRAM_ZOOM.max}
      wheel={WHEEL_OPTIONS}
      centerOnInit
    >
      <DiagramHeader>
        <ZoomControls />
      </DiagramHeader>
      <TransformComponent wrapperStyle={VIEWPORT_STYLE} contentStyle={width === undefined ? undefined : { width }}>
        <DiagramSvg className="w-full" svg={svg} />
      </TransformComponent>
    </TransformWrapper>
  );
}

/** Dialog body; mounted only while open, so each opening renders afresh at the initial zoom. */
function ExpandedDiagram({ id, source }: { id: string; source: string }) {
  const diagram = useDiagram(id, source);
  if (diagram.status === 'rendered') return <ZoomableDiagram svg={diagram.svg} />;
  return (
    <>
      <DiagramHeader />
      {diagram.status === 'failed' && <p className="text-sm text-danger-text">{SPECS_COPY.diagramFailed}</p>}
    </>
  );
}

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** SVG id of the inline diagram. */
  id: string;
  source: string;
}

/** A diagram at natural size with zoom and pan. */
export function DiagramDialog({ open, onOpenChange, id, source }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="grid-rows-[auto_minmax(0,1fr)] sm:max-w-none"
        style={DIALOG_STYLE}
        aria-describedby={undefined}
        showCloseButton={false}
      >
        <ExpandedDiagram id={id + EXPANDED_ID_SUFFIX} source={source} />
      </DialogContent>
    </Dialog>
  );
}

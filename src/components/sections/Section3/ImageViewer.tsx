import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Maximize2, Minus, Plus, X } from 'lucide-react';
import { useCursor } from '../../../context/CursorContext';
import './ImageViewer.css';

interface ImageViewerProps {
  open: boolean;
  origin: HTMLImageElement;
  src: string;
  alt: string;
  onClose: (userInitiated: boolean) => void;
}

const FIT = { scale: 1, x: 0, y: 0 };
const MIN_SCALE = 0.5;
const MAX_SCALE = 6;
const STEP = 1.25;

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

function limitPan(offset: number, size: number, viewport: number) {
  const limit = Math.max(0, (size - viewport) / 2);
  return clamp(offset, -limit, limit);
}

export function ImageViewer({ open, origin, src, alt, onClose }: ImageViewerProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const fitFrame = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(false);
  const closingRef = useRef(false);
  const openingRef = useRef<Animation | undefined>(undefined);
  const closingAnimRef = useRef<Animation | undefined>(undefined);
  const targetRef = useRef<HTMLElement>(origin);
  const mountedRef = useRef(true);
  const [view, setView] = useState(FIT);
  const [smooth, setSmooth] = useState(false);
  const [closing, setClosing] = useState(false);
  const [grabbing, setGrabbing] = useState(false);
  const { setPortalContainer } = useCursor();
  const ratio = origin.naturalWidth / origin.naturalHeight;

  // Keep the point under the wheel or pinch midpoint stationary as the scale changes.
  function zoom(factor: number, anchorX = 0, anchorY = 0, dx = 0, dy = 0) {
    // Always clamp against the unzoomed size, even midway through a transition.
    const { width, height } = fitFrame.current!.getBoundingClientRect();
    const { clientWidth: viewportWidth, clientHeight: viewportHeight } = dialog.current!;
    setView(previous => {
      const scale = clamp(previous.scale * factor, MIN_SCALE, MAX_SCALE);
      const change = scale / previous.scale;
      return {
        scale,
        x: limitPan(anchorX + (previous.x - anchorX) * change + dx, width * scale, viewportWidth),
        y: limitPan(anchorY + (previous.y - anchorY) * change + dy, height * scale, viewportHeight),
      };
    });
  }

  useLayoutEffect(() => {
    mountedRef.current = true;
    const viewer = dialog.current!;
    const photo = image.current!;
    targetRef.current = origin.closest<HTMLElement>('.modal-image-trigger') ?? origin;
    viewer.showModal();
    setPortalContainer(viewer);
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const from = origin.getBoundingClientRect();
      const to = photo.getBoundingClientRect();
      const x = from.left - to.left + (from.width - to.width) / 2;
      const y = from.top - to.top + (from.height - to.height) / 2;
      const scale = from.width / to.width;
      const radius = parseFloat(getComputedStyle(origin).borderTopLeftRadius);

      // Compensate for scale so the visible radius shrinks even on a large zoom.
      const frames = Array.from({ length: 9 }, (_, index) => {
        const remaining = 1 - index / 8;
        const size = 1 + (scale - 1) * remaining;
        return {
          translate: `${x * remaining}px ${y * remaining}px`,
          scale: String(size),
          borderRadius: `${radius * remaining / size}px`,
        };
      });
      openingRef.current = photo.animate(frames, { duration: 460, easing: 'cubic-bezier(.32, 0, .16, 1)' });
    }

    function wheel(event: WheelEvent) {
      if (closingRef.current) return;
      event.preventDefault();
      event.stopPropagation();
      if (event.deltaY === 0) return;
      setSmooth(true);
      const unit = event.deltaMode === WheelEvent.DOM_DELTA_LINE
        ? 16
        : event.deltaMode === WheelEvent.DOM_DELTA_PAGE
          ? viewer.clientHeight
          : 1;
      const delta = event.deltaY * unit;
      zoom(Math.exp(-delta * 0.002), event.clientX - viewer.clientWidth / 2, event.clientY - viewer.clientHeight / 2);
    }

    function keydown(event: KeyboardEvent) {
      if (closingRef.current || event.altKey) return;
      let factor: number | undefined;
      if (event.key === '+' || event.key === '=' || event.code === 'NumpadAdd') factor = STEP;
      else if (event.key === '-' || event.key === '_' || event.code === 'NumpadSubtract') factor = 1 / STEP;
      else if (event.key === '0' || event.code === 'Numpad0') factor = 1;
      if (factor === undefined) return;
      event.preventDefault();
      event.stopPropagation();
      adjust(factor);
    }

    // A native fling can consume the next tap on a zoom control after a fast pan.
    const preventFling = (event: TouchEvent) => {
      if (event.cancelable) event.preventDefault();
    };
    const reset = () => {
      if (closingRef.current) return;
      setSmooth(false);
      setView(FIT);
    };
    viewer.addEventListener('touchmove', preventFling, { passive: false });
    viewer.addEventListener('wheel', wheel, { passive: false });
    window.addEventListener('keydown', keydown, true);
    window.addEventListener('resize', reset);
    return () => {
      mountedRef.current = false;
      openingRef.current?.cancel();
      closingAnimRef.current?.cancel();
      viewer.removeEventListener('touchmove', preventFling);
      viewer.removeEventListener('wheel', wheel);
      window.removeEventListener('keydown', keydown, true);
      window.removeEventListener('resize', reset);
      setPortalContainer(null);
      viewer.close();
    };
  }, [origin, setPortalContainer]);

  function move(event: React.PointerEvent) {
    if (closingRef.current) return;
    const points = pointers.current;
    const start = points.get(event.pointerId);
    if (!start) return;
    const end = { x: event.clientX, y: event.clientY };
    const dx = end.x - start.x;
    const dy = end.y - start.y;
    if (!moved.current && Math.hypot(dx, dy) < 4) return;
    moved.current = true;
    points.set(event.pointerId, end);
    const other = [...points.values()].find(point => point !== end);
    if (!other) {
      setGrabbing(true);
      zoom(1, 0, 0, dx, dy);
      return;
    }
    setGrabbing(false);
    const before = Math.hypot(start.x - other.x, start.y - other.y);
    const after = Math.hypot(end.x - other.x, end.y - other.y);
    const x = (start.x + other.x - dialog.current!.clientWidth) / 2;
    const y = (start.y + other.y - dialog.current!.clientHeight) / 2;
    if (before > 0) zoom(after / before, x, y, dx / 2, dy / 2);
  }

  function adjust(factor: number) {
    if (closingRef.current) return;
    setSmooth(true);
    if (factor === 1) setView(FIT);
    else zoom(factor);
  }

  function close(userInitiated = true) {
    if (closingRef.current) return;
    closingRef.current = true;
    setGrabbing(false);
    const target = targetRef.current;
    const dest = target.getBoundingClientRect();
    if (
      window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
      !target.isConnected ||
      dest.width === 0 ||
      dest.height === 0
    ) {
      onClose(userInitiated);
      return;
    }

    const photo = image.current!;
    const current = photo.getBoundingClientRect();
    const destRadius = parseFloat(getComputedStyle(target).borderTopLeftRadius) || 0;
    openingRef.current?.cancel();
    const base = fitFrame.current!.getBoundingClientRect();
    if (base.width === 0) {
      onClose(userInitiated);
      return;
    }

    const baseCx = base.left + base.width / 2;
    const baseCy = base.top + base.height / 2;
    const startX = current.left + current.width / 2 - baseCx;
    const startY = current.top + current.height / 2 - baseCy;
    const startScale = current.width / base.width;
    const endX = dest.left + dest.width / 2 - baseCx;
    const endY = dest.top + dest.height / 2 - baseCy;
    const endScale = dest.width / base.width;

    const frames = Array.from({ length: 9 }, (_, index) => {
      const t = index / 8;
      const x = startX + (endX - startX) * t;
      const y = startY + (endY - startY) * t;
      const scale = startScale + (endScale - startScale) * t;
      return {
        translate: `${x}px ${y}px`,
        scale: String(scale),
        borderRadius: `${(destRadius * t) / scale}px`,
      };
    });

    const anim = photo.animate(frames, {
      duration: 360,
      easing: 'cubic-bezier(.32, 0, .16, 1)',
      fill: 'forwards',
    });
    closingAnimRef.current = anim;
    setSmooth(false);
    setView(FIT);
    setClosing(true);
    anim.finished.catch(() => {}).finally(() => {
      if (mountedRef.current) onClose(userInitiated);
    });
  }

  const closeRef = useRef(close);
  closeRef.current = close;

  useEffect(() => {
    if (!open) closeRef.current(false);
  }, [open]);

  return (
    <dialog
      ref={dialog}
      className={closing ? 'image-viewer closing' : 'image-viewer'}
      aria-label={`Enlarged ${alt} image`}
      onCancel={event => {
        event.preventDefault();
        close(true);
      }}
      onKeyDown={event => {
        // Let the native dialog handle Escape before the project underneath.
        event.stopPropagation();
      }}
    >
      <div
        className="image-viewer-stage"
        data-cursor={grabbing ? 'grabbing' : undefined}
        onPointerDown={event => {
          if (closingRef.current || event.button !== 0 || pointers.current.size >= 2) return;
          (event.target as Element).setPointerCapture(event.pointerId);
          moved.current = pointers.current.size > 0;
          pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          if (pointers.current.size >= 2) {
            setGrabbing(false);
          } else if (event.pointerType !== 'touch' && event.target === image.current) {
            setGrabbing(true);
          }
          setSmooth(false);
        }}
        onPointerMove={move}
        onLostPointerCapture={event => {
          pointers.current.delete(event.pointerId);
          if (pointers.current.size === 0) setGrabbing(false);
        }}
        onClick={event => {
          if (!moved.current && event.target === event.currentTarget) close(true);
        }}
      >
        <div
          ref={fitFrame}
          className="image-viewer-fit"
          style={{ '--ratio': ratio } as React.CSSProperties}
        >
          <img
            ref={image}
            data-cursor={grabbing ? 'grabbing' : 'grab'}
            crossOrigin="anonymous"
            src={src}
            alt={alt}
            draggable={false}
            className={smooth ? 'smooth' : undefined}
            style={{ width: `${view.scale * 100}%`, left: view.x, top: view.y }}
          />
        </div>
      </div>
      <button type="button" className="image-viewer-close" aria-label="Close image" onClick={() => close(true)}>
        <X />
      </button>
      <div className="image-viewer-controls" role="group" aria-label="Image zoom">
        <button type="button" aria-label="Zoom in" data-tooltip="Zoom in (+)" disabled={view.scale >= MAX_SCALE} onClick={() => adjust(STEP)}>
          <Plus />
        </button>
        <button type="button" aria-label="Zoom out" data-tooltip="Zoom out (-)" disabled={view.scale <= MIN_SCALE} onClick={() => adjust(1 / STEP)}>
          <Minus />
        </button>
        <button type="button" aria-label="Fit to screen" data-tooltip="Fit to screen (0)" onClick={() => adjust(1)}>
          <Maximize2 size={20} />
        </button>
      </div>
    </dialog>
  );
}

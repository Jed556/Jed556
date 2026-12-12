import { useLayoutEffect, useRef, useState } from 'react';
import { Maximize2, Minus, Plus, X } from 'lucide-react';
import './ImageViewer.css';

interface ImageViewerProps {
  origin: HTMLImageElement;
  src: string;
  alt: string;
  onClose: () => void;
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

export function ImageViewer({ origin, src, alt, onClose }: ImageViewerProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(false);
  const [view, setView] = useState(FIT);
  const [smooth, setSmooth] = useState(false);
  const ratio = origin.naturalWidth / origin.naturalHeight;

  // Keep the point under the wheel or pinch midpoint stationary as the scale changes.
  function zoom(factor: number, anchorX = 0, anchorY = 0, dx = 0, dy = 0) {
    const { clientWidth: width, clientHeight: height } = image.current!;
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
    const viewer = dialog.current!;
    const photo = image.current!;
    viewer.showModal();
    let opening: Animation | undefined;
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
      opening = photo.animate(frames, { duration: 460, easing: 'cubic-bezier(.32, 0, .16, 1)' });
    }

    function wheel(event: WheelEvent) {
      event.preventDefault();
      event.stopPropagation();
      setSmooth(false);
      const delta = event.deltaY * (event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16 : 1);
      zoom(Math.exp(-delta * 0.002), event.clientX - viewer.clientWidth / 2, event.clientY - viewer.clientHeight / 2);
    }

    // A native fling can consume the next tap on a zoom control after a fast pan.
    const preventFling = (event: TouchEvent) => {
      if (event.cancelable) event.preventDefault();
    };
    const reset = () => setView(FIT);
    viewer.addEventListener('touchmove', preventFling, { passive: false });
    viewer.addEventListener('wheel', wheel, { passive: false });
    window.addEventListener('resize', reset);
    return () => {
      opening?.cancel();
      viewer.removeEventListener('touchmove', preventFling);
      viewer.removeEventListener('wheel', wheel);
      window.removeEventListener('resize', reset);
      viewer.close();
    };
  }, [origin]);

  function move(event: React.PointerEvent) {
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
      zoom(1, 0, 0, dx, dy);
      return;
    }
    const before = Math.hypot(start.x - other.x, start.y - other.y);
    const after = Math.hypot(end.x - other.x, end.y - other.y);
    const x = (start.x + other.x - dialog.current!.clientWidth) / 2;
    const y = (start.y + other.y - dialog.current!.clientHeight) / 2;
    if (before > 0) zoom(after / before, x, y, dx / 2, dy / 2);
  }

  function adjust(factor: number) {
    setSmooth(true);
    if (factor === 1) setView(FIT);
    else zoom(factor);
  }

  return (
    <dialog
      ref={dialog}
      className="image-viewer"
      aria-label={`Enlarged ${alt} image`}
      onCancel={onClose}
      onKeyDown={event => {
        // Let the native dialog handle Escape before the project underneath.
        event.stopPropagation();
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key === '+' || event.key === '=') adjust(STEP);
        if (event.key === '-') adjust(1 / STEP);
        if (event.key === '0') adjust(1);
      }}
    >
      <div
        className="image-viewer-stage"
        onPointerDown={event => {
          if (event.button !== 0 || pointers.current.size >= 2) return;
          (event.target as Element).setPointerCapture(event.pointerId);
          moved.current = pointers.current.size > 0;
          pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          setSmooth(false);
        }}
        onPointerMove={move}
        onLostPointerCapture={event => pointers.current.delete(event.pointerId)}
        onClick={event => {
          if (!moved.current && event.target === event.currentTarget) onClose();
        }}
      >
        <img
          ref={image}
          crossOrigin="anonymous"
          src={src}
          alt={alt}
          draggable={false}
          className={smooth ? 'smooth' : undefined}
          style={{
            '--ratio': ratio,
            transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
          } as React.CSSProperties}
        />
      </div>
      <button type="button" className="image-viewer-close" aria-label="Close image" onClick={onClose}>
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

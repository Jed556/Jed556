import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './TooltipHost.css';

// React port of AutoMidiPlayer's shared TooltipHost and anchored text tooltips.
const selector = '[data-tooltip], :is(button, a, [role="button"], input[type="range"])[aria-label]';
const timing = { duration: 200, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' };

function trigger(node: EventTarget | null) {
  return node instanceof Element ? node.closest<HTMLElement>(selector) : null;
}

function labelFor(target: HTMLElement) {
  if (!target.isConnected || target.closest('[inert], :disabled')) return '';
  return (target.dataset.tooltip ?? target.getAttribute('aria-label'))?.trim() ?? '';
}

function nearby(a: HTMLElement, b: HTMLElement) {
  const first = a.getBoundingClientRect();
  const next = b.getBoundingClientRect();
  return Math.hypot(
    Math.max(0, first.left - next.right, next.left - first.right),
    Math.max(0, first.top - next.bottom, next.top - first.bottom),
  ) <= 120;
}

// Move and resize the surface independently to keep the text at its natural size.
function morph(box: HTMLElement, label: HTMLElement, before: DOMRect, previous: string) {
  const surface = box.firstElementChild!;
  const after = box.getBoundingClientRect();
  box.animate([
    { translate: `${before.left - after.left}px ${before.top - after.top}px` },
    { translate: '0px 0px' },
  ], timing);
  surface.animate([
    { transform: `scale(${before.width / after.width}, ${before.height / after.height})` },
    { transform: 'scale(1)' },
  ], timing);
  if (previous === label.textContent) return;

  const old = label.cloneNode() as HTMLElement;
  old.textContent = previous;
  old.setAttribute('aria-hidden', 'true');
  old.style.position = 'absolute';
  old.style.inset = '0 auto auto 0';
  box.append(old);
  const start = -Math.max(before.height, after.height);
  const end = Math.max(before.width, after.width);
  const edge = (x: number) => `${x - start}px 0%, ${x}px 100%`;
  const sweep = [start, end];
  const exit = old.animate(sweep.map(x => ({ clipPath: `polygon(${edge(x)}, 100% 100%, 100% 0%)` })), timing);
  exit.onfinish = exit.oncancel = () => old.remove();
  label.animate(sweep.map(x => ({ clipPath: `polygon(0 0, ${edge(x)}, 0 100%)` })), timing);

  // Fade the text at the moving edge while the background changes width.
  if (before.width !== after.width) {
    const mask = [0, 0.18, 0.82, 1].map(offset => {
      const width = before.width + (after.width - before.width) * offset;
      const color = offset === 0 || offset === 1 ? 'black' : 'transparent';
      return {
        offset,
        maskImage: `linear-gradient(to right, black ${Math.max(0, width - 20)}px, ${color} ${width}px)`,
      };
    });
    label.animate(mask, timing);
    old.animate(mask, timing);
  }
}

export default function TooltipHost() {
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const currentTarget = useEffectEvent(() => target);
  const boxRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    let pending: HTMLElement | null = null;
    let timer: number;
    const dismiss = () => {
      clearTimeout(timer);
      pending = null;
      setTarget(null);
    };
    const show = (node: HTMLElement) => {
      const active = currentTarget();
      if (node === pending) return;
      clearTimeout(timer);
      pending = null;
      if (node === active) return;
      if (active && nearby(active, node)) {
        setTarget(node);
        return;
      }
      dismiss();
      pending = node;
      timer = window.setTimeout(() => {
        pending = null;
        if (labelFor(node)) setTarget(node);
      }, 80);
    };
    const enter = (event: PointerEvent | FocusEvent) => {
      if ('pointerType' in event && event.pointerType === 'touch') return;
      const node = trigger(event.target);
      if (!node || !labelFor(node)) return;
      if (event.type === 'focusin' && !node.matches(':focus-visible')) return;
      show(node);
    };
    const leave = (event: PointerEvent | FocusEvent) => {
      const node = trigger(event.target);
      if (!node || node === trigger(event.relatedTarget)) return;
      if (node !== (pending ?? currentTarget())) return;
      if (event.type === 'focusout' && node.matches(':hover')) return;
      clearTimeout(timer);
      pending = null;
      if (currentTarget()) timer = window.setTimeout(dismiss, 120);
    };
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') dismiss();
    };
    const controller = new AbortController();
    const options = { capture: true, signal: controller.signal };
    document.addEventListener('pointerover', enter, options);
    document.addEventListener('pointerout', leave, options);
    document.addEventListener('focusin', enter, options);
    document.addEventListener('focusout', leave, options);
    document.addEventListener('keydown', keydown, options);
    window.addEventListener('blur', dismiss, options);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, []);

  useLayoutEffect(() => {
    const box = boxRef.current!;
    if (!target) {
      box.classList.remove('visible');
      return;
    }
    const label = labelRef.current!;
    let frame: number;
    let first = true;

    // Gallery slides and section dots move via transforms without resize events.
    const update = () => {
      const text = labelFor(target);
      const rect = target.getBoundingClientRect();
      if (!text || !rect.width || !rect.height || rect.bottom < 0 || rect.right < 0 ||
          rect.top > innerHeight || rect.left > innerWidth) {
        setTarget(null);
        return;
      }
      const previous = label.textContent ?? '';
      const animate = (first || previous !== text) && previous && box.matches('.visible')
        && !matchMedia('(prefers-reduced-motion: reduce)').matches;
      const before = animate ? box.getBoundingClientRect() : null;
      if (first || previous !== text) {
        // Interrupt a previous sweep if the pointer crosses several controls quickly.
        for (const animation of box.getAnimations({ subtree: true })) {
          if (!(animation instanceof CSSTransition)) animation.cancel();
        }
      }
      if (previous !== text) label.textContent = text;
      const width = box.offsetWidth;
      const height = box.offsetHeight;
      const above = rect.top - 6 - height;
      const below = rect.bottom + 6;
      const flip = above < 8 && below + height <= innerHeight - 8;
      const x = Math.max(8, Math.min(rect.left + (rect.width - width) / 2, innerWidth - width - 8));
      const y = Math.max(8, Math.min(flip ? below : above, innerHeight - height - 8));
      box.style.left = `${Math.round(x)}px`;
      box.style.top = `${Math.round(y)}px`;
      box.classList.toggle('below', flip);
      if (first) box.classList.add('visible');
      if (before) morph(box, label, before, previous);
      first = false;
      frame = requestAnimationFrame(update);
    };
    update();
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return createPortal(
    <div ref={boxRef} className="amp-tooltip" role="tooltip" aria-hidden={!target}>
      <div className="amp-tooltip-surface" />
      <span ref={labelRef} className="amp-tooltip-label" />
    </div>,
    target?.closest('dialog') ?? document.body,
  );
}

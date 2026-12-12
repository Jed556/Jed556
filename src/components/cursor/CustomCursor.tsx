import { useEffect, useState, useRef, useCallback, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion, useMotionValue, useSpring, useAnimationFrame, useTransform } from 'framer-motion';
import { useCursor } from '../../context/CursorContext';
import type { CursorVariant } from '../../context/CursorContext';
import { useMousePosition } from '../../hooks/useMousePosition';
import { updateTailPath } from './cursorTail';
import './CustomCursor.css';

// Keep the original 144 Hz sensitivity at any refresh rate.
const REFERENCE_HZ = 144;

// Exact 8-segment cubic bezier paths for seamless mathematical morphing:
// All paths share the identical command structure (M ... C ... C ... C ... C ... C ... C ... C ... C ... Z)
const CIRCLE_PATH =
  'M 24 0 C 30.37 0, 36.47 2.53, 40.97 7.03 C 45.47 11.53, 48 17.63, 48 24 C 48 30.37, 45.47 36.47, 40.97 40.97 C 36.47 45.47, 30.37 48, 24 48 C 17.63 48, 11.53 45.47, 7.03 40.97 C 2.53 36.47, 0 30.37, 0 24 C 0 17.63, 2.53 11.53, 7.03 7.03 C 11.53 2.53, 17.63 0, 24 0 Z';

const STAR_REST_PATH =
  'M 24 8 C 28 8, 27.83 14.63, 30.6 17.4 C 33.37 20.17, 40 20, 40 24 C 40 28, 33.37 27.83, 30.6 30.6 C 27.83 33.37, 28 40, 24 40 C 20 40, 20.17 33.37, 17.4 30.6 C 14.63 27.83, 8 28, 8 24 C 8 20, 14.63 20.17, 17.4 17.4 C 20.17 14.63, 20 8, 24 8 Z';

const STAR_STRETCH_PATH =
  'M 24 4.5 C 27.6 4.5, 27.25 16.05, 29.6 18.4 C 31.95 20.75, 43.5 20.4, 43.5 24 C 43.5 27.6, 31.95 27.25, 29.6 29.6 C 27.25 31.95, 27.6 43.5, 24 43.5 C 20.4 43.5, 20.75 31.95, 18.4 29.6 C 16.05 27.25, 4.5 27.6, 4.5 24 C 4.5 20.4, 16.05 20.75, 18.4 18.4 C 20.75 16.05, 20.4 4.5, 24 4.5 Z';

const HAND_SPRING = { type: 'spring' as const, stiffness: 520, damping: 28, mass: 0.5 };

interface TargetInfo {
  isInteractive: boolean;
  variant: CursorVariant;
  element: HTMLElement | null;
}

function getInteractiveTarget(target: HTMLElement | null): TargetInfo {
  if (!target || target === document.body || target === document.documentElement) {
    return { isInteractive: false, variant: 'default', element: null };
  }

  // 1. Check explicit data-cursor on target or ancestor
  const explicit = target.closest('[data-cursor]') as HTMLElement | null;
  if (explicit) {
    const attr = explicit.getAttribute('data-cursor') as CursorVariant;
    if (attr === 'grabbing') {
      return { isInteractive: false, variant: 'grabbing', element: explicit };
    }
    if (attr === 'expand' || attr === 'pointer') {
      return { isInteractive: true, variant: 'pointer', element: explicit };
    }
  }

  // 2. Check standard interactive elements and attributes
  const clickable = target.closest(
    'button:not(:disabled), a[href], input[type="button"], input[type="submit"], input[type="reset"], [role="button"], [role="link"], [data-clickable="true"], .clickable'
  ) as HTMLElement | null;

  if (clickable) {
    if (clickable.getAttribute('data-cursor') === 'default') {
      return { isInteractive: false, variant: 'default', element: clickable };
    }
    return { isInteractive: true, variant: 'pointer', element: clickable };
  }

  // 3. Check computed style for cursor: pointer
  try {
    let curr: HTMLElement | null = target;
    let depth = 0;
    while (curr && depth < 4 && curr !== document.body) {
      const style = window.getComputedStyle(curr);
      if (style.cursor === 'pointer') {
        return { isInteractive: true, variant: 'pointer', element: curr };
      }
      curr = curr.parentElement;
      depth++;
    }
  } catch {
    // Ignore cross-origin / iframe errors
  }

  // 4. Non-interactive explicit containers (like scroll-y, scroll-x, default)
  if (explicit) {
    const attr = explicit.getAttribute('data-cursor') as CursorVariant;
    if (attr) {
      return { isInteractive: false, variant: attr, element: explicit };
    }
  }

  return { isInteractive: false, variant: 'default', element: null };
}

function isPointClickable(clientX: number, clientY: number) {
  const target = document.elementFromPoint(clientX, clientY) as HTMLElement | null;
  return getInteractiveTarget(target).isInteractive;
}

interface ExtraTouchTarget {
  x: number;
  y: number;
  clickable: boolean;
}

interface ExtraTouchCursorProps {
  id: number;
  initialX: number;
  initialY: number;
  initialClickable: boolean;
  radius: number;
  targetsRef: RefObject<Map<number, ExtraTouchTarget>>;
}

function ExtraTouchCursor({
  id,
  initialX,
  initialY,
  initialClickable,
  radius,
  targetsRef,
}: ExtraTouchCursorProps) {
  const rawX = useMotionValue(initialX);
  const rawY = useMotionValue(initialY);
  const x = useSpring(rawX, { damping: 25, stiffness: 400, mass: 0.5 });
  const y = useSpring(rawY, { damping: 25, stiffness: 400, mass: 0.5 });
  const wrapperAngle = useMotionValue(0);
  const tailPath = useMotionValue('');
  const scaleY = useMotionValue(1);
  const lastPos = useRef({ x: initialX, y: initialY });
  const tail = useRef({ angle: 0, middle: 0, end: 0, length: 0 });
  const [clickable, setClickable] = useState(initialClickable);
  const clickableRef = useRef(initialClickable);
  const hasInteractedRef = useRef(initialClickable);
  if (clickable) {
    hasInteractedRef.current = true;
  }

  useAnimationFrame((_, delta) => {
    const target = targetsRef.current.get(id);
    if (target) {
      rawX.set(target.x);
      rawY.set(target.y);
      if (target.clickable !== clickableRef.current) {
        clickableRef.current = target.clickable;
        setClickable(target.clickable);
      }
    }
    const curX = x.get();
    const curY = y.get();
    const dx = curX - lastPos.current.x;
    const dy = curY - lastPos.current.y;
    lastPos.current.x = curX;
    lastPos.current.y = curY;

    const dist = Math.hypot(dx, dy);
    const vel = delta > 0 ? (dist * 1000) / delta : 0;
    const speed = vel / REFERENCE_HZ;
    if (clickableRef.current) {
      const tilt = x.getVelocity() * 0.012;
      wrapperAngle.set(Math.max(-12, Math.min(12, tilt)));
      scaleY.set(1);
      if (tail.current.length) {
        tail.current.length = 0;
        tailPath.set('');
      }
    } else {
      if (dist > 0.1) {
        wrapperAngle.set(Math.atan2(dy, dx) * (180 / Math.PI));
      }
      scaleY.set(1 - Math.min(speed * 0.02, 0.3));
      if (vel || tail.current.length) {
        tailPath.set(updateTailPath(tail.current, wrapperAngle.get(), speed, radius, delta));
      }
    }
  });

  return (
    <motion.div
      className="cursor-wrapper"
      style={{ x, y, rotate: wrapperAngle, transformOrigin: '0 0' }}
    >
      <motion.div
        className="cursor-scale-container"
        initial={{ scale: 0, opacity: 0 }}
        animate={{
          scale: [0, 1.25, 1],
          opacity: [0, 1, 1],
          transition: {
            duration: 0.22,
            times: [0, 0.6, 1],
            ease: [0.16, 1, 0.3, 1],
          },
        }}
        exit={{
          scale: [1, 1.25, 0],
          opacity: [1, 0.9, 0],
          transition: {
            duration: 0.28,
            times: [0, 0.3, 1],
            ease: 'easeOut',
          },
        }}
      >
        <motion.div
          className="custom-cursor"
          animate={{
            width: clickable ? 42 : radius * 2,
            height: clickable ? 42 : radius * 2,
          }}
          transition={{
            type: 'spring',
            stiffness: clickable ? 350 : 500,
            damping: clickable ? 22 : 14,
            mass: 0.5,
          }}
          style={{
            x: '-50%',
            y: '-50%',
            scaleY,
          }}
        >
          {!clickable && (
            <svg className="cursor-tail" aria-hidden="true" width="1" height="1">
              <motion.path d={tailPath} fill="#fff" />
            </svg>
          )}
          <svg viewBox="0 0 48 48" className="cursor-morph-svg">
            <motion.path
              key={clickable ? 'star-state' : 'circle-state'}
              inherit={false}
              fill="#ffffff"
              initial={{
                d: clickable
                  ? CIRCLE_PATH
                  : (hasInteractedRef.current ? STAR_REST_PATH : CIRCLE_PATH),
              }}
              animate={
                clickable
                  ? {
                      d: [STAR_REST_PATH, STAR_STRETCH_PATH, STAR_REST_PATH],
                    }
                  : {
                      d: CIRCLE_PATH,
                    }
              }
              transition={
                clickable
                  ? {
                      d: {
                        duration: 1.2,
                        repeat: Infinity,
                        repeatType: 'loop',
                        ease: 'easeInOut',
                      },
                    }
                  : {
                      d: {
                        duration: 0.22,
                        ease: [0.16, 1, 0.3, 1],
                      },
                    }
              }
            />
          </svg>
        </motion.div>
      </motion.div>
    </motion.div>
  );
}

export default function CustomCursor() {
  const { variant, setVariant, portalContainer } = useCursor();
  const { x, y, rawX, rawY, velocity, angle } = useMousePosition();
  
  const [isOffscreen, setIsOffscreen] = useState(false);
  const [isMouseDown, setIsMouseDown] = useState(false);

  // Detect mobile / touch environment
  const [isMobile, setIsMobile] = useState(() => {
    if (typeof window === 'undefined') return false;
    const hasTouch = 'ontouchstart' in window || navigator.maxTouchPoints > 0;
    const isCoarse = window.matchMedia('(pointer: coarse)').matches;
    const isSmallScreen = window.innerWidth <= 768;
    return (isCoarse && hasTouch) || (isSmallScreen && hasTouch) || isCoarse;
  });

  // Mobile tap animation state: 'hidden' -> 'in' -> 'out' -> 'hidden'
  const [mobileTapState, setMobileTapState] = useState<'hidden' | 'in' | 'out'>('hidden');
  const [tapKey, setTapKey] = useState(0);
  const [isTouchDragging, setIsTouchDragging] = useState(false);
  const [extraTouches, setExtraTouches] = useState<Array<{ id: number } & ExtraTouchTarget>>([]);

  const outTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hiddenTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const touchDragIdleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const multiTouchResumeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const multiTouchCooldownUntilRef = useRef(0);
  const primaryTouchIdRef = useRef<number | null>(null);
  const extraTouchTargetsRef = useRef(new Map<number, ExtraTouchTarget>());
  const activeTouchCountRef = useRef(0);
  const touchStartPos = useRef<{ x: number; y: number; time: number }>({ x: 0, y: 0, time: 0 });

  // Whether the cursor is currently representing a clickable interactive element
  const isClickable = variant === 'pointer' || variant === 'expand';
  const isGrab = variant === 'grab' || variant === 'grabbing';
  const isGrabbing = isMobile
    ? (isGrab && isTouchDragging)
    : (variant === 'grabbing' || (variant === 'grab' && isMouseDown));

  // Track if cursor has entered clickable state at least once to avoid initial load intro morph
  const hasInteractedRef = useRef(false);
  if (isClickable) {
    hasInteractedRef.current = true;
  }

  const variantRef = useRef(variant);
  variantRef.current = variant;

  // Keep mobile detection updated on resize or device change
  useEffect(() => {
    const handleResizeOrChange = () => {
      const hasTouch = 'ontouchstart' in window || navigator.maxTouchPoints > 0;
      const isCoarse = window.matchMedia('(pointer: coarse)').matches;
      const isSmallScreen = window.innerWidth <= 768;
      setIsMobile((isCoarse && hasTouch) || (isSmallScreen && hasTouch) || isCoarse);
    };

    window.addEventListener('resize', handleResizeOrChange);
    const mql = window.matchMedia('(pointer: coarse)');
    mql.addEventListener?.('change', handleResizeOrChange);

    return () => {
      window.removeEventListener('resize', handleResizeOrChange);
      mql.removeEventListener?.('change', handleResizeOrChange);
    };
  }, []);

  // Track mousedown / mouseup for tactile press response
  useEffect(() => {
    const handleMouseDown = () => setIsMouseDown(true);
    const handleMouseUp = () => setIsMouseDown(false);

    window.addEventListener('mousedown', handleMouseDown);
    window.addEventListener('mouseup', handleMouseUp);

    return () => {
      window.removeEventListener('mousedown', handleMouseDown);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, []);

  // Derived motion values for the wrapper to bypass React renders
  const wrapperX = useMotionValue(-100);
  const wrapperY = useMotionValue(-100);
  const wrapperAngle = useMotionValue(0);
  const tailPath = useMotionValue('');
  const tail = useRef({ angle: 0, middle: 0, end: 0, length: 0 });
  const radius = isMobile ? 9 : 6;

  const isSwipingRef = useRef(false);

  useAnimationFrame((_, delta) => {
    wrapperX.set(x.get());
    wrapperY.set(y.get());

    if ((isClickable || isGrab) && (!isMobile || isSwipingRef.current)) {
      // Use the spring's horizontal speed so the star or hand eases upright as it stops.
      const factor = isGrab ? 0.028 : 0.012;
      const maxTilt = isGrab ? 26 : 12;
      const tilt = x.getVelocity() * factor;
      wrapperAngle.set(Math.max(-maxTilt, Math.min(maxTilt, tilt)));
    } else {
      wrapperAngle.set(variant === 'default' ? angle.get() : 0);
    }

    if (variant !== 'default' || isOffscreen) {
      if (tail.current.length) {
        tail.current.length = 0;
        tailPath.set('');
      }
    } else if (velocity.get() || tail.current.length) {
      const speed = velocity.get() / REFERENCE_HZ;
      tailPath.set(updateTailPath(tail.current, angle.get(), speed, radius, delta));
    }
  });

  // Touch handlers for mobile: show on tap with in/out animation, follow finger with desktop physics during swipe
  useEffect(() => {
    const findTouch = (touches: TouchList, id: number): Touch | null => {
      for (let i = 0; i < touches.length; i++) {
        const touch = touches[i];
        if ((touch.identifier ?? i) === id) return touch;
      }
      return null;
    };

    const syncExtraTouches = (touches: TouchList) => {
      const next: Array<{ id: number } & ExtraTouchTarget> = [];
      extraTouchTargetsRef.current.clear();
      for (let i = 0; i < touches.length; i++) {
        const t = touches[i];
        const id = t.identifier ?? i;
        if (id === primaryTouchIdRef.current) continue;
        const entry = {
          x: t.clientX,
          y: t.clientY,
          clickable: isPointClickable(t.clientX, t.clientY),
        };
        extraTouchTargetsRef.current.set(id, entry);
        next.push({ id, ...entry });
      }
      setExtraTouches(next);
    };

    const snapPrimary = (clientX: number, clientY: number) => {
      wrapperX.set(clientX);
      wrapperY.set(clientY);
      wrapperAngle.set(0);
      tail.current.length = 0;
      tailPath.set('');
      rawX.set(clientX);
      rawY.set(clientY);
      if (typeof (x as any).jump === 'function') {
        (x as any).jump(clientX);
        (y as any).jump(clientY);
      } else {
        x.set(clientX);
        y.set(clientY);
      }
      velocity.set(0);
    };

    const handleTouchStart = (e: TouchEvent) => {
      // Card activation changes the variant while the tap's exit timer is pending.
      // Read the latest value without reinstalling listeners and cancelling that timer.
      if (variantRef.current === 'loading') return;
      if (e.touches.length === 0) return;

      activeTouchCountRef.current = e.touches.length;
      setIsMobile(true);
      if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);

      // Multi-finger gesture (e.g. pinch-to-zoom setup): show circle or star per finger, suppress grab hand.
      if (e.touches.length >= 2) {
        if (outTimerRef.current) clearTimeout(outTimerRef.current);
        if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);
        if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
        setIsTouchDragging(false);
        const primaryTouch = primaryTouchIdRef.current !== null
          ? findTouch(e.touches, primaryTouchIdRef.current)
          : null;
        setVariant(primaryTouch && isPointClickable(primaryTouch.clientX, primaryTouch.clientY) ? 'pointer' : 'default');
        if (primaryTouchIdRef.current !== null) {
          setMobileTapState('in');
        }
        syncExtraTouches(e.touches);
        return;
      }

      multiTouchCooldownUntilRef.current = 0;
      extraTouchTargetsRef.current.clear();
      setExtraTouches([]);
      if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
      setIsTouchDragging(false);

      const touch = e.touches[0];
      const tapX = touch.clientX;
      const tapY = touch.clientY;
      primaryTouchIdRef.current = touch.identifier ?? 0;

      touchStartPos.current = { x: tapX, y: tapY, time: Date.now() };
      isSwipingRef.current = false;

      // Snap cursor coordinates immediately to tap position
      snapPrimary(tapX, tapY);

      // Check element under tap for cursor variant (e.g. pointer for buttons/cards)
      const target = document.elementFromPoint(tapX, tapY) as HTMLElement | null;
      const info = getInteractiveTarget(target);
      if (info.isInteractive) {
        setVariant(info.variant);
      } else if (info.variant !== 'default') {
        setVariant(info.variant);
      } else {
        setVariant('default');
      }

      // Reset any active timers from previous tap
      if (outTimerRef.current) clearTimeout(outTimerRef.current);
      if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);

      // Trigger "in" animation
      setTapKey((k) => k + 1);
      setMobileTapState('in');

      // Keep the open hand visible while a finger holds on a grabbable image.
      if (info.variant !== 'grab' && info.variant !== 'grabbing') {
        outTimerRef.current = setTimeout(() => {
          if (!isSwipingRef.current) {
            setMobileTapState('out');
            hiddenTimerRef.current = setTimeout(() => {
              setMobileTapState('hidden');
              setVariant('default');
            }, 350);
          }
        }, 550);
      }
    };

    const handleTouchMove = (e: TouchEvent) => {
      if (e.touches.length === 0) return;

      for (let i = 0; i < e.touches.length; i++) {
        const t = e.touches[i];
        const id = t.identifier ?? i;
        if (id !== primaryTouchIdRef.current) {
          extraTouchTargetsRef.current.set(id, {
            x: t.clientX,
            y: t.clientY,
            clickable: isPointClickable(t.clientX, t.clientY),
          });
        }
      }

      const touch = primaryTouchIdRef.current !== null
        ? findTouch(e.touches, primaryTouchIdRef.current)
        : null;
      if (touch) {
        rawX.set(touch.clientX);
        rawY.set(touch.clientY);
      }

      if (e.touches.length >= 2 || !touch) {
        if (e.touches.length >= 2 && multiTouchResumeTimerRef.current) {
          clearTimeout(multiTouchResumeTimerRef.current);
        }
        setIsTouchDragging(false);
        if (e.touches.length >= 2) {
          setVariant(touch && isPointClickable(touch.clientX, touch.clientY) ? 'pointer' : 'default');
        }
        return;
      }

      const dx = touch.clientX - touchStartPos.current.x;
      const dy = touch.clientY - touchStartPos.current.y;
      const dist = Math.hypot(dx, dy);

      // Finger movement indicates swiping/dragging (just like desktop mouse movement)
      if (dist > 6) {
        isSwipingRef.current = true;
        // Cancel stationary tap out-timer
        if (outTimerRef.current) clearTimeout(outTimerRef.current);
        if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);

        // If previously hidden or animating out, trigger in-animation
        setMobileTapState((prev) => {
          if (prev !== 'in') {
            setTapKey((k) => k + 1);
            return 'in';
          }
          return prev;
        });

        // Keep normal circle cursor during brief post-pinch cooldown so lifting the final finger never flashes the hand.
        if (Date.now() < multiTouchCooldownUntilRef.current) {
          if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
          setIsTouchDragging(false);
          setVariant('default');
          return;
        }

        // Check if swiping over interactive elements
        const target = document.elementFromPoint(touch.clientX, touch.clientY) as HTMLElement | null;
        const info = getInteractiveTarget(target);
        if (info.variant === 'grab' || info.variant === 'grabbing') {
          setVariant('grab');
          setIsTouchDragging(true);
          if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
          touchDragIdleTimerRef.current = setTimeout(() => {
            setIsTouchDragging(false);
          }, 160);
        } else {
          if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
          setIsTouchDragging(false);
          if (info.isInteractive) {
            setVariant(info.variant);
          } else if (info.variant !== 'default') {
            setVariant(info.variant);
          } else {
            setVariant('default');
          }

          // If user pauses their finger mid-swipe for 600ms, gently animate out
          outTimerRef.current = setTimeout(() => {
            setMobileTapState('out');
            hiddenTimerRef.current = setTimeout(() => {
              setMobileTapState('hidden');
            }, 350);
          }, 600);
        }
      }
    };

    const handleTouchEnd = (e: TouchEvent) => {
      const prevTouchCount = activeTouchCountRef.current;
      activeTouchCountRef.current = e.touches.length;
      const primaryStillDown = primaryTouchIdRef.current !== null && findTouch(e.touches, primaryTouchIdRef.current) !== null;
      const primaryJustLifted = primaryTouchIdRef.current !== null && !primaryStillDown;

      if (primaryJustLifted) {
        primaryTouchIdRef.current = null;
        if (outTimerRef.current) clearTimeout(outTimerRef.current);
        if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);
        if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
        if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);
        setIsTouchDragging(false);

        if (isSwipingRef.current) {
          outTimerRef.current = setTimeout(() => {
            setMobileTapState('out');
            hiddenTimerRef.current = setTimeout(() => {
              setMobileTapState('hidden');
              setVariant('default');
              isSwipingRef.current = false;
            }, 350);
          }, 50);
        } else {
          const holdDuration = Date.now() - touchStartPos.current.time;
          const remainingTapTime = Math.max(0, 550 - holdDuration);
          outTimerRef.current = setTimeout(() => {
            setMobileTapState('out');
            hiddenTimerRef.current = setTimeout(() => {
              setMobileTapState('hidden');
              setVariant('default');
            }, 350);
          }, remainingTapTime);
        }
      }

      if (e.touches.length > 0) {
        syncExtraTouches(e.touches);
        if (e.touches.length === 1 && primaryStillDown) {
          const first = e.touches[0];
          if (outTimerRef.current) clearTimeout(outTimerRef.current);
          if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);
          if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
          touchStartPos.current = { x: first.clientX, y: first.clientY, time: Date.now() };
          isSwipingRef.current = false;
          setIsTouchDragging(false);
          if (prevTouchCount >= 2) {
            setVariant('default');
            multiTouchCooldownUntilRef.current = Date.now() + 260;
            if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);
            multiTouchResumeTimerRef.current = setTimeout(() => {
              if (activeTouchCountRef.current !== 1 || primaryTouchIdRef.current === null) return;
              const cx = rawX.get();
              const cy = rawY.get();
              const target = document.elementFromPoint(cx, cy) as HTMLElement | null;
              const info = getInteractiveTarget(target);
              if (info.isInteractive) {
                setVariant(info.variant);
              } else if (info.variant !== 'default') {
                setVariant(info.variant);
              } else {
                setVariant('default');
              }
            }, 260);
          } else {
            const target = document.elementFromPoint(first.clientX, first.clientY) as HTMLElement | null;
            const info = getInteractiveTarget(target);
            if (info.isInteractive) {
              setVariant(info.variant);
            } else if (info.variant !== 'default') {
              setVariant(info.variant);
            } else {
              setVariant('default');
            }
          }
        }
        return;
      }

      if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);
      multiTouchCooldownUntilRef.current = 0;
      extraTouchTargetsRef.current.clear();
      setExtraTouches([]);
      if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
      setIsTouchDragging(false);
    };

    const handleTouchCancel = () => {
      activeTouchCountRef.current = 0;
      primaryTouchIdRef.current = null;
      multiTouchCooldownUntilRef.current = 0;
      extraTouchTargetsRef.current.clear();
      setExtraTouches([]);
      if (outTimerRef.current) clearTimeout(outTimerRef.current);
      if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);
      if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
      if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);
      setIsTouchDragging(false);
      setMobileTapState('out');
      hiddenTimerRef.current = setTimeout(() => {
        setMobileTapState('hidden');
        setVariant('default');
        isSwipingRef.current = false;
      }, 350);
    };

    window.addEventListener('touchstart', handleTouchStart, { passive: true });
    window.addEventListener('touchmove', handleTouchMove, { passive: true });
    window.addEventListener('touchend', handleTouchEnd, { passive: true });
    window.addEventListener('touchcancel', handleTouchCancel, { passive: true });

    return () => {
      window.removeEventListener('touchstart', handleTouchStart);
      window.removeEventListener('touchmove', handleTouchMove);
      window.removeEventListener('touchend', handleTouchEnd);
      window.removeEventListener('touchcancel', handleTouchCancel);
      if (outTimerRef.current) clearTimeout(outTimerRef.current);
      if (hiddenTimerRef.current) clearTimeout(hiddenTimerRef.current);
      if (touchDragIdleTimerRef.current) clearTimeout(touchDragIdleTimerRef.current);
      if (multiTouchResumeTimerRef.current) clearTimeout(multiTouchResumeTimerRef.current);
    };
  }, [setVariant, x, y, rawX, rawY, velocity, wrapperX, wrapperY, wrapperAngle, tailPath]);

  // Desktop mouse offscreen handling
  useEffect(() => {
    if (isMobile) return;

    const handleMouseLeave = () => setIsOffscreen(true);
    const handleMouseEnter = () => setIsOffscreen(false);

    document.addEventListener('mouseleave', handleMouseLeave);
    document.addEventListener('mouseenter', handleMouseEnter);

    return () => {
      document.removeEventListener('mouseleave', handleMouseLeave);
      document.removeEventListener('mouseenter', handleMouseEnter);
    };
  }, [isMobile]);

  // Desktop mouse movement and approaching/hover detection
  const checkElementUnderCursor = useCallback((clientX: number, clientY: number) => {
    if (variantRef.current === 'loading') return;

    const centerEl = document.elementFromPoint(clientX, clientY) as HTMLElement | null;
    let info = getInteractiveTarget(centerEl);

    // Proximity sensing: if center is not yet interactive, check a 16px radius around the cursor.
    // This allows the cursor to begin morphing into the star as it approaches a clickable area.
    if (!info.isInteractive && info.variant !== 'grabbing') {
      const prox = 16;
      const testPoints: [number, number][] = [
        [clientX + prox, clientY],
        [clientX - prox, clientY],
        [clientX, clientY + prox],
        [clientX, clientY - prox],
      ];

      for (const [px, py] of testPoints) {
        const nearEl = document.elementFromPoint(px, py) as HTMLElement | null;
        const nearInfo = getInteractiveTarget(nearEl);
        if (nearInfo.isInteractive) {
          info = nearInfo;
          break;
        }
      }
    }

    if (info.isInteractive) {
      setVariant(info.variant);
    } else if (info.variant !== 'default') {
      setVariant(info.variant);
    } else {
      setVariant('default');
    }
  }, [setVariant]);

  useEffect(() => {
    if (isMobile) return;

    const handleMouseMove = (e: MouseEvent) => {
      checkElementUnderCursor(e.clientX, e.clientY);
    };

    const handleScrollOrWheel = () => {
      const curX = rawX.get();
      const curY = rawY.get();
      if (curX >= 0 && curY >= 0) {
        checkElementUnderCursor(curX, curY);
      }
    };

    window.addEventListener('mousemove', handleMouseMove, { passive: true });
    window.addEventListener('wheel', handleScrollOrWheel, { passive: true });
    window.addEventListener('scroll', handleScrollOrWheel, { passive: true });
    
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('wheel', handleScrollOrWheel);
      window.removeEventListener('scroll', handleScrollOrWheel);
    };
  }, [isMobile, checkElementUnderCursor, rawX, rawY]);

  // Re-evaluate hover target when the cursor portal moves (e.g. dialog opens/closes).
  useEffect(() => {
    if (isMobile) return;
    const frame = requestAnimationFrame(() => {
      const curX = rawX.get();
      const curY = rawY.get();
      if (curX >= 0 && curY >= 0) {
        checkElementUnderCursor(curX, curY);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [portalContainer, isMobile, checkElementUnderCursor, rawX, rawY]);

  // Re-evaluate target on mouse release so grabbing reverts cleanly without mouse movement.
  useEffect(() => {
    if (isMobile || isMouseDown) return;
    const frame = requestAnimationFrame(() => {
      const curX = rawX.get();
      const curY = rawY.get();
      if (curX >= 0 && curY >= 0) {
        checkElementUnderCursor(curX, curY);
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [isMouseDown, isMobile, checkElementUnderCursor, rawX, rawY]);

  // Allow 3D canvas objects or custom interactions to notify the cursor
  useEffect(() => {
    const handleTargetChange = (e: Event) => {
      const customEvent = e as CustomEvent<CursorVariant>;
      if (customEvent.detail) {
        setVariant(customEvent.detail);
      }
    };

    window.addEventListener('cursor-target-change', handleTargetChange);
    return () => {
      window.removeEventListener('cursor-target-change', handleTargetChange);
    };
  }, [setVariant]);

  const variants = {
    default: {
      width: radius * 2,
      height: radius * 2,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 1,
    },
    pointer: {
      width: isMobile ? 42 : 36,
      height: isMobile ? 42 : 36,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 1,
    },
    expand: {
      width: isMobile ? 42 : 36,
      height: isMobile ? 42 : 36,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 1,
    },
    grab: {
      width: isMobile ? 34 : 28,
      height: isMobile ? 34 : 28,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 1,
    },
    grabbing: {
      width: isMobile ? 34 : 28,
      height: isMobile ? 34 : 28,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 1,
    },
    'scroll-y': {
      width: 32,
      height: 32,
      backgroundColor: 'transparent',
      border: '1.5px solid #ffffff',
      opacity: 1,
    },
    'scroll-x': {
      width: 32,
      height: 32,
      backgroundColor: 'transparent',
      border: '1.5px solid #ffffff',
      opacity: 1,
    },
    hidden: {
      width: 12,
      height: 12,
      backgroundColor: 'transparent',
      opacity: 0,
    },
    loading: {
      width: 0,
      height: 0,
      backgroundColor: 'transparent',
      border: '0px solid transparent',
      opacity: 0,
    },
    offscreen: {
      width: 0,
      height: 0,
      opacity: 0,
    }
  };

  const scaleY = useTransform(velocity, (v) => (isClickable || isGrab) ? 1 : 1 - Math.min((v / REFERENCE_HZ) * 0.02, 0.3));

  return createPortal(
    <>
      <motion.div
        className="cursor-wrapper"
        style={{
          x: wrapperX,
          y: wrapperY,
          rotate: wrapperAngle,
          transformOrigin: '0 0',
        }}
      >
      <motion.div
        key={isMobile ? `mobile-cursor-${tapKey}` : 'desktop-cursor'}
        className="cursor-scale-container"
        animate={isMobile ? mobileTapState : 'desktop'}
        variants={{
          desktop: { scale: 1, opacity: 1 },
          hidden: { scale: 0, opacity: 0, transition: { duration: 0.15 } },
          in: {
            scale: [0, 1.25, 1],
            opacity: [0, 1, 1],
            transition: {
              duration: 0.22,
              times: [0, 0.6, 1],
              ease: [0.16, 1, 0.3, 1],
            },
          },
          out: {
            scale: [1, 1.25, 0],
            opacity: [1, 0.9, 0],
            transition: {
              duration: 0.32,
              times: [0, 0.3, 1],
              ease: 'easeOut',
            },
          },
        }}
      >
        <motion.div
          className="custom-cursor"
          initial={variant}
          animate={isOffscreen ? 'offscreen' : variant}
          variants={variants}
          style={{
            x: '-50%',
            y: '-50%',
            scaleY: scaleY,
            scale: isClickable && isMouseDown ? 0.82 : isGrabbing ? 0.9 : 1,
          }}
          transition={{ 
            type: 'spring', 
            stiffness: isClickable ? 350 : 500, 
            damping: isClickable ? 22 : 14, 
            mass: 0.5 
          }}
        >
          {variant === 'default' && !isOffscreen && (
            <svg className="cursor-tail" aria-hidden="true" width="1" height="1">
              <motion.path d={tailPath} fill="#fff" />
            </svg>
          )}

          {/* Morphing Shape: Circle in default mode -> Cute 4-point star in clickable mode with stretching animation */}
          {(variant === 'default' || isClickable) && (
            <svg
              viewBox="0 0 48 48"
              className="cursor-morph-svg"
            >
              <motion.path
                key={isClickable ? 'star-state' : 'circle-state'}
                inherit={false}
                fill="#ffffff"
                initial={{
                  d: isClickable
                    ? CIRCLE_PATH
                    : (hasInteractedRef.current ? STAR_REST_PATH : CIRCLE_PATH),
                }}
                animate={
                  isClickable
                    ? {
                        d: [STAR_REST_PATH, STAR_STRETCH_PATH, STAR_REST_PATH],
                      }
                    : {
                        d: CIRCLE_PATH,
                      }
                }
                transition={
                  isClickable
                    ? {
                        d: {
                          duration: 1.2,
                          repeat: Infinity,
                          repeatType: 'loop',
                          ease: 'easeInOut',
                        },
                      }
                    : {
                        d: {
                          duration: 0.22,
                          ease: [0.16, 1, 0.3, 1],
                        },
                      }
                }
              />
            </svg>
          )}

          {isGrab && (
            <motion.svg
              viewBox="0 0 32 32"
              className="cursor-morph-svg"
              initial={{ scale: 0.55, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ type: 'spring', stiffness: 480, damping: 26 }}
            >
              <motion.path
                d="M 9.2 14.5 L 24.0 14.5 L 24.0 19.8 C 24.0 24.4, 20.9 27.4, 16.4 27.4 C 12.2 27.4, 9.2 24.6, 8.8 20.5 Z"
                fill="#ffffff"
                style={{ transformOrigin: '16.6px 26px' }}
                animate={{ y: isGrabbing ? 0.5 : 0, scaleY: isGrabbing ? 0.92 : 1 }}
                transition={HAND_SPRING}
              />
              <motion.rect
                x="9.2"
                width="3.05"
                rx="1.525"
                fill="#ffffff"
                animate={{ y: isGrabbing ? 11.6 : 7.0, height: isGrabbing ? 5.0 : 9.5 }}
                transition={HAND_SPRING}
              />
              <motion.rect
                x="13.15"
                width="3.05"
                rx="1.525"
                fill="#ffffff"
                animate={{ y: isGrabbing ? 11.0 : 5.0, height: isGrabbing ? 5.6 : 11.5 }}
                transition={HAND_SPRING}
              />
              <motion.rect
                x="17.05"
                width="3.05"
                rx="1.525"
                fill="#ffffff"
                animate={{ y: isGrabbing ? 11.3 : 5.8, height: isGrabbing ? 5.3 : 10.7 }}
                transition={HAND_SPRING}
              />
              <motion.rect
                x="20.95"
                width="3.05"
                rx="1.525"
                fill="#ffffff"
                animate={{ y: isGrabbing ? 12.2 : 8.5, height: isGrabbing ? 4.4 : 8.0 }}
                transition={HAND_SPRING}
              />
              <motion.path
                d="M 10.6 24.2 C 8.4 23.6, 6.4 21.4, 4.9 18.6 C 4.2 17.3, 4.7 15.8, 5.9 15.3 C 7.1 14.8, 8.4 15.4, 9.0 16.6 L 10.8 19.8 Z"
                fill="#ffffff"
                style={{ transformOrigin: '10.5px 22px' }}
                animate={{
                  rotate: isGrabbing ? 24 : 0,
                  x: isGrabbing ? 1.4 : 0,
                  y: isGrabbing ? -1.8 : 0,
                }}
                transition={HAND_SPRING}
              />
            </motion.svg>
          )}

          {variant === 'scroll-y' && (
            <svg viewBox="0 0 24 24" fill="none" className="cursor-icon">
              <path d="M12 4v16m0-16l-4 4m4-4l4 4m-4 12l-4-4m4 4l4-4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          )}
          {variant === 'scroll-x' && (
            <svg viewBox="0 0 24 24" fill="none" className="cursor-icon">
              <path d="M4 12h16M4 12l4-4m-4 4l4 4m12-4l-4-4m4 4l-4 4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          )}
        </motion.div>
      </motion.div>
    </motion.div>
    <AnimatePresence>
      {extraTouches.map(touch => (
        <ExtraTouchCursor
          key={touch.id}
          id={touch.id}
          initialX={touch.x}
          initialY={touch.y}
          initialClickable={touch.clickable}
          radius={radius}
          targetsRef={extraTouchTargetsRef}
        />
      ))}
    </AnimatePresence>
    </>,
    portalContainer ?? document.body
  );
}

import { useEffect, useRef } from 'react';
import { useMotionValue, useSpring, MotionValue } from 'framer-motion';

export interface MouseMotionValues {
  x: MotionValue<number>;
  y: MotionValue<number>;
  rawX: MotionValue<number>;
  rawY: MotionValue<number>;
  velocity: MotionValue<number>; // CSS pixels per second
  angle: MotionValue<number>;
}

export function useMousePosition(springConfig = { damping: 25, stiffness: 400, mass: 0.5 }): MouseMotionValues {
  const rawX = useMotionValue(-100);
  const rawY = useMotionValue(-100);
  
  const x = useSpring(rawX, springConfig);
  const y = useSpring(rawY, springConfig);
  
  const velocity = useMotionValue(0);
  const angle = useMotionValue(0);
  
  const lastX = useRef(-100);
  const lastY = useRef(-100);
  const activeTouchId = useRef<number | null>(null);
  const requestRef = useRef<number>(0);

  useEffect(() => {
    let lastTouchTime = 0;

    const findTouch = (touches: TouchList, id: number): Touch | null => {
      for (let i = 0; i < touches.length; i++) {
        const touch = touches[i];
        if ((touch.identifier ?? i) === id) return touch;
      }
      return null;
    };

    const handleTouchStart = (e: TouchEvent) => {
      lastTouchTime = Date.now();
      if (activeTouchId.current === null && e.touches.length === 1) {
        const touch = e.touches[0];
        activeTouchId.current = touch.identifier ?? 0;
        // Snap springs immediately on new touch down so there's no cross-screen fling
        if (typeof (x as any).jump === 'function') {
          (x as any).jump(touch.clientX);
          (y as any).jump(touch.clientY);
        } else {
          x.set(touch.clientX);
          y.set(touch.clientY);
        }
        rawX.set(touch.clientX);
        rawY.set(touch.clientY);
        lastX.current = touch.clientX;
        lastY.current = touch.clientY;
        velocity.set(0);
      }
    };

    const handleTouchMove = (e: TouchEvent) => {
      lastTouchTime = Date.now();
      if (activeTouchId.current === null) return;
      const touch = findTouch(e.touches, activeTouchId.current);
      if (touch) {
        rawX.set(touch.clientX);
        rawY.set(touch.clientY);
      }
    };

    const handleTouchEnd = (e: TouchEvent) => {
      if (activeTouchId.current !== null && !findTouch(e.touches, activeTouchId.current)) {
        activeTouchId.current = null;
      }
    };

    const handleTouchCancel = () => {
      activeTouchId.current = null;
    };

    const handleMouseMove = (e: MouseEvent) => {
      // Ignore synthesized mousemove events triggered by touch taps
      if (Date.now() - lastTouchTime < 1000) return;
      rawX.set(e.clientX);
      rawY.set(e.clientY);
    };

    const handleMouseEnter = (e: MouseEvent) => {
      if (Date.now() - lastTouchTime < 1000) return;
      rawX.set(e.clientX);
      rawY.set(e.clientY);
      
      // Snap springs immediately without animation
      if (typeof (x as any).jump === 'function') {
        (x as any).jump(e.clientX);
        (y as any).jump(e.clientY);
      } else {
        x.set(e.clientX);
        y.set(e.clientY);
      }
      
      // Reset velocity trackers so it doesn't leave a trail
      lastX.current = e.clientX;
      lastY.current = e.clientY;
      velocity.set(0);
    };

    window.addEventListener('touchstart', handleTouchStart, { passive: true });
    window.addEventListener('touchmove', handleTouchMove, { passive: true });
    window.addEventListener('touchend', handleTouchEnd, { passive: true });
    window.addEventListener('touchcancel', handleTouchCancel, { passive: true });
    window.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseenter', handleMouseEnter);

    let lastTime: number | undefined;
    const updateVelocity = (time: number) => {
      const currentX = x.get();
      const currentY = y.get();
      
      const dx = currentX - lastX.current;
      const dy = currentY - lastY.current;
      
      const elapsed = lastTime === undefined ? 0 : time - lastTime;
      lastTime = time;
      const distance = Math.sqrt(dx * dx + dy * dy);
      velocity.set(elapsed > 0 ? distance * 1000 / elapsed : 0);
      
      if (distance > 0.1) {
        angle.set(Math.atan2(dy, dx) * (180 / Math.PI));
      }
      
      lastX.current = currentX;
      lastY.current = currentY;
      
      requestRef.current = requestAnimationFrame(updateVelocity);
    };

    requestRef.current = requestAnimationFrame(updateVelocity);

    return () => {
      window.removeEventListener('touchstart', handleTouchStart);
      window.removeEventListener('touchmove', handleTouchMove);
      window.removeEventListener('touchend', handleTouchEnd);
      window.removeEventListener('touchcancel', handleTouchCancel);
      window.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseenter', handleMouseEnter);
      if (requestRef.current) cancelAnimationFrame(requestRef.current);
    };
  }, [rawX, rawY, x, y, velocity, angle]);

  return { x, y, rawX, rawY, velocity, angle };
}

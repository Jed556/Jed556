import { useSyncExternalStore } from 'react';
import { scrollManager } from './ScrollManager';

function subscribe(notify: () => void) {
  scrollManager.addEventListener('scrollUpdate', notify);
  return () => scrollManager.removeEventListener('scrollUpdate', notify);
}

export function useScrollState<T extends number | boolean>(select: (state: typeof scrollManager) => T) {
  return useSyncExternalStore(subscribe, () => select(scrollManager));
}

import React, { createContext, useContext, useState } from 'react';
import type { ReactNode } from 'react';

export type CursorVariant = 'default' | 'scroll-y' | 'scroll-x' | 'expand' | 'pointer' | 'grab' | 'grabbing' | 'hidden' | 'loading';

interface CursorContextValue {
  variant: CursorVariant;
  setVariant: (v: CursorVariant) => void;
  portalContainer: HTMLElement | null;
  setPortalContainer: (container: HTMLElement | null) => void;
}

const CursorContext = createContext<CursorContextValue | undefined>(undefined);

interface CursorProviderProps {
  children: ReactNode;
}

export const CursorProvider: React.FC<CursorProviderProps> = ({ children }) => {
  const [variant, setVariant] = useState<CursorVariant>('loading');
  const [portalContainer, setPortalContainer] = useState<HTMLElement | null>(null);

  return (
    <CursorContext.Provider value={{ variant, setVariant, portalContainer, setPortalContainer }}>
      {children}
    </CursorContext.Provider>
  );
};

export const useCursor = (): CursorContextValue => {
  const context = useContext(CursorContext);
  if (!context) {
    throw new Error('useCursor must be used within a CursorProvider');
  }
  return context;
};

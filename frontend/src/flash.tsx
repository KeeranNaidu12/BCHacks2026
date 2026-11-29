import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

export type Flash = { text: string; kind: "info" | "error" };

type FlashState = {
  flash: Flash | null;
  /** Show a message on the next page, e.g. "You have logged out." before navigating home. */
  flashNext: (flash: Flash) => void;
};

const FlashContext = createContext<FlashState | null>(null);

export function FlashProvider({ children }: { children: ReactNode }) {
  const location = useLocation();
  const pending = useRef<Flash | null>(null);
  const [flash, setFlash] = useState<Flash | null>(null);

  useEffect(() => {
    setFlash(pending.current);
    pending.current = null;
  }, [location.key]);

  const flashNext = useCallback((next: Flash) => {
    pending.current = next;
  }, []);

  return <FlashContext.Provider value={{ flash, flashNext }}>{children}</FlashContext.Provider>;
}

export function useFlash(): FlashState {
  const state = useContext(FlashContext);
  if (!state) throw new Error("useFlash must be used inside <FlashProvider>");
  return state;
}

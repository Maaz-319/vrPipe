"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

type ShellState = {
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
};

const ShellContext = createContext<ShellState | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const value = useMemo(() => ({ settingsOpen, setSettingsOpen }), [settingsOpen]);
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

export function useShell(): ShellState {
  const shell = useContext(ShellContext);
  if (!shell) throw new Error("useShell must be used inside ShellProvider");
  return shell;
}

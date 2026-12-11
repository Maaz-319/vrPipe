"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

type ShellState = {
  paletteOpen: boolean;
  setPaletteOpen: (open: boolean) => void;
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
};

const ShellContext = createContext<ShellState | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const value = useMemo(
    () => ({ paletteOpen, setPaletteOpen, settingsOpen, setSettingsOpen }),
    [paletteOpen, settingsOpen],
  );
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

/** Opens the command palette and the settings drawer from anywhere in the app. */
export function useShell(): ShellState {
  const shell = useContext(ShellContext);
  if (!shell) throw new Error("useShell must be used inside ShellProvider");
  return shell;
}

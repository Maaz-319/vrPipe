"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { useState, type ReactNode } from "react";

import { CommandPalette } from "@/components/command-palette";
import { SettingsDrawer } from "@/components/settings/settings-drawer";
import { ShellProvider } from "@/components/shell/shell-context";
import { Toaster } from "@/components/ui/sonner";
import { UploadProvider } from "@/components/upload/upload-provider";
import { TooltipProvider } from "@/components/ui/tooltip";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => new QueryClient());
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <ShellProvider>
            <UploadProvider>
              {children}
              <SettingsDrawer />
              <CommandPalette />
            </UploadProvider>
          </ShellProvider>
        </TooltipProvider>
        <Toaster theme="dark" />
      </QueryClientProvider>
    </MotionConfig>
  );
}

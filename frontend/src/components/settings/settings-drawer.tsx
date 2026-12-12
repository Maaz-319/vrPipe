"use client";

import { ReviewAllSwitch } from "@/components/settings/review-all-switch";
import { useShell } from "@/components/shell/shell-context";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

export function SettingsDrawer() {
  const { settingsOpen, setSettingsOpen } = useShell();
  return (
    <Sheet open={settingsOpen} onOpenChange={setSettingsOpen}>
      <SheetContent side="right" className="w-full border-border bg-chassis sm:max-w-md">
        <SheetHeader>
          <SheetTitle className="text-xl">Settings</SheetTitle>
          <SheetDescription>Decide which reports wait for a person.</SheetDescription>
        </SheetHeader>
        <div className="px-4">
          <ReviewAllSwitch />
        </div>
      </SheetContent>
    </Sheet>
  );
}

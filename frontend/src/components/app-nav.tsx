"use client";

import { useQuery } from "@tanstack/react-query";
import { MenuIcon, SearchIcon, SettingsIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { fetchSettings, fetchStats, SETTINGS_KEY, STATS_KEY } from "@/components/shell/queries";
import { useShell } from "@/components/shell/shell-context";
import { SystemLight } from "@/components/shell/system-light";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

const STATS_POLL_MS = 30_000;

function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" || pathname.startsWith("/reports") : pathname.startsWith(href);
}

function NavLinks({ vertical = false }: { vertical?: boolean }) {
  const pathname = usePathname();
  const stats = useQuery({ queryKey: STATS_KEY, queryFn: fetchStats, refetchInterval: STATS_POLL_MS });
  const waiting = stats.data?.awaiting_review ?? 0;
  const links = [
    { href: "/", label: "Dashboard", count: waiting },
    { href: "/eval", label: "Eval", count: 0 },
  ];
  return (
    <ul className={cn("flex gap-1", vertical ? "flex-col" : "items-center")}>
      {links.map(({ href, label, count }) => (
        <li key={href}>
          <Link
            href={href}
            aria-current={isActive(pathname, href) ? "page" : undefined}
            className={cn(
              "inline-flex h-8 items-center gap-2 rounded-md px-3 text-sm text-muted-foreground transition-colors duration-100 hover:bg-accent hover:text-foreground",
              isActive(pathname, href) && "bg-accent text-foreground",
            )}
          >
            {label}
            {count > 0 && (
              <span
                className="tabular rounded-full bg-caution px-1.5 text-xs leading-5 font-semibold text-bench"
                aria-label={`${count} awaiting review`}
              >
                {count}
              </span>
            )}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function ReviewAllBadge() {
  const { setSettingsOpen } = useShell();
  const settings = useQuery({ queryKey: SETTINGS_KEY, queryFn: fetchSettings });
  if (!settings.data?.review_all) return null;
  return (
    <button
      type="button"
      onClick={() => setSettingsOpen(true)}
      className="hidden h-7 items-center gap-1.5 rounded-full border border-caution/50 px-2.5 text-xs text-caution transition-colors duration-100 hover:bg-caution/10 sm:inline-flex"
    >
      Review all: on
    </button>
  );
}

function useSettingsParam(open: (open: boolean) => void) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const requested = params.get("settings") === "1";
  useEffect(() => {
    if (!requested) return;
    open(true);
    const next = new URLSearchParams(params);
    next.delete("settings");
    const search = next.toString();
    router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false });
  }, [requested, open, params, pathname, router]);
}

function SearchButton() {
  const { setPaletteOpen } = useShell();
  const [mac, setMac] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setMac(/Mac|iPhone|iPad/.test(navigator.platform)), 0);
    return () => clearTimeout(timer);
  }, []);
  return (
    <button
      type="button"
      onClick={() => setPaletteOpen(true)}
      aria-label="Search and actions"
      className="inline-flex h-8 items-center gap-2 rounded-md border border-border px-2 text-sm text-muted-foreground transition-colors duration-100 hover:bg-accent hover:text-foreground sm:px-2.5"
    >
      <SearchIcon className="size-4" />
      <span className="hidden sm:inline">Search</span>
      <kbd className="hidden rounded border border-border px-1.5 font-sans text-[0.6875rem] sm:inline">
        {mac ? "⌘K" : "Ctrl K"}
      </kbd>
    </button>
  );
}

export function AppHeader() {
  const { setSettingsOpen } = useShell();
  useSettingsParam(setSettingsOpen);
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/85 backdrop-blur-md">
      <nav
        aria-label="Main"
        className="mx-auto flex h-14 w-full max-w-[1200px] items-center gap-2 px-4 sm:gap-4 sm:px-6"
      >
        <Popover>
          <PopoverTrigger
            className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-accent sm:hidden"
            aria-label="Open menu"
          >
            <MenuIcon className="size-4" />
          </PopoverTrigger>
          <PopoverContent align="start" className="w-48 border border-border ring-0">
            <NavLinks vertical />
          </PopoverContent>
        </Popover>
        <Link href="/" className="mr-2 text-lg font-semibold tracking-tight">
          vrPipe
        </Link>
        <div className="hidden sm:block">
          <NavLinks />
        </div>
        <div className="ml-auto flex items-center gap-1 sm:gap-2">
          <ReviewAllBadge />
          <SystemLight />
          <SearchButton />
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            aria-label="Open settings"
            className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors duration-100 hover:bg-accent hover:text-foreground"
          >
            <SettingsIcon className="size-4" />
          </button>
        </div>
      </nav>
    </header>
  );
}

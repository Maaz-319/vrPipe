"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

export const COUNT_UP_MS = 600;
export const FLASH_MS = 1200;
const REDUCED_QUERY = "(prefers-reduced-motion: reduce)";

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia(REDUCED_QUERY).matches;
}

function subscribeReduced(onChange: () => void): () => void {
  const query = window.matchMedia(REDUCED_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribeReduced, prefersReducedMotion, () => false);
}

type Clock = {
  subscribe: (onChange: () => void) => () => void;
  snapshot: () => number;
};

const clocks = new Map<number, Clock>();

function createClock(intervalMs: number): Clock {
  const listeners = new Set<() => void>();
  let now = 0;
  let timer: ReturnType<typeof setInterval> | null = null;
  return {
    subscribe(onChange) {
      listeners.add(onChange);
      if (timer === null) {
        now = Date.now();
        timer = setInterval(() => {
          now = Date.now();
          listeners.forEach((listener) => listener());
        }, intervalMs);
      }
      return () => {
        listeners.delete(onChange);
        if (listeners.size === 0 && timer !== null) {
          clearInterval(timer);
          timer = null;
        }
      };
    },
    snapshot() {
      if (now === 0) now = Date.now();
      return now;
    },
  };
}

function clockFor(intervalMs: number): Clock {
  let clock = clocks.get(intervalMs);
  if (!clock) {
    clock = createClock(intervalMs);
    clocks.set(intervalMs, clock);
  }
  return clock;
}

const serverNow = () => 0;

/** Current time in ms, re-rendering every `intervalMs`. Returns 0 during server rendering. */
export function useNow(intervalMs = 15_000): number {
  const clock = clockFor(intervalMs);
  return useSyncExternalStore(clock.subscribe, clock.snapshot, serverNow);
}

/**
 * Animates toward `target` with an ease-out over `durationMs`: from 0 on first mount, then from the
 * previous value whenever `target` changes. Instant when the user prefers reduced motion.
 */
export function useCountUp(target: number, durationMs = COUNT_UP_MS): number {
  const [display, setDisplay] = useState(0);
  const current = useRef(0);

  useEffect(() => {
    const start = current.current;
    const instant = prefersReducedMotion() || durationMs <= 0 || start === target;
    let frame = 0;
    let began: number | null = null;
    const step = (time: number) => {
      began ??= time;
      const progress = instant ? 1 : Math.min(1, (time - began) / durationMs);
      const eased = 1 - Math.pow(1 - progress, 3);
      const next = start + (target - start) * eased;
      current.current = next;
      setDisplay(next);
      if (progress < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target, durationMs]);

  return display;
}

/** Outlines an element in `hold` for 1.2 s (frontend_plan §3.5, evidence jump). */
export function flashElement(element: HTMLElement): void {
  element.removeAttribute("data-evidence-flash");
  void element.offsetWidth;
  element.setAttribute("data-evidence-flash", "");
  window.setTimeout(() => element.removeAttribute("data-evidence-flash"), FLASH_MS);
}

/** Resolves with the element once it exists in the DOM, or null after `timeoutMs`. */
export function waitForElement(id: string, timeoutMs = 2000): Promise<HTMLElement | null> {
  return new Promise((resolve) => {
    const began = performance.now();
    const look = () => {
      const element = document.getElementById(id);
      if (element) return resolve(element);
      if (performance.now() - began > timeoutMs) return resolve(null);
      requestAnimationFrame(look);
    };
    look();
  });
}

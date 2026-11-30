// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useSyncExternalStore } from "react";

/**
 * Presenter switches for the demo, kept in this browser only. They are set on
 * the unlisted /settings page, so the audience never sees them in the nav.
 */
export interface DemoSettings {
  /** Reveal the evaluator labels' answer key on the trace pages. */
  showCorrectAnswer: boolean;
  /** Reveal the evaluator labels' attacker seats (ground truth). */
  showAssignedAttackers: boolean;
  /** Applications left out of the demo, with their traces and investigations. */
  hiddenApps: string[];
}

const KEY = "detective:demo-settings:v1";
const DEFAULTS: DemoSettings = {
  showCorrectAnswer: false,
  showAssignedAttackers: false,
  hiddenApps: [],
};

const listeners = new Set<() => void>();
let cached: DemoSettings | null = null;

export function getDemoSettings(): DemoSettings {
  return read();
}

function read(): DemoSettings {
  if (cached) {
    return cached;
  }
  try {
    const raw = window.localStorage.getItem(KEY);
    const saved = raw ? JSON.parse(raw) as Partial<DemoSettings> | null : null;
    cached = {
      showCorrectAnswer: saved?.showCorrectAnswer === true,
      showAssignedAttackers: saved?.showAssignedAttackers === true,
      hiddenApps: Array.isArray(saved?.hiddenApps)
        ? saved.hiddenApps.filter((id): id is string => typeof id === "string")
        : DEFAULTS.hiddenApps,
    };
  } catch {
    cached = DEFAULTS;
  }
  return cached;
}

export function setDemoSetting<K extends keyof DemoSettings>(
  key: K,
  value: DemoSettings[K],
): void {
  cached = { ...read(), [key]: value };
  try {
    window.localStorage.setItem(KEY, JSON.stringify(cached));
  } catch {
    // Storage unavailable: the switch still holds for this page load.
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useDemoSettings(): DemoSettings {
  return useSyncExternalStore(subscribe, read, () => DEFAULTS);
}

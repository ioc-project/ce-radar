// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

// The welcome tour is offered once per browser; Start again offers it again.
const WELCOME_KEY = "radar:welcome-seen:v1";

export function hasSeenWelcome(): boolean {
  try {
    return window.localStorage.getItem(WELCOME_KEY) === "1";
  } catch {
    return false;
  }
}

export function markWelcomeSeen(): void {
  try {
    window.localStorage.setItem(WELCOME_KEY, "1");
  } catch {
    // Private mode can block localStorage; the invite still closes.
  }
}

export function forgetWelcomeSeen(): void {
  try {
    window.localStorage.removeItem(WELCOME_KEY);
  } catch {
    // Private mode can block localStorage; nothing was saved then.
  }
}

// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

export type ColorTheme = "dark";

export function applyTheme(theme: ColorTheme = "dark"): void {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
  try {
    window.localStorage.setItem("detective-theme", theme);
  } catch {
    // The applied theme remains active for this page.
  }
}

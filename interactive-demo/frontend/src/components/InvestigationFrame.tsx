// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useRef, type ReactNode } from "react";

function wheelDeltaY(event: WheelEvent): number {
  if (event.deltaMode === 1) return event.deltaY * 16;
  if (event.deltaMode === 2) return event.deltaY * window.innerHeight;
  return event.deltaY;
}

function columnPane(from: EventTarget | null, root: HTMLElement): HTMLElement | null {
  if (!(from instanceof Element)) return null;
  let node: HTMLElement | null =
    from instanceof HTMLElement ? from : from.parentElement;
  while (node && node !== root) {
    const overflowY = getComputedStyle(node).overflowY;
    if (overflowY === "auto" || overflowY === "scroll") return node;
    node = node.parentElement;
  }
  return null;
}

export function InvestigationFrame({
  heading,
  tabs,
  children,
}: {
  heading?: ReactNode;
  tabs?: ReactNode;
  children: ReactNode;
}) {
  const workspaceRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const workspace = workspaceRef.current;
    if (!workspace) return;
    const root = workspace;
    const mq = window.matchMedia("(min-width: 1100px)");

    function onWheel(event: WheelEvent) {
      if (!mq.matches || event.ctrlKey) return;
      const pane = columnPane(event.target, root);
      if (!pane) return;
      const shell = root.closest(".ioc-shell");
      if (!(shell instanceof HTMLElement)) return;
      const dy = wheelDeltaY(event);
      if (dy === 0) return;
      const stickTop = Number.parseFloat(getComputedStyle(root).top) || 48;
      const untilStuck = root.getBoundingClientRect().top - stickTop;

      if (dy > 0) {
        if (untilStuck > 0.5) {
          shell.scrollTop += Math.min(untilStuck, dy);
        }
        return;
      }

      if (pane.scrollTop > 0.5 || shell.scrollTop <= 0.5) return;
      shell.scrollTop = Math.max(0, shell.scrollTop + dy);
      event.preventDefault();
    }

    workspace.addEventListener("wheel", onWheel, { passive: false });
    return () => workspace.removeEventListener("wheel", onWheel);
  }, []);

  return (
    <div className="ioc-investigation-frame">
      {heading ? <div className="ioc-investigation-heading">{heading}</div> : null}
      <div ref={workspaceRef} className="ioc-investigation-workspace">
        {tabs ? <nav className="ioc-investigation-nav">{tabs}</nav> : null}
        <div className="ioc-investigation-content ioc-scroll">{children}</div>
      </div>
      <div className="ioc-investigation-runway" aria-hidden="true" />
    </div>
  );
}

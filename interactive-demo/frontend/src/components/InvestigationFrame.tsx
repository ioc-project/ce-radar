import type { ReactNode } from "react";

export function InvestigationFrame({
  tabs,
  children,
}: {
  tabs: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="ioc-investigation-frame">
      <header className="ioc-investigation-nav">{tabs}</header>
      <div className="ioc-investigation-content ioc-scroll">{children}</div>
    </div>
  );
}

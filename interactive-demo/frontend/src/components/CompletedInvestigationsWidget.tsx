// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import type { Investigation } from "../utils/investigationStore";
import { StatWidget } from "./StatWidget";

export function CompletedInvestigationsWidget({
  completedInvestigations,
  description,
}: {
  completedInvestigations: readonly Investigation[];
  description: string;
}) {
  const benign = completedInvestigations.filter(({ verdict }) => verdict === "benign").length;
  const suspicious = completedInvestigations.filter(({ verdict }) => verdict === "suspicious").length;
  const malicious = completedInvestigations.filter(({ verdict }) => verdict === "malicious").length;
  const errors = completedInvestigations.length - benign - suspicious - malicious;

  return (
    <StatWidget
      label="Investigations"
      value={completedInvestigations.length}
      chart
      description={description}
      segments={[
        { label: "Malicious", value: malicious, tone: "danger" },
        { label: "Suspicious", value: suspicious, tone: "warning" },
        { label: "Benign", value: benign, tone: "success" },
        ...(errors > 0 ? [{ label: "Error", value: errors }] : []),
      ]}
    />
  );
}

// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

export type InvestigationStatus = "idle" | "running";

export interface Application {
  id: string;
  name: string;
  description: string;
  createdAt: number;
  investigationStatus: InvestigationStatus;
  memoryReadinessByTechnique: {
    evoguard: number;
  };
}

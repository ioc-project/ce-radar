// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useInvestigationsQuery } from "../query/hooks/useInvestigationsQuery";

export function useInvestigations(appId?: string) {
  const query = useInvestigationsQuery(appId);
  return {
    investigations: query.data ?? [],
    loading: query.isLoading,
  };
}

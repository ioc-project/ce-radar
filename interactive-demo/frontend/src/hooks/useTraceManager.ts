// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useTraceManagerQuery } from "../query/hooks/useTraceManagerQuery";

export function useTraceManager() {
  const tracesQuery = useTraceManagerQuery();

  return {
    traces: tracesQuery.data ?? [],
    loading: tracesQuery.isLoading,
  };
}

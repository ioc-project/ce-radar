// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useApplicationsQuery } from "../query/hooks/useApplicationsQuery";

export function useApplications() {
  const query = useApplicationsQuery();
  return {
    applications: query.data ?? [],
    loading: query.isLoading,
  };
}

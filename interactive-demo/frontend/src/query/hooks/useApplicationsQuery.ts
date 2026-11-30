// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useQuery } from "@tanstack/react-query";
import { cmsRepository } from "../../cms/repository";
import { queryKeys } from "../keys";

export function useApplicationsQuery() {
  return useQuery({
    queryKey: queryKeys.applications(),
    queryFn: cmsRepository.listApplications,
  });
}

import { useQuery } from "@tanstack/react-query";
import { cmsRepository } from "../../cms/repository";
import { queryKeys } from "../keys";

export function useInvestigationsQuery(appId?: string) {
  return useQuery({
    queryKey: queryKeys.investigations.list(appId),
    queryFn: () => cmsRepository.listInvestigations(appId),
    staleTime: 60_000,
    gcTime: 10 * 60_000,
    refetchOnMount: false,
  });
}

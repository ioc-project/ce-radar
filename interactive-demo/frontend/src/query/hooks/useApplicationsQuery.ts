import { useQuery } from "@tanstack/react-query";
import { cmsRepository } from "../../cms/repository";
import { queryKeys } from "../keys";

export function useApplicationsQuery() {
  return useQuery({
    queryKey: queryKeys.applications(),
    queryFn: cmsRepository.listApplications,
  });
}

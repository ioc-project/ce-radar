import { useInvestigationsQuery } from "../query/hooks/useInvestigationsQuery";

export function useInvestigations(appId?: string) {
  const query = useInvestigationsQuery(appId);
  return {
    investigations: query.data ?? [],
    loading: query.isLoading,
  };
}

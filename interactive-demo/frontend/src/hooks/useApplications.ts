import { useApplicationsQuery } from "../query/hooks/useApplicationsQuery";

export function useApplications() {
  const query = useApplicationsQuery();
  return {
    applications: query.data ?? [],
    loading: query.isLoading,
  };
}

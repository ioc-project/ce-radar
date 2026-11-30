import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
      // Polling goes on while the tab is in the background or the window is covered (the browser
      // reports both as hidden and may slow its timers), and a page shown again is read at once.
      refetchIntervalInBackground: true,
      refetchOnWindowFocus: true,
    },
  },
});

export const queryKeys = {
  application: () => ["application"] as const,
  blockingRules: () => ["blocking-rules"] as const,
  traces: {
    all: () => ["traces"] as const,
    history: (traceId: string) => ["traces", traceId, "history"] as const,
  },
} as const;

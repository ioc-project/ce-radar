export const queryKeys = {
  traces: {
    all: () => ["traces"] as const,
    responses: (traceId: string) => ["traces", traceId, "responses"] as const,
  },
} as const;

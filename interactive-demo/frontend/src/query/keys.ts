export const queryKeys = {
  applications: () => ["applications"] as const,
  investigations: {
    all: () => ["investigations"] as const,
    list: (appId?: string) =>
      ["investigations", appId ?? "global"] as const,
  },
  traces: {
    all: () => ["traces"] as const,
    list: () => ["traces", "list"] as const,
  },
} as const;

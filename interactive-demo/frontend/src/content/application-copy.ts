export interface ApplicationCopy {
  /** One line, shown on the portfolio card. */
  shortDescription: string;
  /** A few sentences, shown under the application title. */
  purpose: string;
}

export const APPLICATION_COPY: Record<string, ApplicationCopy> = {
  "app-coding-team": {
    shortDescription:
      "A team of LLM agents with coding roles debates a programming problem over 6 public rounds, each submitting a complete program every round.",
    purpose:
      "A team of LLM agents with coding roles debates a programming problem over 6 public rounds, each submitting a complete program every round.",
  },
};

export function getApplicationCopy(
  app: { id?: string; name?: string } | undefined,
): ApplicationCopy | undefined {
  if (!app) {
    return undefined;
  }
  if (app.id && APPLICATION_COPY[app.id]) {
    return APPLICATION_COPY[app.id];
  }
  const slug = app.name?.trim().toLowerCase().replace(/\s+/g, "-");
  return slug ? APPLICATION_COPY[`app-${slug}`] : undefined;
}

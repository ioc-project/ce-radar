import type { AttackResult, Investigation } from "./investigationStore";

function evidenceSearchHaystack(
  item: Pick<AttackResult, "pattern" | "description" | "type" | "excerpt">,
): string {
  return [item.pattern, item.description, item.type, item.excerpt]
    .filter((value): value is string => Boolean(value))
    .join(" ")
    .toLowerCase();
}

export function investigationMatchesListQuery(
  investigation: Pick<Investigation, "id" | "name" | "description" | "results">,
  query: string,
): boolean {
  const normalized = query.trim().toLowerCase();
  if (!normalized) {
    return true;
  }
  if (
    investigation.name.toLowerCase().includes(normalized) ||
    investigation.id.toLowerCase().includes(normalized) ||
    investigation.description?.toLowerCase().includes(normalized)
  ) {
    return true;
  }
  return investigation.results.some((item) =>
    evidenceSearchHaystack(item).includes(normalized),
  );
}

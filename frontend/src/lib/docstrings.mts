export interface MissingDocstringLike {
  path: string;
  kind: string;
  name: string;
  line: number;
}

export function filterMissingDocstrings<T extends MissingDocstringLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && entry.kind !== kind) return false;
    if (!needle) return true;
    return [entry.path, entry.name, entry.kind].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

export function formatCoveragePercent(coverage: number): string {
  if (!Number.isFinite(coverage)) return "0.0%";
  const percent = Math.round(coverage * 1000) / 10;
  return `${percent.toFixed(1)}%`;
}

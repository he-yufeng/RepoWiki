export interface MissingAnnotationLike {
  path: string;
  kind: string;
  name: string;
  line: number;
  missing_parameters: string[];
  missing_return: boolean;
}

export function filterMissingAnnotations<T extends MissingAnnotationLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && entry.kind !== kind) return false;
    if (!needle) return true;
    const missing = [...entry.missing_parameters, ...(entry.missing_return ? ["return"] : [])];
    return [entry.path, entry.name, entry.kind, ...missing].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

export function formatCoveragePercent(coverage: number): string {
  if (!Number.isFinite(coverage)) return "0.0%";
  const percent = Math.round(coverage * 1000) / 10;
  return `${percent.toFixed(1)}%`;
}

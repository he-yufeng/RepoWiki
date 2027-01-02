export interface IdentityComparisonFindingLike {
  path: string;
  line: number;
  column: number;
  operator: string;
  kind: string;
}

export function filterIdentityComparisonFindings<T extends IdentityComparisonFindingLike>(
  items: T[],
  query: string,
  operator = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (operator !== "all" && entry.operator !== operator) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.operator, entry.kind].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

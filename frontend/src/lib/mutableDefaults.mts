export interface MutableDefaultFindingLike {
  path: string;
  line: number;
  column: number;
  function: string;
  argument: string;
  kind: string;
}

export function filterMutableDefaultFindings<T extends MutableDefaultFindingLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && entry.kind !== kind) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.function, entry.argument, entry.kind].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

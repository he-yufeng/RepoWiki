export interface UnsafeCallFindingLike {
  path: string;
  line: number;
  column: number;
  kind: string;
  function: string;
}

export function filterUnsafeCallFindings<T extends UnsafeCallFindingLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && entry.kind !== kind) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.kind, entry.function].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

export interface WeakHashFindingLike {
  path: string;
  line: number;
  column: number;
  algorithm: string;
  function: string;
}

export function filterWeakHashFindings<T extends WeakHashFindingLike>(
  items: T[],
  query: string,
  algorithm = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (algorithm !== "all" && entry.algorithm !== algorithm) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.algorithm, entry.function].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

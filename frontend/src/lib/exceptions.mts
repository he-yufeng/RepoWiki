export interface ExceptionFindingLike {
  path: string;
  line: number;
  exception: string | null;
  kinds: string[];
}

export function filterExceptionFindings<T extends ExceptionFindingLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && !entry.kinds.includes(kind)) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.exception ?? "", ...entry.kinds].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

export interface DeadCodeEntryLike {
  path: string;
  name: string;
  kind: string;
  line: number;
  end_line: number;
}

export function filterDeadCode<T extends DeadCodeEntryLike>(entries: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return entries.slice();
  return entries.filter((entry) =>
    [entry.path, entry.name, entry.kind].some((value) => value.toLowerCase().includes(needle)),
  );
}

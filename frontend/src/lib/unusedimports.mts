export interface UnusedImportEntryLike {
  path: string;
  name: string;
  source: string;
  kind: string;
  line: number;
}

export function filterUnusedImports<T extends UnusedImportEntryLike>(entries: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return entries.slice();
  return entries.filter((entry) =>
    [entry.path, entry.name, entry.source, entry.kind].some((value) =>
      value.toLowerCase().includes(needle),
    ),
  );
}

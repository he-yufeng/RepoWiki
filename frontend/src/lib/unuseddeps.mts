export interface UnusedDependencyEntryLike {
  name: string;
  manifest: string;
  group: string;
  requirement: string;
}

export function filterUnusedDeps<T extends UnusedDependencyEntryLike>(entries: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return entries.slice();
  return entries.filter((entry) =>
    [entry.name, entry.manifest, entry.group, entry.requirement].some((value) =>
      value.toLowerCase().includes(needle),
    ),
  );
}

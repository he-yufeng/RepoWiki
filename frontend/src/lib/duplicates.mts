export interface DuplicateOccurrenceLike {
  path: string;
  name: string;
  qualified_name: string;
  signature: string;
}

export interface DuplicateGroupLike {
  fingerprint: string;
  lines: number;
  occurrences: DuplicateOccurrenceLike[];
}

export function filterDuplicateGroups<T extends DuplicateGroupLike>(
  groups: T[],
  query: string,
  minimumLines: number,
): T[] {
  const needle = query.trim().toLowerCase();
  return groups.filter((group) => {
    if (group.lines < minimumLines) return false;
    if (!needle) return true;
    if (group.fingerprint.toLowerCase().includes(needle)) return true;
    return group.occurrences.some((entry) =>
      [entry.path, entry.name, entry.qualified_name, entry.signature].some((value) =>
        value.toLowerCase().includes(needle),
      ),
    );
  });
}

export interface RelativeImportLike {
  path: string;
  line: number;
  module: string;
  target: string;
  reason: string;
}

export function filterRelativeImports<T extends RelativeImportLike>(items: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return items.slice();
  return items.filter((entry) =>
    [entry.path, entry.module, entry.target, entry.reason, String(entry.line)].some((value) =>
      value.toLowerCase().includes(needle),
    ),
  );
}

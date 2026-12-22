export interface ExportViolationLike {
  path: string;
  name: string;
  line: number;
}

export function filterExports<T extends ExportViolationLike>(violations: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return violations.slice();
  return violations.filter((entry) =>
    [entry.path, entry.name].some((value) => value.toLowerCase().includes(needle)),
  );
}

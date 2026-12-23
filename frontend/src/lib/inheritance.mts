export interface InheritanceClassLike {
  path: string;
  name: string;
  qualified_name: string;
  resolved_bases: string[];
  unresolved_bases: string[];
}

export function filterInheritanceClasses<T extends InheritanceClassLike>(items: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return items.slice();
  return items.filter((entry) =>
    [
      entry.path,
      entry.name,
      entry.qualified_name,
      entry.resolved_bases.join(" "),
      entry.unresolved_bases.join(" "),
    ].some((value) => value.toLowerCase().includes(needle)),
  );
}

export function basePath(id: string): string {
  const index = id.lastIndexOf(":");
  return index === -1 ? id : id.slice(0, index);
}

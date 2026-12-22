export function filterDeadModules(candidates: string[], query: string): string[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return candidates.slice();
  return candidates.filter((path) => path.toLowerCase().includes(needle));
}

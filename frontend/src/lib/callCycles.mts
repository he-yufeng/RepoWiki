export interface CallCycleLike {
  functions: string[];
  witness: string[];
}

export function filterCallCycles<T extends CallCycleLike>(cycles: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return cycles.slice();
  return cycles.filter((cycle) =>
    [...cycle.functions, ...cycle.witness].some((node) => node.toLowerCase().includes(needle)),
  );
}

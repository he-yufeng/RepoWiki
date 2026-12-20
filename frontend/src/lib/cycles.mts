export interface ImportCycleLike {
  files: string[];
  witness: string[];
}

export interface CyclesSummary {
  groups: number;
  files: number;
  largest: number;
}

export function filterCycles<T extends ImportCycleLike>(cycles: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return cycles.slice();
  return cycles.filter((entry) =>
    [...entry.files, ...entry.witness].some((path) => path.toLowerCase().includes(needle)),
  );
}

export function cyclesSummary(cycles: ImportCycleLike[]): CyclesSummary {
  return cycles.reduce(
    (summary, entry) => ({
      groups: summary.groups + 1,
      files: summary.files + entry.files.length,
      largest: Math.max(summary.largest, entry.files.length),
    }),
    { groups: 0, files: 0, largest: 0 },
  );
}

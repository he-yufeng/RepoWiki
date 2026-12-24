export interface CouplingModuleLike {
  module: string;
  files: number;
  afferent: number;
  efferent: number;
  instability: number;
  imports: string[];
  imported_by: string[];
}

export function filterCouplingModules<T extends CouplingModuleLike>(
  items: T[],
  query: string,
  minInstability: number,
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (entry.instability < minInstability) return false;
    if (!needle) return true;
    return [entry.module, ...entry.imports, ...entry.imported_by].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

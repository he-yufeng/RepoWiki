export interface ComplexityFunctionLike {
  path: string;
  name: string;
  qualified_name: string;
  signature: string;
  complexity: number;
}

export function filterComplexityFunctions<T extends ComplexityFunctionLike>(
  items: T[],
  query: string,
  minimum: number,
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (entry.complexity < minimum) return false;
    if (!needle) return true;
    return [entry.path, entry.name, entry.qualified_name, entry.signature].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

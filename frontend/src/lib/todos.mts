export interface TodoFindingLike {
  path: string;
  line: number;
  column: number;
  tag: string;
  text: string;
}

export function filterTodoFindings<T extends TodoFindingLike>(
  items: T[],
  query: string,
  tag = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (tag !== "all" && entry.tag !== tag) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.tag, entry.text].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

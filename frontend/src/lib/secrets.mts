export interface SecretFindingLike {
  path: string;
  line: number;
  column: number;
  kind: string;
  identifier: string | null;
}

export function filterSecretFindings<T extends SecretFindingLike>(
  items: T[],
  query: string,
  kind = "all",
): T[] {
  const needle = query.trim().toLowerCase();
  return items.filter((entry) => {
    if (kind !== "all" && entry.kind !== kind) return false;
    if (!needle) return true;
    return [entry.path, String(entry.line), entry.kind, entry.identifier ?? ""].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });
}

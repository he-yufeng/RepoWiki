export interface EnvVarUsageLike {
  path: string;
  line: number;
  language: string;
  source: string;
}

export interface EnvVarEntryLike {
  name: string;
  files: string[];
  usages: EnvVarUsageLike[];
}

export function filterEnvVars<T extends EnvVarEntryLike>(entries: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return entries.slice();
  return entries.filter(
    (entry) =>
      entry.name.toLowerCase().includes(needle) ||
      entry.files.some((file) => file.toLowerCase().includes(needle)) ||
      entry.usages.some(
        (usage) =>
          usage.path.toLowerCase().includes(needle) ||
          usage.language.toLowerCase().includes(needle) ||
          usage.source.toLowerCase().includes(needle),
      ),
  );
}

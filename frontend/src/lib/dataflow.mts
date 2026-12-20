export interface DataflowClassLike {
  class: string;
  producers: string[];
  consumers: string[];
}

export interface DataflowSummary {
  classes: number;
  producers: number;
  consumers: number;
}

export function filterDataflowClasses<T extends DataflowClassLike>(classes: T[], query: string): T[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return classes.slice();
  return classes.filter((entry) =>
    [entry.class, ...entry.producers, ...entry.consumers].some((node) =>
      node.toLowerCase().includes(needle),
    ),
  );
}

export function dataflowSummary(classes: DataflowClassLike[]): DataflowSummary {
  const summary: DataflowSummary = { classes: classes.length, producers: 0, consumers: 0 };
  for (const entry of classes) {
    summary.producers += entry.producers.length;
    summary.consumers += entry.consumers.length;
  }
  return summary;
}

export function nodeFile(node: string): string {
  const cut = node.indexOf(":");
  return cut > 0 ? node.slice(0, cut) : "";
}

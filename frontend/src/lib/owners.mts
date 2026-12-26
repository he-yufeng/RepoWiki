export interface OwnersQuery {
  limit?: number;
  perFile?: number;
  since?: string;
}

export function ownersQuery(options: OwnersQuery): string {
  const params = new URLSearchParams();
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  if (options.perFile !== undefined) params.set("per_file", String(options.perFile));
  if (options.since) params.set("since", options.since);
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function formatShare(share: number): string {
  if (!Number.isFinite(share)) return "0%";
  const percent = Math.round(share * 1000) / 10;
  return `${percent}%`;
}

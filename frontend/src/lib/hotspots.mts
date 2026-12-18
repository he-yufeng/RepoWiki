export interface HotspotQuery {
  limit?: number;
  since?: string;
  githubHistory?: boolean;
}

export function hotspotsQuery(options: HotspotQuery): string {
  const params = new URLSearchParams();
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  if (options.since) params.set("since", options.since);
  if (options.githubHistory) params.set("github_history", "true");
  const query = params.toString();
  return query ? `?${query}` : "";
}

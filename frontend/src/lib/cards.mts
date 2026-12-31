export interface CardsQuery {
  githubHistory?: boolean;
}

export function cardsQuery(options: CardsQuery): string {
  const params = new URLSearchParams();
  if (options.githubHistory) params.set("github_history", "true");
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function callsPath(projectId: string, symbol: string): string {
  return `/project/${encodeURIComponent(projectId)}/calls?symbol=${encodeURIComponent(symbol)}`;
}

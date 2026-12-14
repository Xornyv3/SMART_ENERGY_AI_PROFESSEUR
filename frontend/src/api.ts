export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({detail: 'Réponse du serveur illisible.'}));
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail));
  return body as T;
}
export const errorText = (error: unknown) => error instanceof Error ? error.message : 'Une erreur est survenue.';
export const number = (value: unknown, digits = 2) => typeof value === 'number' && Number.isFinite(value)
  ? new Intl.NumberFormat('fr-FR', {maximumFractionDigits: digits}).format(value) : '—';
// Les dates sans fuseau du CSV gardent leur heure locale d'origine.
export const dateTime = (value: string) => value ? value.replace('T', ' ').slice(0, 16).replace(/^(\d{4})-(\d{2})-(\d{2})/, '$3/$2/$1') : '—';
export function downloadJson(value: unknown, filename: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type: 'application/json'}));
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

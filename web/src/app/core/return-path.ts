/**
 * Page de retour après connexion : un chemin du site uniquement (« / » sinon),
 * comme côté API, pour qu'un lien piégé ne renvoie jamais vers un autre site.
 */
export function safeReturn(value: string | null | undefined): string {
  if (
    !value ||
    value.length > 300 ||
    !value.startsWith('/') ||
    value.startsWith('//') ||
    value.includes('\\') ||
    [...value].some((c) => c.charCodeAt(0) < 32)
  ) {
    return '/';
  }
  return value;
}

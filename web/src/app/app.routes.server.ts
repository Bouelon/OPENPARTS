import { RenderMode, ServerRoute } from '@angular/ssr';

/** Toutes les pages sont rendues à la demande : le catalogue change en continu. */
export const serverRoutes: ServerRoute[] = [
  { path: '', renderMode: RenderMode.Server },
  { path: 'recherche', renderMode: RenderMode.Server },
  { path: 'p/:host/:owner/:repo', renderMode: RenderMode.Server },
  { path: 'comment-ca-marche', renderMode: RenderMode.Server },
  { path: 'mentions-legales', renderMode: RenderMode.Server },
  { path: 'confidentialite', renderMode: RenderMode.Server },
  { path: 'conditions', renderMode: RenderMode.Server },
  { path: '**', renderMode: RenderMode.Server, status: 404 },
];

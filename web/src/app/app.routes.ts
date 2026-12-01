import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    loadComponent: () => import('./pages/home/home').then((m) => m.HomePage),
  },
  {
    path: 'recherche',
    loadComponent: () => import('./pages/search/search').then((m) => m.SearchPage),
  },
  {
    path: 'p/:host/:owner/:repo',
    loadComponent: () => import('./pages/piece/piece').then((m) => m.PiecePage),
  },
  {
    path: 'comment-ca-marche',
    loadComponent: () => import('./pages/guide/guide').then((m) => m.GuidePage),
  },
  {
    path: 'connexion',
    loadComponent: () => import('./pages/login/login').then((m) => m.LoginPage),
  },
  {
    path: 'mentions-legales',
    loadComponent: () => import('./pages/legal/legal-notice').then((m) => m.LegalNoticePage),
  },
  {
    path: 'confidentialite',
    loadComponent: () => import('./pages/legal/privacy').then((m) => m.PrivacyPage),
  },
  {
    path: 'conditions',
    loadComponent: () => import('./pages/legal/terms').then((m) => m.TermsPage),
  },
  {
    path: '**',
    loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFoundPage),
  },
];

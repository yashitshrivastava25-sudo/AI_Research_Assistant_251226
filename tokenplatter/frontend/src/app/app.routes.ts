import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    redirectTo: 'dashboard',
  },
  {
    path: 'dashboard',
    loadComponent: () =>
      import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent),
  },
  {
    path: 'research',
    loadComponent: () =>
      import('./features/research/research.component').then((m) => m.ResearchComponent),
  },
  {
    path: 'knowledge',
    loadComponent: () =>
      import('./features/knowledge-base/knowledge-base.component').then(
        (m) => m.KnowledgeBaseComponent,
      ),
  },
  {
    path: 'agents',
    loadComponent: () =>
      import('./features/agents/agents.component').then((m) => m.AgentsComponent),
  },
  {
    path: 'chat',
    loadComponent: () =>
      import('./features/chat/chat.component').then((m) => m.ChatComponent),
  },
  {
    path: '**',
    redirectTo: 'dashboard',
  },
];

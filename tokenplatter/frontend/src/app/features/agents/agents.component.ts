import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Bot, RefreshCw } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import { AgentActivityResponse } from '../../core/api/api.types';

@Component({
  selector: 'app-agents',
  imports: [LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight">Agent Workspace</h1>
          <p class="text-sm text-[var(--tp-text-muted)]">
            Live status, model routing, tools, and execution graph for each agent
          </p>
        </div>
        <button
          type="button"
          (click)="refresh()"
          class="inline-flex items-center gap-2 rounded-lg border border-[var(--tp-border)] bg-[var(--tp-surface)] px-3.5 py-2 text-sm font-medium hover:bg-[var(--tp-surface-elevated)]"
        >
          <lucide-icon [img]="RefreshCwIcon" class="h-4 w-4" />
          Refresh
        </button>
      </div>

      @if (error()) {
        <div
          role="alert"
          class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300"
        >
          {{ error() }}
        </div>
      }

      @if (activity(); as data) {
        <!-- Pipeline view -->
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-2">
          <h2 class="text-xs font-semibold uppercase text-[var(--tp-text-muted)]">Pipeline Graph</h2>
          <div class="flex flex-wrap items-center gap-2 text-xs">
            @for (edge of data.pipeline_edges; track edge[0] + '-' + edge[1]) {
              <span class="rounded-lg bg-[var(--tp-surface-elevated)] px-2.5 py-1 font-mono">
                {{ edge[0] }} → {{ edge[1] }}
              </span>
            }
          </div>
        </section>

        <!-- Agent cards -->
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          @for (agent of data.agents; track agent.agent_name) {
            <article class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-2.5">
              <div class="flex items-center justify-between">
                <div class="flex items-center gap-2">
                  <lucide-icon [img]="BotIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
                  <h3 class="text-sm font-semibold">{{ agent.role }}</h3>
                </div>
                <span class="rounded-full bg-[var(--tp-surface-elevated)] px-2.5 py-0.5 text-[11px] font-medium">
                  {{ agent.status }}
                </span>
              </div>

              <div class="text-xs text-[var(--tp-text-muted)] space-y-1">
                <p>Model: <span class="font-mono text-[var(--tp-text)]">{{ agent.model || 'Deterministic' }}</span></p>
                @if (agent.last_tool) {
                  <p>Last tool: <span class="font-mono text-[var(--tp-text)]">{{ agent.last_tool }}</span></p>
                }
                @if (agent.current_task_objective) {
                  <p class="line-clamp-2">Task: {{ agent.current_task_objective }}</p>
                }
              </div>

              @if (agent.last_error) {
                <p class="rounded-lg bg-red-500/10 px-2.5 py-1.5 text-xs text-red-400">
                  {{ agent.last_error }}
                </p>
              }

              @if (agent.recent_logs.length > 0) {
                <div class="rounded-lg bg-[var(--tp-bg)] p-2 font-mono text-[10px] text-[var(--tp-text-muted)] space-y-0.5">
                  @for (log of agent.recent_logs; track log) {
                    <p>{{ log }}</p>
                  }
                </div>
              }
            </article>
          }
        </div>
      }
    </div>
  `,
})
export class AgentsComponent implements OnInit {
  private readonly api = inject(ApiService);

  protected readonly BotIcon = Bot;
  protected readonly RefreshCwIcon = RefreshCw;

  readonly activity = signal<AgentActivityResponse | null>(null);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.error.set(null);
    this.api.getAgentsActivity().subscribe({
      next: (res) => this.activity.set(res),
      error: () => this.error.set('Sign in to view agent activity.'),
    });
  }
}

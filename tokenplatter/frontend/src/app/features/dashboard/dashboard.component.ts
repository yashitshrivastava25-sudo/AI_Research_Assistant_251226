import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Activity, CheckCircle2, FileText, FolderKanban, MessageSquare, RefreshCw } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import { ApiErrorPayload, DashboardResponse, HealthResponse } from '../../core/api/api.types';
import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-dashboard',
  imports: [LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p class="text-sm text-[var(--tp-text-muted)]">
            Overview of your TokenPlatter.ai workspace
          </p>
        </div>
        <button
          type="button"
          (click)="refresh()"
          class="inline-flex items-center gap-2 rounded-lg border border-[var(--tp-border)] bg-[var(--tp-surface)] px-3.5 py-2 text-sm font-medium transition hover:bg-[var(--tp-surface-elevated)] focus:outline-none focus:ring-2 focus:ring-[var(--tp-accent)]"
        >
          <lucide-icon [img]="RefreshCwIcon" class="h-4 w-4" />
          Refresh
        </button>
      </div>

      @if (health(); as h) {
        <div
          class="flex items-center justify-between rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] px-4 py-3 text-sm"
        >
          <div class="flex items-center gap-2.5">
            <lucide-icon [img]="ActivityIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
            <span class="font-medium">Backend Status:</span>
            <span class="capitalize">{{ h.status }}</span>
            <span class="text-[var(--tp-text-muted)]">(Database: {{ h.database }})</span>
          </div>
          <span class="text-xs text-[var(--tp-text-muted)]">{{ h.app }}</span>
        </div>
      } @else if (healthError()) {
        <div
          role="alert"
          class="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-400"
        >
          {{ healthError() }}
        </div>
      }

      @if (dashboardError(); as err) {
        <div
          role="alert"
          class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300"
        >
          <p class="font-medium">{{ err }}</p>
          @if (!auth.isAuthenticated()) {
            <p class="mt-1 text-xs text-[var(--tp-text-muted)]">
              Sign in with Google to load your personal workspace counts.
            </p>
          }
        </div>
      }

      @if (loading()) {
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          @for (item of [1, 2, 3, 4, 5]; track item) {
            <div
              class="h-28 animate-pulse rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)]"
            ></div>
          }
        </div>
      } @else if (dashboard(); as d) {
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4">
            <div class="flex items-center justify-between text-sm text-[var(--tp-text-muted)]">
              <span>Total Tasks</span>
              <lucide-icon [img]="FolderKanbanIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
            </div>
            <p class="mt-3 text-3xl font-semibold">{{ d.counts.total_tasks }}</p>
          </div>

          <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4">
            <div class="flex items-center justify-between text-sm text-[var(--tp-text-muted)]">
              <span>Completed Tasks</span>
              <lucide-icon [img]="CheckCircle2Icon" class="h-4 w-4 text-emerald-400" />
            </div>
            <p class="mt-3 text-3xl font-semibold">{{ d.counts.completed_tasks }}</p>
          </div>

          <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4">
            <div class="flex items-center justify-between text-sm text-[var(--tp-text-muted)]">
              <span>Documents</span>
              <lucide-icon [img]="FileTextIcon" class="h-4 w-4 text-[var(--tp-accent-secondary)]" />
            </div>
            <p class="mt-3 text-3xl font-semibold">{{ d.counts.documents }}</p>
          </div>

          <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4">
            <div class="flex items-center justify-between text-sm text-[var(--tp-text-muted)]">
              <span>Reports</span>
              <lucide-icon [img]="FileTextIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
            </div>
            <p class="mt-3 text-3xl font-semibold">{{ d.counts.reports }}</p>
          </div>

          <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4">
            <div class="flex items-center justify-between text-sm text-[var(--tp-text-muted)]">
              <span>Conversations</span>
              <lucide-icon [img]="MessageSquareIcon" class="h-4 w-4 text-[var(--tp-accent-secondary)]" />
            </div>
            <p class="mt-3 text-3xl font-semibold">{{ d.counts.conversations }}</p>
          </div>
        </div>

        <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-5">
          <h2 class="text-base font-semibold">Tokens Used Today</h2>
          @if (d.tokens_today.length === 0) {
            <p class="mt-2 text-sm text-[var(--tp-text-muted)]">
              No model calls recorded today.
            </p>
          } @else {
            <div class="mt-3 space-y-2">
              @for (usage of d.tokens_today; track usage.model) {
                <div
                  class="flex items-center justify-between rounded-lg bg-[var(--tp-surface-elevated)] px-3 py-2 text-sm"
                >
                  <span class="font-mono text-xs">{{ usage.model }}</span>
                  <span>{{ usage.input_tokens }} in / {{ usage.output_tokens }} out</span>
                </div>
              }
            </div>
          }
        </div>
      }
    </div>
  `,
})
export class DashboardComponent implements OnInit {
  private readonly api = inject(ApiService);
  protected readonly auth = inject(AuthService);

  protected readonly RefreshCwIcon = RefreshCw;
  protected readonly ActivityIcon = Activity;
  protected readonly FolderKanbanIcon = FolderKanban;
  protected readonly CheckCircle2Icon = CheckCircle2;
  protected readonly FileTextIcon = FileText;
  protected readonly MessageSquareIcon = MessageSquare;

  readonly loading = signal(false);
  readonly health = signal<HealthResponse | null>(null);
  readonly healthError = signal<string | null>(null);
  readonly dashboard = signal<DashboardResponse | null>(null);
  readonly dashboardError = signal<string | null>(null);

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.loading.set(true);
    this.healthError.set(null);
    this.dashboardError.set(null);

    this.api.getHealth().subscribe({
      next: (res) => this.health.set(res),
      error: () => this.healthError.set('Backend health check unavailable.'),
    });

    this.api.getDashboard().subscribe({
      next: (res) => {
        this.dashboard.set(res);
        this.loading.set(false);
      },
      error: (err: HttpErrorResponse) => {
        const apiErr = err.error as Partial<ApiErrorPayload> | null;
        this.dashboardError.set(
          apiErr?.message ?? 'Unable to load dashboard counts (authentication required).',
        );
        this.loading.set(false);
      },
    });
  }
}

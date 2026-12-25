import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  Check,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Square,
  Sparkles,
  X,
} from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import {
  ApiErrorPayload,
  CapabilitiesResponse,
  ResearchTaskDetailResponse,
  ResearchTaskResponse,
} from '../../core/api/api.types';

@Component({
  selector: 'app-research',
  imports: [FormsModule, LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">AI Research</h1>
        <p class="text-sm text-[var(--tp-text-muted)]">
          Plan, approve, execute, and monitor multi-agent research runs
        </p>
      </div>

      @if (error()) {
        <div
          role="alert"
          class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300"
        >
          {{ error() }}
        </div>
      }

      <!-- New research objective -->
      <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-3">
        <h2 class="text-sm font-semibold">New Research Run</h2>
        <textarea
          [(ngModel)]="objective"
          rows="2"
          placeholder="Describe your research objective..."
          class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--tp-accent)]"
        ></textarea>

        <div class="flex flex-wrap items-center justify-between gap-4">
          <div class="flex flex-wrap items-center gap-4 text-sm">
            <label class="inline-flex items-center gap-2">
              <input type="checkbox" [(ngModel)]="useDocuments" />
              <span>Knowledge Base</span>
            </label>
            <label class="inline-flex items-center gap-2">
              <input
                type="checkbox"
                [(ngModel)]="useWeb"
                [disabled]="capabilities() !== null && !capabilities()?.tavily_configured"
              />
              <span>
                Web Search
                @if (capabilities() && !capabilities()?.tavily_configured) {
                  <span class="text-xs text-amber-400">(Unavailable: set TAVILY_API_KEY)</span>
                }
              </span>
            </label>
          </div>

          <button
            type="button"
            (click)="createTask()"
            [disabled]="!objective.trim() || busy()"
            class="inline-flex items-center gap-2 rounded-lg bg-[var(--tp-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            <lucide-icon [img]="PlusIcon" class="h-4 w-4" />
            Create Task
          </button>
        </div>
      </section>

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-[280px_1fr]">
        <!-- Task list -->
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-3 space-y-2">
          <h2 class="px-1 text-sm font-semibold">Research Tasks ({{ tasks().length }})</h2>
          @if (tasks().length === 0) {
            <p class="px-1 text-xs text-[var(--tp-text-muted)]">No research tasks yet.</p>
          } @else {
            @for (t of tasks(); track t.id) {
              <button
                type="button"
                (click)="selectTask(t.id)"
                class="w-full rounded-lg border border-[var(--tp-border)] p-2.5 text-left text-xs transition hover:bg-[var(--tp-surface-elevated)]"
                [class.bg-[var(--tp-surface-elevated)]]="selectedDetail()?.id === t.id"
              >
                <p class="line-clamp-2 font-medium text-[var(--tp-text)]">{{ t.objective }}</p>
                <div class="mt-1 flex items-center justify-between text-[var(--tp-text-muted)]">
                  <span class="capitalize">{{ t.status.replace('_', ' ') }}</span>
                  <span>{{ t.tokens_used }} tok</span>
                </div>
              </button>
            }
          }
        </section>

        <!-- Active task details -->
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-4">
          @if (!selectedDetail()) {
            <p class="text-sm text-[var(--tp-text-muted)]">
              Create or select a research task to generate a plan and run it.
            </p>
          } @else if (selectedDetail(); as d) {
            <div class="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 class="text-base font-semibold">{{ d.objective }}</h2>
                <p class="mt-0.5 text-xs text-[var(--tp-text-muted)]">
                  Status: <span class="font-medium capitalize text-[var(--tp-text)]">{{ d.status.replace('_', ' ') }}</span>
                  · Est. tokens: {{ d.estimated_tokens }} · Used: {{ d.tokens_used }}
                  · Progress: {{ progressCount() }}/{{ d.plan?.subtasks?.length || 0 }}
                </p>
              </div>

              <div class="flex flex-wrap items-center gap-2">
                @if (d.status === 'draft' || d.status === 'failed') {
                  <button
                    type="button"
                    (click)="generatePlan(d.id)"
                    [disabled]="busy()"
                    class="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tp-border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--tp-surface-elevated)]"
                  >
                    <lucide-icon [img]="SparklesIcon" class="h-3.5 w-3.5" />
                    Generate Plan
                  </button>
                }
                @if (d.status === 'planned' || d.status === 'paused') {
                  <button
                    type="button"
                    (click)="runTask(d.id)"
                    [disabled]="busy()"
                    class="inline-flex items-center gap-1.5 rounded-lg bg-[var(--tp-accent)] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
                  >
                    <lucide-icon [img]="PlayIcon" class="h-3.5 w-3.5" />
                    Start
                  </button>
                }
                @if (d.status === 'running') {
                  <button
                    type="button"
                    (click)="pause(d.id)"
                    class="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tp-border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--tp-surface-elevated)]"
                  >
                    <lucide-icon [img]="PauseIcon" class="h-3.5 w-3.5" />
                    Pause
                  </button>
                  <button
                    type="button"
                    (click)="cancel(d.id)"
                    class="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 px-3 py-1.5 text-xs font-medium text-red-400 hover:bg-red-500/10"
                  >
                    <lucide-icon [img]="SquareIcon" class="h-3.5 w-3.5" />
                    Cancel
                  </button>
                }
                @if (d.status === 'failed' || d.status === 'cancelled') {
                  <button
                    type="button"
                    (click)="retry(d.id)"
                    class="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tp-border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--tp-surface-elevated)]"
                  >
                    <lucide-icon [img]="RotateCcwIcon" class="h-3.5 w-3.5" />
                    Retry
                  </button>
                }
              </div>
            </div>

            @if (d.status === 'waiting_approval') {
              <div
                role="alert"
                class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200"
              >
                <span>Approval required before sending document-informed queries to external web search.</span>
                <div class="flex gap-2">
                  <button
                    type="button"
                    (click)="approve(d.id, true)"
                    class="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-500"
                  >
                    <lucide-icon [img]="CheckIcon" class="h-3.5 w-3.5" />
                    Approve
                  </button>
                  <button
                    type="button"
                    (click)="approve(d.id, false)"
                    class="inline-flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1.5 font-medium text-white hover:bg-red-500"
                  >
                    <lucide-icon [img]="XIcon" class="h-3.5 w-3.5" />
                    Reject
                  </button>
                </div>
              </div>
            }

            @if (d.error_message) {
              <p class="rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-400">
                {{ d.error_message }}
              </p>
            }

            <!-- Plan subtasks -->
            @if (d.plan && d.plan.subtasks && d.plan.subtasks.length > 0) {
              <div class="space-y-2">
                <h3 class="text-xs font-semibold uppercase text-[var(--tp-text-muted)]">Plan</h3>
                @for (st of d.plan.subtasks; track st.id) {
                  <div class="rounded-lg bg-[var(--tp-surface-elevated)] px-3 py-2 text-xs">
                    <div class="flex items-center justify-between font-medium">
                      <span>{{ st.title }}</span>
                      <span class="rounded bg-[var(--tp-bg)] px-2 py-0.5 text-[10px] uppercase">{{ st.agent }}</span>
                    </div>
                    @if (st.queries.length > 0) {
                      <p class="mt-1 text-[var(--tp-text-muted)]">
                        Queries: {{ st.queries.join(', ') }}
                      </p>
                    }
                  </div>
                }
              </div>
            }

            <!-- Sources -->
            <div class="space-y-2">
              <h3 class="text-xs font-semibold uppercase text-[var(--tp-text-muted)]">
                Sources ({{ d.sources.length }})
              </h3>
              @if (d.sources.length === 0) {
                <p class="text-xs text-[var(--tp-text-muted)]">No sources collected yet.</p>
              } @else {
                <div class="grid grid-cols-1 gap-2 md:grid-cols-2">
                  @for (s of d.sources; track s.id) {
                    <div class="rounded-lg border border-[var(--tp-border)] p-2.5 text-xs space-y-1">
                      <div class="flex items-center justify-between font-medium">
                        <span class="truncate">{{ s.title }}</span>
                        <span class="uppercase text-[10px] text-[var(--tp-accent)]">{{ s.kind }}</span>
                      </div>
                      <p class="line-clamp-2 text-[var(--tp-text-muted)]">{{ s.excerpt }}</p>
                      @if (s.url) {
                        <a
                          [href]="s.url"
                          target="_blank"
                          rel="noopener noreferrer"
                          class="block truncate text-[10px] text-[var(--tp-accent)] hover:underline"
                        >
                          {{ s.url }}
                        </a>
                      }
                    </div>
                  }
                </div>
              }
            </div>

            <!-- Event log -->
            <div class="space-y-2">
              <h3 class="text-xs font-semibold uppercase text-[var(--tp-text-muted)]">
                Event Log ({{ d.events.length }})
              </h3>
              @if (d.events.length === 0) {
                <p class="text-xs text-[var(--tp-text-muted)]">No events recorded yet.</p>
              } @else {
                <div class="max-h-56 overflow-y-auto rounded-lg bg-[var(--tp-bg)] p-2.5 font-mono text-[11px] space-y-1">
                  @for (ev of d.events; track ev.sequence) {
                    <div>
                      <span class="text-[var(--tp-text-muted)]">#{{ ev.sequence }}</span>
                      <span class="ml-2 text-[var(--tp-accent)]">{{ ev.event_type }}</span>
                    </div>
                  }
                </div>
              }
            </div>
          }
        </section>
      </div>
    </div>
  `,
})
export class ResearchComponent implements OnInit {
  private readonly api = inject(ApiService);

  protected readonly PlusIcon = Plus;
  protected readonly PlayIcon = Play;
  protected readonly PauseIcon = Pause;
  protected readonly SquareIcon = Square;
  protected readonly RotateCcwIcon = RotateCcw;
  protected readonly SparklesIcon = Sparkles;
  protected readonly CheckIcon = Check;
  protected readonly XIcon = X;

  readonly tasks = signal<ResearchTaskResponse[]>([]);
  readonly selectedDetail = signal<ResearchTaskDetailResponse | null>(null);
  readonly capabilities = signal<CapabilitiesResponse | null>(null);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);

  objective = '';
  useDocuments = true;
  useWeb = false;

  readonly progressCount = computed(() => {
    const d = this.selectedDetail();
    if (!d) {
      return 0;
    }
    return d.events.filter((e) => e.event_type === 'node_finished').length;
  });

  ngOnInit(): void {
    this.api.getCapabilities().subscribe({
      next: (cap) => this.capabilities.set(cap),
      error: () => {
        // Ignore unauthenticated capabilities call.
      },
    });
    this.loadTasks();
  }

  loadTasks(): void {
    this.api.listResearchTasks().subscribe({
      next: (list) => {
        this.tasks.set(list);
        if (list.length > 0 && !this.selectedDetail()) {
          this.selectTask(list[0].id);
        }
      },
      error: () => this.error.set('Sign in to view and run research tasks.'),
    });
  }

  selectTask(id: string): void {
    this.api.getResearchDetail(id).subscribe({
      next: (detail) => this.selectedDetail.set(detail),
      error: () => this.error.set('Failed to load research task details.'),
    });
  }

  createTask(): void {
    const obj = this.objective.trim();
    if (!obj) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    this.api.createResearchTask(obj, this.useDocuments, this.useWeb).subscribe({
      next: (task) => {
        this.objective = '';
        this.tasks.update((list) => [task, ...list]);
        this.selectTask(task.id);
        this.busy.set(false);
      },
      error: (err: HttpErrorResponse) => {
        const apiErr = err.error as Partial<ApiErrorPayload> | null;
        this.error.set(apiErr?.message ?? 'Failed to create research task.');
        this.busy.set(false);
      },
    });
  }

  generatePlan(id: string): void {
    this.busy.set(true);
    this.error.set(null);
    this.api.generateResearchPlan(id).subscribe({
      next: () => {
        this.selectTask(id);
        this.loadTasks();
        this.busy.set(false);
      },
      error: (err: HttpErrorResponse) => {
        const apiErr = err.error as Partial<ApiErrorPayload> | null;
        this.error.set(apiErr?.message ?? 'Failed to generate plan.');
        this.busy.set(false);
      },
    });
  }

  runTask(id: string): void {
    this.busy.set(true);
    this.error.set(null);
    this.api.runResearchTask(id).subscribe({
      next: () => {
        this.selectTask(id);
        this.loadTasks();
        this.busy.set(false);
      },
      error: (err: HttpErrorResponse) => {
        const apiErr = err.error as Partial<ApiErrorPayload> | null;
        this.error.set(apiErr?.message ?? 'Failed to run research task.');
        this.busy.set(false);
      },
    });
  }

  pause(id: string): void {
    this.api.pauseResearchTask(id).subscribe({
      next: () => this.selectTask(id),
    });
  }

  cancel(id: string): void {
    this.api.cancelResearchTask(id).subscribe({
      next: () => this.selectTask(id),
    });
  }

  retry(id: string): void {
    this.api.retryResearchTask(id).subscribe({
      next: () => this.selectTask(id),
    });
  }

  approve(id: string, approved: boolean): void {
    this.busy.set(true);
    this.api.approveResearchTask(id, approved).subscribe({
      next: () => {
        this.selectTask(id);
        this.loadTasks();
        this.busy.set(false);
      },
      error: () => this.busy.set(false),
    });
  }
}

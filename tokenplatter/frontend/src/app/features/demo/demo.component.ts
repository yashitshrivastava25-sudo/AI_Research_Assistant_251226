import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Play, Sparkles } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';

@Component({
  selector: 'app-demo',
  imports: [LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <!-- Permanent sample data banner -->
      <div
        role="note"
        class="rounded-xl border border-violet-500/50 bg-violet-500/15 px-4 py-3 text-sm font-semibold text-violet-200"
      >
        SAMPLE DATA – not live research
      </div>

      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight">
            Compare RAG and fine-tuning for enterprise AI applications
          </h1>
          <p class="text-sm text-[var(--tp-text-muted)]">
            Read-only sample replay over two fictional internal documents. Uses zero Groq quota and is excluded from dashboard totals.
          </p>
        </div>

        <button
          type="button"
          (click)="runLive()"
          class="inline-flex items-center gap-2 rounded-lg bg-[var(--tp-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-90"
        >
          <lucide-icon [img]="PlayIcon" class="h-4 w-4" />
          Run this live
        </button>
      </div>

      @if (error()) {
        <div role="alert" class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300">
          {{ error() }}
        </div>
      }

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-2">
          <h2 class="text-sm font-semibold">Fictional Sample Documents</h2>
          <div class="rounded-lg bg-[var(--tp-surface-elevated)] p-3 text-xs space-y-1">
            <p class="font-semibold">sample_rag_notes.md (Fictional)</p>
            <p class="text-[var(--tp-text-muted)]">
              Describes retrieval-augmented generation for updating knowledge bases without retraining model weights.
            </p>
          </div>
          <div class="rounded-lg bg-[var(--tp-surface-elevated)] p-3 text-xs space-y-1">
            <p class="font-semibold">sample_finetuning_notes.md (Fictional)</p>
            <p class="text-[var(--tp-text-muted)]">
              Describes supervised fine-tuning for consistent tone, domain terminology, and structured output style.
            </p>
          </div>
        </section>

        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-2">
          <h2 class="flex items-center gap-2 text-sm font-semibold">
            <lucide-icon [img]="SparklesIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
            Sample Workflow Replay
          </h2>
          <ol class="list-decimal list-inside space-y-1.5 text-xs text-[var(--tp-text-muted)]">
            <li>Planner decomposes objective into document comparison subtasks.</li>
            <li>Knowledge agent inspects both fictional documents.</li>
            <li>Analysis agent summarizes tradeoffs (knowledge freshness vs. style adaptation).</li>
            <li>Verification performs a model-based check against the sample excerpts.</li>
            <li>Report writer structures a Markdown summary with references.</li>
          </ol>
        </section>
      </div>
    </div>
  `,
})
export class DemoComponent {
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);

  protected readonly PlayIcon = Play;
  protected readonly SparklesIcon = Sparkles;
  readonly error = signal<string | null>(null);

  runLive(): void {
    this.error.set(null);
    this.api
      .createResearchTask(
        'Compare RAG and fine-tuning for enterprise AI applications',
        true,
        false,
      )
      .subscribe({
        next: () => void this.router.navigate(['/research']),
        error: () => this.error.set('Sign in to start a live research run.'),
      });
  }
}

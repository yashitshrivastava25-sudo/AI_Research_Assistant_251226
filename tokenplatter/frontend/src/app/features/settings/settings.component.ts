import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Save, Trash2 } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import { CapabilitiesResponse, SettingsResponse } from '../../core/api/api.types';
import { ThemeService } from '../../core/theme/theme.service';

@Component({
  selector: 'app-settings',
  imports: [FormsModule, LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6 max-w-3xl">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Settings</h1>
        <p class="text-sm text-[var(--tp-text-muted)]">
          Integration status, model routing, RAG parameters, theme, and data controls
        </p>
      </div>

      @if (message()) {
        <div
          role="status"
          class="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300"
        >
          {{ message() }}
        </div>
      }

      @if (error()) {
        <div
          role="alert"
          class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300"
        >
          {{ error() }}
        </div>
      }

      <!-- Integration status (no secret values) -->
      @if (capabilities(); as cap) {
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-2">
          <h2 class="text-sm font-semibold">Integration Status</h2>
          <div class="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
            <div class="flex items-center justify-between rounded-lg bg-[var(--tp-surface-elevated)] px-3 py-2">
              <span>Groq API</span>
              <span [class]="cap.groq_configured ? 'text-emerald-400' : 'text-amber-400'">
                {{ cap.groq_configured ? 'Configured' : 'Unavailable' }}
              </span>
            </div>
            <div class="flex items-center justify-between rounded-lg bg-[var(--tp-surface-elevated)] px-3 py-2">
              <span>Tavily Search</span>
              <span [class]="cap.tavily_configured ? 'text-emerald-400' : 'text-amber-400'">
                {{ cap.tavily_configured ? 'Configured' : 'Unavailable' }}
              </span>
            </div>
          </div>
          <p class="text-[11px] text-[var(--tp-text-muted)]">
            Primary: <span class="font-mono">{{ cap.primary_model }}</span> ·
            Fast: <span class="font-mono">{{ cap.fast_model }}</span>
          </p>
        </section>
      }

      <!-- Preferences form -->
      <form
        (ngSubmit)="save()"
        class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-4"
      >
        <h2 class="text-sm font-semibold">Model & Retrieval Defaults</h2>

        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Theme</span>
            <select
              [(ngModel)]="form.theme"
              name="theme"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            >
              <option value="dark">Dark</option>
              <option value="light">Light</option>
            </select>
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Reasoning Effort</span>
            <select
              [(ngModel)]="form.reasoning_effort"
              name="reasoning_effort"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Temperature</span>
            <input
              type="number"
              step="0.1"
              min="0"
              max="2"
              [(ngModel)]="form.temperature"
              name="temperature"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            />
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Top K</span>
            <input
              type="number"
              min="1"
              max="20"
              [(ngModel)]="form.top_k"
              name="top_k"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            />
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Chunk Size (chars)</span>
            <input
              type="number"
              min="200"
              max="4000"
              [(ngModel)]="form.chunk_size"
              name="chunk_size"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            />
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Chunk Overlap (chars)</span>
            <input
              type="number"
              min="0"
              max="1000"
              [(ngModel)]="form.chunk_overlap"
              name="chunk_overlap"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            />
          </label>

          <label class="space-y-1 text-xs">
            <span class="font-medium text-[var(--tp-text-muted)]">Minimum Score</span>
            <input
              type="number"
              step="0.05"
              min="0"
              max="1"
              [(ngModel)]="form.min_score"
              name="min_score"
              class="w-full rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm"
            />
          </label>
        </div>

        <button
          type="submit"
          class="inline-flex items-center gap-2 rounded-lg bg-[var(--tp-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-90"
        >
          <lucide-icon [img]="SaveIcon" class="h-4 w-4" />
          Save Settings
        </button>
      </form>

      <!-- Danger zone -->
      <section class="rounded-xl border border-red-500/40 bg-red-500/5 p-4 space-y-3">
        <h2 class="text-sm font-semibold text-red-400">Delete Workspace Data</h2>
        <p class="text-xs text-[var(--tp-text-muted)]">
          Permanently deletes all your uploaded documents, vectors, conversations, research tasks, and reports.
        </p>
        <button
          type="button"
          (click)="deleteAll()"
          class="inline-flex items-center gap-2 rounded-lg bg-red-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-red-500"
        >
          <lucide-icon [img]="Trash2Icon" class="h-3.5 w-3.5" />
          Delete All My Data
        </button>
      </section>
    </div>
  `,
})
export class SettingsComponent implements OnInit {
  private readonly api = inject(ApiService);
  private readonly themeService = inject(ThemeService);

  protected readonly SaveIcon = Save;
  protected readonly Trash2Icon = Trash2;

  readonly capabilities = signal<CapabilitiesResponse | null>(null);
  readonly message = signal<string | null>(null);
  readonly error = signal<string | null>(null);

  form: SettingsResponse = {
    theme: 'dark',
    reasoning_effort: 'medium',
    temperature: 0.2,
    chunk_size: 1400,
    chunk_overlap: 200,
    top_k: 4,
    min_score: 0.35,
    route_models: {},
  };

  ngOnInit(): void {
    this.api.getCapabilities().subscribe({
      next: (cap) => this.capabilities.set(cap),
      error: () => {
        // Ignore unauthenticated call.
      },
    });
    this.api.getSettings().subscribe({
      next: (s) => (this.form = { ...s }),
      error: () => this.error.set('Sign in to load and update your settings.'),
    });
  }

  save(): void {
    this.message.set(null);
    this.error.set(null);
    this.api.updateSettings(this.form).subscribe({
      next: (updated) => {
        this.form = { ...updated };
        if (this.themeService.theme() !== updated.theme) {
          this.themeService.toggle();
        }
        this.message.set('Settings saved.');
      },
      error: () => this.error.set('Failed to save settings.'),
    });
  }

  deleteAll(): void {
    const confirmed = window.confirm(
      'Are you sure you want to permanently delete all your TokenPlatter.ai workspace data?',
    );
    if (!confirmed) {
      return;
    }
    this.message.set(null);
    this.error.set(null);
    this.api.deleteAllData().subscribe({
      next: (res) => this.message.set(res.message),
      error: () => this.error.set('Failed to delete workspace data.'),
    });
  }
}

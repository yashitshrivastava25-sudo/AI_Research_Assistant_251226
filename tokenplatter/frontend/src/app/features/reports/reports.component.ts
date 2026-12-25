import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Download, FileText, Trash2 } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import { ReportDetailResponse, ReportResponse } from '../../core/api/api.types';

@Component({
  selector: 'app-reports',
  imports: [LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight">Reports</h1>
        <p class="text-sm text-[var(--tp-text-muted)]">
          Verified research reports with Markdown and server-side PDF exports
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

      <div class="grid grid-cols-1 gap-4 lg:grid-cols-[280px_1fr]">
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-3 space-y-2">
          <h2 class="px-1 text-sm font-semibold">Saved Reports ({{ reports().length }})</h2>
          @if (reports().length === 0) {
            <p class="px-1 text-xs text-[var(--tp-text-muted)]">No reports generated yet.</p>
          } @else {
            @for (r of reports(); track r.id) {
              <div
                class="flex items-center justify-between rounded-lg border border-[var(--tp-border)] p-2.5 text-xs"
                [class.bg-[var(--tp-surface-elevated)]]="selected()?.id === r.id"
              >
                <button type="button" (click)="selectReport(r.id)" class="flex-1 text-left">
                  <div class="flex items-center gap-1.5 font-medium">
                    <lucide-icon [img]="FileTextIcon" class="h-3.5 w-3.5 text-[var(--tp-accent)]" />
                    <span class="truncate">{{ r.title }}</span>
                  </div>
                  <p class="mt-0.5 text-[var(--tp-text-muted)]">v{{ r.version }}</p>
                </button>
                <button
                  type="button"
                  (click)="remove(r.id)"
                  aria-label="Delete report"
                  class="rounded p-1 text-red-400 hover:bg-[var(--tp-bg)]"
                >
                  <lucide-icon [img]="Trash2Icon" class="h-3.5 w-3.5" />
                </button>
              </div>
            }
          }
        </section>

        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-4">
          @if (!selected()) {
            <p class="text-sm text-[var(--tp-text-muted)]">
              Select a report to preview or export it.
            </p>
          } @else if (selected(); as detail) {
            <div class="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--tp-border)] pb-3">
              <div>
                <h2 class="text-base font-semibold">{{ detail.title }}</h2>
                <p class="text-xs text-[var(--tp-text-muted)]">Version {{ detail.version }}</p>
              </div>
              <div class="flex gap-2">
                <button
                  type="button"
                  (click)="download(detail.id, 'markdown')"
                  class="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tp-border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--tp-surface-elevated)]"
                >
                  <lucide-icon [img]="DownloadIcon" class="h-3.5 w-3.5" />
                  Export Markdown
                </button>
                <button
                  type="button"
                  (click)="download(detail.id, 'pdf')"
                  class="inline-flex items-center gap-1.5 rounded-lg bg-[var(--tp-accent)] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
                >
                  <lucide-icon [img]="DownloadIcon" class="h-3.5 w-3.5" />
                  Export PDF
                </button>
              </div>
            </div>

            <pre class="whitespace-pre-wrap text-xs leading-relaxed font-sans">{{ detail.content_markdown }}</pre>
          }
        </section>
      </div>
    </div>
  `,
})
export class ReportsComponent implements OnInit {
  private readonly api = inject(ApiService);

  protected readonly FileTextIcon = FileText;
  protected readonly DownloadIcon = Download;
  protected readonly Trash2Icon = Trash2;

  readonly reports = signal<ReportResponse[]>([]);
  readonly selected = signal<ReportDetailResponse | null>(null);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    this.api.listReports().subscribe({
      next: (list) => {
        this.reports.set(list);
        if (list.length > 0) {
          this.selectReport(list[0].id);
        }
      },
      error: () => this.error.set('Sign in to view your reports.'),
    });
  }

  selectReport(id: string): void {
    this.api.getReportDetail(id).subscribe({
      next: (detail) => this.selected.set(detail),
      error: () => this.error.set('Failed to load report details.'),
    });
  }

  remove(id: string): void {
    this.api.deleteReport(id).subscribe({
      next: () => {
        this.reports.update((list) => list.filter((r) => r.id !== id));
        if (this.selected()?.id === id) {
          this.selected.set(null);
        }
      },
      error: () => this.error.set('Failed to delete report.'),
    });
  }

  download(id: string, format: 'pdf' | 'markdown'): void {
    this.api.exportReport(id, format).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `report-${id.slice(0, 8)}.${format === 'pdf' ? 'pdf' : 'md'}`;
        a.click();
        URL.revokeObjectURL(url);
      },
      error: () => this.error.set('Failed to export report.'),
    });
  }
}

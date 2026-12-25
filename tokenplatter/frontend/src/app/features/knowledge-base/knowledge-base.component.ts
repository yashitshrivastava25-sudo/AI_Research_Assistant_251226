import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FileText, RefreshCw, Search, Trash2, Upload } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import {
  ApiErrorPayload,
  DocumentDetailResponse,
  DocumentResponse,
  SearchResponse,
} from '../../core/api/api.types';

@Component({
  selector: 'app-knowledge-base',
  imports: [FormsModule, LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold tracking-tight">Knowledge Base</h1>
          <p class="text-sm text-[var(--tp-text-muted)]">
            Upload PDF, DOCX, TXT, CSV, or Markdown documents for local embedding & search
          </p>
        </div>

        <label
          class="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--tp-accent)] px-4 py-2 text-sm font-medium text-white transition hover:opacity-90"
        >
          <lucide-icon [img]="UploadIcon" class="h-4 w-4" />
          <span>{{ uploading() ? 'Uploading...' : 'Upload Document' }}</span>
          <input
            type="file"
            class="hidden"
            accept=".pdf,.docx,.txt,.csv,.md"
            (change)="onFileSelected($event)"
            [disabled]="uploading()"
          />
        </label>
      </div>

      <!-- Drag & drop zone -->
      <div
        (dragover)="onDragOver($event)"
        (drop)="onDrop($event)"
        class="rounded-xl border border-dashed border-[var(--tp-border)] bg-[var(--tp-surface)] p-6 text-center text-sm text-[var(--tp-text-muted)]"
      >
        Drag and drop a file here, or use the Upload Document button (max 10 MB).
      </div>

      @if (error()) {
        <div
          role="alert"
          class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300"
        >
          {{ error() }}
        </div>
      }

      <!-- Semantic search -->
      <form (ngSubmit)="runSearch()" class="flex gap-2">
        <input
          type="text"
          [(ngModel)]="searchQuery"
          name="searchQuery"
          placeholder="Search your documents..."
          class="flex-1 rounded-lg border border-[var(--tp-border)] bg-[var(--tp-surface)] px-3.5 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--tp-accent)]"
        />
        <button
          type="submit"
          [disabled]="!searchQuery.trim() || searching()"
          class="inline-flex items-center gap-2 rounded-lg border border-[var(--tp-border)] bg-[var(--tp-surface)] px-4 py-2 text-sm font-medium hover:bg-[var(--tp-surface-elevated)] disabled:opacity-50"
        >
          <lucide-icon [img]="SearchIcon" class="h-4 w-4" />
          Search
        </button>
      </form>

      @if (searchResult(); as res) {
        <div class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-3">
          <div class="flex items-center justify-between text-xs text-[var(--tp-text-muted)]">
            <span>Search results ({{ res.hits.length }})</span>
            @if (res.rewritten_query !== res.query) {
              <span>Rewritten: {{ res.rewritten_query }}</span>
            }
          </div>
          @if (res.hits.length === 0) {
            <p class="text-sm text-[var(--tp-text-muted)]">No matching chunks found.</p>
          } @else {
            @for (hit of res.hits; track hit.chunk_id) {
              <div class="rounded-lg bg-[var(--tp-surface-elevated)] p-3 text-sm space-y-1">
                <div class="flex items-center justify-between text-xs font-medium">
                  <span>
                    [{{ hit.index }}] {{ hit.document_name }}
                    @if (hit.page) {
                      <span>(p. {{ hit.page }})</span>
                    }
                  </span>
                  <span class="text-[var(--tp-accent)]">Score: {{ hit.score }}</span>
                </div>
                <p class="text-xs text-[var(--tp-text-muted)] whitespace-pre-wrap">
                  {{ hit.excerpt }}
                </p>
              </div>
            }
          }
        </div>
      }

      <!-- Documents & Preview -->
      <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-3">
          <h2 class="text-sm font-semibold">Uploaded Documents ({{ documents().length }})</h2>
          @if (documents().length === 0) {
            <p class="text-sm text-[var(--tp-text-muted)]">No documents uploaded yet.</p>
          } @else {
            <div class="space-y-2">
              @for (doc of documents(); track doc.id) {
                <div
                  class="flex items-center justify-between rounded-lg border border-[var(--tp-border)] p-3 text-sm"
                >
                  <button
                    type="button"
                    (click)="selectDocument(doc.id)"
                    class="flex-1 text-left"
                  >
                    <div class="flex items-center gap-2 font-medium">
                      <lucide-icon [img]="FileTextIcon" class="h-4 w-4 text-[var(--tp-accent)]" />
                      <span>{{ doc.filename }}</span>
                    </div>
                    <p class="mt-0.5 text-xs text-[var(--tp-text-muted)]">
                      {{ doc.status }} · {{ doc.chunk_count }} chunks · v{{ doc.index_version }}
                      @if (doc.page_count) {
                        <span> · {{ doc.page_count }} pages</span>
                      }
                    </p>
                  </button>

                  <div class="flex items-center gap-1">
                    <button
                      type="button"
                      (click)="reindex(doc.id)"
                      aria-label="Re-index document"
                      class="rounded p-1.5 hover:bg-[var(--tp-surface-elevated)]"
                    >
                      <lucide-icon [img]="RefreshCwIcon" class="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      (click)="remove(doc.id)"
                      aria-label="Delete document"
                      class="rounded p-1.5 text-red-400 hover:bg-[var(--tp-surface-elevated)]"
                    >
                      <lucide-icon [img]="Trash2Icon" class="h-4 w-4" />
                    </button>
                  </div>
                </div>
              }
            </div>
          }
        </section>

        <section class="rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] p-4 space-y-3">
          <h2 class="text-sm font-semibold">Document Preview</h2>
          @if (!selectedDoc()) {
            <p class="text-sm text-[var(--tp-text-muted)]">
              Select a document to preview its extracted chunks.
            </p>
          } @else if (selectedDoc(); as detail) {
            <div class="max-h-96 space-y-2 overflow-y-auto">
              @for (chunk of detail.chunks; track chunk.id) {
                <div class="rounded-lg bg-[var(--tp-surface-elevated)] p-3 text-xs space-y-1">
                  <div class="font-semibold text-[var(--tp-text-muted)]">
                    Chunk #{{ chunk.ordinal + 1 }}
                    @if (chunk.page) {
                      <span>· Page {{ chunk.page }}</span>
                    }
                  </div>
                  <p class="whitespace-pre-wrap leading-relaxed">{{ chunk.text }}</p>
                </div>
              }
            </div>
          }
        </section>
      </div>
    </div>
  `,
})
export class KnowledgeBaseComponent implements OnInit {
  private readonly api = inject(ApiService);

  protected readonly UploadIcon = Upload;
  protected readonly SearchIcon = Search;
  protected readonly FileTextIcon = FileText;
  protected readonly RefreshCwIcon = RefreshCw;
  protected readonly Trash2Icon = Trash2;

  readonly documents = signal<DocumentResponse[]>([]);
  readonly selectedDoc = signal<DocumentDetailResponse | null>(null);
  readonly searchResult = signal<SearchResponse | null>(null);
  readonly uploading = signal(false);
  readonly searching = signal(false);
  readonly error = signal<string | null>(null);
  searchQuery = '';

  ngOnInit(): void {
    this.loadDocuments();
  }

  loadDocuments(): void {
    this.api.listDocuments().subscribe({
      next: (docs) => this.documents.set(docs),
      error: () => this.error.set('Sign in to view your Knowledge Base.'),
    });
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) {
      this.uploadFile(file);
    }
    input.value = '';
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    const file = event.dataTransfer?.files?.[0];
    if (file) {
      this.uploadFile(file);
    }
  }

  private uploadFile(file: File): void {
    this.error.set(null);
    this.uploading.set(true);
    this.api.uploadDocument(file).subscribe({
      next: (doc) => {
        this.documents.update((list) => [doc, ...list]);
        this.uploading.set(false);
      },
      error: (err: HttpErrorResponse) => {
        const apiErr = err.error as Partial<ApiErrorPayload> | null;
        this.error.set(apiErr?.message ?? 'Document upload failed.');
        this.uploading.set(false);
      },
    });
  }

  selectDocument(id: string): void {
    this.api.getDocumentDetail(id).subscribe({
      next: (detail) => this.selectedDoc.set(detail),
      error: () => this.error.set('Failed to load document preview.'),
    });
  }

  reindex(id: string): void {
    this.api.reindexDocument(id).subscribe({
      next: (updated) => {
        this.documents.update((list) => list.map((d) => (d.id === updated.id ? updated : d)));
        if (this.selectedDoc()?.id === updated.id) {
          this.selectDocument(updated.id);
        }
      },
      error: () => this.error.set('Failed to re-index document.'),
    });
  }

  remove(id: string): void {
    this.api.deleteDocument(id).subscribe({
      next: () => {
        this.documents.update((list) => list.filter((d) => d.id !== id));
        if (this.selectedDoc()?.id === id) {
          this.selectedDoc.set(null);
        }
      },
      error: () => this.error.set('Failed to delete document.'),
    });
  }

  runSearch(): void {
    const q = this.searchQuery.trim();
    if (!q) {
      return;
    }
    this.searching.set(true);
    this.error.set(null);
    this.api.searchDocuments(q, 4).subscribe({
      next: (res) => {
        this.searchResult.set(res);
        this.searching.set(false);
      },
      error: () => {
        this.error.set('Search failed.');
        this.searching.set(false);
      },
    });
  }
}

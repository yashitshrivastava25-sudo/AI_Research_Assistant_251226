import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Copy, MessageSquarePlus, Pencil, Send, Square, Trash2 } from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from '../../core/api/api.service';
import { ConversationResponse, MessageResponse } from '../../core/api/api.types';

@Component({
  selector: 'app-chat',
  imports: [FormsModule, LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="grid h-[calc(100vh-7.5rem)] grid-cols-1 gap-4 lg:grid-cols-[280px_1fr]">
      <!-- Conversation list -->
      <section
        class="flex flex-col rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] overflow-hidden"
      >
        <div class="flex items-center justify-between border-b border-[var(--tp-border)] p-3">
          <h1 class="text-sm font-semibold">Chat History</h1>
          <button
            type="button"
            (click)="createNew()"
            class="inline-flex items-center gap-1.5 rounded-lg bg-[var(--tp-accent)] px-2.5 py-1.5 text-xs font-medium text-white hover:opacity-90"
          >
            <lucide-icon [img]="MessageSquarePlusIcon" class="h-3.5 w-3.5" />
            New
          </button>
        </div>

        <div class="flex-1 overflow-y-auto p-2 space-y-1">
          @if (conversations().length === 0) {
            <p class="p-3 text-xs text-[var(--tp-text-muted)]">
              No conversations yet. Click New to start.
            </p>
          } @else {
            @for (conv of conversations(); track conv.id) {
              <div
                class="group flex items-center justify-between rounded-lg px-2.5 py-2 text-sm transition"
                [class.bg-[var(--tp-surface-elevated)]]="selectedId() === conv.id"
              >
                <button
                  type="button"
                  (click)="selectConversation(conv.id)"
                  class="flex-1 truncate text-left font-medium"
                >
                  {{ conv.title }}
                </button>
                <div class="flex items-center gap-1 opacity-80">
                  <button
                    type="button"
                    (click)="renameConv(conv)"
                    aria-label="Rename conversation"
                    class="rounded p-1 hover:bg-[var(--tp-border)]"
                  >
                    <lucide-icon [img]="PencilIcon" class="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    (click)="deleteConv(conv.id)"
                    aria-label="Delete conversation"
                    class="rounded p-1 text-red-400 hover:bg-[var(--tp-border)]"
                  >
                    <lucide-icon [img]="Trash2Icon" class="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            }
          }
        </div>
      </section>

      <!-- Active chat pane -->
      <section
        class="flex flex-col rounded-xl border border-[var(--tp-border)] bg-[var(--tp-surface)] overflow-hidden"
      >
        @if (error()) {
          <div
            role="alert"
            class="border-b border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs text-amber-300"
          >
            {{ error() }}
          </div>
        }

        @if (rateLimitWait()) {
          <div
            role="status"
            class="border-b border-blue-500/40 bg-blue-500/10 px-4 py-2 text-xs text-blue-300"
          >
            {{ rateLimitWait() }}
          </div>
        }

        <div class="flex-1 overflow-y-auto p-4 space-y-4">
          @if (!selectedId()) {
            <div class="flex h-full items-center justify-center text-sm text-[var(--tp-text-muted)]">
              Select or create a conversation to begin chatting.
            </div>
          } @else if (messages().length === 0 && !streamingText()) {
            <div class="flex h-full items-center justify-center text-sm text-[var(--tp-text-muted)]">
              Ask a question to start this conversation.
            </div>
          } @else {
            @for (msg of messages(); track msg.id) {
              <div
                class="rounded-xl border border-[var(--tp-border)] p-3.5 text-sm"
                [class.bg-[var(--tp-surface-elevated)]]="msg.role === 'user'"
              >
                <div class="mb-1 flex items-center justify-between text-xs text-[var(--tp-text-muted)]">
                  <span class="font-semibold uppercase">{{ msg.role }}</span>
                  <button
                    type="button"
                    (click)="copyText(msg.content)"
                    aria-label="Copy message"
                    class="inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:bg-[var(--tp-border)]"
                  >
                    <lucide-icon [img]="CopyIcon" class="h-3 w-3" />
                    Copy
                  </button>
                </div>
                <div class="whitespace-pre-wrap leading-relaxed">{{ msg.content }}</div>
                @if (msg.citations && msg.citations.length > 0) {
                  <div class="mt-3 border-t border-[var(--tp-border)] pt-2 space-y-1.5">
                    <p class="text-[11px] font-semibold uppercase text-[var(--tp-text-muted)]">
                      Citations
                    </p>
                    @for (cite of msg.citations; track cite.chunk_id) {
                      <div class="rounded-lg bg-[var(--tp-bg)] px-2.5 py-1.5 text-xs">
                        <div class="flex items-center justify-between font-medium">
                          <span>
                            [{{ cite.index }}] {{ cite.document_name }}
                            @if (cite.page) {
                              <span>(p. {{ cite.page }})</span>
                            }
                          </span>
                          <span class="text-[var(--tp-accent)]">{{ cite.score }}</span>
                        </div>
                        <p class="mt-0.5 text-[var(--tp-text-muted)] line-clamp-2">
                          {{ cite.excerpt }}
                        </p>
                      </div>
                    }
                  </div>
                }
              </div>
            }

            @if (streamingText()) {
              <div class="rounded-xl border border-[var(--tp-accent)]/50 p-3.5 text-sm">
                <div class="mb-1 text-xs font-semibold uppercase text-[var(--tp-accent)]">
                  ASSISTANT (streaming)
                </div>
                <div class="whitespace-pre-wrap leading-relaxed">{{ streamingText() }}</div>
              </div>
            }
          }
        </div>

        <form
          (ngSubmit)="sendMessage()"
          class="flex items-center gap-2 border-t border-[var(--tp-border)] p-3"
        >
          <input
            type="text"
            [(ngModel)]="draft"
            name="draft"
            [disabled]="!selectedId() || streaming()"
            placeholder="Ask TokenPlatter.ai..."
            class="flex-1 rounded-lg border border-[var(--tp-border)] bg-[var(--tp-bg)] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[var(--tp-accent)]"
          />
          @if (streaming()) {
            <button
              type="button"
              (click)="stopStreaming()"
              class="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-red-500"
            >
              <lucide-icon [img]="SquareIcon" class="h-4 w-4" />
              Stop
            </button>
          } @else {
            <button
              type="submit"
              [disabled]="!selectedId() || !draft.trim()"
              class="inline-flex items-center gap-1.5 rounded-lg bg-[var(--tp-accent)] px-3.5 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
            >
              <lucide-icon [img]="SendIcon" class="h-4 w-4" />
              Send
            </button>
          }
        </form>
      </section>
    </div>
  `,
})
export class ChatComponent implements OnInit {
  private readonly api = inject(ApiService);
  private abortController: AbortController | null = null;

  protected readonly MessageSquarePlusIcon = MessageSquarePlus;
  protected readonly PencilIcon = Pencil;
  protected readonly Trash2Icon = Trash2;
  protected readonly SendIcon = Send;
  protected readonly SquareIcon = Square;
  protected readonly CopyIcon = Copy;

  readonly conversations = signal<ConversationResponse[]>([]);
  readonly selectedId = signal<string | null>(null);
  readonly messages = signal<MessageResponse[]>([]);
  readonly streaming = signal(false);
  readonly streamingText = signal('');
  readonly rateLimitWait = signal<string | null>(null);
  readonly error = signal<string | null>(null);
  draft = '';

  ngOnInit(): void {
    this.loadConversations();
  }

  loadConversations(): void {
    this.api.listConversations().subscribe({
      next: (list) => {
        this.conversations.set(list);
        if (list.length > 0 && !this.selectedId()) {
          this.selectConversation(list[0].id);
        }
      },
      error: () => this.error.set('Sign in to load conversations.'),
    });
  }

  createNew(): void {
    this.error.set(null);
    this.api.createConversation('New Chat', 'knowledge').subscribe({
      next: (conv) => {
        this.conversations.update((prev) => [conv, ...prev]);
        this.selectConversation(conv.id);
      },
      error: () => this.error.set('Unable to create conversation (authentication required).'),
    });
  }

  selectConversation(id: string): void {
    this.selectedId.set(id);
    this.error.set(null);
    this.api.listMessages(id).subscribe({
      next: (msgs) => this.messages.set(msgs),
      error: () => this.error.set('Failed to load messages.'),
    });
  }

  renameConv(conv: ConversationResponse): void {
    const nextTitle = window.prompt('Rename conversation:', conv.title)?.trim();
    if (!nextTitle || nextTitle === conv.title) {
      return;
    }
    this.api.renameConversation(conv.id, nextTitle).subscribe({
      next: (updated) => {
        this.conversations.update((list) =>
          list.map((c) => (c.id === updated.id ? updated : c)),
        );
      },
      error: () => this.error.set('Failed to rename conversation.'),
    });
  }

  deleteConv(id: string): void {
    this.api.deleteConversation(id).subscribe({
      next: () => {
        this.conversations.update((list) => list.filter((c) => c.id !== id));
        if (this.selectedId() === id) {
          const remaining = this.conversations();
          if (remaining.length > 0) {
            this.selectConversation(remaining[0].id);
          } else {
            this.selectedId.set(null);
            this.messages.set([]);
          }
        }
      },
      error: () => this.error.set('Failed to delete conversation.'),
    });
  }

  async sendMessage(): Promise<void> {
    const convId = this.selectedId();
    const content = this.draft.trim();
    if (!convId || !content || this.streaming()) {
      return;
    }

    this.draft = '';
    this.error.set(null);
    this.rateLimitWait.set(null);
    this.streaming.set(true);
    this.streamingText.set('');

    this.messages.update((prev) => [
      ...prev,
      {
        id: `local-${Date.now()}`,
        conversation_id: convId,
        role: 'user',
        content,
        created_at: new Date().toISOString(),
      },
    ]);

    this.abortController = new AbortController();
    try {
      await this.api.streamMessage(convId, content, this.abortController.signal, (ev) => {
        if (ev.type === 'rate_limit_wait') {
          this.rateLimitWait.set(
            `${ev.message ?? 'Waiting for rate limit'} (reset: ${ev.reset_at ?? ''})`,
          );
        } else if (ev.type === 'token' && ev.delta) {
          this.rateLimitWait.set(null);
          this.streamingText.update((t) => t + ev.delta);
        } else if (ev.type === 'error') {
          this.error.set(ev.message ?? 'Streaming error.');
        } else if (ev.type === 'done') {
          const finalText = ev.cleaned_content ?? this.streamingText();
          if (finalText) {
            this.messages.update((prev) => [
              ...prev,
              {
                id: `assistant-${Date.now()}`,
                conversation_id: convId,
                role: 'assistant',
                content: finalText,
                citations: ev.citations ?? null,
                created_at: new Date().toISOString(),
              },
            ]);
          }
          this.streamingText.set('');
        }
      });
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        this.error.set('Failed to stream response.');
      }
    } finally {
      this.streaming.set(false);
      this.abortController = null;
    }
  }

  stopStreaming(): void {
    this.abortController?.abort();
    this.streaming.set(false);
  }

  copyText(text: string): void {
    void navigator.clipboard?.writeText(text);
  }
}

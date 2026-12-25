import { DOCUMENT } from '@angular/common';
import { Injectable, inject, signal } from '@angular/core';

export type ThemeMode = 'dark' | 'light';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly doc = inject(DOCUMENT);
  readonly theme = signal<ThemeMode>('dark');

  constructor() {
    const saved = this.getStoredTheme();
    this.applyTheme(saved);
  }

  toggle(): void {
    const next: ThemeMode = this.theme() === 'dark' ? 'light' : 'dark';
    this.applyTheme(next);
  }

  private applyTheme(mode: ThemeMode): void {
    this.theme.set(mode);
    const root = this.doc.documentElement;
    if (mode === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem('tp-theme', mode);
    } catch {
      // Ignore storage errors in restricted contexts.
    }
  }

  private getStoredTheme(): ThemeMode {
    try {
      const val = localStorage.getItem('tp-theme');
      return val === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  }
}

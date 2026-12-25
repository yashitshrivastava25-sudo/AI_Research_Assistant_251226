import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import {
  BookOpen,
  Bot,
  Compass,
  FileBarChart2,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Settings,
  Sparkles,
  Sun,
  X,
} from 'lucide-angular';
import { LucideAngularModule } from 'lucide-angular';

import { ApiService } from './core/api/api.service';
import { AuthService } from './core/auth/auth.service';
import { ThemeService } from './core/theme/theme.service';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, LucideAngularModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './app.html',
})
export class App implements OnInit {
  private readonly api = inject(ApiService);
  protected readonly themeService = inject(ThemeService);
  protected readonly auth = inject(AuthService);

  ngOnInit(): void {
    this.api.getHealth().subscribe({
      next: (h) => this.auth.setDevBypass(Boolean(h.dev_auth_bypass)),
      error: () => {
        // Ignore if backend is offline.
      },
    });
  }

  protected readonly sidebarOpen = signal(false);

  protected readonly SparklesIcon = Sparkles;
  protected readonly LayoutDashboardIcon = LayoutDashboard;
  protected readonly CompassIcon = Compass;
  protected readonly BookOpenIcon = BookOpen;
  protected readonly BotIcon = Bot;
  protected readonly FileBarChart2Icon = FileBarChart2;
  protected readonly MessageSquareIcon = MessageSquare;
  protected readonly SettingsIcon = Settings;
  protected readonly SunIcon = Sun;
  protected readonly MoonIcon = Moon;
  protected readonly LogInIcon = LogIn;
  protected readonly LogOutIcon = LogOut;
  protected readonly MenuIcon = Menu;
  protected readonly XIcon = X;

  toggleSidebar(): void {
    this.sidebarOpen.update((v) => !v);
  }

  closeSidebar(): void {
    this.sidebarOpen.set(false);
  }
}

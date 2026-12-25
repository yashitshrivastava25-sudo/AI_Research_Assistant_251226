import { Injectable, computed, signal } from '@angular/core';
import { FirebaseApp, getApps, initializeApp } from 'firebase/app';
import {
  Auth,
  GoogleAuthProvider,
  User,
  getAuth,
  onAuthStateChanged,
  signInWithPopup,
  signOut,
} from 'firebase/auth';

import { environment } from '../../../environments/environment';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private auth: Auth | null = null;
  private readonly currentUser = signal<User | null>(null);
  private readonly tokenSignal = signal<string | null>(null);
  private readonly errorSignal = signal<string | null>(null);
  private readonly devBypassSignal = signal<boolean>(false);

  readonly user = this.currentUser.asReadonly();
  readonly idToken = this.tokenSignal.asReadonly();
  readonly authError = this.errorSignal.asReadonly();
  readonly devBypassEnabled = this.devBypassSignal.asReadonly();
  readonly isConfigured = computed(
    () =>
      Boolean(environment.firebase.apiKey) &&
      Boolean(environment.firebase.authDomain) &&
      Boolean(environment.firebase.projectId),
  );
  readonly isAuthenticated = computed(
    () => Boolean(this.currentUser()) || this.devBypassSignal(),
  );

  constructor() {
    if (this.isConfigured()) {
      const app: FirebaseApp =
        getApps().length > 0 ? getApps()[0] : initializeApp(environment.firebase);
      this.auth = getAuth(app);
      onAuthStateChanged(this.auth, async (user) => {
        this.currentUser.set(user);
        if (user) {
          const token = await user.getIdToken();
          this.tokenSignal.set(token);
        } else {
          this.tokenSignal.set(null);
        }
      });
    }
  }

  setDevBypass(enabled: boolean): void {
    this.devBypassSignal.set(enabled);
    if (enabled) {
      this.errorSignal.set(null);
    }
  }

  async signInWithGoogle(): Promise<void> {
    if (!this.auth) {
      this.errorSignal.set(
        'Unavailable: configure Firebase web settings in src/environments/environment.ts.',
      );
      return;
    }
    this.errorSignal.set(null);
    try {
      const provider = new GoogleAuthProvider();
      const result = await signInWithPopup(this.auth, provider);
      const token = await result.user.getIdToken();
      this.tokenSignal.set(token);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Sign-in failed.';
      this.errorSignal.set(message);
    }
  }

  async signOutUser(): Promise<void> {
    if (!this.auth) {
      return;
    }
    await signOut(this.auth);
    this.tokenSignal.set(null);
  }
}

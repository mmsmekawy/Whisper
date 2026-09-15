import { Injectable, signal, effect } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class ThemeService {
  private readonly THEME_KEY = 'endosight-theme';
  
  // Using an Angular Signal for reactive theme state globally
  readonly isDarkMode = signal<boolean>(this.getInitialTheme());

  constructor() {
    // Automatically apply the dark class to the root document body whenever the signal changes
    effect(() => {
      const dark = this.isDarkMode();
      if (dark) {
        document.body.classList.add('dark');
        localStorage.setItem(this.THEME_KEY, 'dark');
      } else {
        document.body.classList.remove('dark');
        localStorage.setItem(this.THEME_KEY, 'light');
      }
    });
  }

  private getInitialTheme(): boolean {
    const saved = localStorage.getItem(this.THEME_KEY);
    if (saved === 'dark') return true;
    if (saved === 'light') return false;
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  }

  toggleTheme(): void {
    this.isDarkMode.update(current => !current);
  }
}
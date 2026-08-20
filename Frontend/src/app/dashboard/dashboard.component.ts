import { Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { ThemeService } from '../services/theme.service';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.css'
})
export class DashboardComponent {
  private router = inject(Router);
  protected themeService = inject(ThemeService);

  toggleDarkMode(): void {
    this.themeService.toggleTheme();
  }

  goToUploadVideo(): void {
    this.router.navigate(['/upload-video']);
  }

  goToUploadImage(): void {
    this.router.navigate(['/upload-image']);
  }

  goToLiveStream(): void {
    this.router.navigate(['/live-stream']);
  }

  goToReview(): void {
    this.router.navigate(['/review']);
  }

  // NEW
  goToReport(): void {
    this.router.navigate(['/report']);
  }
}
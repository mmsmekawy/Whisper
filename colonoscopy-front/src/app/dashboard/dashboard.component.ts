import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.css'
})
export class DashboardComponent implements OnInit {

  isDarkMode = false;
  mouseX = 0;
  mouseY = 0;
  glowVisible = false;

  constructor(private router: Router) {}

  ngOnInit(): void {
    const saved = localStorage.getItem('endosight-theme');
    if (saved === 'dark') {
      this.isDarkMode = true;
    } else if (saved === 'light') {
      this.isDarkMode = false;
    } else {
      this.isDarkMode = window.matchMedia('(prefers-color-scheme: dark)').matches;
    }
  }

  toggleDarkMode(): void {
    this.isDarkMode = !this.isDarkMode;
    localStorage.setItem('endosight-theme', this.isDarkMode ? 'dark' : 'light');
  }

  onMouseMove(event: MouseEvent): void {
    this.mouseX = event.clientX;
    this.mouseY = event.clientY;
    this.glowVisible = true;
  }

  onMouseLeave(): void {
    this.glowVisible = false;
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
}
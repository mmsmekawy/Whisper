import { Component } from '@angular/core';
import { Router } from '@angular/router';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.css'
})
export class DashboardComponent {

  constructor(private router: Router) {}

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
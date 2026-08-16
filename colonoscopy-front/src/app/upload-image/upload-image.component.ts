import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ApiService, ImageDetectionResult } from '../services/api.service';

@Component({
  selector: 'app-upload-image',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './upload-image.component.html',
  styleUrl: './upload-image.component.css'
})
export class UploadImageComponent {

  currentFile: File | null = null;

  previewUrl: string | null = null;

  originalImage: string | null = null;
  coloredImage: string | null = null;

  detectionCount = 0;

  loading = false;
  showPreview = false;
  showResult = false;

  errorMessage = '';

  sliderPosition = 90;

  constructor(private api: ApiService) {}

  selectFile(event: Event): void {

    const input = event.target as HTMLInputElement;

    if (!input.files || input.files.length === 0) {
      return;
    }

    const file = input.files[0];

    if (!file.type.startsWith('image/')) {
      return;
    }

    this.currentFile = file;

    this.previewUrl = URL.createObjectURL(file);

    this.showPreview = true;
    this.showResult = false;
    this.errorMessage = '';
  }

  processImage(): void {

    if (!this.currentFile) {
      return;
    }

    this.loading = true;
    this.showPreview = false;
    this.showResult = false;
    this.errorMessage = '';

    this.api.processImage(this.currentFile)
      .subscribe({

        next: (result: ImageDetectionResult) => {

          this.loading = false;

          if (!result.success) {
            this.errorMessage =
              result.error || 'Processing failed';

            return;
          }

          if (
            !result.original_image ||
            !result.colored_image
          ) {
            this.errorMessage =
              'Backend did not return image data.';

            return;
          }

          this.originalImage =
            `data:image/jpeg;base64,${result.original_image}`;

          this.coloredImage =
            `data:image/jpeg;base64,${result.colored_image}`;

          this.detectionCount =
            result.detection_count;

          this.sliderPosition = 90;

          this.showResult = true;
        },

        error: (error) => {

          this.loading = false;

          this.errorMessage =
            error.error?.error ||
            error.message ||
            'Could not connect to backend.';
        }
      });
  }

  reset(): void {

    this.currentFile = null;
    this.previewUrl = null;

    this.originalImage = null;
    this.coloredImage = null;

    this.detectionCount = 0;

    this.loading = false;
    this.showPreview = false;
    this.showResult = false;

    this.errorMessage = '';
  }

  moveSlider(event: MouseEvent): void {

    const element =
      event.currentTarget as HTMLElement;

    const rect =
      element.getBoundingClientRect();

    let percentage =
      ((event.clientX - rect.left) / rect.width) * 100;

    percentage =
      Math.max(0, Math.min(100, percentage));

    this.sliderPosition = percentage;
  }

  getSliderClip(): string {

    return `inset(0 ${100 - this.sliderPosition}% 0 0)`;
  }
}
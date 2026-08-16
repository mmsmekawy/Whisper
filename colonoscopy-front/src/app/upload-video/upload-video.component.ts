import {
  Component,
  ElementRef,
  ViewChild,
  OnDestroy
} from '@angular/core';

import { CommonModule } from '@angular/common';

import {
  ApiService
} from '../services/api.service';

interface DetectionResult {
  success: boolean;
  detection_count: number;
  original_image?: string;
  colored_image?: string;
  error?: string;
}

interface Detection {
  timestamp: number;
  count: number;
  originalImage: string;
  coloredImage: string;
}

@Component({
  selector: 'app-upload-video',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './upload-video.component.html',
  styleUrl: './upload-video.component.css'
})
export class UploadVideoComponent
  implements OnDestroy {

  @ViewChild('videoPreview')
  videoPreview!: ElementRef<HTMLVideoElement>;

  @ViewChild('videoCanvas')
  videoCanvas!: ElementRef<HTMLCanvasElement>;

  currentFile: File | null = null;

  videoUrl: string | null = null;

  detections: Detection[] = [];

  processing = false;

  converting = false;

  errorMessage = '';

  private intervalId: any = null;

  private frameInFlight = false;

  private readonly FRAME_INTERVAL = 1000;

  constructor(
    private api: ApiService
  ) {}

  selectVideo(event: Event): void {

    const input =
      event.target as HTMLInputElement;

    if (!input.files?.length) {
      return;
    }

    const file = input.files[0];

    if (!file.type.startsWith('video/')) {
      alert('Please select a valid video file.');
      return;
    }

    this.currentFile = file;

    this.detections = [];

    this.errorMessage = '';

    this.stopProcessing();

    const video =
      this.videoPreview.nativeElement;

    const canPlay =
      ['video/mp4', 'video/webm', 'video/ogg']
        .includes(file.type) &&
      video.canPlayType(file.type) !== '';

    if (canPlay) {

      this.videoUrl =
        URL.createObjectURL(file);

    } else {

      this.convertVideo(file);
    }
  }

  private convertVideo(file: File): void {

    this.converting = true;

    this.api.convertVideo(file)
      .subscribe({

        next: (result) => {

          this.converting = false;

          if (!result.success) {

            this.errorMessage =
              result.error ||
              'Video conversion failed.';

            return;
          }

          this.videoUrl =
            result.stream_url;
        },

        error: (error) => {

          this.converting = false;

          this.errorMessage =
            error.error?.error ||
            error.message ||
            'Could not prepare this video for playback.';
        }
      });
  }

  onVideoPlay(): void {

    if (!this.currentFile) {
      return;
    }

    if (this.processing) {
      return;
    }

    this.processing = true;

    this.processFrame();

    this.intervalId =
      setInterval(
        () => this.processFrame(),
        this.FRAME_INTERVAL
      );
  }

  onVideoPause(): void {
    this.stopProcessing();
  }

  onVideoEnded(): void {
    this.stopProcessing();
  }

  private stopProcessing(): void {

    this.processing = false;

    if (this.intervalId) {

      clearInterval(this.intervalId);

      this.intervalId = null;
    }
  }

  private async processFrame(): Promise<void> {

    if (this.frameInFlight) {
      return;
    }

    const video =
      this.videoPreview.nativeElement;

    if (
      !video.videoWidth ||
      !video.videoHeight
    ) {
      return;
    }

    this.frameInFlight = true;

    const timestamp =
      video.currentTime;

    try {

      const blob =
        await this.captureFrame();

      if (!blob) {
        return;
      }

      const result =
        await this.api
          .processImage(blob)
          .toPromise();

      if (
        result?.success &&
        result.detection_count > 0
      ) {

        this.addDetection(
          result,
          timestamp
        );
      }

    } catch (error) {

      console.error(
        'Frame processing error:',
        error
      );

    } finally {

      this.frameInFlight = false;
    }
  }

  private captureFrame(): Promise<Blob | null> {

    return new Promise(resolve => {

      const video =
        this.videoPreview.nativeElement;

      const canvas =
        this.videoCanvas.nativeElement;

      canvas.width =
        video.videoWidth;

      canvas.height =
        video.videoHeight;

      const context =
        canvas.getContext('2d');

      if (!context) {
        resolve(null);
        return;
      }

      context.drawImage(
        video,
        0,
        0,
        canvas.width,
        canvas.height
      );

      canvas.toBlob(
        blob => resolve(blob),
        'image/jpeg',
        0.70
      );
    });
  }

  private addDetection(
    result: DetectionResult,
    timestamp: number
  ): void {

    if (
      !result.original_image ||
      !result.colored_image
    ) {
      return;
    }

    this.detections.unshift({

      timestamp,

      count:
        result.detection_count,

      originalImage:
        `data:image/jpeg;base64,${result.original_image}`,

      coloredImage:
        `data:image/jpeg;base64,${result.colored_image}`
    });
  }

  jumpToDetection(
    detection: Detection
  ): void {

    const video =
      this.videoPreview.nativeElement;

    video.pause();

    video.currentTime =
      detection.timestamp;

    video.scrollIntoView({
      behavior: 'smooth',
      block: 'center'
    });
  }

  formatTime(seconds: number): string {

    const minutes =
      Math.floor(seconds / 60);

    const secs =
      Math.floor(seconds % 60);

    return `${minutes}:${secs
      .toString()
      .padStart(2, '0')}`;
  }

  clearResults(): void {
    this.detections = [];
  }

  changeVideo(input: HTMLInputElement): void {
    input.click();
  }

  ngOnDestroy(): void {

    this.stopProcessing();

    if (this.videoUrl) {
      URL.revokeObjectURL(this.videoUrl);
    }
  }
}
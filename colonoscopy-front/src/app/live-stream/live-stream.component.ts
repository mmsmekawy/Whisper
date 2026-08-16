import { Component, ElementRef, OnDestroy, ViewChild } from '@angular/core';
import { ApiService } from '../services/api.service';

@Component({
  selector: 'app-live-stream',
  standalone: true,
  templateUrl: './live-stream.component.html',
  styleUrl: './live-stream.component.css'
})
export class LiveStreamComponent implements OnDestroy {

  @ViewChild('videoElement')
  videoElement!: ElementRef<HTMLVideoElement>;

  @ViewChild('canvas')
  canvas!: ElementRef<HTMLCanvasElement>;

  stream: MediaStream | null = null;

  isStreaming = false;
  isProcessing = false;

  detectionCount = 0;

  results: any[] = [];

  private processingInterval: any = null;

  constructor(private api: ApiService) {}

  async startCamera(): Promise<void> {

    try {

      this.stream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: false
      });

      this.videoElement.nativeElement.srcObject =
        this.stream;

      this.isStreaming = true;

      this.startProcessing();

    } catch (error) {

      console.error(error);

      alert(
        'Could not access the camera. Please allow camera permission.'
      );
    }
  }

  stopCamera(): void {

    this.stopProcessing();

    if (this.stream) {

      this.stream.getTracks().forEach(track => {
        track.stop();
      });

      this.stream = null;
    }

    this.videoElement.nativeElement.srcObject = null;

    this.isStreaming = false;
  }

  startProcessing(): void {

    if (this.processingInterval) {
      return;
    }

    this.processingInterval = setInterval(() => {
      this.processFrame();
    }, 1000);
  }

  stopProcessing(): void {

    if (this.processingInterval) {

      clearInterval(this.processingInterval);

      this.processingInterval = null;
    }
  }

  processFrame(): void {

    if (!this.isStreaming || this.isProcessing) {
      return;
    }

    const video =
      this.videoElement.nativeElement;

    const canvas =
      this.canvas.nativeElement;

    if (
      video.videoWidth === 0 ||
      video.videoHeight === 0
    ) {
      return;
    }

    this.isProcessing = true;

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const ctx = canvas.getContext('2d');

    if (!ctx) {
      this.isProcessing = false;
      return;
    }

    ctx.drawImage(
      video,
      0,
      0,
      canvas.width,
      canvas.height
    );

    canvas.toBlob((blob) => {

      if (!blob) {
        this.isProcessing = false;
        return;
      }

      this.api.processImage(blob).subscribe({

        next: (result) => {

          if (
            result.success &&
            result.detection_count > 0
          ) {

            this.detectionCount =
              result.detection_count;

            this.results.unshift(result);
          }

          this.isProcessing = false;
        },

        error: (error) => {

          console.error(
            'Frame processing error:',
            error
          );

          this.isProcessing = false;
        }

      });

    }, 'image/jpeg', 0.70);
  }

  clearResults(): void {
    this.results = [];
    this.detectionCount = 0;
  }

  ngOnDestroy(): void {

    this.stopCamera();
    this.stopProcessing();
  }
}
import {
  Component,
  ElementRef,
  ViewChild,
  OnDestroy,
  ChangeDetectorRef
} from '@angular/core';

import { CommonModule } from '@angular/common';

import { ApiService } from '../services/api.service';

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
  sliderPosition: number;
}

@Component({
  selector: 'app-upload-video',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './upload-video.component.html',
  styleUrl: './upload-video.component.css'
})
export class UploadVideoComponent implements OnDestroy {

  @ViewChild('videoPreview')
  videoPreview?: ElementRef<HTMLVideoElement>;

  @ViewChild('videoCanvas')
  videoCanvas!: ElementRef<HTMLCanvasElement>;

  currentFile: File | null = null;

  videoUrl: string | null = null;

  detections: Detection[] = [];

  processing = false;

  converting = false;

  errorMessage = '';

  private intervalId: ReturnType<typeof setInterval> | null = null;

  private frameInFlight = false;

  private readonly FRAME_INTERVAL = 1000;

  constructor(
    private api: ApiService,
    private cdr: ChangeDetectorRef

  ) {}

  // ============================================================
  // SELECT VIDEO
  // ============================================================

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

    /*
     * IMPORTANT:
     *
     * Do NOT access this.videoPreview here.
     *
     * The <video> element has *ngIf="videoUrl && !converting",
     * so it does not exist yet when the user selects the file.
     */

    const canPlay =
      ['video/mp4', 'video/webm', 'video/ogg']
        .includes(file.type);

    if (canPlay) {

      // Release previous object URL
      if (
        this.videoUrl &&
        this.videoUrl.startsWith('blob:')
      ) {
        URL.revokeObjectURL(this.videoUrl);
      }

      this.videoUrl =
        URL.createObjectURL(file);

    } else {

      this.convertVideo(file);
    }
  }

  // ============================================================
  // CONVERT VIDEO
  // ============================================================

  
private convertVideo(file: File): void {

  this.converting = true;
  this.videoUrl = null;
  this.errorMessage = '';

  this.api.convertVideo(file).subscribe({

    next: (result) => {

      console.log('Conversion result:', result);

      if (!result.success || !result.stream_url) {

        this.converting = false;

        this.errorMessage =
          result.error ||
          'Video conversion failed.';

        return;
      }

      const url =
        this.api.getVideoUrl(result.stream_url);

      console.log('Setting video URL:', url);

      this.videoUrl = url;
      this.converting = false;

      // IMPORTANT:
      // Force Angular to create the <video> element
      // because it is inside *ngIf.
      this.cdr.detectChanges();

      console.log(
        'Video element after detectChanges:',
        this.videoPreview?.nativeElement
      );

      const video =
        this.videoPreview?.nativeElement;

      if (!video) {
        console.error(
          'VIDEO ELEMENT STILL DOES NOT EXIST'
        );
        return;
      }

      // Explicitly tell the browser to load the URL
      video.src = url;
      video.load();

      console.log(
        'Video src:',
        video.src
      );
    },

    error: (error) => {

      this.converting = false;

      this.errorMessage =
        error.error?.error ||
        error.message ||
        'Could not prepare this video for playback.';

      console.error(
        'Video conversion error:',
        error
      );
    }

  });
}
onVideoLoaded(): void {

  const video =
    this.videoPreview?.nativeElement;

  if (!video) {
    console.error('Video element is not available.');
    return;
  }

  console.log('VIDEO LOADED');

  console.log('Video URL:', video.src);

  console.log(
    'Video dimensions:',
    video.videoWidth,
    'x',
    video.videoHeight
  );

  console.log(
    'Duration:',
    video.duration
  );

  video.play().catch(error => {

    console.warn(
      'Autoplay blocked. Press Play manually.',
      error
    );

  });
}
onVideoError(): void {

  const video =
    this.videoPreview?.nativeElement;

  console.error(
    'VIDEO ERROR:',
    video?.error
  );

  if (video?.error) {
    console.error(
      'Error code:',
      video.error.code
    );

    console.error(
      'Error message:',
      video.error.message
    );
  }
}
  // ============================================================
  // VIDEO PLAY
  // ============================================================

  onVideoPlay(): void {

    const video =
      this.videoPreview?.nativeElement;

    if (!video) {
      return;
    }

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

  // ============================================================
  // VIDEO PAUSE
  // ============================================================

  onVideoPause(): void {

    this.stopProcessing();
  }

  // ============================================================
  // VIDEO ENDED
  // ============================================================

  onVideoEnded(): void {

    this.stopProcessing();
  }

  // ============================================================
  // STOP PROCESSING
  // ============================================================

  private stopProcessing(): void {

    this.processing = false;

    if (this.intervalId !== null) {

      clearInterval(this.intervalId);

      this.intervalId = null;
    }
  }

  // ============================================================
  // PROCESS FRAME
  // ============================================================

  private async processFrame(): Promise<void> {

    if (this.frameInFlight) {
      return;
    }

    const video =
      this.videoPreview?.nativeElement;

    if (!video) {
      return;
    }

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

  // ============================================================
  // CAPTURE FRAME
  // ============================================================

  private captureFrame(): Promise<Blob | null> {

    return new Promise(resolve => {

      const video =
        this.videoPreview?.nativeElement;

      const canvas =
        this.videoCanvas?.nativeElement;

      if (!video || !canvas) {

        resolve(null);

        return;
      }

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

  // ============================================================
  // ADD DETECTION
  // ============================================================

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

  // ============================================================
  // JUMP TO DETECTION
  // ============================================================

  jumpToDetection(
    detection: Detection
  ): void {

    const video =
      this.videoPreview?.nativeElement;

    if (!video) {
      return;
    }

    video.pause();

    video.currentTime =
      detection.timestamp;

    video.scrollIntoView({
      behavior: 'smooth',
      block: 'center'
    });
  }

  // ============================================================
  // FORMAT TIME
  // ============================================================

  formatTime(seconds: number): string {

    const minutes =
      Math.floor(seconds / 60);

    const secs =
      Math.floor(seconds % 60);

    return `${minutes}:${secs
      .toString()
      .padStart(2, '0')}`;
  }

  // ============================================================
  // CLEAR RESULTS
  // ============================================================

  clearResults(): void {

    this.detections = [];
  }

  // ============================================================
  // CHANGE VIDEO
  // ============================================================

  changeVideo(
    input: HTMLInputElement
  ): void {

    this.stopProcessing();

    input.value = '';

    input.click();
  }

  // ============================================================
  // DESTROY
  // ============================================================

  ngOnDestroy(): void {

    this.stopProcessing();

    if (
      this.videoUrl &&
      this.videoUrl.startsWith('blob:')
    ) {

      URL.revokeObjectURL(
        this.videoUrl
      );
    }
  }
}
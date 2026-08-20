import { Component, ElementRef, ViewChild, AfterViewInit, OnDestroy, ViewEncapsulation } from '@angular/core';
import { RouterLink } from '@angular/router';
/**
 * Ported 1:1 from the original inline <script> ComparisonSlider class.
 * It still builds its DOM manually (not via Angular templates) because
 * it's instantiated dynamically per detection result, exactly like the
 * original vanilla JS version.
 */
class ComparisonSlider {
  container: HTMLElement;
  originalImg!: HTMLImageElement;
  coloredWrapper!: HTMLDivElement;
  coloredImg!: HTMLImageElement;
  divider!: HTMLDivElement;

  private _dragging = false;
  private _percent: number;

  constructor(container: HTMLElement, originalSrc: string, coloredSrc: string, startPercent = 90) {
    this.container = container;
    this.container.classList.add('cs-container');
    this.container.innerHTML = '';

    // Base layer: Original unprocessed image
    this.originalImg = document.createElement('img');
    this.originalImg.src = originalSrc;
    this.originalImg.className = 'cs-image cs-original';
    this.originalImg.draggable = false;

    // Overlay layer: Colored/annotated diagnosis image
    this.coloredWrapper = document.createElement('div');
    this.coloredWrapper.className = 'cs-colored-wrapper';

    this.coloredImg = document.createElement('img');
    this.coloredImg.src = coloredSrc;
    this.coloredImg.className = 'cs-image cs-colored';
    this.coloredImg.draggable = false;

    this.coloredWrapper.appendChild(this.coloredImg);

    // Simple line divider
    this.divider = document.createElement('div');
    this.divider.className = 'cs-divider';

    this.container.appendChild(this.originalImg);
    this.container.appendChild(this.coloredWrapper);
    this.container.appendChild(this.divider);

    this._percent = startPercent;

    this._onPointerDown = this._onPointerDown.bind(this);
    this._onPointerMove = this._onPointerMove.bind(this);
    this._onPointerUp = this._onPointerUp.bind(this);

    this.container.addEventListener('mousedown', this._onPointerDown);
    this.container.addEventListener('touchstart', this._onPointerDown, { passive: false });

    window.addEventListener('mousemove', this._onPointerMove);
    window.addEventListener('touchmove', this._onPointerMove, { passive: false });
    window.addEventListener('mouseup', this._onPointerUp);
    window.addEventListener('touchend', this._onPointerUp);

    this.originalImg.addEventListener('load', () => this._setPercent(this._percent));
    if (this.originalImg.complete) this._setPercent(this._percent);
  }

  private _onPointerDown(e: MouseEvent | TouchEvent) {
    this._dragging = true;
    this._movePointer(e);
    e.preventDefault();
  }

  private _onPointerMove(e: MouseEvent | TouchEvent) {
    if (!this._dragging) return;
    this._movePointer(e);
    e.preventDefault();
  }

  private _onPointerUp() {
    this._dragging = false;
  }

  private _movePointer(e: MouseEvent | TouchEvent) {
    const rect = this.container.getBoundingClientRect();
    const clientX = (e as TouchEvent).touches
      ? (e as TouchEvent).touches[0].clientX
      : (e as MouseEvent).clientX;
    let percent = ((clientX - rect.left) / rect.width) * 100;
    percent = Math.max(0, Math.min(100, percent));
    this._setPercent(percent);
  }

  private _setPercent(percent: number) {
    this._percent = percent;
    this.coloredWrapper.style.clipPath = `inset(0 ${100 - percent}% 0 0)`;
    this.divider.style.left = `${percent}%`;
  }

  update(originalSrc: string, coloredSrc: string) {
    this.originalImg.src = originalSrc;
    this.coloredImg.src = coloredSrc;
    this._setPercent(90);
  }
}

@Component({
  selector: 'app-upload-video',
  templateUrl: './upload-video.component.html',
  imports: [RouterLink],
  styleUrls: ['./upload-video.component.css'],
  encapsulation: ViewEncapsulation.None
})
export class UploadVideoComponent implements AfterViewInit, OnDestroy {
  @ViewChild('videoFileInput') videoFileInputRef!: ElementRef<HTMLInputElement>;
  @ViewChild('videoPreview') videoPreviewRef!: ElementRef<HTMLVideoElement>;
  @ViewChild('uploadBtn') uploadBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('changeVideoBtn') changeVideoBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('videoCanvas') videoCanvasRef!: ElementRef<HTMLCanvasElement>;
  @ViewChild('processingStatus') processingStatusRef!: ElementRef<HTMLDivElement>;
  @ViewChild('detectionResults') detectionResultsRef!: ElementRef<HTMLDivElement>;
  @ViewChild('convertingContainer') convertingContainerRef!: ElementRef<HTMLDivElement>;
  @ViewChild('clearResultsBtn') clearResultsBtnRef!: ElementRef<HTMLButtonElement>;

  private currentFile: File | null = null;
  private processingInterval: ReturnType<typeof setInterval> | null = null;
  private isProcessing = false;
  private frameInFlight = false;

  private readonly FRAME_INTERVAL_MS = 1000;
  private readonly NATIVELY_PLAYABLE = ['video/mp4', 'video/webm', 'video/ogg'];
  private readonly API_BASE = 'http://localhost:8000';

  ngAfterViewInit(): void {
    const uploadBtn = this.uploadBtnRef.nativeElement;
    const changeVideoBtn = this.changeVideoBtnRef.nativeElement;
    const videoFileInput = this.videoFileInputRef.nativeElement;
    const videoPreview = this.videoPreviewRef.nativeElement;
    const clearResultsBtn = this.clearResultsBtnRef.nativeElement;

    uploadBtn.addEventListener('click', () => videoFileInput.click());
    changeVideoBtn.addEventListener('click', () => videoFileInput.click());

    videoFileInput.addEventListener('change', (event: Event) => this.onFileChange(event));

    videoPreview.addEventListener('error', () => this.onVideoError());
    videoPreview.addEventListener('play', () => this.startFrameProcessing());
    videoPreview.addEventListener('pause', () => this.stopFrameProcessing());
    videoPreview.addEventListener('ended', () => this.stopFrameProcessing());

    clearResultsBtn.addEventListener('click', () => this.clearAllResults());
  }

  ngOnDestroy(): void {
    this.stopFrameProcessing();
  }

  private async onFileChange(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files ? input.files[0] : null;

    if (!file || !file.type.startsWith('video/')) {
      alert('Please select a valid video file.');
      return;
    }

    this.currentFile = file;
    this.stopFrameProcessing();
    this.clearAllResults();

    this.uploadBtnRef.nativeElement.style.display = 'none';
    this.changeVideoBtnRef.nativeElement.style.display = 'block';

    const videoPreview = this.videoPreviewRef.nativeElement;
    const canPlayNatively =
      this.NATIVELY_PLAYABLE.includes(file.type) && videoPreview.canPlayType(file.type) !== '';

    if (canPlayNatively) {
      this.playFile(file);
    } else {
      await this.convertAndPlay(file);
    }
  }

  private playFile(fileOrUrl: File | string): void {
    const videoPreview = this.videoPreviewRef.nativeElement;
    this.convertingContainerRef.nativeElement.style.display = 'none';

    // Needed so frames from a cross-origin video (backend on :5000, app on :4200)
    // can be drawn to <canvas> and read back via toBlob() without a
    // "Tainted canvases may not be exported" SecurityError.
    videoPreview.crossOrigin = 'anonymous';

    if (typeof fileOrUrl === 'string') {
      videoPreview.src = fileOrUrl;
    } else {
      videoPreview.src = URL.createObjectURL(fileOrUrl);
    }

    videoPreview.load();
    videoPreview.style.display = 'block';
    videoPreview.play().catch((err) => {
      console.warn('Autoplay was blocked, press play manually:', err);
    });
  }

  private async convertAndPlay(file: File): Promise<void> {
    const videoPreview = this.videoPreviewRef.nativeElement;
    const convertingContainer = this.convertingContainerRef.nativeElement;
    const detectionResults = this.detectionResultsRef.nativeElement;

    videoPreview.style.display = 'none';
    convertingContainer.style.display = 'flex';

    try {
      const formData = new FormData();
      formData.append('video', file);

      const response = await fetch(`${this.API_BASE}/api/convert-video`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json();

      if (!result.success) {
        throw new Error(result.error || 'Conversion failed');
      }

      // Stream converted file via endpoint rather than loading base64 blob into memory
      convertingContainer.style.display = 'none';
      // stream_url from the backend is a relative path (e.g. /api/stream-video/xyz.mp4);
      // resolve it against the backend origin, not Angular's.
      this.playFile(`${this.API_BASE}${result.stream_url}`);
    } catch (error: any) {
      console.error('Error converting video:', error);
      convertingContainer.style.display = 'none';
      detectionResults.innerHTML = `<div class="error-message">Could not prepare this video for playback: ${error.message}</div>`;
    }
  }

  private onVideoError(): void {
    const videoPreview = this.videoPreviewRef.nativeElement;
    const err = videoPreview.error;
    if (!err) return;

    const messages: { [key: number]: string } = {
      1: 'Video loading was aborted.',
      2: 'A network error prevented the video from loading.',
      3: 'The video could not be decoded (corrupt file or unsupported codec).',
      4: 'This video format/codec is not supported by your browser.'
    };
    const message = messages[err.code] || 'Unknown video error.';
    this.detectionResultsRef.nativeElement.innerHTML = `<div class="error-message">${message}</div>`;
  }

  private startFrameProcessing(): void {
    if (this.isProcessing || !this.currentFile) return;
    this.isProcessing = true;
    this.processingStatusRef.nativeElement.style.display = 'block';
    this.processFrame();
    this.processingInterval = setInterval(() => this.processFrame(), this.FRAME_INTERVAL_MS);
  }

  private stopFrameProcessing(): void {
    this.isProcessing = false;
    if (this.processingStatusRef) {
      this.processingStatusRef.nativeElement.style.display = 'none';
    }
    if (this.processingInterval) {
      clearInterval(this.processingInterval);
      this.processingInterval = null;
    }
  }

  private captureFrame(): Promise<Blob | null> {
    const videoPreview = this.videoPreviewRef.nativeElement;
    const videoCanvas = this.videoCanvasRef.nativeElement;

    if (!videoPreview.videoWidth || !videoPreview.videoHeight) {
      return Promise.resolve(null);
    }

    const ctx = videoCanvas.getContext('2d');
    videoCanvas.width = videoPreview.videoWidth;
    videoCanvas.height = videoPreview.videoHeight;
    ctx!.drawImage(videoPreview, 0, 0, videoCanvas.width, videoCanvas.height);

    // Slightly lower quality (0.70) speeds up frame uploads without losing polyp detection clarity
    return new Promise((resolve) => videoCanvas.toBlob(resolve, 'image/jpeg', 0.70));
  }

  private async processFrame(): Promise<void> {
    if (this.frameInFlight) return;
    this.frameInFlight = true;

    const videoPreview = this.videoPreviewRef.nativeElement;
    const captureTimestamp = videoPreview.currentTime;

    try {
      const frameBlob = await this.captureFrame();
      if (!frameBlob) return;

      const formData = new FormData();
      formData.append('image', frameBlob, 'frame.jpg');

      const response = await fetch(`${this.API_BASE}/api/process-image`, {
        method: 'POST',
        body: formData
      });

      if (!response.ok) {
        throw new Error(`Server responded with ${response.status}`);
      }

      const result = await response.json();

      if (result.success && result.detection_count > 0) {
        this.addDetectionResult(result, captureTimestamp);
      } else if (!result.success) {
        console.error('Frame processing error:', result.error);
      }
    } catch (error) {
      console.error('Error processing frame:', error);
    } finally {
      this.frameInFlight = false;
    }
  }

  private addDetectionResult(result: any, timestamp: number): void {
    const detectionResults = this.detectionResultsRef.nativeElement;
    const videoPreview = this.videoPreviewRef.nativeElement;

    const resultDiv = document.createElement('div');
    resultDiv.style.cssText = `
            background: #f8f9fa;
            border: 2px solid #ff4444;
            border-radius: 12px;
            padding: 15px;
            margin-bottom: 15px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            cursor: pointer;
            transition: transform 0.2s, box-shadow 0.2s;
        `;

    resultDiv.addEventListener('mouseenter', () => {
      resultDiv.style.transform = 'translateY(-2px)';
      resultDiv.style.boxShadow = '0 4px 12px rgba(255,68,68,0.2)';
    });
    resultDiv.addEventListener('mouseleave', () => {
      resultDiv.style.transform = 'translateY(0)';
      resultDiv.style.boxShadow = '0 2px 8px rgba(0,0,0,0.1)';
    });

    resultDiv.addEventListener('click', () => {
      videoPreview.pause();
      videoPreview.currentTime = timestamp;
      videoPreview.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });

    const timeInVideo = this.formatTime(timestamp);
    const sliderWrapper = document.createElement('div');

    sliderWrapper.style.cssText = `
            width: 100%;
            aspect-ratio: 4 / 3;
            border-radius: 8px;
            overflow: hidden;
            margin-bottom: 10px;
            position: relative;
        `;

    const originalSrc = 'data:image/jpeg;base64,' + result.original_image;
    const coloredSrc = 'data:image/jpeg;base64,' + result.colored_image;

    resultDiv.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                <div style="color:#ff4444; font-weight:700; font-size:1.1rem;">
                    ⚠️ ${result.detection_count} Polyp(s) Detected!
                </div>
                <div style="color:#666; font-size:0.9rem;">@ ${timeInVideo} (Click to pause & view)</div>
            </div>
        `;
    resultDiv.appendChild(sliderWrapper);

    new ComparisonSlider(sliderWrapper, originalSrc, coloredSrc, 90);

    if (detectionResults.querySelector('.placeholder-message')) {
      detectionResults.innerHTML = '';
    }

    detectionResults.insertBefore(resultDiv, detectionResults.firstChild);
  }

  private formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m}:${s.toString().padStart(2, '0')}`;
  }

  clearAllResults(): void {
    this.detectionResultsRef.nativeElement.innerHTML = `
            <div class="placeholder-message" style="text-align:center; color:#666; margin-top:50px;">
                <div style="font-size:2rem; margin-bottom:10px;">🤖</div>
                <div>Upload a video to see real-time polyp detection results while it plays</div>
            </div>
        `;
  }
}
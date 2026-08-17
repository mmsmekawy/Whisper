import { 
  Component, 
  ElementRef, 
  ViewChild, 
  ViewChildren, 
  QueryList, 
  OnDestroy, 
  NgZone, 
  ChangeDetectorRef,
  AfterViewChecked,
  ViewEncapsulation 
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

// ==========================================
// Comparison Slider Class Definition (File 2 Style)
// ==========================================
export class ComparisonSlider {
  private container: HTMLElement;
  private coloredWrapper!: HTMLDivElement;
  private divider!: HTMLDivElement;
  private isDragging = false;

  constructor(
    container: HTMLElement, 
    originalSrc: string, 
    coloredSrc: string, 
    startPercent: number = 90
  ) {
    this.container = container;
    this.container.innerHTML = ''; // Clear container
    this.container.classList.add('cs-container');

    // Base Layer: Original Image
    const originalImg = document.createElement('img');
    originalImg.src = originalSrc;
    originalImg.className = 'cs-image cs-original';
    originalImg.alt = 'Original frame';

    // Top Layer: AI Detection (Colored) Image
    this.coloredWrapper = document.createElement('div');
    this.coloredWrapper.className = 'cs-colored-wrapper';

    const coloredImg = document.createElement('img');
    coloredImg.src = coloredSrc;
    coloredImg.className = 'cs-image cs-colored';
    coloredImg.alt = 'AI Detection frame';

    this.coloredWrapper.appendChild(coloredImg);

    // Divider Line
    this.divider = document.createElement('div');
    this.divider.className = 'cs-divider';

    // Corner Labels
    const labelOriginal = document.createElement('span');
    labelOriginal.className = 'cs-label cs-label-left';
    labelOriginal.textContent = 'Original';

    const labelAI = document.createElement('span');
    labelAI.className = 'cs-label cs-label-right';
    labelAI.textContent = 'AI Detection';

    // Append all DOM elements
    this.container.appendChild(originalImg);
    this.container.appendChild(this.coloredWrapper);
    this.container.appendChild(this.divider);
    this.container.appendChild(labelOriginal);
    this.container.appendChild(labelAI);

    // Set initial position after image load or immediately if cached
    if (originalImg.complete) {
      this.setPosition(startPercent);
    } else {
      originalImg.onload = () => this.setPosition(startPercent);
    }

    this.initEvents();
  }

  private initEvents(): void {
    const onStart = (e: MouseEvent | TouchEvent) => {
      this.isDragging = true;
      this.updatePosition(e);
      e.preventDefault();
    };

    const onMove = (e: MouseEvent | TouchEvent) => {
      if (!this.isDragging) return;
      this.updatePosition(e);
    };

    const onEnd = () => {
      this.isDragging = false;
    };

    // Attach interaction listeners to the full container area
    this.container.addEventListener('mousedown', onStart);
    this.container.addEventListener('touchstart', onStart, { passive: false });

    window.addEventListener('mousemove', onMove);
    window.addEventListener('touchmove', onMove, { passive: true });

    window.addEventListener('mouseup', onEnd);
    window.addEventListener('touchend', onEnd);
  }

  private updatePosition(e: MouseEvent | TouchEvent): void {
    const rect = this.container.getBoundingClientRect();
    const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX;
    let offsetX = clientX - rect.left;

    if (offsetX < 0) offsetX = 0;
    if (offsetX > rect.width) offsetX = rect.width;

    const percentage = (offsetX / rect.width) * 100;
    this.setPosition(percentage);
  }

  private setPosition(percentage: number): void {
    const insetRight = 100 - percentage;
    this.coloredWrapper.style.clipPath = `inset(0 ${insetRight}% 0 0)`;
    this.divider.style.left = `${percentage}%`;
  }

  public update(originalSrc: string, coloredSrc: string): void {
    const originalImg = this.container.querySelector('.cs-original') as HTMLImageElement;
    const coloredImg = this.container.querySelector('.cs-colored') as HTMLImageElement;

    if (originalImg) originalImg.src = originalSrc;
    if (coloredImg) coloredImg.src = coloredSrc;

    this.setPosition(90);
  }

  public destroy(): void {
    this.container.innerHTML = '';
  }
}

interface ReviewFrame {
  filename: string;
  frame_number: number;
  timestamp: number;
  original_image: string;
  colored_image: string;
  mask_image: string | null;
  detection_count: number;
  detections: any[];
  decision: 'true' | 'false' | null;
}

type ReviewState = 'idle' | 'processing' | 'reviewing' | 'saving' | 'done' | 'error';

declare global {
  interface Window {
    showDirectoryPicker?: (options?: any) => Promise<any>;
  }
}

@Component({
  selector: 'app-review',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './review.component.html',
  styleUrls: ['./review.component.css'],
  encapsulation: ViewEncapsulation.None
})
export class ReviewComponent implements OnDestroy, AfterViewChecked {

  @ViewChild('videoFileInput') videoFileInputRef!: ElementRef<HTMLInputElement>;
  @ViewChildren('sliderContainer') sliderContainers!: QueryList<ElementRef<HTMLDivElement>>;

  private readonly API_BASE = 'http://localhost:5000';

  state: ReviewState = 'idle';
  error = '';
  images: ReviewFrame[] = [];
  processingComplete = false;

  private eventSource?: EventSource;
  private sliderInstances = new Map<number, ComparisonSlider>();

  folderName = '';
  saveError = '';
  savedTrueCount = 0;
  savedFalseCount = 0;
  supportsFileSystemAccess = typeof window !== 'undefined' && !!window.showDirectoryPicker;

  constructor(private ngZone: NgZone, private cdr: ChangeDetectorRef) {}

  get reviewedCount(): number {
    return this.images.filter(img => img.decision !== null).length;
  }

  ngAfterViewChecked(): void {
    this.initPendingSliders();
  }

  private initPendingSliders(): void {
    if (!this.sliderContainers) return;

    this.sliderContainers.forEach(containerRef => {
      const el = containerRef.nativeElement;
      const frameNumber = Number(el.getAttribute('data-frame-number'));

      if (frameNumber && !this.sliderInstances.has(frameNumber)) {
        const frame = this.images.find(img => img.frame_number === frameNumber);
        if (frame) {
          const originalSrc = this.imageSrc(frame.original_image);
          const coloredSrc = this.imageSrc(frame.colored_image);
          // Instantiated with File 2 slider defaults (starts at 90%)
          const slider = new ComparisonSlider(el, originalSrc, coloredSrc, 90);
          this.sliderInstances.set(frameNumber, slider);
        }
      }
    });
  }

  triggerUpload(): void {
    this.videoFileInputRef.nativeElement.click();
  }

  async onFileSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files ? input.files[0] : null;
    input.value = '';

    if (!file || !file.type.startsWith('video/')) {
      this.error = 'Please select a valid video file.';
      this.state = 'error';
      return;
    }

    await this.processVideo(file);
  }

  private async processVideo(file: File): Promise<void> {
    this.clearSliders();
    this.state = 'processing';
    this.error = '';
    this.images = [];
    this.processingComplete = false;
    this.savedTrueCount = 0;
    this.savedFalseCount = 0;
    this.folderName = '';
    this.saveError = '';

    this.closeStream();

    try {
      const formData = new FormData();
      formData.append('video', file);

      const response = await fetch(`${this.API_BASE}/api/review/start`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(result?.error || `Server responded with ${response.status}`);
      }

      if (!result || !result.success || !result.session_id) {
        throw new Error(result?.error || 'Failed to start processing.');
      }

      this.openStream(result.session_id);

    } catch (err: any) {
      console.error('Error starting video processing:', err);
      this.error = err.message || 'Failed to process the video.';
      this.state = 'error';
    }
  }

  private openStream(sessionId: string): void {
    const es = new EventSource(`${this.API_BASE}/api/review/stream/${sessionId}`);
    this.eventSource = es;

    es.addEventListener('image', (event: MessageEvent) => {
  this.ngZone.run(() => {
    const data = JSON.parse(event.data);

    console.log('FRAME:', data.frame_number);
    console.log('Original length:', data.original_image?.length);
    console.log('Colored length:', data.colored_image?.length);
    console.log('Same image:', data.original_image === data.colored_image);
    console.log('Detections:', data.detections);

    const frame: ReviewFrame = {
      ...data,
      decision: null
    };

    this.images.push(frame);

    if (this.state === 'processing') {
      this.state = 'reviewing';
    }

    this.cdr.markForCheck();
  });
});

    es.addEventListener('done', () => {
      this.ngZone.run(() => {
        this.processingComplete = true;
        this.closeStream();

        if (this.images.length === 0) {
          this.error = 'No polyps were detected in this video, so there is nothing to review.';
          this.state = 'error';
        }
        this.cdr.markForCheck();
      });
    });

    es.addEventListener('error', (event: any) => {
      this.ngZone.run(() => {
        let message = 'Failed to process the video.';
        try {
          if (event.data) {
            message = JSON.parse(event.data).message || message;
          }
        } catch {
          // Fallback
        }

        this.closeStream();
        this.error = message;
        this.state = 'error';
        this.cdr.markForCheck();
      });
    });

    es.onerror = () => {
      this.ngZone.run(() => {
        if (this.state === 'processing' || this.state === 'reviewing') {
          this.closeStream();

          if (this.images.length === 0) {
            this.error = 'Lost connection to the server while processing.';
            this.state = 'error';
          } else {
            this.processingComplete = true;
          }
          this.cdr.markForCheck();
        }
      });
    };
  }

  private closeStream(): void {
    this.eventSource?.close();
    this.eventSource = undefined;
  }

  imageSrc(base64: string | null): string {
    if (!base64) return '';
    return base64.startsWith('data:') ? base64 : `data:image/jpeg;base64,${base64}`;
  }

  markTrue(frame: ReviewFrame): void {
    frame.decision = 'true';
  }

  markFalse(frame: ReviewFrame): void {
    frame.decision = 'false';
  }

  proceedToSave(): void {
    this.state = 'saving';
  }

  async chooseFolderAndSave(): Promise<void> {
    this.saveError = '';

    if (!this.supportsFileSystemAccess) {
      this.saveError = 'Your browser does not support choosing a save folder. Please use Chrome or Edge.';
      return;
    }

    if (!this.folderName.trim()) {
      this.saveError = 'Please enter a name for the results folder.';
      return;
    }

    try {
      const baseDirHandle = await window.showDirectoryPicker!();
      const resultsDirHandle = await baseDirHandle.getDirectoryHandle(
        this.folderName.trim(),
        { create: true }
      );

      const trueDirHandle = await resultsDirHandle.getDirectoryHandle('true', { create: true });
      const falseDirHandle = await resultsDirHandle.getDirectoryHandle('false', { create: true });

      let trueCount = 0;
      let falseCount = 0;

      for (const image of this.images) {
        if (!image.decision) continue;

        const targetDirHandle = image.decision === 'true' ? trueDirHandle : falseDirHandle;
        const cleanBase64 = image.colored_image.replace(/^data:image\/\w+;base64,/, '');
        const blob = this.base64ToBlob(cleanBase64, 'image/jpeg');

        const fileHandle = await targetDirHandle.getFileHandle(image.filename, { create: true });
        const writable = await fileHandle.createWritable();
        await writable.write(blob);
        await writable.close();

        if (image.decision === 'true') {
          trueCount++;
        } else {
          falseCount++;
        }
      }

      this.savedTrueCount = trueCount;
      this.savedFalseCount = falseCount;
      this.state = 'done';

    } catch (err: any) {
      if (err?.name === 'AbortError') return;
      console.error('Error saving reviewed images:', err);
      this.saveError = err.message || 'Failed to save images to the selected folder.';
    }
  }

  private base64ToBlob(base64: string, mimeType: string): Blob {
    const byteChars = atob(base64);
    const byteArray = new Uint8Array(byteChars.length);

    for (let i = 0; i < byteChars.length; i++) {
      byteArray[i] = byteChars.charCodeAt(i);
    }

    return new Blob([byteArray], { type: mimeType });
  }

  private clearSliders(): void {
    this.sliderInstances.forEach(slider => slider.destroy());
    this.sliderInstances.clear();
  }

  reviewAnotherVideo(): void {
    this.closeStream();
    this.clearSliders();
    this.state = 'idle';
    this.images = [];
    this.processingComplete = false;
    this.error = '';
    this.saveError = '';
    this.folderName = '';
  }

  ngOnDestroy(): void {
    this.closeStream();
    this.clearSliders();
  }
}
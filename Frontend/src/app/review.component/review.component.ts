import { 
  Component, 
  ElementRef, 
  ViewChild, 
  ViewChildren, 
  QueryList, 
  OnDestroy, 
  NgZone, 
  ChangeDetectorRef,
  AfterViewInit,
  ViewEncapsulation 
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';

// ==========================================
// Comparison Slider Class Definition 
// ==========================================
export class ComparisonSlider {
  private container: HTMLElement;
  private coloredWrapper!: HTMLDivElement;
  private divider!: HTMLDivElement;
  private isDragging = false;
  private originalImg!: HTMLImageElement;
  private coloredImg!: HTMLImageElement;

  constructor(
    container: HTMLElement, 
    originalSrc: string, 
    coloredSrc: string, 
    startPercent: number = 90
  ) {
    this.container = container;
    this.container.innerHTML = '';
    this.container.classList.add('cs-container');

    // Base Layer: Original Image
    this.originalImg = document.createElement('img');
    this.originalImg.className = 'cs-image cs-original';
    this.originalImg.alt = 'Original frame';
    this.originalImg.decoding = 'async';

    // Top Layer: AI Detection (Colored) Image
    this.coloredWrapper = document.createElement('div');
    this.coloredWrapper.className = 'cs-colored-wrapper';

    this.coloredImg = document.createElement('img');
    this.coloredImg.className = 'cs-image cs-colored';
    this.coloredImg.alt = 'AI Detection frame';
    this.coloredImg.decoding = 'async';

    this.coloredWrapper.appendChild(this.coloredImg);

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

    // Append structure first (shows dark background immediately)
    this.container.appendChild(this.originalImg);
    this.container.appendChild(this.coloredWrapper);
    this.container.appendChild(this.divider);
    this.container.appendChild(labelOriginal);
    this.container.appendChild(labelAI);

    // Set sources after structure is in the DOM
    this.originalImg.src = originalSrc;
    this.coloredImg.src = coloredSrc;

    const applyPosition = () => this.setPosition(startPercent);

    if (this.originalImg.complete) {
      applyPosition();
    } else {
      this.originalImg.onload = applyPosition;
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
    if (this.originalImg) this.originalImg.src = originalSrc;
    if (this.coloredImg) this.coloredImg.src = coloredSrc;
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
  colored_image: string;   // Bounding box + Blue mask fill
  bbox_image: string;      // Bounding box ONLY (no blue)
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
  imports: [CommonModule, FormsModule,RouterLink],
  templateUrl: './review.component.html',
  styleUrls: ['./review.component.css'],
  encapsulation: ViewEncapsulation.None
})
export class ReviewComponent implements OnDestroy, AfterViewInit {

  @ViewChild('videoFileInput') videoFileInputRef!: ElementRef<HTMLInputElement>;
  @ViewChildren('sliderContainer') sliderContainers!: QueryList<ElementRef<HTMLDivElement>>;

  private readonly API_BASE = 'http://localhost:8000';

  state: ReviewState = 'idle';
  error = '';
  images: ReviewFrame[] = [];
  processingComplete = false;

  private eventSource?: EventSource;
  private sliderInstances = new Map<number, ComparisonSlider>();
  private sliderSub?: Subscription;

  folderName = '';
  saveError = '';
  savedTrueCount = 0;
  savedFalseCount = 0;
  isSaving = false;
  supportsFileSystemAccess = typeof window !== 'undefined' && !!window.showDirectoryPicker;

  // Blue overlay toggle (default = true)
  showBlueOverlay = true;

  // ---------- Pagination ----------
  readonly pageSize = 20;
  currentPage = 1;

  constructor(private ngZone: NgZone, private cdr: ChangeDetectorRef) {}

  get reviewedCount(): number {
    return this.images.filter(img => img.decision !== null).length;
  }

  get totalPages(): number {
    return Math.max(1, Math.ceil(this.images.length / this.pageSize));
  }

  get paginatedImages(): ReviewFrame[] {
    const start = (this.currentPage - 1) * this.pageSize;
    return this.images.slice(start, start + this.pageSize);
  }

  get canGoPrev(): boolean {
    return this.currentPage > 1;
  }

  get canGoNext(): boolean {
    return this.currentPage < this.totalPages;
  }

  get isLastPage(): boolean {
    return this.currentPage === this.totalPages;
  }

  ngAfterViewInit(): void {
    this.sliderSub = this.sliderContainers.changes.subscribe(() => {
      this.initPendingSliders();
    });
    this.initPendingSliders();
  }

  prevPage(): void {
    if (!this.canGoPrev) return;
    this.clearSliders();
    this.currentPage--;
    this.cdr.detectChanges();
  }

  nextPage(): void {
    if (!this.canGoNext) return;
    this.clearSliders();
    this.currentPage++;
    this.cdr.detectChanges();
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
          
          // Show blue mask + bbox if enabled, otherwise bbox only
          const aiSrc = this.imageSrc(
            this.showBlueOverlay 
              ? (frame.colored_image || frame.bbox_image) 
              : (frame.bbox_image || frame.original_image)
          );

          const slider = new ComparisonSlider(el, originalSrc, aiSrc, 90);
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
    this.isSaving = false;
    this.currentPage = 1;
    this.showBlueOverlay = true;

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

        const frame: ReviewFrame = {
          ...data,
          decision: null
        };

        this.images.push(frame);

        if (this.currentPage > this.totalPages) {
          this.currentPage = this.totalPages;
        }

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

  toggleBlueOverlay(): void {
    this.showBlueOverlay = !this.showBlueOverlay;
    this.refreshAllSliders();
  }

  private refreshAllSliders(): void {
    this.sliderInstances.forEach((slider, frameNumber) => {
      const frame = this.images.find(img => img.frame_number === frameNumber);
      if (frame) {
        const originalSrc = this.imageSrc(frame.original_image);
        
        // Toggle between blue overlay + box and box-only
        const aiSrc = this.imageSrc(
          this.showBlueOverlay 
            ? (frame.colored_image || frame.bbox_image) 
            : (frame.bbox_image || frame.original_image)
        );

        slider.update(originalSrc, aiSrc);
      }
    });
  }

  proceedToSave(): void {
    this.state = 'saving';
  }

  async chooseFolderAndSave(): Promise<void> {
  this.saveError = '';

  if (this.isSaving) return;

  if (!this.supportsFileSystemAccess) {
    this.saveError = 'Your browser does not support choosing a save folder. Please use Chrome or Edge.';
    return;
  }

  if (!this.folderName.trim()) {
    this.saveError = 'Please enter a name for the results folder.';
    return;
  }

  this.isSaving = true;

  try {
    const parentDirHandle = await window.showDirectoryPicker!();

    const resultsDirHandle = await parentDirHandle.getDirectoryHandle(
      this.folderName.trim(),
      { create: true }
    );

    // polyp/ (true decisions)
    const polypDir = await resultsDirHandle.getDirectoryHandle('polyp', { create: true });
    const polypImagesDir = await polypDir.getDirectoryHandle('images', { create: true });
    const polypMasksDir = await polypDir.getDirectoryHandle('masks', { create: true });

    // normal/ (false decisions)
    const normalDir = await resultsDirHandle.getDirectoryHandle('normal', { create: true });
    const normalImagesDir = await normalDir.getDirectoryHandle('images', { create: true });
    const normalMasksDir = await normalDir.getDirectoryHandle('masks', { create: true });

    let trueCount = 0;
    let falseCount = 0;

    for (const image of this.images) {
      if (!image.decision) continue;

      const isPolyp = image.decision === 'true';

      // ----- 1. Save original image -----
      const originalBase64 = image.original_image.replace(/^data:image\/\w+;base64,/, '');
      const originalBlob = this.base64ToBlob(originalBase64, 'image/jpeg');

      const imagesDir = isPolyp ? polypImagesDir : normalImagesDir;
      const imageHandle = await imagesDir.getFileHandle(image.filename, { create: true });
      const imageWritable = await imageHandle.createWritable();
      await imageWritable.write(originalBlob);
      await imageWritable.close();

      // ----- 2. Save mask -----
      const masksDir = isPolyp ? polypMasksDir : normalMasksDir;

      if (isPolyp && image.mask_image) {
        // Real polyp mask from the model
        const maskBase64 = image.mask_image.replace(/^data:image\/\w+;base64,/, '');
        const maskBlob = this.base64ToBlob(maskBase64, 'image/jpeg');
        const maskHandle = await masksDir.getFileHandle(image.filename, { create: true });
        const maskWritable = await maskHandle.createWritable();
        await maskWritable.write(maskBlob);
        await maskWritable.close();
      } else {
        // Empty (black) mask for normal / false samples
        const emptyMaskBlob = await this.createEmptyMaskBlob(image.original_image);
        const maskHandle = await masksDir.getFileHandle(image.filename, { create: true });
        const maskWritable = await maskHandle.createWritable();
        await maskWritable.write(emptyMaskBlob);
        await maskWritable.close();
      }

      if (isPolyp) {
        trueCount++;
      } else {
        falseCount++;
      }
    }

    this.ngZone.run(() => {
      this.savedTrueCount = trueCount;
      this.savedFalseCount = falseCount;
      this.state = 'done';
      this.isSaving = false;
      this.cdr.detectChanges();
    });

  } catch (err: any) {
    this.ngZone.run(() => {
      this.isSaving = false;
      if (err?.name === 'AbortError') {
        this.cdr.detectChanges();
        return;
      }
      console.error('Error saving reviewed images:', err);
      this.saveError = err.message || 'Failed to save images to the selected folder.';
      this.cdr.detectChanges();
    });
  }
}

/** Creates a solid black mask of the same size as the given base64 image */
private async createEmptyMaskBlob(originalBase64: string): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = img.width;
      canvas.height = img.height;
      const ctx = canvas.getContext('2d')!;
      ctx.fillStyle = '#000000';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error('Failed to create empty mask'))),
        'image/jpeg',
        0.9
      );
    };
    img.onerror = () => reject(new Error('Failed to load image for empty mask'));
    img.src = originalBase64.startsWith('data:')
      ? originalBase64
      : `data:image/jpeg;base64,${originalBase64}`;
  });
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
    this.isSaving = false;
    this.currentPage = 1;
    this.showBlueOverlay = true;
  }

  ngOnDestroy(): void {
    this.sliderSub?.unsubscribe();
    this.closeStream();
    this.clearSliders();
  }
}
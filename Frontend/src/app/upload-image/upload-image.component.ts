import { Component, ElementRef, ViewChild, AfterViewInit, OnDestroy, ViewEncapsulation } from '@angular/core';
import { RouterLink } from '@angular/router';
/**
 * Ported 1:1 from the original inline <script> ComparisonSlider class.
 * It still builds its DOM manually (not via Angular templates) because
 * it's instantiated dynamically after the result card is populated,
 * exactly like the original vanilla JS version.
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
  selector: 'app-upload-image',
  templateUrl: './upload-image.component.html',
  imports: [RouterLink],
  styleUrls: ['./upload-image.component.css'],
  // Disabled so CSS (.cs-container, .cs-colored-wrapper, .cs-divider, .cs-image, etc.)
  // applies to the ComparisonSlider's manually-created DOM nodes, which never receive
  // Angular's emulated-encapsulation scoping attribute.
  encapsulation: ViewEncapsulation.None
})
export class UploadImageComponent implements AfterViewInit, OnDestroy {
  @ViewChild('uploadBtn') uploadBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('imageInput') imageInputRef!: ElementRef<HTMLInputElement>;
  @ViewChild('previewContainer') previewContainerRef!: ElementRef<HTMLDivElement>;
  @ViewChild('previewImage') previewImageRef!: ElementRef<HTMLImageElement>;
  @ViewChild('processBtn') processBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('loadingContainer') loadingContainerRef!: ElementRef<HTMLDivElement>;
  @ViewChild('detectionInfo') detectionInfoRef!: ElementRef<HTMLDivElement>;
  @ViewChild('resultCard') resultCardRef!: ElementRef<HTMLDivElement>;

  private currentFile: File | null = null;
  private sliderInstance: ComparisonSlider | null = null;

  private readonly API_BASE = 'http://localhost:8000';

  private readonly PLACEHOLDER_HTML = `
            <div class="placeholder-text">
                <i class="fas fa-arrow-left" style="font-size: 2rem; margin-bottom: 15px; display: block;"></i>
                Upload an image to see results here
            </div>
        `;

  ngAfterViewInit(): void {
    const uploadBtn = this.uploadBtnRef.nativeElement;
    const imageInput = this.imageInputRef.nativeElement;
    const processBtn = this.processBtnRef.nativeElement;

    uploadBtn.addEventListener('click', () => {
      imageInput.click();
    });

    imageInput.addEventListener('change', (event: Event) => this.onImageChange(event));

    processBtn.addEventListener('click', () => this.onProcessClick());

    // The original page's error-retry button uses inline onclick="resetToUpload()"
    // because resetToUpload was a global function. Since that HTML string is injected
    // dynamically (via innerHTML) rather than through Angular's template, we expose
    // the same function on window so that inline handler keeps working unchanged.
    (window as any).resetToUpload = () => this.resetToUpload();
  }

  ngOnDestroy(): void {
    delete (window as any).resetToUpload;
  }

  private onImageChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files ? input.files[0] : null;

    if (file && file.type.startsWith('image/')) {
      this.currentFile = file;
      const reader = new FileReader();
      reader.onload = (e: ProgressEvent<FileReader>) => {
        this.uploadBtnRef.nativeElement.style.display = 'none';
        this.previewImageRef.nativeElement.src = e.target?.result as string;
        this.previewContainerRef.nativeElement.style.display = 'flex';
        this.loadingContainerRef.nativeElement.style.display = 'none';
      };
      reader.readAsDataURL(file);
    }
  }

  private async onProcessClick(): Promise<void> {
    if (!this.currentFile) {
      alert('Please upload an image first');
      return;
    }

    const previewContainer = this.previewContainerRef.nativeElement;
    const loadingContainer = this.loadingContainerRef.nativeElement;
    const detectionInfo = this.detectionInfoRef.nativeElement;
    const uploadBtn = this.uploadBtnRef.nativeElement;
    const resultCard = this.resultCardRef.nativeElement;

    previewContainer.style.display = 'none';
    loadingContainer.style.display = 'block';
    detectionInfo.style.display = 'none';

    try {
      const formData = new FormData();
      formData.append('image', this.currentFile);

      const response = await fetch(`${this.API_BASE}/api/process-image`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json();
      console.log(result);

      if (result.success) {
        loadingContainer.style.display = 'none';
        uploadBtn.style.display = 'block';

        if (!result.original_image || !result.colored_image) {
          console.error(result);
          throw new Error("Backend didn't return image data.");
        }

        const originalSrc = `data:image/jpeg;base64,${result.original_image}`;
        const coloredSrc = `data:image/jpeg;base64,${result.colored_image}`;

        // Clear placeholder and mount slider container
        resultCard.innerHTML = `<div id="sliderWrapper" style="width: 100%; height: 100%;"></div>`;

        // Initialize slider starting at 90% (matches original)
        const sliderWrapper = document.getElementById('sliderWrapper') as HTMLDivElement;
        this.sliderInstance = new ComparisonSlider(sliderWrapper, originalSrc, coloredSrc, 90);

        // Update detection info
        if (result.detection_count > 0) {
          detectionInfo.innerHTML = `
                        <div style="color: #ff4444; font-weight: 700; margin-bottom: 5px;">
                            ⚠️ ${result.detection_count} polyp(s) detected!
                        </div>
                        <div style="font-size: 0.9rem;">
                            Please consult with a healthcare professional for further evaluation.
                        </div>
                    `;
        } else {
          detectionInfo.innerHTML = `
                        <div style="color: #00aa00; font-weight: 700; margin-bottom: 5px;">
                            ✅ No polyps detected
                        </div>
                        <div style="font-size: 0.9rem;">
                            This image appears to be clear of polyps.
                        </div>
                    `;
        }
        detectionInfo.style.display = 'block';
      } else {
        throw new Error(result.error || 'Processing failed');
      }
    } catch (error: any) {
      console.error('Error:', error);
      loadingContainer.innerHTML = `
                <div class="error-message">
                    Error: ${error.message}<br>
                    Please make sure the backend server is running.
                </div>
                <button class="back-btn" onclick="resetToUpload()">Try Again</button>
            `;
    }
  }

  private resetToUpload(): void {
    const uploadBtn = this.uploadBtnRef.nativeElement;
    const previewContainer = this.previewContainerRef.nativeElement;
    const loadingContainer = this.loadingContainerRef.nativeElement;
    const imageInput = this.imageInputRef.nativeElement;
    const detectionInfo = this.detectionInfoRef.nativeElement;
    const resultCard = this.resultCardRef.nativeElement;

    uploadBtn.style.display = 'block';
    previewContainer.style.display = 'none';
    loadingContainer.style.display = 'none';
    imageInput.value = '';
    this.currentFile = null;
    detectionInfo.style.display = 'none';
    this.sliderInstance = null;
    resultCard.innerHTML = this.PLACEHOLDER_HTML;
  }
}
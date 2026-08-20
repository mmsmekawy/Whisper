import { Component, ElementRef, ViewChild, AfterViewInit, OnDestroy } from '@angular/core';
import { RouterLink } from '@angular/router';
@Component({
  selector: 'app-live-stream',
  templateUrl: './live-stream.component.html',
  imports: [RouterLink],
  styleUrls: ['./live-stream.component.css']
})
export class LiveStreamComponent implements AfterViewInit, OnDestroy {
  @ViewChild('liveVideo') liveVideoRef!: ElementRef<HTMLVideoElement>;
  @ViewChild('videoCanvas') videoCanvasRef!: ElementRef<HTMLCanvasElement>;
  @ViewChild('startProcessingBtn') startProcessingBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('stopProcessingBtn') stopProcessingBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('processingStatus') processingStatusRef!: ElementRef<HTMLDivElement>;
  @ViewChild('detectionResults') detectionResultsRef!: ElementRef<HTMLDivElement>;
  @ViewChild('mirrorToggle') mirrorToggleRef!: ElementRef<HTMLInputElement>;
  @ViewChild('cameraSelect') cameraSelectRef!: ElementRef<HTMLSelectElement>;
  @ViewChild('clearResultsBtn') clearResultsBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('liveLeft') liveLeftRef!: ElementRef<HTMLDivElement>;

  // Recording modal elements
  @ViewChild('recordModalOverlay') recordModalOverlayRef!: ElementRef<HTMLDivElement>;
  @ViewChild('recordYesBtn') recordYesBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('recordNoBtn') recordNoBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('recordBackBtn') recordBackBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('recordChoiceButtons') recordChoiceButtonsRef!: ElementRef<HTMLDivElement>;
  @ViewChild('recordFileNameSection') recordFileNameSectionRef!: ElementRef<HTMLDivElement>;
  @ViewChild('recordFileNameInput') recordFileNameInputRef!: ElementRef<HTMLInputElement>;
  @ViewChild('recordConfirmBtn') recordConfirmBtnRef!: ElementRef<HTMLButtonElement>;
  @ViewChild('saveLocationHint') saveLocationHintRef!: ElementRef<HTMLDivElement>;

  private isProcessing = false;
  private processingInterval: ReturnType<typeof setInterval> | null = null;
  private detectionCount = 0;
  private availableCameras: MediaDeviceInfo[] = [];

  // --- Recording state ---
  private mediaRecorder: MediaRecorder | null = null;
  private recordedChunks: Blob[] = [];
  private isRecording = false;
  private recordingFileName = 'live_stream_recording';
  private fileSaveHandle: any = null; // FileSystemFileHandle when the browser supports choosing a save location
  private readonly supportsSavePicker = 'showSaveFilePicker' in window;

  private readonly API_BASE = 'http://localhost:8000';

  private readonly beforeUnloadHandler = () => {
    if (this.isRecording && this.mediaRecorder) {
      this.mediaRecorder.stop();
    }
  };

  ngAfterViewInit(): void {
    const liveVideo = this.liveVideoRef.nativeElement;
    const startProcessingBtn = this.startProcessingBtnRef.nativeElement;
    const stopProcessingBtn = this.stopProcessingBtnRef.nativeElement;
    const clearResultsBtn = this.clearResultsBtnRef.nativeElement;
    const mirrorToggle = this.mirrorToggleRef.nativeElement;
    const cameraSelect = this.cameraSelectRef.nativeElement;
    const saveLocationHint = this.saveLocationHintRef.nativeElement;

    saveLocationHint.textContent = this.supportsSavePicker
      ? 'A dialog will open now so you can choose the folder to save the recording in.'
      : "Your browser doesn't support choosing a folder directly, so the recording will be downloaded to your default Downloads folder.";

    // Event listeners for processing controls
    startProcessingBtn.addEventListener('click', async () => {
      const choice = await this.askRecordingPreference();
      if (choice.record) {
        await this.startRecording(choice.fileName!);
      }
      this.startProcessing();
    });

    stopProcessingBtn.addEventListener('click', () => {
      this.stopProcessing();
      if (this.isRecording) {
        this.stopRecording();
      }
    });

    // Safety net: if the user closes/leaves the tab while recording, stop the recorder
    // so the browser flushes whatever data it can (best effort - may not always save).
    window.addEventListener('beforeunload', this.beforeUnloadHandler);

    clearResultsBtn.addEventListener('click', () => this.clearAllResults());
    mirrorToggle.addEventListener('change', () => this.updateVideoMirroring());
    cameraSelect.addEventListener('change', (e: Event) =>
      this.switchCamera((e.target as HTMLSelectElement).value)
    );

    // Handle video errors
    liveVideo.addEventListener('error', () => {
      console.error('Video element error:', liveVideo.error);
    });

    // Handle video loading
    liveVideo.addEventListener('loadedmetadata', () => {
      console.log('Video metadata loaded');
    });

    // Initialize camera when the view is ready (equivalent to the original DOMContentLoaded)
    this.initializeCamera();
    this.updateVideoMirroring(); // Initialize mirroring state
  }

  ngOnDestroy(): void {
    this.stopProcessing();

    if (this.isRecording && this.mediaRecorder) {
      this.mediaRecorder.stop();
    }

    const liveVideo = this.liveVideoRef?.nativeElement;
    if (liveVideo && liveVideo.srcObject) {
      (liveVideo.srcObject as MediaStream).getTracks().forEach((track) => track.stop());
    }

    window.removeEventListener('beforeunload', this.beforeUnloadHandler);
  }

  // Ask the user (via the modal) whether they want to record, and if so, get a filename.
  // Resolves to { record: false } or { record: true, fileName: string }
  private askRecordingPreference(): Promise<{ record: boolean; fileName?: string }> {
    const recordChoiceButtons = this.recordChoiceButtonsRef.nativeElement;
    const recordFileNameSection = this.recordFileNameSectionRef.nativeElement;
    const recordFileNameInput = this.recordFileNameInputRef.nativeElement;
    const recordModalOverlay = this.recordModalOverlayRef.nativeElement;
    const recordNoBtn = this.recordNoBtnRef.nativeElement;
    const recordYesBtn = this.recordYesBtnRef.nativeElement;
    const recordBackBtn = this.recordBackBtnRef.nativeElement;
    const recordConfirmBtn = this.recordConfirmBtnRef.nativeElement;

    return new Promise((resolve) => {
      recordChoiceButtons.style.display = 'flex';
      recordFileNameSection.style.display = 'none';
      recordFileNameInput.value = 'live_stream_recording';
      recordModalOverlay.style.display = 'flex';

      recordNoBtn.onclick = () => {
        recordModalOverlay.style.display = 'none';
        resolve({ record: false });
      };

      recordYesBtn.onclick = () => {
        recordChoiceButtons.style.display = 'none';
        recordFileNameSection.style.display = 'block';
      };

      recordBackBtn.onclick = () => {
        recordFileNameSection.style.display = 'none';
        recordChoiceButtons.style.display = 'flex';
      };

      recordConfirmBtn.onclick = () => {
        const fileName = recordFileNameInput.value.trim() || 'live_stream_recording';
        recordModalOverlay.style.display = 'none';
        resolve({ record: true, fileName });
      };
    });
  }

  // If the browser supports it, let the user pick the exact file/folder to save into.
  private async prepareRecordingDestination(fileName: string): Promise<void> {
    this.fileSaveHandle = null;
    if (!this.supportsSavePicker) return;

    const suggestedName = fileName.toLowerCase().endsWith('.webm') ? fileName : fileName + '.webm';
    try {
      this.fileSaveHandle = await (window as any).showSaveFilePicker({
        suggestedName,
        types: [
          {
            description: 'WebM Video',
            accept: { 'video/webm': ['.webm'] }
          }
        ]
      });
    } catch (err) {
      // User cancelled the picker (or it's unsupported) - fall back to auto-download later.
      console.warn('Save location not chosen, will fall back to automatic download:', err);
      this.fileSaveHandle = null;
    }
  }

  // Start recording the live video stream currently shown in liveVideo.
  private async startRecording(fileName: string): Promise<void> {
    const liveVideo = this.liveVideoRef.nativeElement;
    const stream = liveVideo.srcObject as MediaStream;
    if (!stream) {
      console.error('No video stream available to record');
      alert('Could not start recording: no camera stream is active.');
      return;
    }

    this.recordedChunks = [];
    this.recordingFileName = fileName;

    // Ask where to save BEFORE recording starts, so the user picks the location up front.
    await this.prepareRecordingDestination(fileName);

    let mimeType = 'video/webm;codecs=vp9,opus';
    if (!MediaRecorder.isTypeSupported(mimeType)) {
      mimeType = 'video/webm';
    }

    try {
      this.mediaRecorder = new MediaRecorder(stream, { mimeType });
    } catch (err) {
      console.error('MediaRecorder could not be created:', err);
      return;
    }

    this.mediaRecorder.ondataavailable = (e: BlobEvent) => {
      if (e.data && e.data.size > 0) {
        this.recordedChunks.push(e.data);
      }
    };

    this.mediaRecorder.onstop = () => {
      this.saveRecording();
    };

    this.mediaRecorder.start(1000); // gather data every second
    this.isRecording = true;
    console.log('Recording started, will save as:', this.recordingFileName);
  }

  // Write the recorded blob to the chosen file, or fall back to a normal browser download.
  private async saveRecording(): Promise<void> {
    if (this.recordedChunks.length === 0) return;
    const blob = new Blob(this.recordedChunks, { type: 'video/webm' });
    this.recordedChunks = [];

    if (this.fileSaveHandle) {
      try {
        const writable = await this.fileSaveHandle.createWritable();
        await writable.write(blob);
        await writable.close();
        console.log('Recording saved to the chosen location.');
        return;
      } catch (err) {
        console.error('Failed to write to chosen file, falling back to download:', err);
      }
    }

    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = this.recordingFileName.toLowerCase().endsWith('.webm')
      ? this.recordingFileName
      : this.recordingFileName + '.webm';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    console.log('Recording downloaded to the default Downloads folder.');
  }

  private stopRecording(): void {
    if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
    }
    this.isRecording = false;
  }

  // Function to get available video devices
  private async getAvailableCameras(): Promise<MediaDeviceInfo[]> {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      return devices.filter((device) => device.kind === 'videoinput');
    } catch (error) {
      console.error('Error enumerating devices:', error);
      return [];
    }
  }

  // Function to start video stream with specified device
  private async startVideoStream(deviceId: string | null = null): Promise<void> {
    const liveVideo = this.liveVideoRef.nativeElement;

    try {
      const constraints: MediaStreamConstraints = {
        video: {
          width: { ideal: 1920 },
          height: { ideal: 1080 },
          frameRate: { ideal: 30 }
        }
      };

      // If deviceId is provided, use that specific camera
      if (deviceId) {
        (constraints.video as MediaTrackConstraints).deviceId = { exact: deviceId };
      }

      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      liveVideo.srcObject = stream;

      // Show success message
      console.log('Video stream started successfully');
    } catch (error) {
      console.error('Error starting video stream:', error);
      // Fallback to any available camera
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true });
        liveVideo.srcObject = stream;
      } catch (fallbackError) {
        console.error('Fallback camera also failed:', fallbackError);
        // Show error message to user
        liveVideo.style.display = 'none';
        const errorDiv = document.createElement('div');
        errorDiv.style.cssText =
          'display:flex; align-items:center; justify-content:center; height:100%; color:#666; font-size:1.1rem;';
        errorDiv.textContent = 'No camera available. Please connect a camera and refresh the page.';
        this.liveLeftRef.nativeElement.appendChild(errorDiv);
      }
    }
  }

  // Function to prioritize external/HDMI cameras over built-in cameras
  private prioritizeCameras(cameras: MediaDeviceInfo[]): MediaDeviceInfo[] {
    // Enhanced keywords for external/HDMI devices
    const externalKeywords = [
      'hdmi', 'external', 'usb', 'capture', 'device', 'card', 'video', 'input',
      'colonscope', 'colonoscope', 'endoscope', 'medical', 'surgical',
      'blackmagic', 'elgato', 'avermedia', 'roxio', 'hauppauge',
      'pci', 'pcie', 'firewire', 'thunderbolt', 'displayport'
    ];

    const builtInKeywords = [
      'front', 'back', 'selfie', 'built-in', 'integrated', 'internal',
      'laptop', 'notebook', 'webcam', 'facetime', 'camera'
    ];

    return cameras.sort((a, b) => {
      const aLabel = a.label.toLowerCase();
      const bLabel = b.label.toLowerCase();

      // Check if either camera has external keywords
      const aIsExternal = externalKeywords.some((keyword) => aLabel.includes(keyword));
      const bIsExternal = externalKeywords.some((keyword) => bLabel.includes(keyword));

      // Check if either camera has built-in keywords
      const aIsBuiltIn = builtInKeywords.some((keyword) => aLabel.includes(keyword));
      const bIsBuiltIn = builtInKeywords.some((keyword) => bLabel.includes(keyword));

      // Prioritize external cameras
      if (aIsExternal && !bIsExternal) return -1;
      if (!aIsExternal && bIsExternal) return 1;

      // If both are external or both are built-in, prefer non-built-in
      if (aIsBuiltIn && !bIsBuiltIn) return 1;
      if (!aIsBuiltIn && bIsBuiltIn) return -1;

      // Additional priority: prefer devices with higher resolution capabilities
      // This often indicates external/HDMI devices
      const aHasHighRes = aLabel.includes('4k') || aLabel.includes('1080') || aLabel.includes('hd');
      const bHasHighRes = bLabel.includes('4k') || bLabel.includes('1080') || bLabel.includes('hd');

      if (aHasHighRes && !bHasHighRes) return -1;
      if (!aHasHighRes && bHasHighRes) return 1;

      // If still tied, use alphabetical order
      return aLabel.localeCompare(bLabel);
    });
  }

  // Function to populate camera dropdown
  private populateCameraDropdown(cameras: MediaDeviceInfo[]): void {
    const cameraSelect = this.cameraSelectRef.nativeElement;
    cameraSelect.innerHTML = '';
    this.availableCameras = cameras;

    cameras.forEach((camera, index) => {
      const option = document.createElement('option');
      option.value = camera.deviceId;
      option.textContent = camera.label || `Camera ${index + 1}`;
      cameraSelect.appendChild(option);
    });

    // Select the first (prioritized) camera
    if (cameras.length > 0) {
      cameraSelect.value = cameras[0].deviceId;
    }
  }

  // Function to handle camera switching
  private async switchCamera(deviceId: string): Promise<void> {
    const liveVideo = this.liveVideoRef.nativeElement;

    try {
      // Stop current stream
      if (liveVideo.srcObject) {
        (liveVideo.srcObject as MediaStream).getTracks().forEach((track) => track.stop());
      }

      // Start new stream
      await this.startVideoStream(deviceId);
      console.log('Switched to camera:', deviceId);
    } catch (error) {
      console.error('Error switching camera:', error);
    }
  }

  // Main function to initialize camera
  private async initializeCamera(): Promise<void> {
    try {
      // Request permission first
      await navigator.mediaDevices.getUserMedia({ video: true });

      // Get available cameras
      const cameras = await this.getAvailableCameras();

      if (cameras.length === 0) {
        throw new Error('No cameras found');
      }

      // Prioritize external/HDMI cameras
      const prioritizedCameras = this.prioritizeCameras(cameras);

      console.log('Available cameras:', prioritizedCameras.map((c) => c.label));

      // Populate camera dropdown
      this.populateCameraDropdown(prioritizedCameras);

      // Start with the first (preferred) camera
      await this.startVideoStream(prioritizedCameras[0].deviceId);
    } catch (error) {
      console.error('Error initializing camera:', error);
      // Try fallback to any available camera
      await this.startVideoStream();
    }
  }

  // Function to capture frame from video
  private captureFrame(): Promise<Blob | null> {
    const liveVideo = this.liveVideoRef.nativeElement;
    if (!liveVideo.videoWidth || !liveVideo.videoHeight) return Promise.resolve(null);

    const canvas = this.videoCanvasRef.nativeElement;
    const ctx = canvas.getContext('2d');

    // Set canvas size to match video
    canvas.width = liveVideo.videoWidth;
    canvas.height = liveVideo.videoHeight;

    // Draw the current video frame to canvas
    ctx!.drawImage(liveVideo, 0, 0, canvas.width, canvas.height);

    // Convert to blob
    return new Promise((resolve) => {
      canvas.toBlob(resolve, 'image/jpeg', 0.8);
    });
  }

  // Function to process a single frame
  private async processFrame(): Promise<void> {
    try {
      const frameBlob = await this.captureFrame();
      if (!frameBlob) return;

      const formData = new FormData();
      formData.append('image', frameBlob, 'frame.jpg');

      const response = await fetch(`${this.API_BASE}/api/process-image`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json();

      if (result.success && result.detection_count > 0) {
        // Add detection result to the right panel
        this.addDetectionResult(result);
      }
    } catch (error) {
      console.error('Error processing frame:', error);
    }
  }

  // Function to update video mirroring
  private updateVideoMirroring(): void {
    const liveVideo = this.liveVideoRef.nativeElement;
    const mirrorToggle = this.mirrorToggleRef.nativeElement;

    if (mirrorToggle.checked) {
      liveVideo.style.transform = 'scaleX(-1)';
    } else {
      liveVideo.style.transform = 'scaleX(1)';
    }
  }

  // Function to add detection result to the results panel
  private addDetectionResult(result: any): void {
    const detectionResults = this.detectionResultsRef.nativeElement;
    const mirrorToggle = this.mirrorToggleRef.nativeElement;

    this.detectionCount++;

    const resultDiv = document.createElement('div');
    resultDiv.style.cssText = `
                background: #f8f9fa;
                border: 2px solid #ff4444;
                border-radius: 12px;
                padding: 15px;
                margin-bottom: 15px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            `;

    const timestamp = new Date().toLocaleTimeString();
    const resultImage = document.createElement('img');
    resultImage.src = 'data:image/jpeg;base64,' + result.result_image;

    // Apply mirroring to detected images based on current toggle state
    if (mirrorToggle.checked) {
      resultImage.style.cssText = 'width:100%; border-radius:8px; margin-bottom:10px; transform: scaleX(-1);';
    } else {
      resultImage.style.cssText = 'width:100%; border-radius:8px; margin-bottom:10px; transform: scaleX(1);';
    }

    resultDiv.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                    <div style="color:#ff4444; font-weight:700; font-size:1.1rem;">
                        ⚠️ ${result.detection_count} Polyp(s) Detected!
                    </div>
                    <div style="color:#666; font-size:0.9rem;">${timestamp}</div>
                </div>
            `;

    resultDiv.appendChild(resultImage);

    // Add to the top of results
    detectionResults.insertBefore(resultDiv, detectionResults.firstChild);

    // Keep only last 10 results
    const results = detectionResults.querySelectorAll('div');
    if (results.length > 10) {
      results[results.length - 1].remove();
    }
  }

  // Function to start real-time processing
  private startProcessing(): void {
    if (this.isProcessing) return;

    const startProcessingBtn = this.startProcessingBtnRef.nativeElement;
    const stopProcessingBtn = this.stopProcessingBtnRef.nativeElement;
    const processingStatus = this.processingStatusRef.nativeElement;

    this.isProcessing = true;
    startProcessingBtn.style.display = 'none';
    stopProcessingBtn.style.display = 'block';
    processingStatus.style.display = 'block';

    // Process frames every 2 seconds
    this.processingInterval = setInterval(() => this.processFrame(), 2000);

    console.log('Started real-time processing');
  }

  // Function to stop real-time processing
  private stopProcessing(): void {
    if (!this.isProcessing) return;

    const startProcessingBtn = this.startProcessingBtnRef.nativeElement;
    const stopProcessingBtn = this.stopProcessingBtnRef.nativeElement;
    const processingStatus = this.processingStatusRef.nativeElement;

    this.isProcessing = false;
    startProcessingBtn.style.display = 'block';
    stopProcessingBtn.style.display = 'none';
    processingStatus.style.display = 'none';

    if (this.processingInterval) {
      clearInterval(this.processingInterval);
      this.processingInterval = null;
    }

    console.log('Stopped real-time processing');
  }

  // Function to clear all results manually
  private clearAllResults(): void {
    this.detectionResultsRef.nativeElement.innerHTML = `
                <div style="text-align:center; color:#666; margin-top:50px;">
                    <div style="font-size:2rem; margin-bottom:10px;">🤖</div>
                    <div>Start AI processing to see real-time polyp detection results</div>
                </div>
            `;
    this.detectionCount = 0;
  }
}
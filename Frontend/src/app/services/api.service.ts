import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ImageDetectionResult {
  success: boolean;
  detection_count: number;
  original_image?: string;
  colored_image?: string;
  mask_image?: string;
  detections?: any[];
  session_id?: string;
  error?: string;
}

@Injectable({
  providedIn: 'root'
})
export class ApiService {

  private readonly API_URL = 'http://localhost:8000/api';

  constructor(private http: HttpClient) {}

  processImage(file: Blob): Observable<ImageDetectionResult> {

    const formData = new FormData();

    formData.append(
      'image',
      file,
      'frame.jpg'
    );

    return this.http.post<ImageDetectionResult>(
      `${this.API_URL}/process-image`,
      formData
    );
  }

  convertVideo(file: File): Observable<any> {

    const formData = new FormData();

    formData.append(
      'video',
      file,
      file.name
    );

    return this.http.post<any>(
      `${this.API_URL}/convert-video`,
      formData
    );
  }

  getVideoUrl(streamUrl: string): string {

    if (streamUrl.startsWith('http')) {
      return streamUrl;
    }

    return `http://localhost:5000${streamUrl}`;
  }
}
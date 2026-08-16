import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ImageDetectionResult {
  success: boolean;
  detection_count: number;
  original_image?: string;
  colored_image?: string;
  error?: string;
}

@Injectable({
  providedIn: 'root'
})
export class ApiService {

  private apiUrl = 'http://localhost:5000/api';

  constructor(private http: HttpClient) {}

processImage(file: File | Blob): Observable<any> {
  const formData = new FormData();

  formData.append('image', file, 'frame.jpg');

  return this.http.post<any>(
    `${this.apiUrl}/process-image`,
    formData
  );
}

  convertVideo(file: File): Observable<any> {

    const formData = new FormData();

    formData.append('video', file);

    return this.http.post(
      `${this.apiUrl}/convert-video`,
      formData
    );
  }
}
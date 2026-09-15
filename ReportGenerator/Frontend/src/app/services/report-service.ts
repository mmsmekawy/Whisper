import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';

@Injectable({
  providedIn: 'root'
})
export class ReportService {

  constructor(private http: HttpClient) {}

  generate(file: File) {

    const formData = new FormData();

    formData.append('audio', file);

    return this.http.post(
      'http://localhost:8000/generate-report',
      formData,
      {
        responseType: 'blob'
      }
    );

  }

}
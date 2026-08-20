import { Component, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { firstValueFrom } from 'rxjs';
import { ReportService } from '../../services/report-service';
import { RouterLink } from '@angular/router';
@Component({
  selector: 'app-report',
  standalone: true,
  imports: [CommonModule,RouterLink],
  templateUrl: './report.component.html',
  styleUrls: ['./report.component.css']
})
export class ReportComponent {

  selectedFile!: File;

  loading = false;

  reportReady = false;

  reportBlob!: Blob;
  errorMessage = '';

  constructor(
    private reportService: ReportService,
    private cdr: ChangeDetectorRef
  ) { }

  onFileSelected(event: any): void {

    if (event.target.files.length > 0) {

      this.selectedFile = event.target.files[0];

      this.reportReady = false;

    }

  }

  async generateReport() {

    if (!this.selectedFile) {

      alert("Please choose an audio file.");

      return;

    }

    this.loading = true;

    this.reportReady = false;

    try {

      this.reportBlob = await firstValueFrom(
        this.reportService.generate(this.selectedFile)
      );

      this.reportReady = true;
      this.loading = false;
      this.cdr.detectChanges();
      this.errorMessage = '';
    }

    catch (err) {
      this.loading = false;
      this.cdr.detectChanges();
      alert("Error generating report.");
    }

    finally {


    }

  }

  async saveReport() {

    try {

      const handle = await (window as any).showSaveFilePicker({

        suggestedName: "report.docx",

        types: [

          {

            description: "Word Document",

            accept: {

              "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [
                ".docx"
              ]

            }

          }

        ]

      });

      const writable = await handle.createWritable();

      await writable.write(this.reportBlob);

      await writable.close();

      alert("Report saved successfully.");

    }

    catch (err) {

      console.error(err);

    }

  }

}
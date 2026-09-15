import { Routes } from '@angular/router';
import { ReportComponent } from './pages/report/report.component';

import { HomeComponent }
  from './home/home.component';

import { UploadImageComponent }
  from './upload-image/upload-image.component';

import { UploadVideoComponent }
  from './upload-video/upload-video.component';

import { LiveStreamComponent }
  from './live-stream/live-stream.component';

import { DashboardComponent } from './dashboard/dashboard.component';
import { ReviewComponent } from './review.component/review.component';

export const routes: Routes = [
  {
    path: 'report',
    component: ReportComponent
  },
  
  {
    path: '',
    component: DashboardComponent
  },

  {
    path: 'upload-image',
    component: UploadImageComponent
  },

  {
    path: 'upload-video',
    component: UploadVideoComponent
  },

  {
    path: 'live-stream',
    component: LiveStreamComponent
  },

  
  {
    path: 'review',
    component: ReviewComponent
  },
  
  {
    path: '**',
    redirectTo: ''
  }
];
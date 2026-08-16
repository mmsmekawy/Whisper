import { Routes } from '@angular/router';

import { HomeComponent }
  from './home/home.component';

import { UploadImageComponent }
  from './upload-image/upload-image.component';

import { UploadVideoComponent }
  from './upload-video/upload-video.component';

import { LiveStreamComponent }
  from './live-stream/live-stream.component';

export const routes: Routes = [

  {
    path: '',
    component: HomeComponent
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
    path: '**',
    redirectTo: ''
  }

];
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { UploadImage } from './upload-image.component';

describe('UploadImage', () => {
  let component: UploadImage;
  let fixture: ComponentFixture<UploadImage>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [UploadImage],
    }).compileComponents();

    fixture = TestBed.createComponent(UploadImage);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});

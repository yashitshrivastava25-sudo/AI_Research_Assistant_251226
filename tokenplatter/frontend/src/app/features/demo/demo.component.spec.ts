import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { DemoComponent } from './demo.component';

describe('DemoComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DemoComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  it('should permanently label workspace as sample data', () => {
    const fixture = TestBed.createComponent(DemoComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('SAMPLE DATA – not live research');
    expect(el.textContent).toContain('Run this live');
  });
});

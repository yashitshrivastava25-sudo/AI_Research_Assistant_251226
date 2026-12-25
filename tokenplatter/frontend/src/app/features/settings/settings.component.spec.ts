import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { SettingsComponent } from './settings.component';

describe('SettingsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should load capabilities and settings without secrets', () => {
    const fixture = TestBed.createComponent(SettingsComponent);
    fixture.detectChanges();

    httpMock.expectOne('http://127.0.0.1:8001/api/capabilities').flush({
      groq_configured: true,
      tavily_configured: false,
      models: {},
      primary_model: 'openai/gpt-oss-120b',
      fast_model: 'openai/gpt-oss-20b',
    });
    httpMock.expectOne('http://127.0.0.1:8001/api/settings').flush({
      theme: 'dark',
      reasoning_effort: 'medium',
      temperature: 0.2,
      chunk_size: 1400,
      chunk_overlap: 200,
      top_k: 4,
      min_score: 0.35,
      route_models: {},
    });

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Configured');
    expect(el.textContent).toContain('Unavailable');
  });
});

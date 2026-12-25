import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ResearchComponent } from './research.component';

describe('ResearchComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ResearchComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should load capabilities and research tasks', () => {
    const fixture = TestBed.createComponent(ResearchComponent);
    fixture.detectChanges();

    const capReq = httpMock.expectOne('http://127.0.0.1:8001/api/capabilities');
    capReq.flush({
      groq_configured: true,
      tavily_configured: false,
      models: {},
      primary_model: 'openai/gpt-oss-120b',
      fast_model: 'openai/gpt-oss-20b',
    });

    const listReq = httpMock.expectOne('http://127.0.0.1:8001/api/research');
    listReq.flush([]);

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('AI Research');
    expect(el.textContent).toContain('Unavailable: set TAVILY_API_KEY');
  });
});

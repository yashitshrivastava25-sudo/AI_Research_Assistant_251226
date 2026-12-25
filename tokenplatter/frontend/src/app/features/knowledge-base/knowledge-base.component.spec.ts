import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { KnowledgeBaseComponent } from './knowledge-base.component';

describe('KnowledgeBaseComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [KnowledgeBaseComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should load documents list', () => {
    const fixture = TestBed.createComponent(KnowledgeBaseComponent);
    fixture.detectChanges();

    const req = httpMock.expectOne('http://127.0.0.1:8001/api/documents');
    req.flush([
      {
        id: 'doc-1',
        filename: 'architecture.pdf',
        mime_type: 'application/pdf',
        size_bytes: 1024,
        status: 'ready',
        content_hash: 'abc',
        page_count: 3,
        index_version: 1,
        chunk_count: 4,
        error_message: null,
        created_at: '2026-12-25T00:00:00Z',
        updated_at: '2026-12-25T00:00:00Z',
      },
    ]);

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('architecture.pdf');
    expect(el.textContent).toContain('3 pages');
  });
});

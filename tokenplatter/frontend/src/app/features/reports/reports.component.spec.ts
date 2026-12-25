import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ReportsComponent } from './reports.component';

describe('ReportsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ReportsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should load and display report markdown', () => {
    const fixture = TestBed.createComponent(ReportsComponent);
    fixture.detectChanges();

    const listReq = httpMock.expectOne('http://127.0.0.1:8001/api/reports');
    listReq.flush([
      {
        id: 'rep-1',
        task_id: 'task-1',
        title: 'Research Report: RAG',
        version: 1,
        created_at: '2026-12-25T00:00:00Z',
        updated_at: '2026-12-25T00:00:00Z',
      },
    ]);

    const detailReq = httpMock.expectOne('http://127.0.0.1:8001/api/reports/rep-1');
    detailReq.flush({
      id: 'rep-1',
      task_id: 'task-1',
      title: 'Research Report: RAG',
      version: 1,
      content_markdown: '# Research Report: RAG\n\n## Executive Summary\n\nVerified.',
      created_at: '2026-12-25T00:00:00Z',
      updated_at: '2026-12-25T00:00:00Z',
    });

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Research Report: RAG');
    expect(el.textContent).toContain('Export PDF');
  });
});

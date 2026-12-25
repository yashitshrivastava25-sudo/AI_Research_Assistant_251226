import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { DashboardComponent } from './dashboard.component';

describe('DashboardComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DashboardComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should render real empty counts from /api/dashboard', () => {
    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    const healthReq = httpMock.expectOne('http://127.0.0.1:8001/api/health');
    healthReq.flush({ status: 'ok', app: 'TokenPlatter.ai', database: 'ok' });

    const dashReq = httpMock.expectOne('http://127.0.0.1:8001/api/dashboard');
    dashReq.flush({
      user_email: 'user@example.com',
      user_name: 'Test User',
      counts: {
        total_tasks: 0,
        completed_tasks: 0,
        documents: 0,
        reports: 0,
        conversations: 0,
      },
      tokens_today: [],
    });

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Total Tasks');
    expect(el.textContent).toContain('No model calls recorded today.');
  });

  it('should show error alert when dashboard returns 401', () => {
    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    const healthReq = httpMock.expectOne('http://127.0.0.1:8001/api/health');
    healthReq.flush({ status: 'ok', app: 'TokenPlatter.ai', database: 'ok' });

    const dashReq = httpMock.expectOne('http://127.0.0.1:8001/api/dashboard');
    dashReq.flush(
      {
        code: 'UNAUTHORIZED',
        message: 'Authentication credentials were not provided.',
        retryable: false,
        requestId: 'req-123',
      },
      { status: 401, statusText: 'Unauthorized' },
    );

    fixture.detectChanges();
    const alert = fixture.nativeElement.querySelector('[role="alert"]') as HTMLElement;
    expect(alert).toBeTruthy();
    expect(alert.textContent).toContain('Authentication credentials were not provided.');
  });
});

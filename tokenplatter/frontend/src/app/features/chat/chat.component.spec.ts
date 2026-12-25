import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ChatComponent } from './chat.component';

describe('ChatComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChatComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should load conversations and select the first one', () => {
    const fixture = TestBed.createComponent(ChatComponent);
    fixture.detectChanges();

    const listReq = httpMock.expectOne('http://127.0.0.1:8001/api/conversations');
    listReq.flush([
      {
        id: 'conv-1',
        title: 'First Chat',
        mode: 'knowledge',
        created_at: '2026-12-25T00:00:00Z',
        updated_at: '2026-12-25T00:00:00Z',
      },
    ]);

    const msgReq = httpMock.expectOne('http://127.0.0.1:8001/api/conversations/conv-1/messages');
    msgReq.flush([]);

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('First Chat');
  });
});

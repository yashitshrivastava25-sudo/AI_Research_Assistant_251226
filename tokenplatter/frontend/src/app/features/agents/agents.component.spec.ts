import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { AgentsComponent } from './agents.component';

describe('AgentsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AgentsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should render agent cards and pipeline edges', () => {
    const fixture = TestBed.createComponent(AgentsComponent);
    fixture.detectChanges();

    const req = httpMock.expectOne('http://127.0.0.1:8001/api/agents/activity');
    req.flush({
      agents: [
        {
          agent_name: 'planner',
          role: 'Research Planner',
          model: 'openai/gpt-oss-20b',
          status: 'Idle',
          current_task_id: null,
          current_task_objective: null,
          last_tool: null,
          last_error: null,
          started_at: null,
          updated_at: null,
          recent_logs: [],
        },
      ],
      pipeline_edges: [['planner', 'orchestrator']],
    });

    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Research Planner');
    expect(el.textContent).toContain('planner → orchestrator');
  });
});

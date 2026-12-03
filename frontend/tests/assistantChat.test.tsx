import { render, screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';

const answer = {
  run_id: 'sales-run',
  answer: 'On January 16, 2026, recorded sales were $27.00.',
  generated_at: '2026-01-16T12:00:00Z',
  recommendation: null,
  evidence: [
    {
      tool: 'get_sales_for_dates',
      label: 'Sales revenue · Jan 16, 2026',
      value: '$27.00',
      href: '/dashboard/live',
    },
  ],
};
const lines = (events: object[]) =>
  events.map((event) => JSON.stringify(event)).join('\n') + '\n';
const started = {
  type: 'step_started',
  run_id: 'sales-run',
  step_id: 's1',
  tool: 'get_sales_for_dates',
  label: 'Checking sales for Jan 16, 2026',
};
const finished = {
  type: 'step_finished',
  run_id: 'sales-run',
  step_id: 's1',
  tool: 'get_sales_for_dates',
  status: 'done',
};

/** A fetch Response whose body is pushed chunk by chunk by the test. */
function controlledStream() {
  let push!: (text: string) => void;
  let end!: () => void;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      const encoder = new TextEncoder();
      push = (text) => controller.enqueue(encoder.encode(text));
      end = () => controller.close();
    },
  });
  return {
    response: new Response(body, {
      headers: { 'Content-Type': 'application/x-ndjson' },
    }),
    push: (text: string) => push(text),
    end: () => end(),
  };
}

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv('VITE_DATA_MODE', 'demo');
  vi.stubEnv('VITE_AGENT_MODE', 'api');
  vi.stubEnv('VITE_AGENT_BASE_URL', 'http://127.0.0.1:8001/api/v1');
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe('agent stream client', () => {
  it('posts the question to /agent/query/stream and reports steps before the answer', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(
          lines([
            { type: 'run_started', run_id: 'sales-run' },
            started,
            finished,
            { type: 'answer', run_id: 'sales-run', response: answer },
          ]),
        ),
      );
    vi.stubGlobal('fetch', fetchMock);
    const { streamAssistant, applyStepEvent } =
      await import('../src/features/assistant/stream');
    const seen: string[] = [];
    let steps: ReturnType<typeof applyStepEvent> = [];
    const result = await streamAssistant('Sales on January 16?', {
      onEvent: (event) => {
        seen.push(event.type);
        steps = applyStepEvent(steps, event);
      },
    });
    expect(result).toEqual(answer);
    expect(seen).toEqual([
      'run_started',
      'step_started',
      'step_finished',
      'answer',
    ]);
    expect(steps).toEqual([
      {
        id: 's1',
        tool: 'get_sales_for_dates',
        label: 'Checking sales for Jan 16, 2026',
        // No role in the event: an older agent, so the tool decides it.
        role: 'analyst',
        status: 'done',
      },
    ]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('http://127.0.0.1:8001/api/v1/agent/query/stream');
    expect(init).toMatchObject({ method: 'POST', credentials: 'omit' });
    // A new chat sends no earlier turns.
    expect(JSON.parse(init.body)).toEqual({
      question: 'Sales on January 16?',
      history: [],
    });
  });

  it('posts earlier turns as history for follow-up questions', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(
          lines([{ type: 'answer', run_id: 'sales-run', response: answer }]),
        ),
      );
    vi.stubGlobal('fetch', fetchMock);
    const { streamAssistant } =
      await import('../src/features/assistant/stream');
    const history = [{ question: 'Rice?', answer: 'You have 5,000 grams.' }];
    await streamAssistant('And waste?', { history });
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      question: 'And waste?',
      history,
    });
  });

  it('throws the server detail on an error event', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          lines([
            { type: 'run_started', run_id: 'r' },
            { type: 'error', run_id: 'r', detail: 'The model is unavailable.' },
          ]),
        ),
      ),
    );
    const { streamAssistant } =
      await import('../src/features/assistant/stream');
    await expect(streamAssistant('Sales?')).rejects.toThrow(
      'The model is unavailable.',
    );
  });

  it('treats a stream that ends without an answer as a dropped connection', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(lines([started]))),
    );
    const { streamAssistant } =
      await import('../src/features/assistant/stream');
    await expect(streamAssistant('Sales?')).rejects.toThrow(/dropped/);
  });

  it('maps 429 before the stream to the busy message', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(Response.json({ detail: 'busy' }, { status: 429 })),
    );
    const { streamAssistant } =
      await import('../src/features/assistant/stream');
    await expect(streamAssistant('Sales?')).rejects.toThrow(
      'The assistant is busy (429). Please try again in a moment.',
    );
  });

  it('rejects events that do not match the contract', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('{"type":"surprise"}\n')),
    );
    const { streamAssistant } =
      await import('../src/features/assistant/stream');
    await expect(streamAssistant('Sales?')).rejects.toThrow(
      /agreed data format/,
    );
  });
});

describe('chatHistory', () => {
  const turn = (n: number, answer = `answer ${n}`) => ({
    question: `question ${n}`,
    response: { ...answer_(n), answer },
  });
  const answer_ = (n: number) => ({ ...answer, run_id: `run-${n}` });

  it('keeps the last four turns, oldest first, as question and answer text', async () => {
    const { chatHistory, MAX_HISTORY_TURNS } =
      await import('../src/features/assistant/stream');
    const history = chatHistory([1, 2, 3, 4, 5, 6].map((n) => turn(n)));
    expect(MAX_HISTORY_TURNS).toBe(4);
    expect(history).toEqual(
      [3, 4, 5, 6].map((n) => ({
        question: `question ${n}`,
        answer: `answer ${n}`,
      })),
    );
  });

  it('shortens long answers to the agent limit and skips blank ones', async () => {
    const { chatHistory, MAX_ANSWER_CHARS } =
      await import('../src/features/assistant/stream');
    const history = chatHistory([
      turn(1, 'x'.repeat(MAX_ANSWER_CHARS + 50)),
      turn(2, '   '),
    ]);
    expect(history).toHaveLength(1);
    expect(history[0].answer).toHaveLength(MAX_ANSWER_CHARS);
  });
});

/** Desktop mouse ('fine') or touch screen ('coarse') for matchMedia('(pointer: fine)'). */
function stubPointer(pointer: 'fine' | 'coarse') {
  vi.stubGlobal(
    'matchMedia',
    (query: string) =>
      ({
        matches: query.includes('pointer: fine') && pointer === 'fine',
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
        addListener: () => undefined,
        removeListener: () => undefined,
      }) as unknown as MediaQueryList,
  );
}

async function mountLivePage() {
  const { default: AssistantPage } =
    await import('../src/features/assistant/AssistantPage');
  const { default: RestaurantProvider } =
    await import('../src/app/RestaurantProvider');
  return render(
    <MemoryRouter initialEntries={['/assistant']}>
      <RestaurantProvider>
        <AssistantPage />
      </RestaurantProvider>
    </MemoryRouter>,
  );
}

describe('Ask JUTTI.AI live page', () => {
  it('shows live agent steps while streaming, then the answer with linked evidence', async () => {
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? stream.response
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    expect(
      screen.getByRole('note', { name: 'Assistant restaurant scope' }),
    ).toBeInTheDocument();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'What were total sales on January 16, 2026?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    stream.push(lines([{ type: 'run_started', run_id: 'sales-run' }, started]));
    const steps = await screen.findByRole('list', { name: 'Agent steps' });
    expect(
      within(steps).getByText('Checking sales for Jan 16, 2026'),
    ).toBeVisible();
    expect(
      screen.getByRole('status', { name: 'Analyst at work…' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Cancel request' }),
    ).toBeInTheDocument();
    stream.push(
      lines([
        finished,
        { type: 'answer', run_id: 'sales-run', response: answer },
      ]),
    );
    stream.end();
    await screen.findByText(answer.answer);
    const evidence = screen.getByRole('complementary', { name: 'Evidence' });
    expect(
      within(evidence).getByRole('link', {
        name: /Sales revenue · Jan 16, 2026/,
      }),
    ).toHaveAttribute('href', '/dashboard/live');
    expect(
      screen.getByRole('button', { name: /Analyst · 1 step/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Approve' }),
    ).not.toBeInTheDocument();
    expect(
      within(
        screen.getByRole('complementary', { name: 'Chat history' }),
      ).getByRole('button', {
        name: 'What were total sales on January 16, 2026?',
      }),
    ).toBeInTheDocument();
  });

  it.each([
    [
      { location: 'local', model: 'qwen3.5:9b' },
      'Answered by qwen3.5:9b, running locally',
      false,
    ],
    [
      { location: 'cloud', model: 'gpt-cloud', reason: 'fallback' },
      'Answered by gpt-cloud in the cloud: the local model was unavailable',
      true,
    ],
    [
      { location: 'cloud', model: 'gpt-cloud', reason: 'skill' },
      'Answered by gpt-cloud in the cloud for this multi-step task',
      true,
    ],
  ])('says which model answered (%o)', async (answeredBy, label, isCloud) => {
    const reply = { ...answer, answered_by: answeredBy };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: reply },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'Sales on January 16?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    const note = await screen.findByText(label);
    expect(note.classList.contains('jt-ask-model--cloud')).toBe(isCloud);
  });

  it('shows **bold** as bold text, never raw asterisks', async () => {
    const reply = {
      ...answer,
      answer:
        '**This week:** 2 reviews.\n**Draft reply (not posted):** Thanks, Maya.',
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: reply },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    const { container } = await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'Any bad reviews?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await screen.findByText(/2 reviews\./);
    const answerText = container.querySelector('.jt-ask-answer');
    expect(answerText?.textContent).not.toContain('**');
    expect(
      [...(answerText?.querySelectorAll('strong') ?? [])].map(
        (el) => el.textContent,
      ),
    ).toEqual(['This week:', 'Draft reply (not posted):']);
  });

  it('highlights numbers and colours growth green, decline red', async () => {
    const reply = {
      ...answer,
      answer:
        'This week $1,050.60 from 30 orders (+13.7%). Today -$136.70 (−45.2%).',
      evidence: [{ ...answer.evidence[0], value: '+$126.35 (+13.7%)' }],
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: reply },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    const { container } = await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'How are sales?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await screen.findByRole('complementary', { name: 'Evidence' });
    const marked = (selector: string) =>
      [...container.querySelectorAll(selector)].map((el) =>
        el.textContent?.replace(/[▲▼]/g, ''),
      );
    expect(marked('.jt-ask-answer .jt-num--number')).toEqual([
      '$1,050.60',
      '30 orders',
    ]);
    expect(marked('.jt-ask-answer .jt-num--up')).toEqual(['+13.7%']);
    expect(marked('.jt-ask-answer .jt-num--down')).toEqual([
      '-$136.70',
      '−45.2%',
    ]);
    expect(marked('.jt-ask-ev__value .jt-num--up')).toEqual([
      '+$126.35',
      '+13.7%',
    ]);
  });

  it('draws a markdown table in an answer as a real table', async () => {
    const reply = {
      ...answer,
      answer:
        '2 items will run short:\n\n| Ingredient | Short by |\n|---|---|\n| **Papadum** | 500 grams |\n| Chicken breast | 4,240 grams |\n\nOrder soon.',
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: reply },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    const { container } = await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'What will run short?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    const table = await screen.findByRole('table');
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Ingredient', 'Short by']);
    expect(within(table).getAllByRole('row')).toHaveLength(3);
    expect(within(table).getByText('Papadum').tagName).toBe('STRONG');
    expect(
      container.querySelector('.jt-ask-answer')?.textContent,
    ).not.toContain('|');
  });

  it('shows every evidence item, even two with the same label', async () => {
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {});
    const change = {
      tool: 'compare_sales',
      label: 'Revenue change',
      value: '+$1.00 (+1%)',
      href: '/dashboard/live',
    };
    const reply = {
      ...answer,
      evidence: [change, { ...change, value: '+$2.00 (+2%)' }],
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: reply },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'Catch me up',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    const evidence = await screen.findByRole('complementary', {
      name: 'Evidence',
    });
    expect(
      within(evidence).getAllByRole('link', { name: /Revenue change/ }),
    ).toHaveLength(2);
    expect(
      errors.mock.calls.some((call) => String(call[0]).includes('same key')),
    ).toBe(false);
    errors.mockRestore();
  });

  it('shows no model note for answers from an agent without answered_by', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/query/stream')
            ? new Response(
                lines([
                  { type: 'run_started', run_id: 'sales-run' },
                  { type: 'answer', run_id: 'sales-run', response: answer },
                ]),
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'Sales on January 16?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await screen.findByText(answer.answer);
    expect(screen.queryByText(/^Answered by/)).not.toBeInTheDocument();
  });

  it('sends the chat so far with a follow-up, and nothing after New chat', async () => {
    const bodies: Array<{ question: string; history: unknown[] }> = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        if (!url.includes('/agent/query/stream'))
          return Promise.resolve(Response.json([]));
        bodies.push(JSON.parse(String(init?.body)));
        return Promise.resolve(
          new Response(
            lines([
              {
                type: 'answer',
                run_id: `run-${bodies.length}`,
                response: { ...answer, run_id: `run-${bodies.length}` },
              },
            ]),
          ),
        );
      }),
    );
    const user = userEvent.setup();
    await mountLivePage();
    const ask = async (text: string) => {
      await user.type(
        screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
        text,
      );
      await user.click(screen.getByRole('button', { name: 'Send question' }));
      await waitFor(() =>
        expect(
          screen.getByRole('button', { name: 'Send question' }),
        ).toBeInTheDocument(),
      );
    };
    await ask('Sales on January 16?');
    await screen.findAllByText(answer.answer);
    await ask('And the day before?');
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[0].history).toEqual([]);
    expect(bodies[1].history).toEqual([
      { question: 'Sales on January 16?', answer: answer.answer },
    ]);
    await screen.findAllByText(answer.answer);
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Back to new chat' }),
      ).toBeEnabled(),
    );
    await user.click(screen.getByRole('button', { name: 'Back to new chat' }));
    await ask('Stock?');
    await waitFor(() => expect(bodies).toHaveLength(3));
    expect(bodies[2].history).toEqual([]);
  });

  it('keeps the cursor in the message box after sending and after the answer', async () => {
    stubPointer('fine');
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? stream.response
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    // Ready to type as soon as the page opens.
    expect(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
    ).toHaveFocus();
    await user.keyboard('Sales on January 16?{Enter}');
    stream.push(
      lines([{ type: 'answer', run_id: 'sales-run', response: answer }]),
    );
    stream.end();
    await screen.findAllByText(answer.answer);
    // The thread's composer is a new element; the cursor follows it.
    await waitFor(() =>
      expect(
        screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      ).toHaveFocus(),
    );
  });

  it('does not move the cursor on touch screens (it would open the keyboard)', async () => {
    stubPointer('coarse');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json([])));
    await mountLivePage();
    expect(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
    ).not.toHaveFocus();
  });

  it('keeps a draft typed while the agent is still answering', async () => {
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? stream.response
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    const box = () => screen.getByRole('textbox', { name: 'Message JUTTI.AI' });
    await user.type(box(), 'Sales on January 16?');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await user.clear(box());
    await user.type(box(), 'And the day before?');
    stream.push(
      lines([{ type: 'answer', run_id: 'sales-run', response: answer }]),
    );
    stream.end();
    await screen.findAllByText(answer.answer);
    expect(box()).toHaveValue('And the day before?');
  });

  it('clears the box as soon as the question is sent', async () => {
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? stream.response
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    const box = () => screen.getByRole('textbox', { name: 'Message JUTTI.AI' });
    await user.type(box(), 'Sales on January 16?');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    // The question moves into the conversation; the box is empty while it runs.
    expect(box()).toHaveValue('');
    stream.push(
      lines([{ type: 'answer', run_id: 'sales-run', response: answer }]),
    );
    stream.end();
    await screen.findAllByText(answer.answer);
    expect(box()).toHaveValue('');
  });

  it('does not overwrite a new draft when a question fails', async () => {
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? stream.response
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    const box = () => screen.getByRole('textbox', { name: 'Message JUTTI.AI' });
    await user.type(box(), 'Sales yesterday?');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await user.type(box(), 'And stock?');
    stream.push(lines([{ type: 'run_started', run_id: 'r' }]));
    stream.end(); // dropped before an answer
    await screen.findByRole('alert');
    expect(box()).toHaveValue('And stock?');
  });

  it('keeps the question and shows the error when the agent fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(
            url.includes('/agent/query/stream')
              ? Response.json({}, { status: 503 })
              : Response.json([]),
          ),
        ),
    );
    const user = userEvent.setup();
    await mountLivePage();
    const box = screen.getByRole('textbox', { name: 'Message JUTTI.AI' });
    await user.type(box, 'Sales yesterday?');
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The assistant is unavailable right now (503).',
    );
    expect(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
    ).toHaveValue('Sales yesterday?');
  });

  it('cancels an in-flight question', async () => {
    const stream = controlledStream();
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init: RequestInit) => {
        if (!url.includes('/agent/query/stream'))
          return Promise.resolve(Response.json([]));
        init.signal?.addEventListener('abort', () =>
          stream.push('not-json-after-abort\n'),
        );
        return Promise.resolve(stream.response);
      }),
    );
    const user = userEvent.setup();
    await mountLivePage();
    await user.type(
      screen.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      'Sales yesterday?',
    );
    await user.click(screen.getByRole('button', { name: 'Send question' }));
    await user.click(
      await screen.findByRole('button', { name: 'Cancel request' }),
    );
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(
        'The assistant request was cancelled.',
      ),
    );
  });
});

describe('Ask JUTTI.AI demo history', () => {
  it('keeps separate conversations in session history and New chat resets', async () => {
    vi.stubEnv('VITE_AGENT_MODE', 'demo');
    const user = userEvent.setup();
    const { default: AssistantPage } =
      await import('../src/features/assistant/AssistantPage');
    const { default: RestaurantProvider } =
      await import('../src/app/RestaurantProvider');
    render(
      <MemoryRouter>
        <RestaurantProvider>
          <AssistantPage />
        </RestaurantProvider>
      </MemoryRouter>,
    );
    await user.click(
      screen.getByRole('button', {
        name: 'Which ingredients are running low?',
      }),
    );
    // The evidence value's number is highlighted in its own element, so match
    // the evidence link by its accessible name rather than one text node.
    expect(
      await screen.findByRole('link', { name: /8 kg on hand/ }),
    ).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: /New chat/ })[0]);
    expect(
      screen.queryByRole('link', { name: /8 kg on hand/ }),
    ).not.toBeInTheDocument();
    await user.click(
      screen.getByRole('button', { name: 'How is profit looking this week?' }),
    );
    await screen.findAllByText('$7,142');
    const history = screen.getByRole('complementary', { name: 'Chat history' });
    await user.click(
      within(history).getByRole('button', {
        name: 'Which ingredients are running low?',
      }),
    );
    expect(
      await screen.findByRole('link', { name: /8 kg on hand/ }),
    ).toBeInTheDocument();
  });
});

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { evidenceSchema } from '../src/types/contracts';

const FILE_ID = '1b4e28ba-2fa1-4d2b-883f-0016d3cca427';
const uploaded = {
  file_id: FILE_ID,
  name: 'expenses.csv',
  rows: 5,
  columns: ['Date', 'Amount'],
};

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv('VITE_DATA_MODE', 'demo');
  vi.stubEnv('VITE_AGENT_MODE', 'api');
  vi.stubEnv('VITE_AGENT_BASE_URL', '');
});

function csv(name = 'expenses.csv', text = 'Date,Amount\n2026-10-03,$12\n') {
  return new File([text], name, { type: 'text/csv' });
}

describe('spreadsheet attachments', () => {
  it('refuses other file types, empty files and files over 2 MB before uploading', async () => {
    const { fileProblem, MAX_FILE_BYTES } =
      await import('../src/features/assistant/attachment/fileApi');

    expect(fileProblem(csv('menu.pdf'))).toMatch(/Only CSV and Excel/);
    expect(fileProblem(csv('a.csv', ''))).toMatch(/empty/);
    expect(fileProblem(csv('big.csv', 'x'.repeat(MAX_FILE_BYTES + 1)))).toMatch(
      /larger than 2 MB/,
    );
    expect(fileProblem(csv('Sales.XLSX'))).toBeNull();
  });

  it('uploads the file as base64 JSON to the agent', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(uploaded));
    vi.stubGlobal('fetch', fetchMock);
    const { uploadSpreadsheet } =
      await import('../src/features/assistant/attachment/fileApi');

    expect(await uploadSpreadsheet(csv())).toEqual(uploaded);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe('http://localhost:8001/api/v1/agent/files');
    const body = JSON.parse(options.body);
    expect(body.name).toBe('expenses.csv');
    expect(atob(body.content)).toBe('Date,Amount\n2026-10-03,$12\n');
  });

  it("shows the agent's reason when it can't read the file", async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          Response.json(
            { detail: 'The file needs a header row.' },
            { status: 422 },
          ),
        ),
    );
    const { uploadSpreadsheet } =
      await import('../src/features/assistant/attachment/fileApi');

    await expect(uploadSpreadsheet(csv())).rejects.toThrow(
      'The file needs a header row.',
    );
  });

  it('sends the file id with questions only when a file is attached', async () => {
    const answer = {
      run_id: 'r',
      answer: 'Total of Amount: $12.00',
      generated_at: '2026-12-02T00:00:00Z',
      evidence: [],
      recommendation: null,
    };
    const stream = () =>
      new Response(
        JSON.stringify({ type: 'answer', run_id: 'r', response: answer }) +
          '\n',
      );
    const fetchMock = vi
      .fn()
      .mockImplementation(() => Promise.resolve(stream()));
    vi.stubGlobal('fetch', fetchMock);
    const { streamAssistant } =
      await import('../src/features/assistant/stream');

    await streamAssistant('Total spend?', { fileId: FILE_ID });
    await streamAssistant('Sales today?');

    const bodies = fetchMock.mock.calls.map(([, options]) =>
      JSON.parse(options.body),
    );
    expect(bodies[0]).toEqual({
      question: 'Total spend?',
      history: [],
      file_id: FILE_ID,
    });
    expect(bodies[1]).toEqual({ question: 'Sales today?', history: [] });
  });

  it('explains an expired file (410)', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(Response.json({ detail: 'gone' }, { status: 410 })),
    );
    const { streamAssistant } =
      await import('../src/features/assistant/stream');

    await expect(
      streamAssistant('Total?', { fileId: FILE_ID }),
    ).rejects.toMatchObject({
      status: 410,
      message: 'The attached file has expired. Please attach it again.',
    });
  });

  it('accepts evidence without a page link (figures from the file)', () => {
    const fact = {
      tool: 'analyze_file',
      label: 'expenses.csv · Total',
      value: '$12.00',
    };

    expect(evidenceSchema.safeParse({ ...fact, href: '' }).success).toBe(true);
    expect(
      evidenceSchema.safeParse({ ...fact, href: 'https://evil.example' })
        .success,
    ).toBe(false);
  });
});

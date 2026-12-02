import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';

const proposal = {
  proposal_id: '7c1e2b0e-5d0a-4a43-9a51-3f1b8f0b9d1a',
  invoice: {
    supplier: 'Delta Dry Goods Co.',
    invoice_number: 'DDG-26-0917',
    invoice_date: '2026-11-24',
    subtotal: '294.1',
    tax: null,
    total: '306.1',
  },
  lines: [
    {
      line: 1,
      description: 'Basmati Rice Extra Long Grain',
      quantity: '3',
      unit: 'bag 10 kg',
      unit_price: '18.5',
      line_total: '55.5',
      match: 'matched',
      ingredient_id: 1,
      ingredient_name: 'Basmati rice (dry)',
      grams: '30000',
      conversion: '3 × 10 kg = 30,000 g',
      status: 'ready',
    },
    {
      line: 2,
      description: 'Vegetable Oil',
      quantity: '2',
      unit: 'jug 20 L',
      unit_price: '38.6',
      line_total: '77.2',
      match: 'matched',
      ingredient_id: 25,
      ingredient_name: 'Vegetable oil',
      grams: null,
      conversion:
        "Volume (20 L) can't be converted to grams; enter the weight.",
      status: 'needs_quantity',
    },
    {
      line: 3,
      description: 'Plain whole-milk yogurt',
      quantity: '10',
      unit: 'tub',
      unit_price: '3.85',
      line_total: '38.5',
      match: 'suggested',
      ingredient_id: 20,
      ingredient_name: 'Plain yoghurt',
      grams: '9071.8474',
      conversion: '10 × 32 oz = 9,071.8474 g',
      status: 'ready',
    },
    {
      line: 4,
      description: 'Takeout container 16 oz',
      quantity: '2',
      unit: 'case',
      unit_price: '32.5',
      line_total: '65',
      match: 'none',
      ingredient_id: null,
      ingredient_name: null,
      grams: null,
      conversion:
        "Not one of this restaurant's ingredients; not added to stock.",
      status: 'skip',
    },
  ],
  checks: [],
  summary:
    'Read 4 lines from Delta Dry Goods Co. invoice DDG-26-0917 ($306.10): 2 ready, 1 needs a quantity, 1 not a stock item.',
  model: 'qwen3.5:9b',
  seconds: 5.7,
};

const applied = {
  recorded: 2,
  already_recorded: 0,
  failed: 1,
  results: [
    {
      line: 1,
      ingredient_name: 'Basmati rice (dry)',
      grams: '30000',
      status: 'recorded',
      detail: null,
    },
    {
      line: 2,
      ingredient_name: 'Vegetable oil',
      grams: '18400',
      status: 'recorded',
      detail: null,
    },
    {
      line: 3,
      ingredient_name: 'Plain yoghurt',
      grams: '9071.8474',
      status: 'failed',
      detail:
        "Stock for this ingredient hasn't been opened, so a delivery can't be added.",
    },
  ],
  summary: 'Added 2 of 3 lines to stock. 1 failed: Plain yoghurt.',
};

const photo = () =>
  new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3])], 'delta.jpg', {
    type: 'image/jpeg',
  });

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

async function mountPage() {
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

/** fetch stub: proposal for /read, `applyResponse` for /apply, [] otherwise. */
function stubAgent(applyResponse: Response = Response.json(applied)) {
  const calls: Array<{ url: string; body: Record<string, unknown> }> = [];
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes('/agent/invoices/')) {
        calls.push({ url, body: JSON.parse(String(init?.body)) });
        return Promise.resolve(
          url.endsWith('/read') ? Response.json(proposal) : applyResponse,
        );
      }
      return Promise.resolve(Response.json([]));
    }),
  );
  return calls;
}

describe('invoice delivery in the Assistant', () => {
  it('reads a photo, lets the manager fix a line, and adds only approved lines', async () => {
    const calls = stubAgent();
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());

    const card = await screen.findByRole('region', {
      name: 'Delivery to approve',
    });
    expect(calls[0].url).toBe(
      'http://127.0.0.1:8001/api/v1/agent/invoices/read',
    );
    expect(calls[0].body).toEqual({
      image: '/9j/4AECAw==',
      media_type: 'image/jpeg',
    });
    expect(within(card).getByText('Not saved yet')).toBeInTheDocument();
    expect(within(card).getByText('Suggested')).toBeInTheDocument();
    expect(
      within(card).getByRole('checkbox', {
        name: 'Add Basmati rice (dry) to stock',
      }),
    ).toBeChecked();
    const oil = within(card).getByRole('checkbox', {
      name: 'Add Vegetable oil to stock',
    });
    expect(oil).not.toBeChecked();
    expect(oil).toBeDisabled();
    expect(
      within(card).getByRole('checkbox', {
        name: 'Add Not a stock item to stock',
      }),
    ).toBeDisabled();
    expect(
      within(card).getByRole('button', { name: 'Add 2 lines to stock' }),
    ).toBeEnabled();

    // Typing a weight for the oil ticks it.
    await user.type(
      within(card).getByRole('textbox', { name: 'Grams of Vegetable oil' }),
      '18400',
    );
    expect(oil).toBeChecked();
    await user.click(
      within(card).getByRole('button', { name: 'Add 3 lines to stock' }),
    );

    const result = await screen.findByRole('region', {
      name: 'Delivery result',
    });
    expect(calls[1].url).toBe(
      'http://127.0.0.1:8001/api/v1/agent/invoices/apply',
    );
    expect(calls[1].body).toEqual({
      proposal_id: proposal.proposal_id,
      supplier: 'Delta Dry Goods Co.',
      invoice_number: 'DDG-26-0917',
      lines: [
        { line: 1, ingredient_id: 1, grams: '30000' },
        { line: 2, ingredient_id: 25, grams: '18400' },
        { line: 3, ingredient_id: 20, grams: '9071.8474' },
      ],
    });
    expect(within(result).getByText('Partly added')).toBeInTheDocument();
    expect(
      within(result).getByText(/Basmati rice \(dry\) \+30,000 g/),
    ).toBeInTheDocument();
    expect(
      within(result).getByText(
        /Plain yoghurt not added: Stock for this ingredient/,
      ),
    ).toBeInTheDocument();
  });

  it('shows price changes against the cost on file', async () => {
    const rice = {
      ...proposal.lines[0],
      price: {
        invoice_per_kg: '1.85',
        on_file_per_kg: '2.80',
        change_percent: '-33.9',
        direction: 'down',
        alert: true,
        text: 'Price down 33.9%: $1.85/kg on this invoice vs $2.80/kg on file.',
      },
    };
    const yoghurt = {
      ...proposal.lines[2],
      price: {
        invoice_per_kg: '4.24',
        on_file_per_kg: '4.20',
        change_percent: '1.0',
        direction: 'up',
        alert: false,
        text: 'Price up 1.0%: $4.24/kg on this invoice vs $4.20/kg on file.',
      },
    };
    const priced = {
      ...proposal,
      lines: [rice, proposal.lines[1], yoghurt, proposal.lines[3]],
    };
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation((url: string) =>
          Promise.resolve(Response.json(url.endsWith('/read') ? priced : [])),
        ),
    );
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());

    const card = await screen.findByRole('region', {
      name: 'Delivery to approve',
    });
    const alert = within(card).getByText(/Price down 33\.9%/);
    expect(alert).toHaveClass('jt-inv-price--down');
    expect(alert).toHaveClass('jt-inv-price--alert');
    const small = within(card).getByText(/Price up 1\.0%/);
    expect(small).not.toHaveClass('jt-inv-price--alert');
    // Lines without a price check (older agent, or no cost on file) show none.
    expect(within(card).getAllByText(/on file/)).toHaveLength(2);
  });

  it('an unticked or invalid line is never sent', async () => {
    const calls = stubAgent();
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    const card = await screen.findByRole('region', {
      name: 'Delivery to approve',
    });
    await user.click(
      within(card).getByRole('checkbox', {
        name: 'Add Plain yoghurt to stock',
      }),
    );
    const rice = within(card).getByRole('textbox', {
      name: 'Grams of Basmati rice (dry)',
    });
    await user.clear(rice);
    await user.type(rice, '0');
    expect(rice).toHaveAttribute('aria-invalid', 'true');
    expect(
      within(card).getByRole('button', { name: 'Add 0 lines to stock' }),
    ).toBeDisabled();
    expect(calls).toHaveLength(1);
  });

  it('discarding saves nothing', async () => {
    const calls = stubAgent();
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    await user.click(await screen.findByRole('button', { name: 'Discard' }));
    expect(
      screen.getByText('Invoice discarded. Nothing was saved.'),
    ).toBeInTheDocument();
    expect(calls.map((call) => call.url)).toEqual([
      'http://127.0.0.1:8001/api/v1/agent/invoices/read',
    ]);
  });

  it("shows the agent's own explanation when a photo can't be read", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) =>
        Promise.resolve(
          url.includes('/agent/invoices/read')
            ? Response.json(
                {
                  detail:
                    "I couldn't read an invoice in that photo. Try a sharp, flat, well-lit photo of the whole page.",
                },
                { status: 422 },
              )
            : Response.json([]),
        ),
      ),
    );
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "I couldn't read an invoice in that photo",
    );
  });

  it('keeps the card for a retry when adding to stock fails', async () => {
    stubAgent(
      Response.json(
        { detail: 'The assistant is unavailable right now.' },
        { status: 503 },
      ),
    );
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    await user.click(
      await screen.findByRole('button', { name: 'Add 2 lines to stock' }),
    );
    const card = await screen.findByRole('region', {
      name: 'Delivery to approve',
    });
    expect(await within(card).findByRole('alert')).toHaveTextContent(
      'you can try again',
    );
    expect(
      within(card).getByRole('button', { name: 'Add 2 lines to stock' }),
    ).toBeEnabled();
  });

  it('Try again resends the same approved lines after a failed delivery', async () => {
    const notAdded = {
      recorded: 0,
      already_recorded: 0,
      failed: 2,
      results: [1, 3].map((line) => ({
        line,
        ingredient_name: line === 1 ? 'Basmati rice (dry)' : 'Plain yoghurt',
        grams: line === 1 ? '30000' : '9071.8474',
        status: 'failed',
        detail: "The inventory service can't record deliveries (HTTP 404).",
      })),
      summary:
        'Added 0 of 2 lines to stock. 2 failed: Basmati rice (dry), Plain yoghurt.',
    };
    const calls = stubAgent();
    vi.mocked(fetch).mockImplementation((url, init) => {
      const href = String(url);
      if (!href.includes('/agent/invoices/'))
        return Promise.resolve(Response.json([]));
      calls.push({ url: href, body: JSON.parse(String(init?.body)) });
      return Promise.resolve(
        href.endsWith('/read')
          ? Response.json(proposal)
          : Response.json(notAdded),
      );
    });
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    await user.click(
      await screen.findByRole('button', { name: 'Add 2 lines to stock' }),
    );
    const result = await screen.findByRole('region', {
      name: 'Delivery result',
    });
    expect(within(result).getByText('Not added')).toBeInTheDocument();
    await user.click(within(result).getByRole('button', { name: 'Try again' }));
    await screen.findByRole('region', { name: 'Delivery result' });
    const applies = calls.filter((call) => call.url.endsWith('/apply'));
    expect(applies).toHaveLength(2);
    expect(applies[1].body).toEqual(applies[0].body);
  });

  it('says when an invoice was already added from an earlier photo', async () => {
    stubAgent(
      Response.json({
        recorded: 0,
        already_recorded: 2,
        failed: 0,
        results: [
          {
            line: 1,
            ingredient_name: 'Basmati rice (dry)',
            grams: '30000',
            status: 'already_recorded',
            detail:
              'Already added from this invoice earlier, so not added again.',
          },
          {
            line: 3,
            ingredient_name: 'Plain yoghurt',
            grams: '9071.8474',
            status: 'already_recorded',
            detail:
              'Already added from this invoice earlier, so not added again.',
          },
        ],
        summary:
          'Added 0 of 2 lines to stock. 2 were already added from this invoice earlier: Basmati rice (dry), Plain yoghurt.',
      }),
    );
    const user = userEvent.setup();
    await mountPage();
    await user.upload(screen.getByTestId('invoice-file'), photo());
    await user.click(
      await screen.findByRole('button', { name: 'Add 2 lines to stock' }),
    );
    const result = await screen.findByRole('region', {
      name: 'Delivery result',
    });
    expect(within(result).getByText('Already in stock')).toBeInTheDocument();
    expect(
      within(result).getByText(
        /Basmati rice \(dry\) 30,000 g already added from this invoice earlier/,
      ),
    ).toBeInTheDocument();
    expect(
      within(result).queryByRole('button', { name: 'Try again' }),
    ).not.toBeInTheDocument();
  });

  it('rejects a file that is not an image without calling the agent', async () => {
    const calls = stubAgent();
    const user = userEvent.setup({ applyAccept: false });
    await mountPage();
    await user.upload(
      screen.getByTestId('invoice-file'),
      new File(['%PDF'], 'invoice.pdf', { type: 'application/pdf' }),
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Choose a photo of the invoice',
    );
    expect(calls).toHaveLength(0);
  });
});

describe('invoice button in demo mode', () => {
  it('is shown but disabled, because reading needs the live agent', async () => {
    vi.stubEnv('VITE_AGENT_MODE', 'demo');
    await mountPage();
    const button = screen.getByRole('button', {
      name: 'Add a supplier invoice photo',
    });
    expect(button).toHaveAttribute('aria-disabled', 'true');
    expect(button).toHaveAttribute(
      'title',
      'Reading invoices needs the live agent',
    );
  });
});

describe('validGrams', () => {
  it('accepts what the backend accepts', async () => {
    const { validGrams } =
      await import('../src/features/assistant/invoice/grams');
    expect(['1', '30000', '9071.8474', '99999999.9999'].every(validGrams)).toBe(
      true,
    );
    expect(
      ['0', '-5', '1.00001', '100000000', 'abc', '', '1e5'].some(validGrams),
    ).toBe(false);
  });
});

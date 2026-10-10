import {
  assistantSchema,
  recommendationSchema,
  decisionSchema,
  type Decision,
} from '../../types/contracts';
import {
  isAgentDemo,
  demo,
  request,
  requestAgent,
} from '../../services/apiClient';
export async function askAssistant(question: string, signal?: AbortSignal) {
  if (!isAgentDemo)
    return requestAgent('/agent/query', assistantSchema, {
      method: 'POST',
      body: JSON.stringify({ question }),
      signal,
    });
  const lower = question.toLowerCase();
  const inventory = /stock|ingredient|inventory|mozzarella/.test(lower);
  const finance = /profit|finance|revenue|cost/.test(lower);
  const weekend = /weekend|saturday|forecast|demand|prepar/.test(lower);
  const evidence = finance
    ? [
        {
          tool: 'finance_service.get_summary',
          label: 'Operating profit · Sep 16–22',
          value: '$7,142',
          href: '/finance',
        },
        {
          tool: 'finance_service.get_summary',
          label: 'Food cost ratio · Sep 16–22',
          value: '29.4%',
          href: '/finance',
        },
      ]
    : inventory
      ? [
          {
            tool: 'demo_inventory_snapshot',
            label: 'Mozzarella · sample balance',
            value: '8 kg on hand',
            href: '/inventory?status=attention',
          },
          {
            tool: 'demo_inventory_snapshot',
            label: 'Mozzarella · sample minimum',
            value: '12 kg minimum',
            href: '/inventory?status=attention',
          },
        ]
      : [];
  return demo(
    assistantSchema,
    {
      run_id: crypto.randomUUID(),
      generated_at: new Date().toISOString(),
      answer: finance
        ? 'In this sample week, operating profit is $7,142 and food cost is 29.4% of revenue. These are separate UI fixtures, not results from the takeaway datasets.'
        : inventory
          ? 'This separate inventory demo has 8 kg of mozzarella against a 12 kg minimum, a 4 kg gap. This is a threshold comparison, not a model forecast or stock record from the takeaway datasets.'
          : weekend
            ? 'Current demand forecasts and weekend ingredient requirements are unavailable. The active takeaway model uses historical recorded orders. Open the Takeaway model page for measured results and coverage; no synthetic forecast fallback is used.'
            : 'This is a scripted demo, not a live AI model. Ask about the model results, sample inventory or sample finance.',
      evidence,
      recommendation:
        !finance && inventory
          ? {
              id: crypto.randomUUID(),
              title: 'Review mozzarella replenishment',
              detail:
                'Separate inventory demo: restore the sample minimum. The sample price is $12 per kg; no forecast or purchase is implied.',
              suggested_quantity: 4,
              unit: 'kg',
              estimated_cost: '48.00',
              status: 'pending',
            }
          : null,
    },
    signal,
  );
}
export async function decide(
  id: string,
  input: Decision,
  signal?: AbortSignal,
) {
  const decision = decisionSchema.parse(input);
  if (!isAgentDemo)
    return request(
      `/recommendations/${encodeURIComponent(id)}/decision`,
      recommendationSchema,
      {
        method: 'POST',
        body: JSON.stringify(decision),
        signal,
      },
    );
  return demo(
    recommendationSchema,
    {
      id,
      title: 'Review mozzarella replenishment',
      detail:
        'Decision recorded in this demo session only. No purchase or inventory change was made.',
      suggested_quantity: decision.quantity ?? 4,
      unit: 'kg',
      estimated_cost: ((decision.quantity ?? 4) * 12).toFixed(2),
      status: decision.status,
    },
    signal,
  );
}

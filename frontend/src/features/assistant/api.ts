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
  const supported = inventory || finance || weekend;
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
    : supported
      ? [
          {
            tool: 'forecast_service.forecast_demand',
            label: 'Saturday · demo-demand-v1',
            value: '218 expected orders',
            href: '/forecast',
          },
          {
            tool: 'inventory_service.project_shortage',
            label: 'Mozzarella · projected requirement',
            value: '18 kg needed · 8 kg available',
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
        ? 'In this sample week, operating profit is $7,142 and food cost is 29.4% of revenue. The demo comparison shows profit increasing 16.4%. A real explanation of the drivers requires the finance service’s period comparison; this demo cannot establish why profit changed.'
        : supported
          ? 'The sample forecast suggests a busy Saturday with 218 orders. Mozzarella needs attention: projected demand requires 18 kg and you have 8 kg available, leaving a 10 kg shortage. Tomatoes and basil also need review. Confirm the proposed mozzarella replenishment before taking action.'
          : 'This is a scripted demo, not a live AI model. Try asking about weekend readiness, low-stock ingredients, or this week’s profit. In connected mode, your team’s agent service will handle the question.',
      evidence,
      recommendation:
        !finance && supported
          ? {
              id: crypto.randomUUID(),
              title: 'Review mozzarella replenishment',
              detail:
                'Proposed for Saturday service. The sample estimate is $12 per kg; confirm your supplier’s current price.',
              suggested_quantity: 10,
              unit: 'kg',
              estimated_cost: '120.00',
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
      { method: 'POST', body: JSON.stringify(decision), signal },
    );
  // Demo decisions record manager intent only. They do not purchase or alter inventory.
  return demo(
    recommendationSchema,
    {
      id,
      title: 'Review mozzarella replenishment',
      detail:
        'Decision recorded in this demo session only. No purchase or inventory change was made.',
      suggested_quantity: decision.quantity ?? 10,
      unit: 'kg',
      estimated_cost: '120.00',
      status: decision.status,
      decision_note: decision.note,
    },
    signal,
  );
}

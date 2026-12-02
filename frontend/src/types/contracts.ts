import { z } from 'zod';
const internalHref = z
  .string()
  .refine(
    (value) =>
      /^\/(?:inventory|finance|forecast|menu|orders|dashboard\/live|inventory\/live)?(?:\?[^#]*)?$/.test(
        value,
      ),
    'Evidence links must point to a supported workspace page',
  );
export const money = z.string().regex(/^-?\d+(\.\d{1,2})?$/);
export const periodSchema = z.enum(['7d', '30d']);
export type Period = z.infer<typeof periodSchema>;
const metricSchema = z.object({
  label: z.string(),
  value: z.string(),
  change: z.string(),
  direction: z.enum(['up', 'down']),
  positive: z.boolean(),
  description: z.string(),
});
export const trendSchema = z.object({
  date: z.string(),
  revenue: z.number(),
  previous: z.number(),
  profit: z.number(),
  orders: z.number(),
});
export const menuSchema = z.object({
  id: z.number(),
  name: z.string(),
  category: z.string(),
  price: money,
  food_cost: money,
  contribution: money,
  margin: z.number(),
  sold: z.number(),
  revenue: money,
  status: z.enum(['Star', 'Popular', 'Opportunity']),
  color: z.string(),
  ingredients: z.array(z.string()),
});
export const inventorySchema = z.object({
  id: z.number(),
  ingredient_name: z.string(),
  category: z.string(),
  quantity: z.number(),
  unit: z.string(),
  low_stock: z.boolean(),
  status: z.enum(['Healthy', 'Low stock', 'Critical']),
  minimum: z.number(),
  capacity: z.number(),
  usage: z.number(),
  waste: z.number(),
  required: z.number(),
  shortage: z.number(),
  supplier: z.string(),
  updated_at: z.string(),
});
export const orderSchema = z.object({
  id: z.string(),
  placed_at: z.string(),
  channel: z.enum(['Dine-in', 'Takeaway', 'Delivery']),
  items: z.array(z.object({ name: z.string(), quantity: z.number() })),
  total: money,
  status: z.enum(['Completed', 'Preparing', 'Cancelled']),
});
export const dashboardSchema = z.object({
  period_label: z.string(),
  comparison_label: z.string(),
  updated_at: z.string(),
  metrics: z.array(metricSchema),
  trend: z.array(trendSchema),
  channels: z.array(
    z.object({
      name: z.string(),
      value: z.number(),
      revenue: money,
      color: z.string(),
    }),
  ),
  top_items: z.array(menuSchema),
  alerts: z.array(
    z.object({
      id: z.number(),
      title: z.string(),
      detail: z.string(),
      severity: z.enum(['warning', 'info']),
      href: internalHref,
    }),
  ),
});
export const financeSchema = z.object({
  metrics: z.array(metricSchema),
  trend: z.array(trendSchema),
  revenue: money,
  food_cost: money,
  gross_profit: money,
  operating_expenses: money,
  operating_profit: money,
  expenses: z.array(
    z.object({
      id: z.number(),
      category: z.string(),
      description: z.string(),
      amount: money,
      date: z.string(),
      share: z.number(),
      color: z.string(),
    }),
  ),
});
export const evidenceSchema = z.object({
  tool: z.string(),
  label: z.string(),
  value: z.string(),
  // Empty for facts with no page to open (figures from an attached spreadsheet).
  href: internalHref.or(z.literal('')),
});
export const recommendationSchema = z.object({
  id: z.string(),
  title: z.string(),
  detail: z.string(),
  suggested_quantity: z.number(),
  unit: z.string(),
  estimated_cost: money,
  status: z.enum(['pending', 'approved', 'modified', 'dismissed']),
  decision_note: z.string().optional(),
});
// A supplier's public web page. Links open in a new tab; photos load only over https.
const webLink = z
  .string()
  .max(2048)
  .refine((value) => /^https?:\/\//i.test(value), 'Must be a web link');
export const productSchema = z.object({
  supplier: z.string().max(200),
  title: z.string().max(200),
  url: webLink,
  // Only a price the page itself shows; null means "not listed".
  price: z.string().max(40).nullable(),
  image_url: z
    .string()
    .max(1000)
    .refine((value) => value.startsWith('https://'), 'Photos must use https')
    .nullable(),
});
export const assistantSchema = z.object({
  run_id: z.string(),
  answer: z.string(),
  generated_at: z.string(),
  evidence: z.array(evidenceSchema),
  recommendation: recommendationSchema.nullable(),
  // Which model wrote the reply. "cloud" only when the local model couldn't be
  // reached; missing from agents older than the cloud fallback.
  answered_by: z
    .object({
      location: z.enum(['local', 'cloud']),
      model: z.string(),
      // "skill": a skill that needs the cloud model; "fallback": local unreachable.
      reason: z.enum(['skill', 'fallback']).nullable().optional(),
    })
    .nullable()
    .optional(),
  // Supplier product cards (supplier search only); missing from older agents.
  products: z.array(productSchema).max(5).optional(),
});
export const decisionSchema = z.object({
  status: z.enum(['approved', 'modified', 'dismissed']),
  quantity: z.number().positive().optional(),
  note: z.string().max(500),
});
export type Dashboard = z.infer<typeof dashboardSchema>;
export type InventoryItem = z.infer<typeof inventorySchema>;
export type MenuItem = z.infer<typeof menuSchema>;
export type Order = z.infer<typeof orderSchema>;
export type Finance = z.infer<typeof financeSchema>;
export type AssistantResponse = z.infer<typeof assistantSchema>;
export type Recommendation = z.infer<typeof recommendationSchema>;
export type Product = z.infer<typeof productSchema>;
export type Decision = z.infer<typeof decisionSchema>;

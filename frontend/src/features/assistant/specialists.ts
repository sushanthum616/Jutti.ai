import type { IconName } from './icons';

/**
 * The three specialist roles of the one JUTTI.AI agent (landing page: Orchestrator
 * gold, Inventory sage, Analyst amber). The agent tags each step with its role
 * in code (agents/streaming.py TOOL_ROLES); roleForTool is only the fallback for
 * an agent that sends none.
 */
export type Role = 'orchestrator' | 'inventory' | 'analyst';
export interface Specialist {
  name: string;
  tone: 'gold' | 'sage' | 'amber';
  icon: IconName;
}
export const SPECIALISTS: Record<Role, Specialist> = {
  orchestrator: { name: 'Orchestrator', tone: 'gold', icon: 'logo' },
  inventory: { name: 'Inventory', tone: 'sage', icon: 'box' },
  analyst: { name: 'Analyst', tone: 'amber', icon: 'trend' },
};

export function roleForTool(tool: string): Role {
  if (
    /stock|inventory|waste|ingredient|shortage|web_search|fetch_page/.test(tool)
  )
    return 'inventory';
  if (/sales|compare|revenue|finance|forecast|dishes|analyze_file/.test(tool))
    return 'analyst';
  return 'orchestrator';
}

/** The specialist a tool belongs to, for its colour, icon and name. */
export function toolFamily(tool: string): Specialist {
  return SPECIALISTS[roleForTool(tool)];
}

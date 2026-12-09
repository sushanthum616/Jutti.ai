import {
  effectivePersonalState,
  resolveInboxActionRoute,
  type InboxAction,
  type InboxItem,
  type InboxKind,
  type PersonalNotificationState,
  type ResolutionReason,
} from '../../types/phaseAContracts';
import { ICONS } from './nav';

export type InboxTone = 'bad' | 'good' | 'brand' | 'info';

export interface PresentedInboxItem {
  id: string;
  title: string;
  body: string;
  conditionLabel: string;
  personalLabel: string;
  personalState: PersonalNotificationState;
  unread: boolean;
  tone: InboxTone;
  icon: string;
  to: string;
  actionLabel: string;
  unknownStockNotice: boolean;
}

const KIND_DEFAULT_TITLE: Record<InboxKind, string> = {
  LOW_STOCK: 'Low stock alert',
  SALE_NEEDS_REVIEW: 'Sale needs review',
  POS_CONNECTION_ISSUE: 'POS connection issue',
  POS_SYNC_FAILURE: 'POS sync failure',
  WASTE_FOLLOW_UP: 'Waste follow-up',
  INVENTORY_SETUP_REQUIRED: 'Inventory setup required',
};

const KIND_ICON: Record<InboxKind, string> = {
  LOW_STOCK: ICONS.box,
  SALE_NEEDS_REVIEW: ICONS.cart,
  POS_CONNECTION_ISSUE: ICONS.plug,
  POS_SYNC_FAILURE: ICONS.plug,
  WASTE_FOLLOW_UP: ICONS.trend,
  INVENTORY_SETUP_REQUIRED: ICONS.box,
};

const ACTION_LABEL: Record<InboxAction, string> = {
  VIEW_INVENTORY: 'View inventory',
  UPDATE_INVENTORY: 'Update stock',
  VIEW_HISTORY: 'View history',
  REVIEW_SALE: 'Review sale',
  REVIEW_CONNECTION: 'Check connection',
  RECORD_WASTE: 'Record waste',
  COMPLETE_SETUP: 'Complete setup',
};

const RESOLUTION_TEXT: Record<ResolutionReason, string> = {
  recovered: 'Resolved · stock recovered',
  ingredient_inactive: 'Closed · ingredient inactive',
  threshold_removed: 'Closed · threshold removed',
};

const PERSONAL_LABEL: Record<PersonalNotificationState, string> = {
  UNREAD: 'Unread',
  READ: 'Read',
  ACKNOWLEDGED: 'Acknowledged',
  SNOOZED: 'Snoozed',
};

export function presentInboxItem(
  item: InboxItem,
  nowMs = Date.now(),
): PresentedInboxItem {
  const personalState = effectivePersonalState(
    item.personal_state,
    item.snoozed_until,
    nowMs,
  );
  const conditionLabel =
    item.condition_state === 'RESOLVED'
      ? item.resolution_reason
        ? RESOLUTION_TEXT[item.resolution_reason]
        : 'Resolved'
      : item.condition === 'unknown_stock'
        ? 'Open · stock unknown'
        : 'Open condition';

  let personalLabel = PERSONAL_LABEL[personalState];
  if (personalState === 'SNOOZED' && item.snoozed_until) {
    const d = new Date(item.snoozed_until);
    if (!Number.isNaN(d.getTime())) {
      personalLabel = `Snoozed until ${d.toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
      })}`;
    }
  }

  const tone: InboxTone =
    item.condition_state === 'RESOLVED'
      ? 'good'
      : item.kind === 'POS_CONNECTION_ISSUE' ||
          item.kind === 'POS_SYNC_FAILURE' ||
          item.kind === 'LOW_STOCK'
        ? 'bad'
        : 'brand';

  return {
    id: item.incident_id,
    title: item.title ?? KIND_DEFAULT_TITLE[item.kind],
    body:
      item.body ??
      `${ACTION_LABEL[item.action]} for record #${item.resource_id}.`,
    conditionLabel,
    personalLabel,
    personalState,
    unread: personalState === 'UNREAD',
    tone,
    icon: KIND_ICON[item.kind],
    to: resolveInboxActionRoute(item.action, item.resource_id),
    actionLabel: ACTION_LABEL[item.action],
    unknownStockNotice:
      item.condition_state === 'OPEN' && item.condition === 'unknown_stock',
  };
}

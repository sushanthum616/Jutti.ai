import { useContext, useSyncExternalStore } from 'react';
import type { CurrentUser } from '../../features/auth/currentUserApi';
import { getSession, subscribeSession } from '../../features/auth/session';
import { RestaurantContext } from '../../app/restaurantContext';
import { isDemo } from '../../services/apiClient';

/** What the org card (sidebar, More sheet) shows: a name and one detail line. */
export interface OrgIdentity {
  name: string;
  detail: string;
}

const ROLE: Record<CurrentUser['user']['role'], string> = {
  owner: 'Owner',
  manager: 'Manager',
  staff: 'Staff',
};

export interface OrgInputs {
  account?: CurrentUser | null;
  restaurantName?: string | null;
  /** Account-scoped reports route: never borrow the checkpoint restaurant selection. */
  accountReports?: boolean;
}

/**
 * Signed-in account first (restaurant + "name · role"), else the restaurant picked in
 * RestaurantProvider, else a neutral prompt. Never invents an organisation.
 */
export function orgIdentity({
  account,
  restaurantName,
  accountReports = false,
}: OrgInputs): OrgIdentity {
  if (account)
    return {
      name: account.restaurant.name,
      detail: `${account.user.name} · ${ROLE[account.user.role]}`,
    };
  if (accountReports)
    return { name: 'Account workspace', detail: 'Sign in to see your team' };
  if (restaurantName)
    return { name: restaurantName, detail: 'Restaurant · Read-only' };
  return isDemo
    ? { name: 'Demo restaurant', detail: 'Sample data' }
    : { name: 'Choose a restaurant', detail: 'Open Connections to pick one' };
}

/** orgIdentity() from the live session + RestaurantProvider (works without a provider). */
export function useOrgIdentity(accountReports = false): OrgIdentity {
  const session = useSyncExternalStore(subscribeSession, getSession);
  const restaurant = useContext(RestaurantContext)?.restaurant ?? null;
  return orgIdentity({
    account: session.account,
    restaurantName: accountReports ? null : restaurant?.name,
    accountReports,
  });
}

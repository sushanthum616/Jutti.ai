import { useRestaurant } from '../../app/restaurantContext';
import { isAgentDemo } from '../../services/apiClient';

function initials(name: string) {
  return (
    name
      .split(/\s+/)
      .filter((word) => /^[A-Za-z0-9]/.test(word))
      .slice(0, 2)
      .map((word) => word[0].toUpperCase())
      .join('') || 'J'
  );
}

/**
 * The design's org card, used honestly: the agent answers for its server-configured
 * restaurant, which the dashboard's restaurant selection does not change.
 */
export function ScopeNote() {
  const { restaurant } = useRestaurant();
  if (isAgentDemo)
    return (
      <div className="jt-ask-org">
        <span className="jt-ask-org__avatar" aria-hidden="true">
          J.
        </span>
        <span className="jt-ask-org__text">
          <span className="jt-ask-org__name">Scripted demo</span>
          <span className="jt-ask-org__sub">
            Sample answers · no live AI connection
          </span>
        </span>
      </div>
    );
  return (
    <div
      className="jt-ask-org"
      role="note"
      aria-label="Assistant restaurant scope"
    >
      <span className="jt-ask-org__avatar" aria-hidden="true">
        {restaurant ? initials(restaurant.name) : '–'}
      </span>
      <span className="jt-ask-org__text">
        <span className="jt-ask-org__name">
          {restaurant
            ? `${restaurant.name} (#${restaurant.id})`
            : 'No restaurant selected in the live dashboard.'}
        </span>
        <span className="jt-ask-org__sub">
          Dashboard selection. The agent answers for its server-configured
          restaurant.
        </span>
      </span>
    </div>
  );
}

import { Link } from 'react-router-dom';
import { Icon, type IconName } from './icons';
import { toolFamily } from './specialists';
import { isAgentDemo } from '../../services/apiClient';
import { highlightNumbers } from './highlightNumbers';
import type { Entry } from './useAssistantChat';

function evidenceIcon(tool: string): IconName {
  const family = toolFamily(tool);
  if (family.icon === 'box') return 'box';
  if (family.icon === 'trend') return 'chart';
  return 'doc';
}

/** The evidence rows for one answer; each links into the app page it came from. */
export function EvidenceList({ entry }: { entry: Entry }) {
  const { response } = entry;
  return (
    <>
      {!response.evidence.length && (
        <p className="jt-ask-ev__empty">
          No evidence sources were returned with this answer.
        </p>
      )}
      <ul className="jt-ask-ev__list">
        {response.evidence.map((item, index) => {
          const body = (
            <>
              <span className="jt-ask-ev__icon">
                <Icon name={evidenceIcon(item.tool)} size={16} />
              </span>
              <span className="jt-ask-ev__text">
                <span className="jt-ask-ev__title">{item.label}</span>
                <span className="jt-ask-ev__meta">
                  {item.tool} ·{' '}
                  {isAgentDemo
                    ? 'Fixture'
                    : item.href
                      ? 'Cited source'
                      : 'Your attached file'}
                </span>
              </span>
              <strong className="jt-ask-ev__value">
                {highlightNumbers(item.value)}
              </strong>
            </>
          );
          return (
            // Position in the key: two items can share a tool and label.
            <li key={`${index}-${item.tool}-${item.label}`}>
              {item.href ? (
                <Link to={item.href} className="jt-ask-ev__item">
                  {body}
                </Link>
              ) : (
                <div className="jt-ask-ev__item">{body}</div>
              )}
            </li>
          );
        })}
      </ul>
      <span className="jt-ask-ev__run">
        Run {response.run_id} ·{' '}
        {new Date(response.generated_at).toLocaleTimeString()}
      </span>
    </>
  );
}

interface EvidencePanelProps {
  entry: Entry;
  onClose: () => void;
}

/** Chat.dc.html right-hand Evidence panel (desktop). */
export function EvidencePanel({ entry, onClose }: EvidencePanelProps) {
  return (
    <aside aria-label="Evidence" className="jt-ask-ev">
      <div className="jt-ask-ev__head">
        <h2 className="jt-ask-ev__h">Evidence</h2>
        <button
          type="button"
          className="jt-ask-round jt-ask-round--sm"
          aria-label="Close evidence panel"
          onClick={onClose}
        >
          <Icon name="close" size={15} strokeWidth={2} />
        </button>
      </div>
      <span className="jt-ask-ev__intro">
        Everything JUTTI.AI used for this answer. Tap any item to open it.
      </span>
      <EvidenceList entry={entry} />
    </aside>
  );
}

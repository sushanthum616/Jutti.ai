import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon, JTile } from './icons';
import { ScopeNote } from './ScopeNote';
import type { Chat } from './useAssistantChat';

interface HistoryListProps {
  chats: Chat[];
  activeChat: number;
  disabled: boolean;
  onNewChat: () => void;
  onSelect: (id: number) => void;
}

/** New chat + search + the session's chats. Shared by the desktop sidebar and the phone sheet. */
export function HistoryList({
  chats,
  activeChat,
  disabled,
  onNewChat,
  onSelect,
}: HistoryListProps) {
  const [query, setQuery] = useState('');
  const needle = query.trim().toLowerCase();
  const shown = needle
    ? chats.filter((chat) =>
        chat.entries[0].question.toLowerCase().includes(needle),
      )
    : chats;
  return (
    <>
      <button
        type="button"
        className="jt-ask-newchat"
        onClick={onNewChat}
        disabled={disabled}
      >
        <Icon name="plus" size={16} strokeWidth={2.2} />
        New chat
      </button>
      {chats.length > 0 && (
        <>
          <label htmlFor="jt-ask-find" className="jt-sr-only">
            Search chats
          </label>
          <input
            id="jt-ask-find"
            type="search"
            className="jt-ask-find"
            placeholder="Search chats"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </>
      )}
      <div className="jt-ask-history__group">
        <span className="jt-ask-history__label">Today</span>
        {!chats.length && (
          <p className="jt-ask-history__empty">
            Your conversations appear here. They are only kept while this page
            is open.
          </p>
        )}
        {chats.length > 0 && !shown.length && (
          <p className="jt-ask-history__empty">No chats match “{query}”.</p>
        )}
        {shown.map((chat) => (
          <button
            key={chat.id}
            type="button"
            className="jt-ask-history__item"
            aria-pressed={chat.id === activeChat}
            disabled={disabled}
            onClick={() => onSelect(chat.id)}
          >
            <span>{chat.entries[0].question}</span>
          </button>
        ))}
      </div>
    </>
  );
}

interface HistorySidebarProps extends HistoryListProps {
  className?: string;
}

/** Desktop chat-history panel (Chat.dc.html aside). */
export function HistorySidebar({ className, ...list }: HistorySidebarProps) {
  return (
    <aside
      id="jt-ask-history"
      aria-label="Chat history"
      className={`jt-ask-side ${className ?? ''}`}
    >
      <Link
        to="/dashboard/live"
        className="jt-ask-brand"
        aria-label="JUTTI.AI home"
      >
        <JTile variant="side" />
        <span className="jt-ask-brand__word">JUTTI.AI</span>
      </Link>
      <HistoryList {...list} />
      <div className="jt-ask-side__foot">
        <Link to="/dashboard/live" className="jt-ask-side__link">
          <Icon name="dashboard" size={18} strokeWidth={1.7} />
          Dashboards
        </Link>
        <ScopeNote />
      </div>
    </aside>
  );
}

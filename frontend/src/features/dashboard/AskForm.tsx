import { useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { assistantHref } from './model';

interface AskFormProps {
  /** Visually hidden label for the text field. */
  label: string;
  placeholder: string;
  /** Sent when the field is left empty (e.g. the chart's default question). */
  fallbackQuestion?: string;
  className?: string;
  /** Class of the <label> that wraps `leading` + the input. */
  fieldClassName?: string;
  inputClassName?: string;
  /** Decorative content before the input (the chart row's pencil icon). */
  leading?: ReactNode;
  /** Content after the field; include a type="submit" button if needed. */
  children?: ReactNode;
  role?: 'search';
}

/**
 * A text field that hands its question to the Assistant page
 * (`/assistant?question=…`). The dashboard itself never calls the agent.
 */
export function AskForm({
  label,
  placeholder,
  fallbackQuestion,
  className,
  fieldClassName,
  inputClassName,
  leading,
  children,
  role,
}: AskFormProps) {
  const navigate = useNavigate();
  const [text, setText] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    const question = text.trim() || fallbackQuestion?.trim();
    if (question) navigate(assistantHref(question));
  }

  return (
    <form className={className} onSubmit={submit} role={role}>
      <label className={fieldClassName}>
        {leading}
        <span className="jt-sr-only">{label}</span>
        <input
          type={role === 'search' ? 'search' : 'text'}
          className={inputClassName}
          placeholder={placeholder}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      {children}
    </form>
  );
}

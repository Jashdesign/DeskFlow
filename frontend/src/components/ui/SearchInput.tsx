import { Search } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { cx } from '@/lib/cx';

import { controlStyles } from './styles';

const DEBOUNCE_MS = 350;

interface SearchInputProps {
  label: string;
  /** The applied search (for example from the URL). */
  value: string;
  /** Called once typing pauses. */
  onSearch: (value: string) => void;
  placeholder?: string;
  className?: string;
}

export function SearchInput({ label, value, onSearch, placeholder, className }: SearchInputProps) {
  const [text, setText] = useState(value);
  const [appliedValue, setAppliedValue] = useState(value);
  const timer = useRef<number | undefined>(undefined);

  // Follow outside changes, such as the back button or "Clear filters".
  if (value !== appliedValue) {
    setAppliedValue(value);
    setText(value);
  }

  useEffect(() => () => window.clearTimeout(timer.current), []);

  return (
    <div className={cx('relative', className)}>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400" aria-hidden />
      <input
        type="search"
        aria-label={label}
        placeholder={placeholder}
        value={text}
        onChange={(event) => {
          const next = event.target.value;
          setText(next);
          window.clearTimeout(timer.current);
          timer.current = window.setTimeout(() => onSearch(next), DEBOUNCE_MS);
        }}
        className={controlStyles(false, 'h-10 pl-9')}
      />
    </div>
  );
}

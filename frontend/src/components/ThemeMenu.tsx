import { Monitor, Moon, Sun } from 'lucide-react';

import { Menu } from '@/components/ui/Menu';
import { type Theme, setTheme, useTheme } from '@/lib/theme';

const THEMES: { theme: Theme; label: string; icon: typeof Sun }[] = [
  { theme: 'light', label: 'Light', icon: Sun },
  { theme: 'dark', label: 'Dark', icon: Moon },
  { theme: 'system', label: 'System', icon: Monitor },
];

/** Light, dark or the device's setting, remembered in this browser. */
export function ThemeMenu() {
  const current = useTheme();
  const CurrentIcon = THEMES.find(({ theme }) => theme === current)?.icon ?? Monitor;
  return (
    <Menu
      label="Theme"
      triggerClassName="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-700"
      trigger={<CurrentIcon className="size-5" aria-hidden />}
      items={THEMES.map(({ theme, label, icon }) => ({
        label,
        icon,
        checked: theme === current,
        onSelect: () => setTheme(theme),
      }))}
    />
  );
}

import { cx } from '@/lib/cx';

const BUTTON_VARIANTS = {
  primary:
    'bg-brand-600 text-white shadow-sm hover:bg-brand-700 disabled:bg-brand-300 dark:hover:bg-brand-500 dark:disabled:bg-brand-600/50',
  secondary: 'border border-slate-300 bg-surface text-slate-700 shadow-sm hover:bg-slate-50 disabled:text-slate-400',
  ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 disabled:text-slate-300',
  ghostDanger: 'text-red-700 hover:bg-red-50 hover:text-red-800 disabled:text-red-300',
  danger: 'bg-red-600 text-white shadow-sm hover:bg-red-700 disabled:bg-red-300 dark:hover:bg-red-500 dark:disabled:bg-red-600/50',
  // For use on the brand-coloured panels of the public site.
  inverse: 'border border-white/40 text-white hover:bg-white/10',
};

const BUTTON_SIZES = {
  sm: 'h-8 px-3 text-sm',
  md: 'h-10 px-4 text-sm',
  lg: 'h-12 px-6 text-base',
};

export type ButtonVariant = keyof typeof BUTTON_VARIANTS;
export type ButtonSize = keyof typeof BUTTON_SIZES;

/** Button look, also used for links that act as buttons. */
export function buttonStyles(variant: ButtonVariant = 'primary', size: ButtonSize = 'md', className?: string) {
  return cx(
    'inline-flex items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed',
    BUTTON_VARIANTS[variant],
    BUTTON_SIZES[size],
    className,
  );
}

export function controlStyles(invalid: boolean, className?: string) {
  return cx(
    'block w-full rounded-lg border bg-surface px-3 text-sm text-slate-900 shadow-sm placeholder:text-slate-400',
    'focus:border-brand-500 focus:ring-2 focus:ring-brand-200 focus:outline-none disabled:bg-slate-50 disabled:text-slate-500',
    invalid ? 'border-red-400' : 'border-slate-300',
    className,
  );
}

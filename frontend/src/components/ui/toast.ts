import { createContext, useContext } from 'react';

export interface Toaster {
  success: (message: string) => void;
  error: (message: string) => void;
}

export const ToastContext = createContext<Toaster | null>(null);

export function useToast() {
  const toaster = useContext(ToastContext);
  if (!toaster) throw new Error('useToast must be used inside <ToastProvider>.');
  return toaster;
}

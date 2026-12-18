import { createContext, useContext } from 'react';

import type { Site } from './site';

export const SiteContext = createContext<Site>({ kind: 'local' });

export function useSite() {
  return useContext(SiteContext);
}

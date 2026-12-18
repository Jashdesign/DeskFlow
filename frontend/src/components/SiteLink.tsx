import type { ComponentProps } from 'react';
import { Link } from 'react-router';

import { isExternalHref } from '@/config/site';

/** A router link, or a plain link when the target is on another DeskFlow host. */
export function SiteLink({ href, ...props }: Omit<ComponentProps<'a'>, 'href'> & { href: string }) {
  if (isExternalHref(href)) return <a href={href} {...props} />;
  return <Link to={href} {...props} />;
}

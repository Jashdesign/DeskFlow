import { describe, expect, it } from 'vitest';

import { platformHref, portalHref, resolveSite, staffHref } from './site';

const ROOT = 'deskflow.test';

describe('resolveSite', () => {
  it('runs every part of DeskFlow on one origin when no root domain is set', () => {
    expect(resolveSite('localhost', '')).toEqual({ kind: 'local' });
    expect(resolveSite('acme.deskflow.test', '')).toEqual({ kind: 'local' });
  });

  it('maps the root domain, the app host and organization subdomains', () => {
    expect(resolveSite('deskflow.test', ROOT)).toEqual({ kind: 'public', rootDomain: ROOT });
    expect(resolveSite('www.deskflow.test', ROOT)).toEqual({ kind: 'public', rootDomain: ROOT });
    expect(resolveSite('app.deskflow.test', ROOT)).toEqual({ kind: 'staff', rootDomain: ROOT });
    expect(resolveSite('admin.deskflow.test', ROOT)).toEqual({ kind: 'platform', rootDomain: ROOT });
    expect(resolveSite('Acme-Support.deskflow.test', ROOT)).toEqual({ kind: 'portal', rootDomain: ROOT, slug: 'acme-support' });
  });

  it('never treats reserved, nested, malformed or look-alike hosts as a portal', () => {
    for (const host of ['api.deskflow.test', 'a.admin.deskflow.test', 'a.b.deskflow.test', 'acme_x.deskflow.test', 'evil-deskflow.test', 'deskflow.test.evil.example']) {
      expect(resolveSite(host, ROOT)).toEqual({ kind: 'local' });
    }
  });
});

describe('links between sites', () => {
  it('uses path prefixes on a single origin', () => {
    expect(staffHref({ kind: 'local' }, '/tickets')).toBe('/app/tickets');
    expect(portalHref({ kind: 'local' }, 'acme', '/tickets')).toBe('/portal/acme/tickets');
    expect(platformHref({ kind: 'local' }, '/plans')).toBe('/platform/plans');
  });

  it('uses the right subdomain in production', () => {
    const portal = { kind: 'portal', rootDomain: ROOT, slug: 'acme' } as const;
    // jsdom serves the page from http://localhost:3000.
    expect(staffHref(portal, '/login')).toBe('http://app.deskflow.test:3000/login');
    expect(portalHref(portal, 'acme', '/tickets')).toBe('/tickets');
    expect(portalHref({ kind: 'staff', rootDomain: ROOT }, 'acme', '/')).toBe('http://acme.deskflow.test:3000/');
    expect(platformHref({ kind: 'platform', rootDomain: ROOT }, '/plans')).toBe('/plans');
    expect(platformHref({ kind: 'staff', rootDomain: ROOT }, '/login')).toBe('http://admin.deskflow.test:3000/login');
  });
});

import { HttpResponse, http } from 'msw';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { apiUrl, server } from '@/test/server';

import { api } from './client';
import { ApiError, toApiError } from './errors';
import { getAccessToken, getRefreshToken, onSessionExpired, startSession } from './tokens';

/** The ApiError a request fails with. */
async function failure(request: Promise<unknown>) {
  try {
    await request;
  } catch (error) {
    return toApiError(error);
  }
  throw new Error('Expected the request to fail.');
}

const tokenRejected = () => HttpResponse.json({ detail: 'Given token not valid', code: 'token_not_valid' }, { status: 401 });

describe('token refresh', () => {
  const unsubscribe: (() => void)[] = [];
  afterEach(() => unsubscribe.splice(0).forEach((stop) => stop()));

  it('refreshes once for concurrent 401s and retries each request with the new token', async () => {
    startSession({ access: 'expired-access', refresh: 'refresh-1' });
    const refreshBodies: unknown[] = [];
    server.use(
      http.post(apiUrl('/auth/refresh/'), async ({ request }) => {
        refreshBodies.push(await request.json());
        return HttpResponse.json({ access: 'new-access', refresh: 'refresh-2' });
      }),
      http.get(apiUrl('/things/:id/'), ({ request, params }) =>
        request.headers.get('Authorization') === 'Bearer new-access' ? HttpResponse.json({ id: params.id }) : tokenRejected(),
      ),
    );

    const responses = await Promise.all(['1', '2', '3'].map((id) => api.get(`/things/${id}/`)));

    expect(responses.map((response) => response.data as unknown)).toEqual([{ id: '1' }, { id: '2' }, { id: '3' }]);
    // With rotation a second refresh with the same token would be rejected.
    expect(refreshBodies).toEqual([{ refresh: 'refresh-1' }]);
    expect(getAccessToken()).toBe('new-access');
    expect(getRefreshToken()).toBe('refresh-2');
  });

  it('ends the session once when the refresh token is rejected', async () => {
    startSession({ access: 'expired-access', refresh: 'revoked' });
    const expired = vi.fn();
    unsubscribe.push(onSessionExpired(expired));
    let refreshCalls = 0;
    let requestCalls = 0;
    server.use(
      http.post(apiUrl('/auth/refresh/'), () => {
        refreshCalls += 1;
        return tokenRejected();
      }),
      http.get(apiUrl('/things/1/'), () => {
        requestCalls += 1;
        return tokenRejected();
      }),
    );

    await expect(api.get('/things/1/')).rejects.toMatchObject({ status: 401 });
    expect([refreshCalls, requestCalls]).toEqual([1, 1]);
    expect(getAccessToken()).toBeNull();
    expect(getRefreshToken()).toBeNull();
    expect(expired).toHaveBeenCalledOnce();
  });

  it('retries a request only once, even if the new token is rejected too', async () => {
    startSession({ access: 'expired-access', refresh: 'refresh-1' });
    let refreshCalls = 0;
    let requestCalls = 0;
    server.use(
      http.post(apiUrl('/auth/refresh/'), () => {
        refreshCalls += 1;
        return HttpResponse.json({ access: 'new-access', refresh: 'refresh-2' });
      }),
      http.get(apiUrl('/things/1/'), () => {
        requestCalls += 1;
        return tokenRejected();
      }),
    );

    await expect(api.get('/things/1/')).rejects.toBeInstanceOf(ApiError);
    expect([refreshCalls, requestCalls]).toEqual([1, 2]);
  });

  it('keeps the session when refreshing is rate limited', async () => {
    startSession({ access: 'expired-access', refresh: 'refresh-1' });
    server.use(
      http.post(apiUrl('/auth/refresh/'), () =>
        HttpResponse.json({ detail: 'Request was throttled. Expected available in 30 seconds.' }, { status: 429 }),
      ),
      http.get(apiUrl('/things/1/'), tokenRejected),
    );

    await expect(api.get('/things/1/')).rejects.toMatchObject({ status: 401 });
    expect(getRefreshToken()).toBe('refresh-1');
  });

  it('sends no token with anonymous requests and never refreshes them', async () => {
    startSession({ access: 'some-access', refresh: 'refresh-1' });
    const refresh = vi.fn();
    let authorization: string | null = 'not called';
    server.use(
      http.post(apiUrl('/auth/refresh/'), refresh),
      http.post(apiUrl('/organizations/verify-email/'), ({ request }) => {
        authorization = request.headers.get('Authorization');
        return tokenRejected();
      }),
    );

    await expect(api.post('/organizations/verify-email/', { token: 'x' }, { anonymous: true })).rejects.toMatchObject({
      status: 401,
    });
    expect(authorization).toBeNull();
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe('duplicated tabs', () => {
  const channels: BroadcastChannel[] = [];
  afterEach(() => channels.splice(0).forEach((channel) => channel.close()));

  /** Stands in for a duplicated tab: it has a copy of sessionStorage, and so joins the same session. */
  function tabOfThisSession() {
    const channel = new BroadcastChannel(`deskflow.session.${sessionStorage.getItem('deskflow.session')}`);
    channels.push(channel);
    return channel;
  }

  it('hands a refreshed token to the tabs of the same sign-in only', async () => {
    startSession({ access: 'other-access', refresh: 'other-refresh' });
    const earlierSignIn: unknown[] = [];
    tabOfThisSession().onmessage = (event: MessageEvent<unknown>) => earlierSignIn.push(event.data);
    startSession({ access: 'expired-access', refresh: 'refresh-1' });
    const received = new Promise((resolve) => {
      tabOfThisSession().onmessage = (event: MessageEvent<unknown>) => resolve(event.data);
    });
    server.use(
      http.post(apiUrl('/auth/refresh/'), () => HttpResponse.json({ access: 'new-access', refresh: 'refresh-2' })),
      http.get(apiUrl('/things/1/'), ({ request }) =>
        request.headers.get('Authorization') === 'Bearer new-access' ? HttpResponse.json({ id: '1' }) : tokenRejected(),
      ),
    );

    await api.get('/things/1/');

    expect(await received).toEqual({ previous: 'refresh-1', refresh: 'refresh-2' });
    expect(earlierSignIn).toEqual([]);
  });

  it('takes the token another tab refreshed, but never an older one', async () => {
    startSession({ access: 'some-access', refresh: 'refresh-1' });
    const otherTab = tabOfThisSession();

    otherTab.postMessage({ previous: 'refresh-1', refresh: 'refresh-2' });
    await vi.waitFor(() => expect(getRefreshToken()).toBe('refresh-2'));
    // A late message about a token this tab no longer holds is ignored, so the next one still applies.
    otherTab.postMessage({ previous: 'refresh-1', refresh: 'refresh-3' });
    otherTab.postMessage({ previous: 'refresh-2', refresh: 'refresh-4' });
    await vi.waitFor(() => expect(getRefreshToken()).toBe('refresh-4'));
    expect(getAccessToken()).toBe('some-access');
  });
});

describe('API errors', () => {
  it('never shows the body of a server error', async () => {
    server.use(http.get(apiUrl('/broken/'), () => new HttpResponse('<html>Traceback: secret</html>', { status: 500 })));
    const error = await failure(api.get('/broken/'));
    expect(error.message).toBe('Something went wrong on our side. Please try again in a moment.');
    expect(error.message).not.toContain('Traceback');
  });

  it('keeps field errors, including per-file attachment errors', async () => {
    server.use(
      http.post(apiUrl('/tickets/'), () =>
        HttpResponse.json(
          { subject: ['This field is required.'], attachments: { '1': ['Files of this type are not allowed.'] } },
          { status: 400 },
        ),
      ),
    );
    const error = await failure(api.post('/tickets/', {}));
    expect(error.fieldErrors).toEqual({
      subject: ['This field is required.'],
      attachments: ['File 2: Files of this type are not allowed.'],
    });
  });

  it("keeps a form field named code, but not DRF's error code", async () => {
    server.use(
      http.post(apiUrl('/platform/plans/'), () =>
        HttpResponse.json({ code: ['A plan with this code already exists.'] }, { status: 400 }),
      ),
      http.get(apiUrl('/platform/dashboard/'), () =>
        HttpResponse.json({ detail: 'Only DeskFlow platform administrators can do this.', code: 'permission_denied' }, { status: 403 }),
      ),
    );
    const fieldError = await failure(api.post('/platform/plans/', {}));
    expect(fieldError.fieldErrors).toEqual({ code: ['A plan with this code already exists.'] });
    expect(fieldError.message).toBe('A plan with this code already exists.');

    const refused = await failure(api.get('/platform/dashboard/'));
    expect(refused.fieldErrors).toEqual({});
    expect(refused.message).toBe('Only DeskFlow platform administrators can do this.');
  });

  it('turns throttling into a readable wait time', async () => {
    server.use(
      http.post(apiUrl('/auth/login/'), () =>
        HttpResponse.json({ detail: 'Request was throttled. Expected available in 42 seconds.' }, { status: 429 }),
      ),
    );
    const error = await failure(api.post('/auth/login/', {}, { anonymous: true }));
    expect(error.message).toBe('Too many attempts. Please try again in 42 seconds.');
  });
});

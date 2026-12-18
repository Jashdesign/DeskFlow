import { HttpResponse, http } from 'msw';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { apiUrl, server } from '@/test/server';

import { api } from './client';
import { ApiError, toApiError } from './errors';
import { getAccessToken, getRefreshToken, onSessionExpired, saveTokens } from './tokens';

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
    saveTokens({ access: 'expired-access', refresh: 'refresh-1' });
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
    saveTokens({ access: 'expired-access', refresh: 'revoked' });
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
    saveTokens({ access: 'expired-access', refresh: 'refresh-1' });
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
    saveTokens({ access: 'expired-access', refresh: 'refresh-1' });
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
    saveTokens({ access: 'some-access', refresh: 'refresh-1' });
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

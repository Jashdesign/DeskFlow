import { isAxiosError } from 'axios';

export type FieldErrors = Record<string, string[]>;

const NETWORK_ERROR = "We couldn't reach DeskFlow. Check your connection and try again.";
const SERVER_ERROR = 'Something went wrong on our side. Please try again in a moment.';
const SESSION_EXPIRED = 'Your session has expired. Please sign in again.';
const STATUS_MESSAGES: Partial<Record<number, string>> = {
  400: 'Please check the details and try again.',
  401: 'Please sign in to continue.',
  403: "You don't have permission to do that.",
  404: "We couldn't find what you were looking for.",
  413: 'The upload is too large.',
};
// DRF bookkeeping keys that are not about a form field.
const NOT_FIELDS = new Set(['detail', 'messages', 'non_field_errors']);

/** Every failed API call is turned into this, so pages never see raw server responses. */
export class ApiError extends Error {
  readonly status: number | null;
  readonly detail: string | null;
  readonly fieldErrors: FieldErrors;
  readonly nonFieldErrors: string[];

  constructor(
    message: string,
    init: { status: number | null; detail?: string | null; fieldErrors?: FieldErrors; nonFieldErrors?: string[] },
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = init.status;
    this.detail = init.detail ?? null;
    this.fieldErrors = init.fieldErrors ?? {};
    this.nonFieldErrors = init.nonFieldErrors ?? [];
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function messagesOf(value: unknown): string[] {
  if (typeof value === 'string') return [value];
  if (Array.isArray(value)) return value.flatMap(messagesOf);
  if (isRecord(value)) {
    // File errors are keyed by the file's position: {"attachments": {"0": [...]}}.
    return Object.entries(value).flatMap(([key, nested]) =>
      messagesOf(nested).map((message) =>
        /^\d+$/.test(key) ? `File ${Number(key) + 1}: ${message}` : `${key}: ${message}`,
      ),
    );
  }
  return [];
}

function throttledMessage(detail: string | null) {
  const seconds = Number(/(\d+) seconds?/.exec(detail ?? '')?.[1]);
  if (!seconds) return 'Too many attempts. Please wait a moment and try again.';
  if (seconds < 90) return `Too many attempts. Please try again in ${seconds} seconds.`;
  return `Too many attempts. Please try again in about ${Math.ceil(seconds / 60)} minutes.`;
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (!isAxiosError(error)) return new ApiError(SERVER_ERROR, { status: null });
  if (!error.response) return new ApiError(NETWORK_ERROR, { status: null });

  const { status } = error.response;
  // Server errors may carry HTML or a traceback: never show them.
  if (status >= 500) return new ApiError(SERVER_ERROR, { status });

  const body: unknown = error.response.data;
  const data = isRecord(body) ? body : {};
  const detail = typeof data.detail === 'string' ? data.detail : null;

  if (status === 429) {
    const message = throttledMessage(detail);
    return new ApiError(message, { status, detail: message });
  }
  if (status === 401 && data.code === 'token_not_valid') {
    return new ApiError(SESSION_EXPIRED, { status, detail: SESSION_EXPIRED });
  }

  // A plain ValidationError raised in a view arrives as a bare list of messages.
  const nonFieldErrors = messagesOf(Array.isArray(body) ? body : data.non_field_errors);
  const fieldErrors: FieldErrors = {};
  for (const [field, value] of Object.entries(data)) {
    // DRF's error code is a single string; a form field named `code` (a plan's) gets a list of messages.
    const bookkeeping = NOT_FIELDS.has(field) || (field === 'code' && !Array.isArray(value));
    const messages = bookkeeping ? [] : messagesOf(value);
    if (messages.length) fieldErrors[field] = messages;
  }
  const message =
    detail ?? nonFieldErrors[0] ?? Object.values(fieldErrors)[0]?.[0] ?? STATUS_MESSAGES[status] ?? SERVER_ERROR;
  return new ApiError(message, { status, detail, fieldErrors, nonFieldErrors });
}

export function errorStatus(error: unknown) {
  return error instanceof ApiError ? error.status : null;
}

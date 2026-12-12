# Frontend snapshot — src/api/client.ts

Reference only. Check the live client before making contract changes.

```typescript
import type { ConfirmRequest, RoomRequest, RoomResult, Understanding } from './types';
import * as mock from './mock';

/**
 * The only place the UI talks to the backend.
 * Set VITE_USE_MOCK=false and VITE_API_BASE_URL in .env to use the real server.
 */
const USE_MOCK = (import.meta.env.VITE_USE_MOCK ?? 'true') !== 'false';
const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, init);
  if (!res.ok) {
    let message = 'حدث خطأ في الاتصال بالخادم';
    try {
      const body = await res.json();
      if (body?.message) message = body.message;
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(message, res.status);
  }
  return res.json() as Promise<T>;
}

/** POST /uploads/photos  (multipart, field name "photos") */
export async function uploadPhotos(files: File[]): Promise<string[]> {
  if (USE_MOCK) return mock.uploadPhotos(files);
  const form = new FormData();
  files.forEach((f) => form.append('photos', f));
  const data = await request<{ photoIds: string[] }>('/uploads/photos', { method: 'POST', body: form });
  return data.photoIds;
}

/** POST /room-analyses */
export async function createAnalysis(body: RoomRequest): Promise<Understanding> {
  if (USE_MOCK) return mock.createAnalysis(body);
  return request<Understanding>('/room-analyses', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

/** POST /room-analyses/{analysisId}/confirm */
export async function confirmAnalysis(analysisId: string, body: ConfirmRequest): Promise<RoomResult> {
  if (USE_MOCK) return mock.confirmAnalysis(analysisId, body);
  return request<RoomResult>(`/room-analyses/${encodeURIComponent(analysisId)}/confirm`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export const isMock = USE_MOCK;

```

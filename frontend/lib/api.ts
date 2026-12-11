export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

type Options = { method?: string; json?: unknown; form?: FormData };

export async function api<T>(path: string, { method, json, form }: Options = {}): Promise<T> {
  const headers: Record<string, string> = { "x-changeguard-csrf": "1" };
  if (json !== undefined) headers["content-type"] = "application/json";
  const response = await fetch(`/api/v1${path}`, {
    method: method ?? (json !== undefined || form ? "POST" : "GET"),
    headers,
    body: json !== undefined ? JSON.stringify(json) : form,
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item: { msg: string }) => item.msg).join(" ")
      : (detail ?? `Request failed (${response.status}). Is the API running?`);
    throw new ApiError(message, response.status);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

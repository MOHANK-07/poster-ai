import { apiOrigin, ApiError } from "../[step]/api";

export type Row = { id: number; updated_at: string };
export type Place = Row & {
  name: string;
  description?: string;
  address?: string;
  city?: string;
  state?: string;
  postal_code?: string;
  country?: string;
  email?: string;
};
export type Profile = Place & {
  category?: string;
  website?: string;
  branch_count: number;
  is_default: boolean;
  logo_id: number | null;
};
export type Branch = Place & { is_primary: boolean };
export type Contact = Row & {
  value: string;
  type: "phone" | "email";
  branch_id: number | null;
  label?: string;
  description?: string;
  is_primary: boolean;
};
export const kinds = {
  logo: "Logo",
  secondary_logo: "Secondary logo",
  reference: "Reference image",
};
export type Asset = Row & { kind: keyof typeof kinds; size: number };
export type Detail = {
  business: Profile;
  branches: Branch[];
  contacts: Contact[];
  assets: Asset[];
};
export const imageUrl = (id: number, key: number) =>
  apiOrigin + "/api/businesses/" + id + "/assets/" + key;

export async function api<T>(
  path: string,
  method = "GET",
  body?: object,
  version?: string,
): Promise<T> {
  return apiRequest<T>("/businesses" + path, method, body, version);
}

export async function apiRequest<T>(
  path: string,
  method = "GET",
  body?: object,
  version?: string,
): Promise<T> {
  const headers = new Headers();
  if (method !== "GET") headers.set("X-PosterAI", "1");
  if (version) headers.set("If-Match", '"' + version + '"');
  if (body && !(body instanceof FormData))
    headers.set("Content-Type", "application/json");
  const response = await fetch(apiOrigin + "/api" + path, {
    method,
    headers,
    credentials: "include",
    cache: "no-store",
    body: body instanceof FormData ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(30000),
  });
  if (response.status === 204) return undefined as T;
  const result = await response.json();
  if (!response.ok) throw new ApiError(result.error.message, result.error.code);
  return result as T;
}
export async function details(id: number): Promise<Detail> {
  const [business, branches, contacts, assets] = await Promise.all([
    api<Profile>("/" + id),
    api<Branch[]>("/" + id + "/branches"),
    api<Contact[]>("/" + id + "/contacts"),
    api<Asset[]>("/" + id + "/assets"),
  ]);
  return { business, branches, contacts, assets };
}
export function explain(e: unknown) {
  return e instanceof ApiError
    ? e.message
    : "Couldn’t reach PosterAI. Check your connection and try again.";
}

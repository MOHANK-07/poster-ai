export const apiOrigin =
  process.env.NEXT_PUBLIC_API_URL === "/"
    ? ""
    : process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public code: string,
  ) {
    super(message);
  }
}

export async function request(path: string, data?: Record<string, string>) {
  try {
    const response = await fetch(apiOrigin + "/api/auth/" + path, {
      method: data ? "POST" : "GET",
      credentials: "include",
      cache: "no-store",
      headers: data
        ? { "Content-Type": "application/json", "X-PosterAI": "1" }
        : {},
      body: data ? JSON.stringify(data) : undefined,
      signal: AbortSignal.timeout(30000),
    });
    const result = await response.json();
    if (!response.ok)
      throw new ApiError(result.error.message, result.error.code);
    return result as { message: string; username: string; email: string };
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError(
      "Couldn’t reach PosterAI. Check your connection and try again.",
      "network",
    );
  }
}

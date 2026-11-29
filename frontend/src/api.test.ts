// The shared API client: CSRF token handling, the one-time retry, and errors.
import { beforeEach, describe, expect, it, vi } from "vitest";

type Api = typeof import("./api");

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

/** A fresh copy of api.ts for each test, because it caches the CSRF token. */
async function load(): Promise<Api> {
  vi.resetModules();
  return import("./api");
}

describe("api()", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  it("sends GET requests without a CSRF token", async () => {
    const { api } = await load();
    fetchMock.mockResolvedValueOnce(json({ id: 1 }));

    expect(await api("/api/groups")).toEqual({ id: 1 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/groups");
    expect(init.headers["X-CSRFToken"]).toBeUndefined();
    expect(init.credentials).toBe("same-origin");
  });

  it("fetches the CSRF token once and sends it with changes", async () => {
    const { api } = await load();
    fetchMock
      .mockResolvedValueOnce(json({ csrfToken: "tok-1" }))
      .mockResolvedValueOnce(json({ id: 1 }, 201))
      .mockResolvedValueOnce(json({ id: 2 }, 201));

    await api("/api/groups", "POST", { name: "Maple" });
    await api("/api/groups", "POST", { name: "Oak" });

    expect(fetchMock.mock.calls.map(([path]) => path)).toEqual(["/api/csrf", "/api/groups", "/api/groups"]);
    const [, init] = fetchMock.mock.calls[1];
    expect(init.headers["X-CSRFToken"]).toBe("tok-1");
    expect(init.body).toBe(JSON.stringify({ name: "Maple" }));
    expect(fetchMock.mock.calls[2][1].headers["X-CSRFToken"]).toBe("tok-1"); // cached, not fetched again
  });

  it("gets a fresh token and retries once when the token has expired", async () => {
    const { api } = await load();
    fetchMock
      .mockResolvedValueOnce(json({ csrfToken: "old" }))
      .mockResolvedValueOnce(json({ error: "The CSRF token has expired." }, 400, { "X-CSRF-Error": "1" }))
      .mockResolvedValueOnce(json({ csrfToken: "new" }))
      .mockResolvedValueOnce(json({ ok: true }));

    expect(await api("/api/logout", "POST")).toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(fetchMock.mock.calls[3][1].headers["X-CSRFToken"]).toBe("new");
  });

  it("doesn't retry an ordinary 400", async () => {
    const { api, ApiError } = await load();
    fetchMock
      .mockResolvedValueOnce(json({ csrfToken: "tok" }))
      .mockResolvedValueOnce(json({ errors: { phone: ["Enter a mobile number that can get texts."] } }, 400));

    const error = (await api("/api/join", "POST", {}).catch((e: unknown) => e)) as InstanceType<typeof ApiError>;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(400);
    expect(error.fieldErrors).toEqual({ phone: ["Enter a mobile number that can get texts."] });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("uses the server's error message", async () => {
    const { api } = await load();
    fetchMock.mockResolvedValueOnce(json({ error: "Not found." }, 404));

    await expect(api("/api/groups/99")).rejects.toThrow("Not found.");
  });

  it("returns undefined for 204 No Content", async () => {
    const { api } = await load();
    fetchMock.mockResolvedValueOnce(json({ csrfToken: "tok" })).mockResolvedValueOnce(new Response(null, { status: 204 }));

    expect(await api("/api/households/1", "DELETE")).toBeUndefined();
  });
});

describe("safeNext()", () => {
  it("keeps addresses inside FireWatch", async () => {
    const { safeNext } = await load();
    expect(safeNext("/groups/3/dashboard")).toBe("/groups/3/dashboard");
    expect(safeNext("/groups?tab=1")).toBe("/groups?tab=1");
  });

  it("refuses links to other websites, so login can't be used to send people to a fake site", async () => {
    const { safeNext } = await load();
    for (const next of ["//evil.example.com", "https://evil.example.com", "evil.example.com", "javascript:alert(1)"]) {
      expect(safeNext(next)).toBe("/");
    }
  });

  it("falls back to the home page when there's nothing to return to", async () => {
    const { safeNext } = await load();
    expect(safeNext(null)).toBe("/");
    expect(safeNext("")).toBe("/");
  });
});

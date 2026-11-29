// Helpers for page tests: a fake API server and a page rendered with the app's providers.
import { render } from "@testing-library/react";
import { ReactElement } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { vi } from "vitest";

import * as client from "../api";
import { AuthProvider } from "../auth";
import { FlashProvider } from "../flash";

type Handler = unknown | ((body: unknown) => unknown);

/** Fake the API by "METHOD /path" (or just "/path" for GET). An Error value makes the call fail. */
export function mockApi(routes: Record<string, Handler>) {
  return vi.spyOn(client, "api").mockImplementation(async (path: string, method = "GET", body?: unknown) => {
    const key = `${method} ${path}` in routes ? `${method} ${path}` : method === "GET" && path in routes ? path : null;
    if (key === null) throw new Error(`No fake for ${method} ${path}`);
    const handler = routes[key];
    const result = typeof handler === "function" ? (handler as (b: unknown) => unknown)(body) : handler;
    if (result instanceof Error) throw result;
    return result as never;
  });
}

export const loggedIn = { "/api/me": { user: { id: 1, name: "Sam Captain", email: "sam@example.com" } } };
export const loggedOut = { "/api/me": { user: null } };

/** Shows where the app navigated to, so tests can check redirects. */
function Location() {
  const location = useLocation();
  return <p data-testid="location">{location.pathname + location.search}</p>;
}

/** Render `element` at `path` (matched by `route`), inside the router, flash and auth providers. */
export function renderPage(element: ReactElement, { path, route = path.split("?")[0] }: { path: string; route?: string }) {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <FlashProvider>
        <AuthProvider>
          <Routes>
            <Route path={route} element={element} />
            <Route path="*" element={<Location />} />
          </Routes>
        </AuthProvider>
      </FlashProvider>
    </MemoryRouter>,
  );
}

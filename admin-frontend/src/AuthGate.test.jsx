import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import AuthGate from "./AuthGate";
import STRINGS from "./strings";
import { getToken, setToken, signOut } from "./auth";
import { listDocuments } from "./api";
import { json } from "./test-utils";

const T = STRINGS.login;

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

async function signIn(name, password) {
  await userEvent.type(screen.getByLabelText(T.username), name);
  await userEvent.type(screen.getByLabelText(T.password), password);
  await userEvent.click(screen.getByRole("button", { name: T.submit }));
}

describe("AuthGate", () => {
  test("without a token it shows the sign-in page, and a good password opens the dashboard", async () => {
    const fetch = vi.fn().mockResolvedValue(json(200, { access_token: "tok", token_type: "bearer" }));
    vi.stubGlobal("fetch", fetch);
    render(<AuthGate><p>dashboard</p></AuthGate>);

    expect(screen.queryByText("dashboard")).not.toBeInTheDocument();
    await signIn("owner", "secret");

    expect(await screen.findByText("dashboard")).toBeInTheDocument();
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe("/admin/login");
    expect(options.method).toBe("POST");
    expect(options.body).toBe("username=owner&password=secret");
    expect(getToken()).toBe("tok");
  });

  test("a wrong password shows the error and stays on the sign-in page", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, { detail: "wrong username or password" })));
    render(<AuthGate><p>dashboard</p></AuthGate>);

    await signIn("owner", "nope");

    expect(await screen.findByRole("alert")).toHaveTextContent(T.wrong);
    expect(screen.queryByText("dashboard")).not.toBeInTheDocument();
    expect(getToken()).toBeNull();
  });

  test("the server's reason is shown when sign-in is not set up", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(503, { detail: "admin sign-in is not set up" })));
    render(<AuthGate><p>dashboard</p></AuthGate>);

    await signIn("owner", "x");

    expect(await screen.findByRole("alert")).toHaveTextContent("admin sign-in is not set up");
  });

  test("with a token the dashboard shows, and signing out brings the sign-in page back", async () => {
    setToken("tok");
    render(<AuthGate><p>dashboard</p></AuthGate>);
    expect(screen.getByText("dashboard")).toBeInTheDocument();

    signOut();

    expect(await screen.findByLabelText(T.password)).toBeInTheDocument();
    expect(screen.getByText(T.expired)).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });
});

describe("the token on requests", () => {
  test("every request carries the token", async () => {
    setToken("tok");
    const fetch = vi.fn().mockResolvedValue(json(200, { documents: [] }));
    vi.stubGlobal("fetch", fetch);

    await listDocuments();

    expect(fetch).toHaveBeenCalledWith("/admin/documents", { headers: { Authorization: "Bearer tok" } });
  });

  test("a 401 signs the admin out", async () => {
    setToken("old");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, { detail: "your session has expired" })));
    const signedOut = vi.fn();
    window.addEventListener("moroccotech-admin-signed-out", signedOut);

    await expect(listDocuments()).rejects.toMatchObject({ status: 401, message: T.expired });

    expect(getToken()).toBeNull();
    expect(signedOut).toHaveBeenCalledTimes(1);
    window.removeEventListener("moroccotech-admin-signed-out", signedOut);
  });
});

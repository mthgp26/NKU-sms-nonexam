import assert from "node:assert/strict";
import worker from "../oauth-worker/src/index.mjs";

const env = {
  GITHUB_CLIENT_ID: "client-id",
  GITHUB_CLIENT_SECRET: "client-secret",
  ALLOWED_ORIGINS: "https://mthgp26.github.io",
  REDIRECT_URI: "https://mthgp26.github.io/NKU-sms-nonexam/upload.html",
};
const allowedOrigin = "https://mthgp26.github.io";
const exchangeUrl = "https://worker.example.workers.dev/exchange";

let exchangedBody = null;
const originalFetch = globalThis.fetch;
globalThis.fetch = async (url, options) => {
  assert.equal(url, "https://github.com/login/oauth/access_token");
  assert.equal(options.method, "POST");
  exchangedBody = JSON.parse(options.body);
  return new Response(
    JSON.stringify({
      access_token: "gho_test_token",
      token_type: "bearer",
      scope: "public_repo read:user",
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
};

try {
  const preflight = await worker.fetch(
    new Request(exchangeUrl, {
      method: "OPTIONS",
      headers: {
        Origin: allowedOrigin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
      },
    }),
    env,
  );
  assert.equal(preflight.status, 204);
  assert.equal(preflight.headers.get("Access-Control-Allow-Origin"), allowedOrigin);

  const response = await worker.fetch(
    new Request(exchangeUrl, {
      method: "POST",
      headers: {
        Origin: allowedOrigin,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ code: "one-time-code" }),
    }),
    env,
  );
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), allowedOrigin);
  const payload = await response.json();
  assert.equal(payload.access_token, "gho_test_token");
  assert.equal(exchangedBody.client_id, "client-id");
  assert.equal(exchangedBody.client_secret, "client-secret");
  assert.equal(exchangedBody.code, "one-time-code");
  assert.equal(exchangedBody.redirect_uri, env.REDIRECT_URI);

  const forbidden = await worker.fetch(
    new Request(exchangeUrl, {
      method: "POST",
      headers: {
        Origin: "https://evil.example",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ code: "one-time-code" }),
    }),
    env,
  );
  assert.equal(forbidden.status, 403);

  const missingCode = await worker.fetch(
    new Request(exchangeUrl, {
      method: "POST",
      headers: {
        Origin: allowedOrigin,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({}),
    }),
    env,
  );
  assert.equal(missingCode.status, 400);
} finally {
  globalThis.fetch = originalFetch;
}

console.log("OAuth worker tests passed");

function corsHeaders(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Max-Age": "600",
    "Cache-Control": "no-store",
    Vary: "Origin",
  };
}

function jsonResponse(payload, status, origin) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...corsHeaders(origin),
    },
  });
}

function allowedOrigins(env) {
  return String(env.ALLOWED_ORIGINS || "")
    .split(",")
    .map((value) => value.trim())
    .filter(Boolean);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";
    const origins = allowedOrigins(env);
    const originAllowed = Boolean(origin && origins.includes(origin));

    if (url.pathname === "/health" && request.method === "GET") {
      return new Response("ok", {
        headers: { "Content-Type": "text/plain; charset=utf-8" },
      });
    }

    if (request.method === "OPTIONS") {
      if (!originAllowed) return new Response("Forbidden", { status: 403 });
      return new Response(null, { status: 204, headers: corsHeaders(origin) });
    }

    if (url.pathname !== "/exchange" || request.method !== "POST") {
      return new Response("Not Found", { status: 404 });
    }
    if (!originAllowed) {
      return new Response("Forbidden", { status: 403 });
    }

    const clientId = String(env.GITHUB_CLIENT_ID || "").trim();
    const clientSecret = String(env.GITHUB_CLIENT_SECRET || "").trim();
    if (!clientId || !clientSecret || !env.REDIRECT_URI) {
      return jsonResponse(
        { error: "OAuth proxy is not configured." },
        500,
        origin,
      );
    }

    let body;
    try {
      body = await request.json();
    } catch (error) {
      return jsonResponse({ error: "Invalid JSON body." }, 400, origin);
    }
    const code = body && body.code;
    if (!code || typeof code !== "string") {
      return jsonResponse({ error: "Missing authorization code." }, 400, origin);
    }

    let tokenResponse;
    try {
      tokenResponse = await fetch("https://github.com/login/oauth/access_token", {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          client_id: clientId,
          client_secret: clientSecret,
          code,
          redirect_uri: env.REDIRECT_URI,
        }),
      });
    } catch (error) {
      return jsonResponse({ error: "Could not reach GitHub." }, 502, origin);
    }

    let tokenData;
    try {
      tokenData = await tokenResponse.json();
    } catch (error) {
      return jsonResponse({ error: "GitHub returned an invalid response." }, 502, origin);
    }
    if (!tokenResponse.ok || !tokenData || tokenData.error || !tokenData.access_token) {
      const message =
        (tokenData && (tokenData.error_description || tokenData.error)) ||
        `GitHub OAuth exchange failed (${tokenResponse.status}).`;
      return jsonResponse({ error: message }, 400, origin);
    }

    return jsonResponse(
      {
        access_token: tokenData.access_token,
        token_type: tokenData.token_type || "bearer",
        scope: tokenData.scope || "",
      },
      200,
      origin,
    );
  },
};

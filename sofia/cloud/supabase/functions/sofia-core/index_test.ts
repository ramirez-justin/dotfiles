import assert from "node:assert/strict";

const ACCESS_KEY = "test-access-key";

type Handler = (request: Request) => Response | Promise<Response>;

// index.ts reads env and calls Deno.serve on import: stub both so the test gets
// the production handler with dummy values, without env or net permissions.
async function loadHandler(): Promise<Handler> {
  const env: Record<string, string> = {
    MCP_ACCESS_KEY: ACCESS_KEY,
    OPENROUTER_API_KEY: "test-openrouter-key",
    SUPABASE_URL: "http://supabase.invalid",
    SUPABASE_SERVICE_ROLE_KEY: "test-service-role-key",
  };
  const { serve } = Deno;
  const { get } = Deno.env;
  let handler: Handler | undefined;
  try {
    Object.assign(Deno.env, { get: (name: string) => env[name] });
    Object.assign(Deno, { serve: (fetch: Handler) => (handler = fetch) });
    await import("./index.ts");
  } finally {
    Object.assign(Deno, { serve });
    Object.assign(Deno.env, { get });
  }
  assert.ok(handler, "index.ts did not call Deno.serve");
  return handler;
}

function mcpRequest(message: object, key = ACCESS_KEY): Request {
  return new Request("http://localhost/sofia-core", {
    method: "POST",
    headers: {
      accept: "application/json, text/event-stream",
      "content-type": "application/json",
      "x-sofia-key": key,
    },
    body: JSON.stringify({ jsonrpc: "2.0", ...message }),
  });
}

async function rpcResult(response: Response) {
  const body = await response.text();
  assert.equal(response.status, 200, body);
  const data = body
    .split("\n")
    .find((line) => line.startsWith("data:"));
  assert.ok(data, "response has no SSE data line");
  return JSON.parse(data.slice("data:".length)).result;
}

const initialize = {
  id: 1,
  method: "initialize",
  params: {
    protocolVersion: "2025-03-26",
    capabilities: {},
    clientInfo: { name: "regression-test", version: "0.0.0" },
  },
};

Deno.test("MCP route serves sequential requests from one warm isolate", async () => {
  const handler = await loadHandler();

  const denied = await handler(mcpRequest(initialize, "wrong-key"));
  assert.equal(denied.status, 401);
  await denied.body?.cancel();

  const first = await rpcResult(await handler(mcpRequest(initialize)));
  assert.equal(first.serverInfo.name, "sofia-cloud");

  const initialized = await handler(
    mcpRequest({ method: "notifications/initialized" }),
  );
  assert.equal(initialized.status, 202, await initialized.text());

  const { tools } = await rpcResult(
    await handler(mcpRequest({ id: 2, method: "tools/list" })),
  );
  assert.ok(
    tools.some((tool: { name: string }) => tool.name === "capture_event"),
  );

  const second = await rpcResult(await handler(mcpRequest(initialize)));
  assert.equal(second.serverInfo.name, "sofia-cloud");
});

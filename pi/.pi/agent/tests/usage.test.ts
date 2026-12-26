import { describe, expect, mock, test } from "bun:test";
import { realpathSync } from "node:fs";
import { dirname } from "node:path";

// Fake Pi API, registry, and fetch: no real credentials or network. The TUI
// package is Pi's installed copy, which Pi itself provides to extensions.
const piBin = Bun.which("pi");
if (!piBin) throw new Error("pi is not on PATH; install it with mise");
const PI_ENTRY = realpathSync(
	Bun.resolveSync("@earendil-works/pi-coding-agent", dirname(realpathSync(piBin))),
);
const tui = await import(realpathSync(Bun.resolveSync("@earendil-works/pi-tui", PI_ENTRY)));
mock.module("@earendil-works/pi-tui", () => tui);
const { default: registerUsage } = await import("../extensions/usage.ts");

const CODEX = "https://chatgpt.com/backend-api/wham/usage";
const CLAUDE = "https://api.anthropic.com/api/oauth/usage";
const OAUTH = { auth: { apiKey: "fake-token" }, source: "OAuth" };

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), { status });

const resetText = (date: Date) =>
	date.toLocaleString(undefined, {
		weekday: "short",
		month: "short",
		day: "numeric",
		hour: "numeric",
		minute: "2-digit",
	});

async function run(
	auth: Record<string, unknown>,
	responses: Record<string, Response>,
) {
	const calls: { url: string; init: RequestInit }[] = [];
	const request = (async (url: string, init: RequestInit) => {
		calls.push({ url, init });
		return responses[url];
	}) as unknown as typeof fetch;
	const commands = new Map<string, { handler: (args: string, ctx: unknown) => Promise<void> }>();
	registerUsage(
		{ registerCommand: (name: string, options: never) => commands.set(name, options) } as never,
		request,
	);
	expect([...commands.keys()]).toEqual(["usage"]);

	let lines: readonly string[] = [];
	let closed = 0;
	let input: (data: string) => void = () => {};
	const ctx = {
		modelRegistry: { getProviderAuth: async (provider: string) => auth[provider] },
		ui: {
			custom: async (factory: Function) => {
				const component = await factory({}, {}, {}, () => closed++);
				lines = component.render(120);
				input = (data) => component.handleInput(data);
			},
		},
	};
	await commands.get("usage")?.handler("", ctx);
	const text = lines.map((line) => line.trimEnd()).join("\n");
	return { calls, text, input, closed: () => closed };
}

describe("/usage", () => {
	test("renders only reported windows for both providers", async () => {
		const weekly = new Date(1_800_000_000 * 1000);
		const fiveHour = new Date("2027-01-04T15:30:00Z");
		const result = await run(
			{ "openai-codex": OAUTH, anthropic: OAUTH },
			{
				[CODEX]: json({
					rate_limit: {
						primary_window: {
							used_percent: 47,
							limit_window_seconds: 604800,
							reset_at: 1_800_000_000,
						},
					},
				}),
				[CLAUDE]: json({
					five_hour: { utilization: 0, resets_at: fiveHour.toISOString() },
					seven_day: null,
					extra_usage: { is_enabled: false, utilization: 17 },
				}),
			},
		);

		expect(result.calls.map((call) => call.url)).toEqual([CODEX, CLAUDE]);
		for (const call of result.calls) {
			expect(call.init.redirect).toBe("error");
			expect((call.init.headers as Record<string, string>).Authorization).toBe(
				"Bearer fake-token",
			);
		}
		expect((result.calls[1].init.headers as Record<string, string>)["anthropic-beta"]).toBe(
			"oauth-2025-04-20",
		);
		expect(result.text).toBe(
			[
				"OpenAI Codex",
				`Weekly  █████░░░░░ 47% used · resets ${resetText(weekly)}`,
				"",
				"Claude",
				`5-hour  ░░░░░░░░░░ 0% used · resets ${resetText(fiveHour)}`,
			]
				.map((line) => ` ${line}`.trimEnd())
				.join("\n"),
		);

		result.input("\x1b");
		expect(result.closed()).toBe(1);
	});

	test("shows a failed provider as unavailable beside a valid one", async () => {
		const result = await run(
			{ "openai-codex": OAUTH, anthropic: OAUTH },
			{
				[CODEX]: json({ error: "nope" }, 500),
				[CLAUDE]: json({
					five_hour: { utilization: 120, resets_at: "not-a-date" },
					seven_day: { utilization: 12, resets_at: null },
				}),
			},
		);
		expect(result.text).toContain("OpenAI Codex\n Unavailable");
		expect(result.text).toContain("5-hour  ██████████ 120% used\n");
		expect(result.text).toEndWith("Weekly  █░░░░░░░░░ 12% used");
	});

	test("shows paid Extra Usage separately when included Claude quota is unreported", async () => {
		const result = await run(
			{ anthropic: OAUTH },
			{
				[CLAUDE]: json({
					five_hour: null,
					seven_day: null,
					extra_usage: { is_enabled: true, monthly_limit: 5000, utilization: 0 },
				}),
			},
		);
		expect(result.text).toEndWith(
			" Claude\n Included quota not reported\n Monthly Extra Usage (paid)  ░░░░░░░░░░ 0% used",
		);
	});

	test("shows a Codex monthly limit without rate-limit windows", async () => {
		const reset = new Date(1_801_000_000 * 1000);
		const codex = (limit: unknown) =>
			json({
				rate_limit: null,
				additional_rate_limits: null,
				spend_control: {
					individual_limit: { limit, used_percent: 30, reset_at: 1_801_000_000 },
				},
			});
		const auth = { "openai-codex": OAUTH };

		const limited = await run(auth, { [CODEX]: codex(100) });
		expect(limited.text).toStartWith(
			` OpenAI Codex\n Monthly limit  ███░░░░░░░ 30% used · resets ${resetText(reset)}\n`,
		);
		expect(resetText(reset)).toContain(String(reset.getDate()));

		const unlimited = await run(auth, { [CODEX]: codex("unlimited") });
		expect(unlimited.text).toStartWith(" OpenAI Codex\n Unavailable\n");
	});

	test("does not request usage without OAuth", async () => {
		const result = await run(
			{ anthropic: { auth: { apiKey: "fake-key" }, source: "ANTHROPIC_API_KEY" } },
			{},
		);
		expect(result.calls).toEqual([]);
		expect(result.text).toBe(" OpenAI Codex\n Unavailable\n\n Claude\n Unavailable");
	});
});

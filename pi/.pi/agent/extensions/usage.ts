/**
 * /usage: subscription quota for OpenAI Codex and Anthropic Claude.
 *
 * Reads Pi's own OAuth credentials through the model registry and calls each
 * provider's first-party usage endpoint once per command. These endpoints
 * are not public compatibility contracts, so every field is checked at
 * runtime and an unusable reply shows the provider as unavailable. Nothing
 * is polled, persisted, or logged.
 */

import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { matchesKey, Text } from "@earendil-works/pi-tui";

const endpoints = {
	"openai-codex": "https://chatgpt.com/backend-api/wham/usage",
	anthropic: "https://api.anthropic.com/api/oauth/usage",
} as const;
type Provider = keyof typeof endpoints;
type Window = { label: string; used: number; reset?: Date };
const extraUsageLabel = "Monthly Extra Usage (paid)";

const names: Record<Provider, string> = {
	"openai-codex": "OpenAI Codex",
	anthropic: "Claude",
};

const record = (value: unknown): Record<string, unknown> | undefined =>
	typeof value === "object" && value !== null ? (value as Record<string, unknown>) : undefined;

const percent = (value: unknown): number | undefined =>
	typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : undefined;

const date = (value: Date): Date | undefined =>
	Number.isNaN(value.getTime()) ? undefined : value;

// Codex windows are identified by duration, not by primary/secondary slot.
function codexLabel(seconds: unknown, fallback: string): string {
	if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds <= 0) {
		return fallback;
	}
	if (seconds === 604_800) return "Weekly";
	return `${Number((seconds / 3600).toFixed(1))}-hour`;
}

const unixDate = (value: unknown): Date | undefined =>
	typeof value === "number" && Number.isFinite(value) && value > 0
		? date(new Date(value * 1000))
		: undefined;

function parse(provider: Provider, payload: unknown): Window[] {
	const body = record(payload);
	const windows: Window[] = [];
	if (provider === "openai-codex") {
		const limits = record(body?.rate_limit);
		for (const [key, fallback] of [
			["primary_window", "Primary"],
			["secondary_window", "Secondary"],
		] as const) {
			const window = record(limits?.[key]);
			const used = percent(window?.used_percent);
			if (used === undefined) continue;
			windows.push({
				label: codexLabel(window?.limit_window_seconds, fallback),
				used,
				reset: unixDate(window?.reset_at),
			});
		}
		// Workspace spend control, shown by the Codex TUI as a monthly limit.
		const limit = record(record(body?.spend_control)?.individual_limit);
		const used = percent(limit?.used_percent);
		if (limit && limit.limit !== "unlimited" && used !== undefined) {
			windows.push({ label: "Monthly limit", used, reset: unixDate(limit.reset_at) });
		}
		return windows;
	}
	for (const [key, label] of [
		["five_hour", "5-hour"],
		["seven_day", "Weekly"],
	] as const) {
		const window = record(body?.[key]);
		const used = percent(window?.utilization);
		if (used === undefined) continue;
		const resetAt = window?.resets_at;
		windows.push({
			label,
			used,
			reset: typeof resetAt === "string" ? date(new Date(resetAt)) : undefined,
		});
	}
	const extra = record(body?.extra_usage);
	const monthlyLimit = percent(extra?.monthly_limit);
	const used = percent(extra?.utilization);
	if (extra?.is_enabled === true && monthlyLimit && used !== undefined) {
		windows.push({ label: extraUsageLabel, used });
	}
	return windows;
}

async function load(
	registry: ExtensionContext["modelRegistry"],
	provider: Provider,
	request: typeof fetch,
): Promise<Window[]> {
	const resolved = await registry.getProviderAuth(provider);
	const token = resolved?.auth.apiKey;
	if (resolved?.source !== "OAuth" || !token) return [];
	const response = await request(endpoints[provider], {
		headers: {
			Authorization: `Bearer ${token}`,
			...(provider === "anthropic" ? { "anthropic-beta": "oauth-2025-04-20" } : {}),
		},
		redirect: "error",
		signal: AbortSignal.timeout(5_000),
	});
	if (!response.ok) return [];
	return parse(provider, await response.json());
}

function row(window: Window): string {
	const filled = Math.min(10, Math.round(window.used / 10));
	const bar = "█".repeat(filled) + "░".repeat(10 - filled);
	const reset = window.reset?.toLocaleString(undefined, {
		weekday: "short",
		month: "short",
		day: "numeric",
		hour: "numeric",
		minute: "2-digit",
	});
	return (
		`${window.label}  ${bar} ${Math.round(window.used)}% used` +
		(reset ? ` · resets ${reset}` : "")
	);
}

export default function registerUsage(pi: ExtensionAPI, request: typeof fetch = fetch) {
	pi.registerCommand("usage", {
		description: "Show OpenAI Codex and Claude subscription usage",
		handler: async (_args, ctx) => {
			const providers = Object.keys(endpoints) as Provider[];
			const results = await Promise.allSettled(
				providers.map((provider) => load(ctx.modelRegistry, provider, request)),
			);
			const sections = providers.map((provider, index) => {
				const result = results[index];
				const windows = result.status === "fulfilled" ? result.value : [];
				const lines = [names[provider]];
				if (!windows.length) lines.push("Unavailable");
				if (windows.length === 1 && windows[0].label === extraUsageLabel) {
					lines.push("Included quota not reported");
				}
				return lines.concat(windows.map(row)).join("\n");
			});
			await ctx.ui.custom<undefined>((_tui, _theme, _keybindings, done) => {
				const text = new Text(sections.join("\n\n"), 1, 0);
				return {
					render: (width: number) => text.render(width),
					invalidate: () => text.invalidate(),
					handleInput(data: string) {
						if (matchesKey(data, "escape") || matchesKey(data, "enter")) done(undefined);
					},
				};
			});
		},
	});
}

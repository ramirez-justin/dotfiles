import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type {
	ExtensionAPI,
	ExtensionContext,
} from "@earendil-works/pi-coding-agent";

// tiers/tier-N are selectable presets used by agents and the model picker.
// model-tiers.json fixes each one's physical provider/model and thinking level.
// Edit only that file to change a preset, then /reload or restart Pi. The
// preset's level replaces the caller's; Pi clamps it to the physical model and
// rejects targets that are missing, virtual, or unauthed.

const MAPPING = fileURLToPath(new URL("./model-tiers.json", import.meta.url));
const THINKING_LEVELS = [
	"off",
	"minimal",
	"low",
	"medium",
	"high",
	"xhigh",
	"max",
] as const;

function readMapping() {
	let mapping: unknown;
	try {
		mapping = JSON.parse(readFileSync(MAPPING, "utf8"));
	} catch (error) {
		throw new Error(`${MAPPING}: ${(error as Error).message}`);
	}
	const entries =
		mapping && typeof mapping === "object" && !Array.isArray(mapping)
			? Object.entries(mapping)
			: [];
	if (entries.length === 0) {
		throw new Error(`${MAPPING}: expected tier-N entries`);
	}
	return entries.map(([tier, value]) => {
		const preset = value as { model?: unknown; thinking?: unknown } | null;
		// The provider ends at the first slash; model IDs may contain slashes.
		const match =
			typeof preset?.model === "string"
				? /^([^/\s]+)\/(\S+)$/.exec(preset.model)
				: null;
		const thinking = THINKING_LEVELS.find((level) => level === preset?.thinking);
		if (!/^tier-\d+$/.test(tier) || !match || !thinking) {
			throw new Error(
				`${MAPPING}: ${tier} must map to {"model": "provider/model", ` +
					`"thinking": ${THINKING_LEVELS.join("|")}}, ` +
					`got ${JSON.stringify(value)}`,
			);
		}
		return { tier, provider: match[1], id: match[2], thinking };
	});
}

export default function modelTiers(pi: ExtensionAPI) {
	// Subagent sessions share the parent's model runtime. A non-isolated child
	// that loads this extension re-registers the tiers, and its context goes
	// stale when it is disposed. Keep only the runtime-backed registry facade,
	// never the context, so the parent can still route after the child ends.
	let registry: ExtensionContext["modelRegistry"] | undefined;
	pi.on("session_start", (_event, ctx) => {
		registry = ctx.modelRegistry;
	});
	for (const { tier, provider, id, thinking } of readMapping()) {
		pi.registerVirtualModel({
			provider: "tiers",
			id: tier,
			name: `Tier ${tier.slice("tier-".length)} (${id} / ${thinking})`,
			thinkingLevels: [thinking],
			route(_request, ctx) {
				// Exact lookup; Pi rejects virtual or credential-less targets.
				const model = (registry ?? ctx.modelRegistry).find(provider, id);
				if (!model) {
					throw new Error(
						`tiers/${tier} maps to ${provider}/${id}, ` +
							"which is not in the Pi model catalog",
					);
				}
				return { model, thinkingLevel: thinking };
			},
		});
	}
}

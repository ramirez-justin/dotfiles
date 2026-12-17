import { describe, expect, spyOn, test } from "bun:test";
import * as childProcess from "node:child_process";
import stopNotification, { startsAuthCommand } from "../extensions/stop-notification.ts";

describe("stop notification", () => {
	test("waits for settlement and stays silent outside the TUI", async () => {
		const handlers = new Map<string, (event: unknown, ctx: unknown) => unknown>();
		stopNotification({
			on: (name: string, handler: (event: unknown, ctx: unknown) => unknown) =>
				handlers.set(name, handler),
		} as never);
		expect([...handlers.keys()].sort()).toEqual([
			"agent_settled",
			"tool_execution_start",
		]);
		// Never runs a real sound or notification: the spy replaces execFile.
		const execFile = spyOn(childProcess, "execFile").mockImplementation(
			(() => undefined) as never,
		);
		try {
			for (const mode of ["print", "json", "rpc"]) {
				await handlers.get("agent_settled")?.(
					{ type: "agent_settled", aborted: false },
					{ mode },
				);
			}
			expect(execFile).not.toHaveBeenCalled();
		} finally {
			execFile.mockRestore();
		}
	});
});

describe("auth command sound", () => {
	test("recognizes agent-initiated AWS and 1Password commands", () => {
		for (const command of [
			"aws-vault exec justin.ramirez -- aws sts get-caller-identity",
			"aws-me -- aws sts get-caller-identity",
			"zsh -ic 'aws-me -- aws sts get-caller-identity'",
			"op read 'op://vault/item/field'",
			"export TOKEN=$(op read 'op://vault/item/field')",
			"op run -- command",
			"op signin",
		]) {
			expect(startsAuthCommand(command)).toBe(true);
		}
	});

	test("ignores inspection, quoted examples, and non-auth operations", () => {
		for (const command of [
			"rg -n 'op read' .",
			"echo 'aws-vault exec example'",
			"printf 'aws-me -- example'",
			"op --version",
			"aws-vault list",
			"aws sts get-caller-identity",
		]) {
			expect(startsAuthCommand(command)).toBe(false);
		}
	});
});

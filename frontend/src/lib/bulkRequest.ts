import { RequestActions as RequestActionCommands } from '$lib/enums';
import { RequestActions } from '$lib/schema';

export interface BulkOp {
	id: number;
	action: RequestActions;
	/** Tag slug for tag commands, or work ID string for work:* commands */
	primary: string;
	/** Optional work display label for work:* commands */
	workTitle?: string;
	/** Secondary tag slugs (empty for unary actions) */
	targets: string[];
}

export const UNARY_BULK_ACTIONS = new Set<RequestActions>([
	RequestActions.Tagwork_Unalias,
	RequestActions.Tagwork_Deprecate,
	RequestActions.Tagwork_Undeprecate
]);

export const WORK_BULK_ACTIONS = new Set<RequestActions>([
	RequestActions.Mediawork_Attachtag,
	RequestActions.Mediawork_Detachtag
]);

export const COMMAND_NAME_TO_ACTION: Record<string, RequestActions> = Object.fromEntries(
	Object.entries(RequestActionCommands).map(([k, v]) => [v, Number(k) as RequestActions])
);

export function serializeBulkOps(ops: BulkOp[]): string {
	return ops
		.map((op) => {
			const cmd = RequestActionCommands[op.action];
			if (UNARY_BULK_ACTIONS.has(op.action)) {
				return `${cmd} ${op.primary}`;
			}
			return `${cmd} ${op.primary} ${op.targets.join(' ')}`;
		})
		.join('\n');
}

export function parseBulkScript(
	script: string,
	startId = 1
): { ops: BulkOp[]; skippedLines: number } {
	const ops: BulkOp[] = [];
	let skippedLines = 0;
	let nextId = startId;

	for (const rawLine of script.split(/\r?\n/)) {
		const line = rawLine.trim();
		if (!line || line.startsWith('#')) continue;

		const tokens = line.split(/\s+/);
		const action = COMMAND_NAME_TO_ACTION[tokens[0].toLowerCase()];
		if (!action) {
			skippedLines++;
			continue;
		}

		if (UNARY_BULK_ACTIONS.has(action)) {
			if (tokens.length !== 2) {
				skippedLines++;
				continue;
			}
			ops.push({ id: nextId++, action, primary: tokens[1], targets: [] });
		} else {
			if (tokens.length < 3) {
				skippedLines++;
				continue;
			}
			let primary = tokens[1];
			if (WORK_BULK_ACTIONS.has(action)) {
				primary = primary.replace(/^w/i, '');
				if (!/^\d+$/.test(primary)) {
					skippedLines++;
					continue;
				}
			}
			ops.push({
				id: nextId++,
				action,
				primary,
				targets: tokens.slice(2)
			});
		}
	}

	return { ops, skippedLines };
}

export interface CommandRefRow {
	action: RequestActions;
	syntax: string;
	example: string;
}

export const COMMAND_REFERENCE: CommandRefRow[] = [
	{
		action: RequestActions.Tagwork_Mass_Attach,
		syntax: 'worktag:mass-attach <source_tag> <add_tag...>',
		example: 'worktag:mass-attach tag_a tag_b tag_c'
	},
	{
		action: RequestActions.Tagwork_Mass_Detach,
		syntax: 'worktag:mass-detach <source_tag> <remove_tag...>',
		example: 'worktag:mass-detach tag_a tag_b'
	},
	{
		action: RequestActions.Mediawork_Attachtag,
		syntax: 'work:attach-tag <work_id> <tag...>',
		example: 'work:attach-tag 123 tag_a tag_b'
	},
	{
		action: RequestActions.Mediawork_Detachtag,
		syntax: 'work:detach-tag <work_id> <tag...>',
		example: 'work:detach-tag 123 tag_a'
	},
	{
		action: RequestActions.Tagwork_Alias,
		syntax: 'worktag:alias <into_tag> <from_tag...>',
		example: 'worktag:alias canonical_tag old_tag_1 old_tag_2'
	},
	{
		action: RequestActions.Tagwork_Unalias,
		syntax: 'worktag:unalias <alias_tag>',
		example: 'worktag:unalias old_tag_1'
	},
	{
		action: RequestActions.Tagwork_Parent,
		syntax: 'worktag:parent <child_tag> <parent_tag...>',
		example: 'worktag:parent child_tag parent_tag'
	},
	{
		action: RequestActions.Tagwork_Unparent,
		syntax: 'worktag:unparent <child_tag> <parent_tag...>',
		example: 'worktag:unparent child_tag parent_tag'
	},
	{
		action: RequestActions.Tagwork_Deprecate,
		syntax: 'worktag:deprecate <tag>',
		example: 'worktag:deprecate old_tag'
	},
	{
		action: RequestActions.Tagwork_Undeprecate,
		syntax: 'worktag:undeprecate <tag>',
		example: 'worktag:undeprecate old_tag'
	}
];

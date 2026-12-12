<script lang="ts">
	import client from '$lib/api';
	import Banner from '$lib/Banner.svelte';
	import {
		COMMAND_REFERENCE,
		parseBulkScript,
		serializeBulkOps,
		UNARY_BULK_ACTIONS,
		WORK_BULK_ACTIONS,
		type BulkOp
	} from '$lib/bulkRequest';
	import { dirtyEnhance } from '$lib/dirty';
	import { RequestActionNames } from '$lib/enums';
	import { hasUserLevel } from '$lib/enums/userLevel';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { formatApiErrorMessage, type ErrorPayload } from '$lib/errors';
	import { m } from '$lib/paraglide/messages.js';
	import { Levels, RequestActions, WorkTagCategory, type components } from '$lib/schema';
	import Section from '$lib/Section.svelte';
	import TagFilterInput, { type FilterTagMeta } from '$lib/TagFilterInput.svelte';
	import { getDisplayText, getTagDisplayName } from '$lib/ui';
	import WorkField from '$lib/WorkField.svelte';
	import { untrack } from 'svelte';

	let { data, form } = $props();

	type ThinWork = components['schemas']['ThinWorkSchema'];

	const isAdmin = $derived(hasUserLevel(data.user?.level, Levels.Admin));

	const initialScript = untrack(
		() =>
			(form && 'script' in form && typeof form.script === 'string' ? form.script : null) ??
			data.preFilledData ??
			''
	);
	const initialDescription = untrack(() =>
		form && 'description' in form && typeof form.description === 'string' ? form.description : ''
	);
	const initialMode = untrack<'simple' | 'advanced'>(() => {
		if (form && 'mode' in form && (form.mode === 'simple' || form.mode === 'advanced')) {
			return form.mode;
		}
		return data.preFilledData ? 'advanced' : 'simple';
	});

	let mode = $state<'simple' | 'advanced'>(initialMode);
	let scriptText = $state(initialScript);
	let description = $state(initialDescription);

	let nextOpId = $state(1);
	let queuedOps = $state<BulkOp[]>(
		initialMode === 'simple' && initialScript ? parseBulkScript(initialScript, 1).ops : []
	);
	$effect(() => {
		if (queuedOps.length >= nextOpId) {
			nextOpId = queuedOps.reduce((max, op) => Math.max(max, op.id), 0) + 1;
		}
	});

	// Simple mode builder state
	let selectedAction = $state<RequestActions>(RequestActions.Tagwork_Mass_Attach);
	let primaryTags = $state<string[]>([]);
	let secondaryTags = $state<string[]>([]);
	let selectedWork = $state<ThinWork | null | undefined>(null);
	let tagMeta = $state<Record<string, FilterTagMeta>>({});
	let builderError = $state<string | null>(null);

	let primaryTagInput = $state<ReturnType<typeof TagFilterInput>>();
	let secondaryTagInput = $state<ReturnType<typeof TagFilterInput>>();

	// Live preview count for mass-attach / mass-detach
	let previewCount = $state<number | null>(null);
	let previewLoading = $state(false);
	let previewController: AbortController | undefined;

	const isUnary = $derived(UNARY_BULK_ACTIONS.has(selectedAction));
	const isWorkAction = $derived(WORK_BULK_ACTIONS.has(selectedAction));
	const isAliasAction = $derived(selectedAction === RequestActions.Tagwork_Alias);
	const isMassAction = $derived(
		selectedAction === RequestActions.Tagwork_Mass_Attach ||
			selectedAction === RequestActions.Tagwork_Mass_Detach
	);

	// Reset builder fields when action changes
	const handleActionChange = () => {
		builderError = null;
		primaryTagInput?.clearPending();
		secondaryTagInput?.clearPending();
		if (WORK_BULK_ACTIONS.has(selectedAction)) {
			primaryTags = [];
		} else {
			selectedWork = null;
		}
		if (UNARY_BULK_ACTIONS.has(selectedAction)) {
			secondaryTags = [];
		}
	};

	// Live affected works count preview for mass-attach / mass-detach
	$effect(() => {
		const action = selectedAction;
		const sourceSlug = primaryTags[0];
		const targetSlug = secondaryTags[0];

		previewController?.abort();
		previewCount = null;
		previewLoading = false;

		if (
			(action !== RequestActions.Tagwork_Mass_Attach &&
				action !== RequestActions.Tagwork_Mass_Detach) ||
			!sourceSlug
		) {
			return;
		}

		const controller = new AbortController();
		previewController = controller;
		previewLoading = true;

		const query: {
			query: string;
			include_tags?: string;
			exclude_tags?: string;
			limit: number;
		} = {
			query: '',
			include_tags: sourceSlug,
			limit: 1
		};

		if (action === RequestActions.Tagwork_Mass_Attach && targetSlug && targetSlug !== sourceSlug) {
			query.exclude_tags = targetSlug;
		} else if (
			action === RequestActions.Tagwork_Mass_Detach &&
			targetSlug &&
			targetSlug !== sourceSlug
		) {
			query.include_tags = `${sourceSlug} ${targetSlug}`;
		}

		client
			.GET('/api/work/search', {
				params: { query },
				signal: controller.signal
			})
			.then(({ data: res }) => {
				if (controller.signal.aborted) return;
				previewCount = res?.count ?? null;
			})
			.catch(() => {
				if (controller.signal.aborted) return;
				previewCount = null;
			})
			.finally(() => {
				if (!controller.signal.aborted) previewLoading = false;
			});
	});

	const previewSearchUrl = $derived.by(() => {
		const sourceSlug = primaryTags[0];
		const targetSlug = secondaryTags[0];
		if (!sourceSlug) return '';
		const entries: [string, string][] = [];
		if (
			selectedAction === RequestActions.Tagwork_Mass_Attach &&
			targetSlug &&
			targetSlug !== sourceSlug
		) {
			entries.push(['include_tags', sourceSlug], ['exclude_tags', targetSlug]);
		} else if (
			selectedAction === RequestActions.Tagwork_Mass_Detach &&
			targetSlug &&
			targetSlug !== sourceSlug
		) {
			entries.push(['include_tags', `${sourceSlug} ${targetSlug}`]);
		} else {
			entries.push(['include_tags', sourceSlug]);
		}
		return `/work?${new URLSearchParams(entries).toString()}`;
	});

	const buildCurrentOp = (commitInputs = true): { op: BulkOp | null; error: string | null } => {
		if (commitInputs) {
			primaryTagInput?.commitPending();
			secondaryTagInput?.commitPending();
		}

		if (isWorkAction) {
			if (!selectedWork || secondaryTags.length === 0) {
				return { op: null, error: m.bulk_builder_validation_incomplete() };
			}
			return {
				op: {
					id: nextOpId,
					action: selectedAction,
					primary: selectedWork.id,
					workTitle: getDisplayText(selectedWork.title, `#${selectedWork.id}`),
					targets: [...secondaryTags]
				},
				error: null
			};
		}

		if (isUnary) {
			const slug = primaryTags[0];
			if (!slug) {
				return { op: null, error: m.bulk_builder_validation_incomplete() };
			}
			return {
				op: {
					id: nextOpId,
					action: selectedAction,
					primary: slug,
					targets: []
				},
				error: null
			};
		}

		const primarySlug = primaryTags[0];
		if (!primarySlug || secondaryTags.length === 0) {
			return { op: null, error: m.bulk_builder_validation_incomplete() };
		}

		if (
			(selectedAction === RequestActions.Tagwork_Alias ||
				selectedAction === RequestActions.Tagwork_Parent ||
				selectedAction === RequestActions.Tagwork_Mass_Attach) &&
			secondaryTags.includes(primarySlug)
		) {
			return { op: null, error: m.bulk_builder_validation_same_tag() };
		}

		return {
			op: {
				id: nextOpId,
				action: selectedAction,
				primary: primarySlug,
				targets: [...secondaryTags]
			},
			error: null
		};
	};

	const addCurrentOperation = () => {
		const { op, error } = buildCurrentOp(true);
		if (error || !op) {
			builderError = error;
			return;
		}
		builderError = null;
		nextOpId += 1;
		queuedOps = [...queuedOps, op];
		// Reset inputs for the next entry
		primaryTags = [];
		secondaryTags = [];
		selectedWork = null;
	};

	const removeQueuedOp = (id: number) => {
		queuedOps = queuedOps.filter((op) => op.id !== id);
	};

	const clearQueuedOps = () => {
		queuedOps = [];
	};

	const switchMode = (target: 'simple' | 'advanced') => {
		if (target === mode) return;
		builderError = null;
		if (target === 'advanced') {
			const serialized = serializeBulkOps(queuedOps);
			if (serialized) {
				scriptText = serialized;
			}
			mode = 'advanced';
		} else {
			const { ops, skippedLines } = parseBulkScript(scriptText, nextOpId);
			if (skippedLines > 0 && !confirm(m.bulk_builder_switch_warning())) {
				return;
			}
			queuedOps = ops;
			nextOpId = ops.reduce((max, op) => Math.max(max, op.id), nextOpId) + 1;
			mode = 'simple';
		}
	};

	// Effective script submitted with the form
	const effectiveScript = $derived.by(() => {
		if (mode === 'advanced') return scriptText;
		if (queuedOps.length > 0) return serializeBulkOps(queuedOps);
		const candidate = buildCurrentOp(false);
		return candidate.op ? serializeBulkOps([candidate.op]) : '';
	});

	const canSubmit = $derived(effectiveScript.trim().length > 0);

	const serverErrorMessage = $derived.by(() => {
		if (!form || !('failed' in form) || !form.failed) return null;
		return formatApiErrorMessage({
			code: form.code,
			data: ('errorData' in form ? form.errorData : null) as ErrorPayload | null
		});
	});

	const primaryLabel = $derived.by(() => {
		switch (selectedAction) {
			case RequestActions.Tagwork_Mass_Attach:
			case RequestActions.Tagwork_Mass_Detach:
				return m.bulk_builder_source_tag();
			case RequestActions.Tagwork_Alias:
				return m.bulk_builder_alias_into();
			case RequestActions.Tagwork_Unalias:
				return m.bulk_builder_unalias_tag();
			case RequestActions.Tagwork_Parent:
			case RequestActions.Tagwork_Unparent:
				return m.bulk_builder_child_tag();
			default:
				return m.bulk_builder_target_tag();
		}
	});

	const secondaryLabel = $derived.by(() => {
		switch (selectedAction) {
			case RequestActions.Tagwork_Mass_Attach:
				return m.bulk_builder_add_tags();
			case RequestActions.Tagwork_Mass_Detach:
				return m.bulk_builder_remove_tags();
			case RequestActions.Mediawork_Attachtag:
				return m.bulk_builder_work_tags_attach();
			case RequestActions.Mediawork_Detachtag:
				return m.bulk_builder_work_tags_detach();
			case RequestActions.Tagwork_Alias:
				return m.bulk_builder_alias_from();
			case RequestActions.Tagwork_Parent:
				return m.bulk_builder_parent_tags_add();
			case RequestActions.Tagwork_Unparent:
				return m.bulk_builder_parent_tags_remove();
			default:
				return '';
		}
	});

	const menuLinks = [
		{ title: m.bulk_request_list_title(), pathname: 'request' },
		{ title: m.muddy_tough_swan_view(), pathname: 'request/new' }
	];
</script>

{#snippet tagChip(slug: string)}
	{@const meta = tagMeta[slug]}
	{@const category = meta?.category ?? WorkTagCategory.Uncategorized}
	{@const label = meta ? getTagDisplayName(meta) : slug}
	<a
		href="/tag/{slug}"
		target="_blank"
		class="inline-flex items-center rounded-xl border-2 border-solid px-2 no-underline"
		style="border-color: {WorkTagCategoryMap[category].color};"
	>
		{label}
	</a>
{/snippet}

<Section title={m.muddy_tough_swan_view()} {menuLinks}>
	<p class="text-otodb-content-faint mb-3">{m.bulk_intro_note()}</p>

	{#if isAdmin}
		<Banner variant="info">
			<p>{m.bulk_admin_immediate_note()}</p>
		</Banner>
	{/if}

	{#if serverErrorMessage}
		<Banner variant="danger">
			<p>{serverErrorMessage}</p>
		</Banner>
	{/if}

	<div class="mb-4 flex flex-wrap items-center gap-2">
		<span class="inline-flex">
			<button
				type="button"
				class={['mode-btn', { active: mode === 'simple' }]}
				aria-pressed={mode === 'simple'}
				onclick={() => switchMode('simple')}
			>
				{m.bulk_mode_simple()}
			</button><button
				type="button"
				class={['mode-btn', { active: mode === 'advanced' }]}
				aria-pressed={mode === 'advanced'}
				onclick={() => switchMode('advanced')}
			>
				{m.bulk_mode_advanced()}
			</button>
		</span>
	</div>

	<form
		method="POST"
		use:dirtyEnhance={{
			custom_submit: ({ cancel }) => {
				if (isAdmin && !confirm(m.bulk_confirm_admin_submit())) {
					cancel();
				}
			}
		}}
	>
		<input type="hidden" name="mode" value={mode} />
		<input type="hidden" name="script" value={effectiveScript} />

		{#if mode === 'simple'}
			<div class="border-otodb-content-faint bg-otodb-bg-primary/50 border p-4">
				<div class="flex flex-col gap-3">
					<label class="flex flex-col gap-1">
						<span class="font-bold">{m.bulk_builder_action()}</span>
						<select
							bind:value={selectedAction}
							onchange={handleActionChange}
							class="w-full max-w-xl"
						>
							<optgroup label={m.bulk_group_mass_works()}>
								<option value={RequestActions.Tagwork_Mass_Attach}>
									{m.bulk_action_mass_attach()}
								</option>
								<option value={RequestActions.Tagwork_Mass_Detach}>
									{m.bulk_action_mass_detach()}
								</option>
							</optgroup>
							<optgroup label={m.bulk_group_single_work()}>
								<option value={RequestActions.Mediawork_Attachtag}>
									{m.bulk_action_work_attach()}
								</option>
								<option value={RequestActions.Mediawork_Detachtag}>
									{m.bulk_action_work_detach()}
								</option>
							</optgroup>
							<optgroup label={m.bulk_group_tag_mgmt()}>
								<option value={RequestActions.Tagwork_Alias}>
									{m.bulk_action_alias()}
								</option>
								<option value={RequestActions.Tagwork_Unalias}>
									{m.bulk_action_unalias()}
								</option>
								<option value={RequestActions.Tagwork_Parent}>
									{m.bulk_action_parent()}
								</option>
								<option value={RequestActions.Tagwork_Unparent}>
									{m.bulk_action_unparent()}
								</option>
								<option value={RequestActions.Tagwork_Deprecate}>
									{m.bulk_action_deprecate()}
								</option>
								<option value={RequestActions.Tagwork_Undeprecate}>
									{m.bulk_action_undeprecate()}
								</option>
							</optgroup>
						</select>
					</label>

					{#if isWorkAction}
						<div class="flex flex-col gap-1">
							<span>{m.bulk_builder_target_work()}</span>
							<div>
								<WorkField bind:value={selectedWork} />
							</div>
						</div>
						<div class="flex flex-col gap-1">
							<label for="bulk-secondary-tags">{secondaryLabel}</label>
							<TagFilterInput
								bind:this={secondaryTagInput}
								id="bulk-secondary-tags"
								bind:tags={secondaryTags}
								bind:tagMeta
							/>
						</div>
					{:else if isAliasAction}
						<div class="grid grid-cols-1 gap-4 md:grid-cols-2">
							<div class="flex flex-col gap-1">
								<label for="bulk-alias-from">{secondaryLabel}</label>
								<TagFilterInput
									bind:this={secondaryTagInput}
									id="bulk-alias-from"
									bind:tags={secondaryTags}
									bind:tagMeta
								/>
							</div>
							<div class="flex flex-col gap-1">
								<label for="bulk-alias-into">{primaryLabel}</label>
								<TagFilterInput
									bind:this={primaryTagInput}
									id="bulk-alias-into"
									maxTags={1}
									bind:tags={primaryTags}
									bind:tagMeta
								/>
							</div>
						</div>
					{:else if isUnary}
						<div class="flex max-w-xl flex-col gap-1">
							<label for="bulk-primary-tag">{primaryLabel}</label>
							<TagFilterInput
								bind:this={primaryTagInput}
								id="bulk-primary-tag"
								maxTags={1}
								preserveAlias={selectedAction === RequestActions.Tagwork_Unalias}
								bind:tags={primaryTags}
								bind:tagMeta
							/>
						</div>
					{:else}
						<div class="grid grid-cols-1 gap-4 md:grid-cols-2">
							<div class="flex flex-col gap-1">
								<label for="bulk-primary-tag">{primaryLabel}</label>
								<TagFilterInput
									bind:this={primaryTagInput}
									id="bulk-primary-tag"
									maxTags={1}
									bind:tags={primaryTags}
									bind:tagMeta
								/>
							</div>
							<div class="flex flex-col gap-1">
								<label for="bulk-secondary-tags">{secondaryLabel}</label>
								<TagFilterInput
									bind:this={secondaryTagInput}
									id="bulk-secondary-tags"
									bind:tags={secondaryTags}
									bind:tagMeta
								/>
							</div>
						</div>
					{/if}

					{#if isMassAction && primaryTags.length > 0}
						<div class="text-otodb-content-faint flex flex-wrap items-center gap-3 text-sm">
							{#if previewLoading}
								<span>{m.bulk_builder_preview_loading()}</span>
							{:else if previewCount !== null}
								<span class="tabular-nums">
									{m.bulk_builder_preview_count({ count: previewCount })}
								</span>
								{#if previewSearchUrl}
									<a href={previewSearchUrl} target="_blank">
										{m.bulk_builder_preview_view()}
									</a>
								{/if}
							{/if}
						</div>
					{/if}

					{#if builderError}
						<Banner variant="warning">
							<p>{builderError}</p>
						</Banner>
					{/if}

					<div class="mt-1 flex flex-wrap items-center gap-2">
						<button type="button" class="px-3 py-1" onclick={addCurrentOperation}>
							{m.bulk_builder_add()}
						</button>
					</div>
				</div>
			</div>

			<div class="mt-4">
				<div class="mb-2 flex flex-wrap items-center justify-between gap-2">
					<h2 class="font-bold">
						{m.bulk_builder_queued_title({ count: queuedOps.length })}
					</h2>
					{#if queuedOps.length > 0}
						<button type="button" class="px-2 py-0.5" onclick={clearQueuedOps}>
							{m.bulk_builder_clear_list()}
						</button>
					{/if}
				</div>

				{#if queuedOps.length === 0}
					<p class="text-otodb-content-faint">{m.bulk_builder_empty_queue()}</p>
				{:else}
					<div class="overflow-x-auto">
						<table class="w-full">
							<thead>
								<tr>
									<th>#</th>
									<th>{m.bulk_detail_col_action()}</th>
									<th>{m.bulk_detail_col_content()}</th>
									<th></th>
								</tr>
							</thead>
							<tbody>
								{#each queuedOps as op, idx (op.id)}
									<tr>
										<td class="tabular-nums">{idx + 1}</td>
										<td class="whitespace-nowrap">
											{RequestActionNames[op.action]()}
										</td>
										<td>
											<div class="flex flex-wrap items-center gap-1.5">
												{#if op.action === RequestActions.Tagwork_Alias}
													{#each op.targets as slug (slug)}
														{@render tagChip(slug)}
													{/each}
													<span aria-hidden="true">→</span>
													{@render tagChip(op.primary)}
												{:else if WORK_BULK_ACTIONS.has(op.action)}
													<a href="/work/{op.primary}" target="_blank">
														{op.workTitle ?? `#${op.primary}`}
													</a>
													<span aria-hidden="true">→</span>
													{#each op.targets as slug (slug)}
														{@render tagChip(slug)}
													{/each}
												{:else if UNARY_BULK_ACTIONS.has(op.action)}
													{@render tagChip(op.primary)}
												{:else}
													{@render tagChip(op.primary)}
													<span aria-hidden="true">→</span>
													{#each op.targets as slug (slug)}
														{@render tagChip(slug)}
													{/each}
												{/if}
											</div>
										</td>
										<td class="whitespace-nowrap">
											<button
												type="button"
												class="px-2 py-0.5"
												onclick={() => removeQueuedOp(op.id)}
											>
												{m.bulk_builder_remove()}
											</button>
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>

					<details class="mt-3">
						<summary class="cursor-pointer">{m.bulk_command_preview_toggle()}</summary>
						<pre
							class="bg-otodb-bg-primary border-otodb-content-faint mt-2 overflow-x-auto border p-3 font-mono text-sm">{serializeBulkOps(
								queuedOps
							)}</pre>
					</details>
				{/if}
			</div>
		{:else}
			<div>
				<label for="bulk-script" class="mb-1 block font-bold">{m.bulk_command_label()}</label>
				<textarea
					id="bulk-script"
					rows="10"
					class="w-full font-mono"
					placeholder="worktag:mass-attach source_tag added_tag"
					bind:value={scriptText}
				></textarea>

				<details class="mt-3">
					<summary class="cursor-pointer">{m.bulk_command_reference_toggle()}</summary>
					<div class="mt-2 overflow-x-auto">
						<table class="w-full">
							<thead>
								<tr>
									<th>{m.bulk_detail_col_action()}</th>
									<th>Syntax</th>
									<th>Example</th>
								</tr>
							</thead>
							<tbody>
								{#each COMMAND_REFERENCE as row (row.action)}
									<tr>
										<td class="whitespace-nowrap">{RequestActionNames[row.action]()}</td>
										<td class="font-mono whitespace-nowrap"><code>{row.syntax}</code></td>
										<td class="font-mono whitespace-nowrap">
											<code>{row.example}</code>
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</details>
			</div>
		{/if}

		<hr class="my-5" />

		<div class="flex flex-col gap-1">
			<label for="bulk-description" class="font-bold">{m.bulk_description_label()}</label>
			<textarea
				id="bulk-description"
				name="description"
				rows="3"
				class="w-full"
				placeholder={m.bulk_description_placeholder()}
				bind:value={description}
			></textarea>
		</div>

		<div class="mt-4 flex flex-wrap items-center gap-2">
			<button type="submit" class="px-3 py-1" disabled={!canSubmit}>
				{isAdmin ? m.bulk_submit_button_admin() : m.bulk_submit_button()}
			</button>
		</div>
	</form>
</Section>

<style>
	.mode-btn {
		padding: 0 0.5rem;
		&.active {
			background-color: var(--otodb-color-bg-primary);
			border-color: var(--otodb-color-content-primary);
		}
	}
</style>

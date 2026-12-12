<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import client from '$lib/api.js';
	import CommentTree from '$lib/CommentTree/CommentTree.svelte';
	import { dirtyClick } from '$lib/dirty';
	import DisplayText from '$lib/DisplayText.svelte';
	import {
		BulkRequestStatusNames,
		RequestActionNames,
		RequestActions as RequestActionCommands
	} from '$lib/enums.js';
	import { hasUserLevel } from '$lib/enums/userLevel.js';
	import { m } from '$lib/paraglide/messages.js';
	import {
		Levels,
		ModelsWithComments,
		RequestActions,
		Status,
		type components
	} from '$lib/schema.js';
	import Section from '$lib/Section.svelte';
	import Time from '$lib/Time.svelte';
	import { callSuccessToast } from '$lib/toast';
	import WorkTag from '$lib/WorkTag.svelte';

	let { data } = $props();

	type TagEntity = ['tagwork', components['schemas']['TagWorkSchema']];
	type WorkEntity = ['mediawork', components['schemas']['SlimWorkSchema']];
	type AnyEntity = TagEntity | WorkEntity | null | undefined;

	const isEditor = $derived(hasUserLevel(data.user?.level, Levels.Editor));
	const isAuthor = $derived(
		Boolean(data.user && data.user.username === data.request.user.username)
	);
	const isPending = $derived(data.request.status === Status.Pending);
	const canCreate = $derived(hasUserLevel(data.user?.level, Levels.Member));

	const menuLinks = $derived([
		{ title: m.bulk_request_list_title(), pathname: 'request' },
		...(canCreate ? [{ title: m.muddy_tough_swan_view(), pathname: 'request/new' }] : [])
	]);

	const statusBadgeClass = (status: Status) => {
		switch (status) {
			case Status.Pending:
				return 'text-sky-600 font-bold';
			case Status.Approved:
				return 'text-green-600 font-bold';
			case Status.Delisted:
				return 'text-red-600 font-bold';
		}
	};

	const setStatus = async (status: Status, kind: 'approve' | 'reject' | 'withdraw') => {
		const confirmMsg =
			kind === 'approve'
				? m.bulk_detail_confirm_approve()
				: kind === 'reject'
					? m.bulk_detail_confirm_reject()
					: m.bulk_detail_confirm_withdraw();
		if (!confirm(confirmMsg)) return;

		const { error } = await client.POST('/api/request/confirm', {
			fetch,
			params: { query: { request_id: data.id, status } }
		});
		if (error) return;

		callSuccessToast(
			kind === 'approve'
				? m.bulk_detail_approved_toast()
				: kind === 'reject'
					? m.bulk_detail_rejected_toast()
					: m.bulk_detail_withdrawn_toast()
		);
		await invalidateAll();
	};

	const getImpactUrl = (command: RequestActions, a: AnyEntity, b: AnyEntity): string | null => {
		if (!a || a[0] !== 'tagwork' || !b || b[0] !== 'tagwork') return null;
		const entries: [string, string][] = [];
		if (command === RequestActions.Tagwork_Mass_Attach) {
			entries.push(['include_tags', a[1].slug], ['exclude_tags', b[1].slug]);
			return `/work?${new URLSearchParams(entries).toString()}`;
		}
		if (command === RequestActions.Tagwork_Mass_Detach) {
			entries.push(['include_tags', `${a[1].slug} ${b[1].slug}`]);
			return `/work?${new URLSearchParams(entries).toString()}`;
		}
		if (command === RequestActions.Tagwork_Alias) {
			entries.push(['include_tags', b[1].slug]);
			return `/work?${new URLSearchParams(entries).toString()}`;
		}
		return null;
	};
</script>

{#snippet renderEntity(ent: AnyEntity)}
	{#if !ent}
		<span class="text-otodb-content-faint">{m.bulk_detail_deleted_entity()}</span>
	{:else if ent[0] === 'tagwork'}
		<WorkTag tag={ent[1]} />
	{:else if ent[0] === 'mediawork'}
		<a href="/work/{ent[1].id}" class="inline-flex items-center gap-1">
			<span>#{ent[1].id}</span>
			<DisplayText value={ent[1].title} />
		</a>
	{/if}
{/snippet}

<Section title={'#' + data.id} type={m.last_jumpy_barbel_mop()} {menuLinks}>
	<table class="mb-4 w-full max-w-2xl">
		<tbody>
			<tr>
				<th class="w-28 whitespace-nowrap sm:w-36">{m.bulk_request_col_status()}</th>
				<td>
					<span class={statusBadgeClass(data.request.status)}>
						{BulkRequestStatusNames[data.request.status]()}
					</span>
				</td>
			</tr>
			<tr>
				<th class="whitespace-nowrap">{m.bulk_request_col_requester()}</th>
				<td>
					<a href="/user/{data.request.user.username}">{data.request.user.username}</a>
				</td>
			</tr>
			<tr>
				<th class="whitespace-nowrap">{m.bulk_detail_created_at()}</th>
				<td>
					<Time date={data.request.created_at} format="absolute" />
				</td>
			</tr>
			{#if data.request.processed_by}
				<tr>
					<th class="whitespace-nowrap">{m.bulk_request_col_processor()}</th>
					<td>
						<a href="/user/{data.request.processed_by.username}">
							{data.request.processed_by.username}
						</a>
					</td>
				</tr>
			{/if}
			{#if data.request.processed_at}
				<tr>
					<th class="whitespace-nowrap">{m.bulk_detail_processed_at()}</th>
					<td>
						<Time date={data.request.processed_at} format="absolute" />
					</td>
				</tr>
			{/if}
			{#if data.request.description}
				<tr>
					<th class="align-top whitespace-nowrap">{m.bulk_detail_description()}</th>
					<td class="wrap-anywhere whitespace-pre-wrap">{data.request.description}</td>
				</tr>
			{/if}
		</tbody>
	</table>

	<h2 class="mb-2 font-bold">
		{m.bulk_detail_operations()} ({data.request.requests.length})
	</h2>

	<div class="overflow-x-auto">
		<table class="w-full">
			<thead>
				<tr>
					<th>#</th>
					<th>{m.bulk_detail_col_action()}</th>
					<th>{m.bulk_detail_col_content()}</th>
					{#if isPending}
						<th>{m.bulk_detail_col_impact()}</th>
					{/if}
				</tr>
			</thead>
			<tbody>
				{#each data.request.requests as r, i (i)}
					{@const entA = r.A as AnyEntity}
					{@const entB = r.B as AnyEntity}
					{@const impactUrl = getImpactUrl(r.command, entA, entB)}
					<tr>
						<td class="tabular-nums">{i + 1}</td>
						<td class="whitespace-nowrap">
							<div>{RequestActionNames[r.command]()}</div>
							<code class="text-otodb-content-faint text-xs">
								{RequestActionCommands[r.command]}
							</code>
						</td>
						<td>
							<div class="flex flex-wrap items-center gap-1.5">
								{#if r.command === RequestActions.Tagwork_Alias}
									{@render renderEntity(entB)}
									<span aria-hidden="true">→</span>
									{@render renderEntity(entA)}
								{:else if entB}
									{@render renderEntity(entA)}
									<span aria-hidden="true">→</span>
									{@render renderEntity(entB)}
								{:else}
									{@render renderEntity(entA)}
								{/if}
							</div>
						</td>
						{#if isPending}
							<td class="whitespace-nowrap tabular-nums">
								{#if r.affected_work_count !== null && r.affected_work_count !== undefined}
									{#if impactUrl}
										<a href={impactUrl} target="_blank">
											{m.bulk_detail_impact_works({ count: r.affected_work_count })}
										</a>
									{:else}
										{m.bulk_detail_impact_works({ count: r.affected_work_count })}
									{/if}
								{:else}
									-
								{/if}
							</td>
						{/if}
					</tr>
				{/each}
			</tbody>
		</table>
	</div>

	{#if data.request.script}
		<details class="mt-4">
			<summary class="cursor-pointer">{m.bulk_detail_script_toggle()}</summary>
			<pre
				class="bg-otodb-bg-primary border-otodb-content-faint mt-2 overflow-x-auto border p-3 font-mono text-sm">{data
					.request.script}</pre>
			{#if canCreate}
				<div class="mt-2">
					<a href="/request/new?pre_filled={encodeURIComponent(data.request.script)}">
						{m.bulk_detail_reuse_script()}
					</a>
				</div>
			{/if}
		</details>
	{/if}

	{#if isPending && (isEditor || isAuthor)}
		<div class="mt-4 flex flex-wrap items-center gap-2">
			{#if isEditor}
				<button
					type="button"
					class="px-3 py-1"
					{@attach dirtyClick(() => setStatus(Status.Approved, 'approve'))}
				>
					{m.bulk_detail_approve_btn()}
				</button>
				<button
					type="button"
					class="px-3 py-1"
					{@attach dirtyClick(() => setStatus(Status.Delisted, 'reject'))}
				>
					{m.bulk_detail_reject_btn()}
				</button>
			{:else if isAuthor}
				<button
					type="button"
					class="px-3 py-1"
					{@attach dirtyClick(() => setStatus(Status.Delisted, 'withdraw'))}
				>
					{m.bulk_detail_withdraw_btn()}
				</button>
			{/if}
		</div>
	{/if}
</Section>

<Section title={m.same_broad_haddock_pinch()}>
	<CommentTree
		comments={data.comments}
		user={data.user ?? null}
		model={ModelsWithComments.bulkrequest}
		pk={data.id}
	/>
</Section>

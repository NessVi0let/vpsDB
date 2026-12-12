<script lang="ts" module>
	import type { WorkRelationTypes, components } from '$lib/schema';

	export interface DraftRelationRow {
		selected: boolean;
		tr: HTMLTableRowElement | null;
		item: components['schemas']['ThinWorkSchema'];
		swapped: boolean;
		relation: WorkRelationTypes;
		targetChapterId: string | null;
		chapterUid: string | null;
	}
</script>

<script lang="ts">
	import { enumValues, WorkRelationEditorPredicate } from '$lib/enums';
	import { isSOV } from '$lib/enums/language';
	import { m } from '$lib/paraglide/messages';
	import { getLocale } from '$lib/paraglide/runtime';
	import { WorkRelationTypes as WRT } from '$lib/schema';
	import WorkCard from '$lib/WorkCard.svelte';
	import WorkField from '$lib/WorkField.svelte';

	type ThinWork = components['schemas']['ThinWorkSchema'];
	type FullWork = components['schemas']['WorkSchema'];

	interface DraftChapterRef {
		uid: string;
		name: string;
	}

	interface Props {
		relations: DraftRelationRow[];
		draftChapters?: DraftChapterRef[];
		relatedWorkDetails?: Record<string, FullWork>;
		onAddWork?: (work: ThinWork) => void;
		onSelectChapterForWork?: (chapterUid: string, work: ThinWork) => void;
	}

	let {
		relations = $bindable([]),
		draftChapters = [],
		relatedWorkDetails = {},
		onAddWork,
		onSelectChapterForWork
	}: Props = $props();

	let new_item: ThinWork | null = $state(null);
	let field: WorkField | null = $state(null);

	const normalizeRelationChapters = (r: DraftRelationRow) => {
		if (r.relation !== WRT.Collab_Part) return;
		if (r.swapped) {
			r.chapterUid = null;
			const otherChapters = relatedWorkDetails[r.item.id]?.chapters ?? [];
			if (
				r.targetChapterId &&
				otherChapters.some((ch) => ch.id === r.targetChapterId && !!ch.linked_work_id)
			) {
				r.targetChapterId = null;
			}
		} else {
			r.targetChapterId = null;
		}
	};

	const add = (self: HTMLElement, v: ThinWork | null) => {
		if (v && !relations.some((r) => r.item.id === v.id)) {
			self.dispatchEvent(new Event('change', { bubbles: true }));
			relations.unshift({
				selected: false,
				tr: null,
				swapped: false,
				item: v,
				relation: WRT.Sequel,
				targetChapterId: null,
				chapterUid: null
			});
			onAddWork?.(v);
		}
		new_item = null;
		field?.focus();
	};

	let last_clicked_index: number | null = $state(null);
	let last_entered_index: number | null = $state(null);
	let last_lo = $derived(
		last_clicked_index !== null ? Math.min(last_clicked_index, last_entered_index!) : null
	);
	let last_hi = $derived(
		last_clicked_index !== null ? Math.max(last_clicked_index, last_entered_index!) : null
	);

	const any_selected = $derived(relations.some((r) => r.selected));
	const all_selected = $derived(relations.length > 0 && relations.every((r) => r.selected));
	const uniform_relation = $derived.by(() => {
		const selected = relations.filter((r) => r.selected);
		if (selected.length === 0) return null;
		const first = selected[0].relation;
		if (!selected.every((r) => r.relation === first)) return null;
		return enumValues(WRT).find((r) => r === first) ?? null;
	});
</script>

{#snippet workCell(relation: DraftRelationRow, swapped: boolean)}
	{#if swapped}
		<WorkCard work={relation.item} />
	{:else}
		{m.stout_frail_warbler_support()}{m.great_clean_beaver_amuse()}{m.grand_merry_fly_succeed()}
	{/if}
{/snippet}

<svelte:window
	onmousemove={(e) => {
		if (e.buttons !== 1 || last_clicked_index === null) return;
		last_entered_index = relations
			.map((el) => el.tr!.getBoundingClientRect().top)
			.findIndex(
				(top, i, arr) => top <= e.clientY && (i + 1 === arr.length || e.clientY < arr[i + 1])
			);
	}}
	onmouseup={() => {
		if (last_clicked_index !== null)
			for (let i = last_lo!; i <= last_hi!; i++)
				relations[i].selected = relations[last_clicked_index].selected;
		last_entered_index = last_clicked_index = null;
	}}
/>

<div class="w-fit">
	<WorkField bind:value={new_item} oninput={add} bind:this={field} />
</div>

{#snippet batch_select()}
	<select
		disabled={!any_selected}
		value={uniform_relation ?? ''}
		onchange={(e) => {
			const v = e.currentTarget.value;
			if (v === '') return;
			const num = Number(v) as WorkRelationTypes;
			relations.forEach((r) => {
				if (r.selected) {
					r.relation = num;
					normalizeRelationChapters(r);
				}
			});
		}}
	>
		{#if uniform_relation === null}
			<option value="" disabled={any_selected}
				>{any_selected ? m.mild_bold_finch_mix() : '---'}</option
			>
		{/if}
		{#each enumValues(WRT) as rel, j (j)}
			<option value={rel}>{WorkRelationEditorPredicate[rel]()}</option>
		{/each}
	</select>
{/snippet}

{#if relations.length > 0}
	<div class="mt-2 w-0 min-w-full overflow-x-auto">
		<table>
			<thead>
				<tr>
					<th>
						<input
							type="checkbox"
							checked={all_selected}
							indeterminate={!all_selected && any_selected}
							onchange={(e) => {
								e.stopPropagation();
								const v = e.currentTarget.checked;
								relations.forEach((r) => (r.selected = v));
							}}
						/>
					</th>
					<th></th>
					{#if isSOV(getLocale())}
						<th></th>
						<th></th>
						<th>{@render batch_select()}</th>
					{:else}
						<th>{@render batch_select()}</th>
						<th></th>
					{/if}
					<th></th>
					<th>
						<button
							type="button"
							disabled={!any_selected}
							onclick={(e) => {
								e.currentTarget.dispatchEvent(new Event('change', { bubbles: true }));
								relations.forEach((r) => {
									if (r.selected) {
										r.swapped = !r.swapped;
										if (r.relation === WRT.Collab_Part) {
											r.targetChapterId = null;
											r.chapterUid = null;
										}
									}
								});
							}}
						>
							{m.less_green_angelfish_hunt()}
						</button>
					</th>
					<th>
						<button
							type="button"
							disabled={!any_selected}
							onclick={(e) => {
								e.currentTarget.dispatchEvent(new Event('change', { bubbles: true }));
								relations = relations.filter((r) => !r.selected);
							}}
						>
							{m.even_alert_grebe_taste()}
						</button>
					</th>
				</tr>
			</thead>
			<tbody>
				{#each relations as relation, i (relation.item.id)}
					{@const fullOther = relatedWorkDetails[relation.item.id]}
					{@const otherChapters = fullOther?.chapters ?? []}
					{@const showOtherChapter =
						otherChapters.length > 0 && (relation.relation !== WRT.Collab_Part || relation.swapped)}
					{@const showSelfChapter =
						draftChapters.length > 0 &&
						(relation.relation !== WRT.Collab_Part || !relation.swapped)}
					{@const showBothChapters = showOtherChapter && showSelfChapter}
					<tr bind:this={relation.tr}>
						<td
							onmousedown={(e) => {
								if (e.button !== 0) return;
								e.preventDefault();
								if (e.shiftKey) {
									const lo = relations.findIndex((r) => r.selected);
									const hi = relations.findLastIndex((r) => r.selected);
									if (lo !== -1 && hi !== -1) {
										if (i < lo) for (let k = i; k < lo; k++) relations[k].selected = true;
										else if (i > hi) for (let k = hi + 1; k <= i; k++) relations[k].selected = true;
										else relation.selected = !relation.selected;
									}
								} else {
									relation.selected = !relation.selected;
								}
								last_entered_index = last_clicked_index = i;
							}}
						>
							<input
								type="checkbox"
								checked={last_clicked_index !== null && last_lo! <= i && i <= last_hi!
									? relations[last_clicked_index].selected
									: relation.selected}
								onclick={(e) => e.preventDefault()}
								onkeydown={(e) => {
									if (e.key === ' ') {
										e.preventDefault();
										relation.selected = !relation.selected;
									}
								}}
							/>
						</td>
						<td class="w-64">{@render workCell(relation, !relation.swapped)}</td>
						{#if isSOV(getLocale())}
							<td>{m.grand_vexed_snail_ripple()}</td>
							<td class="w-64">{@render workCell(relation, relation.swapped)}</td>
							<td>
								<select
									bind:value={relation.relation}
									onchange={() => normalizeRelationChapters(relation)}
								>
									{#each enumValues(WRT) as rel, j (j)}
										<option value={rel}>{WorkRelationEditorPredicate[rel]()}</option>
									{/each}
								</select>
							</td>
						{:else}
							<td>
								<select
									bind:value={relation.relation}
									onchange={() => normalizeRelationChapters(relation)}
								>
									{#each enumValues(WRT) as rel, j (j)}
										<option value={rel}>{WorkRelationEditorPredicate[rel]()}</option>
									{/each}
								</select>
							</td>
							<td class="w-64">{@render workCell(relation, relation.swapped)}</td>
						{/if}
						<td>
							{#if showOtherChapter || showSelfChapter}
								<div class="flex flex-col gap-1">
									{#if showOtherChapter}
										<label class="text-xs">
											{showBothChapters ? m.chapter_other_chapter() : m.chapter_target_chapter()}:
											<select
												value={relation.targetChapterId ?? ''}
												onchange={(e) => (relation.targetChapterId = e.currentTarget.value || null)}
											>
												<option value="">{m.chapter_none()}</option>
												{#each otherChapters as ch, ci (ch.id)}
													<option
														value={ch.id}
														disabled={relation.relation === WRT.Collab_Part && !!ch.linked_work_id}
													>
														#{ci + 1}
														{ch.name || ch.linked_work_title || ''}
													</option>
												{/each}
											</select>
										</label>
									{/if}
									{#if showSelfChapter}
										<label class="text-xs">
											{showBothChapters ? m.chapter_this_chapter() : m.chapter_target_chapter()}:
											<select
												value={relation.chapterUid ?? ''}
												onchange={(e) => {
													const uid = e.currentTarget.value || null;
													relation.chapterUid = uid;
													if (uid && relation.relation === WRT.Collab_Part) {
														onSelectChapterForWork?.(uid, relation.item);
													}
												}}
											>
												<option value="">{m.chapter_none()}</option>
												{#each draftChapters as ch, ci (ch.uid)}
													<option value={ch.uid}>
														#{ci + 1}
														{ch.name}
													</option>
												{/each}
											</select>
										</label>
									{/if}
								</div>
							{/if}
						</td>
						<td>
							<button
								type="button"
								onclick={(e) => {
									e.currentTarget.dispatchEvent(new Event('change', { bubbles: true }));
									relations[i].swapped = !relations[i].swapped;
									if (relations[i].relation === WRT.Collab_Part) {
										relations[i].targetChapterId = null;
										relations[i].chapterUid = null;
									}
								}}
							>
								{m.less_green_angelfish_hunt()}
							</button>
						</td>
						<td>
							<button
								type="button"
								onclick={(e) => {
									e.currentTarget.dispatchEvent(new Event('change', { bubbles: true }));
									relations.splice(i, 1);
								}}
							>
								{m.even_alert_grebe_taste()}
							</button>
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
{/if}

<style>
	th {
		font-weight: normal;
	}

	tbody > tr:has(input[type='checkbox']:checked) {
		background-color: color-mix(
			in hsl,
			var(--otodb-color-bg-faint) 60%,
			var(--otodb-color-content-fainter)
		);

		&:hover {
			background-color: color-mix(
				in hsl,
				var(--otodb-color-bg-faint) 40%,
				var(--otodb-color-content-fainter)
			);
		}
	}
</style>

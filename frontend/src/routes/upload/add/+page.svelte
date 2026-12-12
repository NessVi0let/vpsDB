<script lang="ts">
	import Section from '$lib/Section.svelte';
	import { rawClient } from '$lib/api';
	import { m } from '$lib/paraglide/messages.js';
	import { dirtyEnhance } from '$lib/dirty';
	import { enumValues, PlatformNames } from '$lib/enums';
	import { hasUserLevel } from '$lib/enums/userLevel.js';
	import { formatTimeMs } from '$lib/ExternalEmbed/segmentController';
	import { Levels, Platform, type components } from '$lib/schema.js';

	type BilibiliDateEstimate = components['schemas']['BilibiliDateEstimateSchema'];

	let { data, form } = $props();
	let isUnavailable = $derived(!!data.unavailable_source || !!form?.durationError);

	let urlValue = $derived(form?.url ?? data.link ?? '');
	let manualDateValue = $derived(
		form?.manual_date ?? data.unavailable_source?.published_date ?? ''
	);
	let estimatingDate = $state(false);
	let estimateResult = $state<BilibiliDateEstimate | null>(null);
	let estimateError = $state<string | null>(null);

	const BILIBILI_VIDEO_RE =
		/(?:^|(?:https?:\/\/)?(?:www\.|m\.)?bilibili\.com\/(?:video|s\/video)\/)(?:av\d+|BV1[0-9A-Za-z]{9})(?:[/?#_]|$)/i;

	let effectiveUrl = $derived((data.unavailable_source?.url ?? urlValue).trim());
	let isBilibiliUrl = $derived(BILIBILI_VIDEO_RE.test(effectiveUrl));

	$effect(() => {
		void effectiveUrl;
		estimateResult = null;
		estimateError = null;
	});

	const formatDuration = (sec: number | null | undefined) =>
		sec != null ? formatTimeMs(sec * 1000) : '';

	async function estimateBilibiliDate() {
		if (!effectiveUrl || estimatingDate) return;
		estimatingDate = true;
		estimateResult = null;
		estimateError = null;
		try {
			const { data: res, error } = await rawClient.GET('/api/upload/estimate-bilibili-date', {
				params: { query: { url: effectiveUrl } }
			});
			if (error || !res) {
				estimateError = m.bilibili_estimate_date_upstream_error();
				return;
			}
			if (res.status === 'ok' && res.estimated_date) {
				manualDateValue = res.estimated_date;
				estimateResult = res;
				return;
			}
			switch (res.status) {
				case 'invalid_url':
					estimateError = m.bilibili_estimate_date_invalid_url();
					break;
				case 'non_sequential':
					estimateError = m.bilibili_estimate_date_non_sequential();
					break;
				case 'not_found':
					estimateError = m.bilibili_estimate_date_not_found();
					break;
				default:
					estimateError = m.bilibili_estimate_date_upstream_error();
			}
		} catch {
			estimateError = m.bilibili_estimate_date_upstream_error();
		} finally {
			estimatingDate = false;
		}
	}
</script>

<Section title={data.head.title}>
	{#if !data.unavailable_source}
		<p>{m.mild_loud_shad_enchant({ type: m.fit_noble_niklas_build(), name: '' })}</p>
		<ul>
			{#each enumValues(Platform) as platform, i (i)}
				<li>{PlatformNames[platform]}</li>
			{/each}
		</ul>
	{/if}
	<form method="POST" use:dirtyEnhance class="mt-4">
		<div class="overflow-x-auto">
			<table class="w-full">
				<tbody>
					{#if !data.unavailable_source}
						<tr>
							<th class="w-min whitespace-nowrap">
								<label for="url">URL</label>
							</th>
							<td class="w-full">
								<input required type="text" name="url" bind:value={urlValue} class="w-full" />
							</td>
						</tr>
						<tr>
							<th class="w-min sm:whitespace-nowrap">
								<label>{m.watery_fuzzy_fireant_thrive()}</label>
							</th>
							<td class="flex w-full gap-4">
								<label>
									<input
										type="radio"
										name="origin"
										value="true"
										required
										checked={form?.origin === true}
									/>
									{m.broad_large_squid_zoom()}
								</label>
								<label>
									<input
										type="radio"
										name="origin"
										value="false"
										required
										checked={form?.origin === false}
									/>
									{m.great_lucky_goldfish_sail()}
								</label>
							</td>
						</tr>
						{#if hasUserLevel(data.user?.level, Levels.Editor)}
							<tr>
								<th class="w-min sm:whitespace-nowrap">
									{m.that_large_mare_ascend()}
								</th>
								<td class="flex w-full gap-4">
									<label>
										<input
											type="radio"
											name="isUnavailable"
											bind:group={isUnavailable}
											value={true}
										/>
										{m.broad_large_squid_zoom()}
									</label>
									<label>
										<input
											type="radio"
											name="isUnavailable"
											bind:group={isUnavailable}
											value={false}
										/>
										{m.great_lucky_goldfish_sail()}
									</label>
								</td>
							</tr>
						{/if}
					{/if}
					{#if isUnavailable}
						<tr>
							<th><label for="manual_title">{m.large_factual_octopus_exhale()}</label></th>
							<td>
								<input
									type="text"
									id="manual_title"
									name="manual_title"
									class="w-full"
									value={form?.manual_title ?? data.unavailable_source?.title ?? ''}
								/>
							</td>
						</tr>
						<tr>
							<th><label for="manual_description">{m.clear_lucky_peacock_pick()}</label></th>
							<td
								><textarea
									id="manual_description"
									name="manual_description"
									class="w-full"
									rows="3"
									value={form?.manual_description ?? data.unavailable_source?.description ?? ''}
								></textarea></td
							>
						</tr>
						<tr>
							<th><label for="manual_uploader_id">{m.vivid_still_bumblebee_explore()}</label></th>
							<td
								><input
									type="text"
									id="manual_uploader_id"
									name="manual_uploader_id"
									class="w-full"
									value={form?.manual_uploader_id ?? data.unavailable_source?.uploader_id ?? ''}
								/></td
							>
						</tr>
						<tr>
							<th><label for="manual_thumbnail_url">{m.heroic_ideal_orangutan_aid()}</label></th>
							<td
								><input
									type="url"
									id="manual_thumbnail_url"
									name="manual_thumbnail_url"
									class="w-full"
									value={form?.manual_thumbnail_url ?? data.unavailable_source?.thumbnail ?? ''}
								/></td
							>
						</tr>
						<tr>
							<th><label for="manual_width">{m.big_dry_seahorse_succeed()}</label></th>
							<td>
								<div class="flex flex-wrap items-center gap-1">
									<input
										type="number"
										id="manual_width"
										name="manual_width"
										class="w-24"
										min="0"
										placeholder={m.home_yummy_eel_scold()}
										value={form?.manual_width ?? data.unavailable_source?.work_width ?? ''}
									/>
									<span>x</span>
									<input
										type="number"
										id="manual_height"
										name="manual_height"
										class="w-24"
										min="0"
										placeholder={m.legal_strong_ladybug_fade()}
										value={form?.manual_height ?? data.unavailable_source?.work_height ?? ''}
									/>
								</div>
							</td>
						</tr>
						<tr>
							<th><label for="manual_duration">{m.nice_tense_mule_grasp()}</label></th>
							<td>
								<input
									type="text"
									id="manual_duration"
									name="manual_duration"
									inputmode="numeric"
									placeholder="0:00"
									value={form?.manual_duration ??
										formatDuration(data.unavailable_source?.work_duration)}
								/>
								{#if form?.durationError}
									<p class="mt-1 text-xs text-red-600">{form.durationError}</p>
								{/if}
							</td>
						</tr>
						<tr>
							<th><label for="manual_date">{m.super_agent_pigeon_aim()}</label></th>
							<td>
								<div class="flex flex-wrap items-center gap-2">
									<input
										type="date"
										id="manual_date"
										name="manual_date"
										bind:value={manualDateValue}
									/>
									{#if isBilibiliUrl}
										<button
											type="button"
											class="px-2 py-1"
											disabled={estimatingDate}
											onclick={estimateBilibiliDate}
										>
											{estimatingDate
												? m.bilibili_estimate_date_loading()
												: m.bilibili_estimate_date_button()}
										</button>
									{/if}
								</div>
								{#if estimateResult?.status === 'ok' && estimateResult.estimated_date}
									<p class="text-otodb-content-faint mt-1 text-xs">
										{#if estimateResult.source_available}
											{m.bilibili_estimate_date_live({ date: estimateResult.estimated_date })}
										{:else if estimateResult.exact}
											{m.bilibili_estimate_date_exact({ date: estimateResult.estimated_date })}
										{:else}
											{m.bilibili_estimate_date_interpolated({
												date: estimateResult.estimated_date
											})}
										{/if}
										{#if estimateResult.lower || estimateResult.upper}
											<span>
												（{#if estimateResult.lower}{m.bilibili_estimate_date_prev()}:
													<a
														href="https://www.bilibili.com/video/av{estimateResult.lower.aid}/"
														target="_blank"
														rel="noopener noreferrer">av{estimateResult.lower.aid}</a
													>
													[{estimateResult.lower
														.published_date}]{/if}{#if estimateResult.lower && estimateResult.upper}
													/
												{/if}{#if estimateResult.upper}{m.bilibili_estimate_date_next()}:
													<a
														href="https://www.bilibili.com/video/av{estimateResult.upper.aid}/"
														target="_blank"
														rel="noopener noreferrer">av{estimateResult.upper.aid}</a
													>
													[{estimateResult.upper.published_date}]{/if}）
											</span>
										{/if}
									</p>
								{:else if estimateError}
									<p class="mt-1 text-xs text-red-600">{estimateError}</p>
								{/if}
							</td>
						</tr>
					{/if}
				</tbody>
			</table>
		</div>
		<input class="mt-4" type="submit" />
	</form>
</Section>

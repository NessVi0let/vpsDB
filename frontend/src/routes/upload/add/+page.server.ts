import client, { rawClient } from '$lib/api.server';
import { hasUserLevel } from '$lib/enums/userLevel';
import { apiFail } from '$lib/errors';
import { parseTimeMs } from '$lib/ExternalEmbed/segmentController';
import { m } from '$lib/paraglide/messages';
import { userLevelGuard } from '$lib/route_guard';
import { Levels, WorkStatus, type components } from '$lib/schema';
import { getDisplayText, linkifyDescriptionForSave } from '$lib/ui';
import { error, fail, redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ fetch, url, locals }) => {
	userLevelGuard(locals.user, Levels.Member, url.pathname);

	const link = url.searchParams.get('url');
	const work = url.searchParams.get('for_work');
	const source = url.searchParams.get('for_source');

	let title = null;
	let unavailable_source = null;
	if (work) {
		const { data } = await client.GET('/api/work/work', {
			params: {
				query: {
					work_id: work
				}
			},
			fetch
		});
		title = data.title;
	} else if (source) {
		const { data } = await client.GET('/api/upload/source', {
			params: {
				query: {
					source_id: source
				}
			},
			fetch
		});
		if (data.work_status === WorkStatus.Available) error(400, { message: 'Bad Request' });
		unavailable_source = data;
		title = unavailable_source.title;
	}
	return {
		title,
		link,
		unavailable_source,
		head: {
			title: title
				? m.mild_loud_shad_enchant({
						type: unavailable_source ? m.new_aloof_camel_read() : m.helpful_away_jay_succeed(),
						name: getDisplayText(title)
					})
				: m.helpful_away_jay_succeed()
		}
	};
};

export const actions = {
	default: async ({ request, fetch, url, locals }) => {
		const data = await request.formData();
		const link = data.get('url') as string,
			is_official = data.get('origin') === 'true';
		const work = url.searchParams.get('for_work');
		const source = url.searchParams.get('for_source');
		const editing_unavailable_source = !!source;

		// Build metadata object only if user is editor AND manual fields provided
		let metadata: components['schemas']['WorkSourceMetadataSchema'] | undefined = undefined;
		const manualTitle = (data.get('manual_title') as string) || '';
		const manualDescriptionRaw = (data.get('manual_description') as string) || '';
		const manualUploaderId = (data.get('manual_uploader_id') as string) || '';
		const manualThumbnailUrl = (data.get('manual_thumbnail_url') as string) || '';
		const manualWidth = (data.get('manual_width') as string) || '';
		const manualHeight = (data.get('manual_height') as string) || '';
		const manualDurationRaw = ((data.get('manual_duration') as string) || '').trim();
		const manualDate = (data.get('manual_date') as string) || '';

		const formState: {
			url: string;
			origin: boolean;
			manual_title?: string;
			manual_description?: string;
			manual_uploader_id?: string;
			manual_thumbnail_url?: string;
			manual_width?: string;
			manual_height?: string;
			manual_duration?: string;
			manual_date?: string;
		} = {
			url: link,
			origin: is_official,
			manual_title: manualTitle,
			manual_description: manualDescriptionRaw,
			manual_uploader_id: manualUploaderId,
			manual_thumbnail_url: manualThumbnailUrl,
			manual_width: manualWidth,
			manual_height: manualHeight,
			manual_duration: manualDurationRaw,
			manual_date: manualDate
		};

		if (hasUserLevel(locals.user?.level, Levels.Editor)) {
			const hasManualData =
				manualTitle ||
				manualDescriptionRaw ||
				manualUploaderId ||
				manualThumbnailUrl ||
				manualWidth ||
				manualHeight ||
				manualDurationRaw ||
				manualDate;

			if (hasManualData) {
				let workDuration: number | null = null;
				if (manualDurationRaw) {
					const parsedMs = parseTimeMs(manualDurationRaw);
					if (parsedMs === null) {
						return fail(400, {
							...formState,
							durationError: m.upload_duration_invalid()
						});
					}
					workDuration = Math.round(parsedMs / 1000);
				}

				metadata = {
					title: manualTitle || null,
					description: manualDescriptionRaw
						? linkifyDescriptionForSave(manualDescriptionRaw)
						: null,
					uploader_id: manualUploaderId || null,
					thumbnail_url: manualThumbnailUrl || null,
					work_width: manualWidth ? +manualWidth : null,
					work_height: manualHeight ? +manualHeight : null,
					work_duration: workDuration,
					published_date: manualDate || null
				};
			}
		}

		if (editing_unavailable_source && metadata) {
			const { data: work_id, error: putError } = await rawClient.PUT('/api/upload/source', {
				fetch,
				params: { query: { source_id: source! } },
				body: metadata
			});
			if (putError) return apiFail(putError, formState);

			redirect(303, `/work/${work_id}`);
		}

		const { data: result, error: postError } = await rawClient.POST('/api/upload/source', {
			fetch,
			params: {
				query: {
					url: link,
					is_reupload: !is_official,
					work_id: work ?? undefined
				}
			},
			body: metadata
		});
		if (postError) return apiFail(postError, formState);

		// Source already has a work -> redirect to work page
		if (result.work_id) redirect(303, `/work/${result.work_id}`);

		// New source -> redirect to source page (for review/work creation)
		if (result.source_id) redirect(303, `/upload/${result.source_id}`);

		// Fallback
		if (locals.user) redirect(303, `/user/${locals.user.username}/submissions`);
		else redirect(303, '/login');
	}
} satisfies Actions;

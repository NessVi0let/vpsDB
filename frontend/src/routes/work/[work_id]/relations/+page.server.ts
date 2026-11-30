import type { PageServerLoad } from './$types';
import client from '$lib/api.server';
import { get_svg_gv, prepare_work_graph } from '$lib/viz.server';
import { asEnum, enumValues } from '$lib/enums';
import { WorkRelationTypes } from '$lib/schema';

export const load: PageServerLoad = async ({ params, fetch, url, parent }) => {
	const [
		{
			data: [relations, worksRaw]
		},
		{ data: graphChapters },
		parentData
	] = await Promise.all([
		client.GET('/api/work/relations', {
			params: {
				query: {
					work_id: params.work_id
				}
			},
			fetch
		}),
		client.GET('/api/work/relation_chapters', {
			params: {
				query: {
					work_id: params.work_id
				}
			},
			fetch
		}),
		parent()
	]);

	const chapters = graphChapters ?? [];
	if (relations.length === 0 && chapters.length === 0) return;

	const works = worksRaw.some((w) => w.id === params.work_id)
		? worksRaw
		: [
				...worksRaw,
				{
					id: parentData.id,
					title: parentData.title,
					thumbnail: parentData.thumbnail,
					status: parentData.status
				}
			];

	const direction_param = url.searchParams.get('rel_dir'),
		allowed_types_param = url.searchParams.getAll('rel_allowed_types'),
		show_thumbs_params = url.searchParams.getAll('rel_show_thumbs'),
		show_chapters_params = url.searchParams.getAll('rel_show_chapters'),
		degree = Math.max(1, parseInt(url.searchParams.get('rel_deg') ?? '0', 10) || 1);
	const allowed_types =
		allowed_types_param.length !== 0
			? allowed_types_param
					.map((v) => asEnum(WorkRelationTypes, Number(v)))
					.filter((v): v is WorkRelationTypes => v !== null)
			: enumValues(WorkRelationTypes);
	const show_thumbs = show_thumbs_params.length === 0 || show_thumbs_params.includes('true');
	const show_chapters = show_chapters_params.length === 0 || show_chapters_params.includes('true');

	const [nodes, links, images, max_distance, auto_dir] = prepare_work_graph(
		works,
		relations,
		params.work_id,
		allowed_types,
		degree,
		show_thumbs,
		chapters,
		show_chapters
	);
	const direction = (['LR', 'TB'] as unknown[]).includes(direction_param)
		? (direction_param as 'LR' | 'TB')
		: auto_dir;
	const svg = get_svg_gv(nodes, links, direction, show_thumbs ? images : undefined);

	return {
		works,
		svg,
		direction,
		allowed_types,
		degree,
		max_distance,
		show_thumbs,
		show_chapters
	};
};

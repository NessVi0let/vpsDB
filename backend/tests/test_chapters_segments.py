import pytest

from otodb.api.common import ApiError
from otodb.api.source import source_router
from otodb.models import (
	MediaWork,
	TagWork,
	TagWorkChapterAssignment,
	WorkChapter,
	WorkRelation,
	WorkSource,
	WorkSourceSegment,
)
from otodb.models.enums import (
	ErrorCode,
	Platform,
	Rating,
	Role,
	WorkRelationTypes,
	WorkTagCategory,
)
from otodb.models.work_source import WorkSourceInfoPayload
from tests.conftest import AuthenticatedTestClient


def _make_source(member, source_id: str, duration: int = 600, chapters=None):
	src = WorkSource.objects.create(
		platform=Platform.YOUTUBE,
		source_id=source_id,
		url=f'https://www.youtube.com/watch?v={source_id}',
		title=f'Video {source_id}',
		work_duration=duration,
		added_by=member,
	)
	if chapters is not None:
		WorkSourceInfoPayload.objects.create(
			source=src,
			payload={
				'extractor': 'youtube',
				'id': source_id,
				'title': src.title,
				'description': '',
				'webpage_url': src.url,
				'duration': duration,
				'tags': [],
				'chapters': chapters,
			},
		)
	return src


def test_youtube_chapter_extraction(member):
	source_client = AuthenticatedTestClient(source_router, member)
	src = _make_source(
		member,
		'ytChap00001',
		duration=480,
		chapters=[
			{'start_time': 0.0, 'end_time': 140.0, 'title': 'Part 1'},
			{'start_time': 300.0, 'end_time': 420.5, 'title': 'Part 2'},
			{'start_time': 10.0, 'end_time': 10.0, 'title': 'Invalid zero-len'},
		],
	)

	res = source_client.get(f'/suggestions?source_id={src.pk}')
	assert res.status_code == 200
	data = res.json()
	assert data['chapters'] == [
		{'start_ms': 0, 'end_ms': 140000, 'title': 'Part 1'},
		{'start_ms': 300000, 'end_ms': 420500, 'title': 'Part 2'},
	]

	res2 = source_client.get(f'/source_chapters?source_id={src.pk}')
	assert res2.status_code == 200
	assert res2.json() == data['chapters']


def test_create_compilation_with_chapters_segments_and_tag_overrides(
	member, work_client
):
	author_a = TagWork.objects.create(name='AuthorA', category=WorkTagCategory.CREATOR)
	song_tag = TagWork.objects.create(name='Bad Apple', category=WorkTagCategory.SONG)
	src = _make_source(member, 'ytComp00001', duration=600)

	res = work_client.post(
		'/create',
		json={
			'source_id': str(src.pk),
			'title': 'Compilation A',
			'description': 'desc',
			'rating': Rating.GENERAL,
			'chapters': [
				{'name': 'Part 1', 'order': 0},
				{'name': 'Part 2', 'order': 1},
			],
			'segments': [
				{
					'start_ms': 0,
					'end_ms': 140000,
					'label': 'Part 1',
					'chapter_index': 0,
				},
				{
					'start_ms': 300000,
					'end_ms': 420000,
					'label': 'Part 2',
					'chapter_index': 1,
				},
			],
			'tags': [
				{
					'slug': author_a.slug,
					'sample': False,
					'roles': [Role.DIRECTOR],
					'chapters': [
						{'chapter_index': 0, 'roles': [Role.AUDIO]},
						{'chapter_index': 1, 'sample': True},
					],
				},
				{
					'slug': song_tag.slug,
					'chapters': [{'chapter_index': 0}],
				},
			],
		},
	)
	assert res.status_code == 200
	comp_id = res.json()

	work_res = work_client.get(f'/work?work_id={comp_id}')
	assert work_res.status_code == 200
	work_data = work_res.json()
	assert len(work_data['chapters']) == 2
	ch1_id = work_data['chapters'][0]['id']
	ch2_id = work_data['chapters'][1]['id']

	author_data = next(t for t in work_data['tags'] if t['slug'] == author_a.slug)
	assert author_data['creator_roles'] == [Role.DIRECTOR]
	assert author_data['sample'] is False
	by_ch = {a['chapter_id']: a for a in author_data['chapter_assignments']}
	assert by_ch[ch1_id]['creator_roles'] == [Role.AUDIO]
	assert by_ch[ch1_id]['sample'] is None
	assert by_ch[ch2_id]['sample'] is True

	# Register standalone work linked to empty chapter 1 -> upgrades linked_work automatically
	standalone_src = _make_source(member, 'ytPart00001', duration=140)
	res2 = work_client.post(
		'/create',
		json={
			'source_id': str(standalone_src.pk),
			'title': 'Standalone Part 1',
			'rating': Rating.GENERAL,
			'tags': [],
			'relations': [
				{
					'other_work_id': comp_id,
					'swapped': True,
					'relation': WorkRelationTypes.COLLAB_PART,
					'target_chapter_id': ch1_id,
				}
			],
		},
	)
	assert res2.status_code == 200
	standalone_id = res2.json()

	ch1 = WorkChapter.objects.get(pk=ch1_id)
	assert str(ch1.linked_work_id) == str(standalone_id)
	assert WorkRelation.objects.filter(
		A_id=standalone_id, B_id=comp_id, relation=WorkRelationTypes.COLLAB_PART
	).exists()

	# Graph chapters endpoint includes both linked and empty chapters with timestamps
	graph_res = work_client.get(f'/relation_chapters?work_id={comp_id}')
	assert graph_res.status_code == 200
	gchs = graph_res.json()
	assert len(gchs) == 2
	assert gchs[0]['linked_work_id'] == str(standalone_id)
	assert gchs[0]['start_ms'] == 0
	assert gchs[0]['end_ms'] == 140000
	assert gchs[1]['linked_work_id'] is None
	assert gchs[1]['start_ms'] == 300000


def test_segments_validation_and_update(member, work_client):
	source_client = AuthenticatedTestClient(source_router, member)
	src = _make_source(member, 'ytSegVal001', duration=300)
	work = MediaWork.objects.create(title='W', rating=Rating.GENERAL)
	src.media = work
	src.save()

	# Overlapping segments rejected
	with pytest.raises(ApiError) as exc:
		source_client.put(
			f'/segments?source_id={src.pk}',
			json=[
				{'start_ms': 0, 'end_ms': 60000, 'label': 'A'},
				{'start_ms': 50000, 'end_ms': 100000, 'label': 'B'},
			],
		)
	assert exc.value.code == ErrorCode.VALIDATION_ERROR

	# Valid segments accepted and sorted
	ok = source_client.put(
		f'/segments?source_id={src.pk}',
		json=[
			{'start_ms': 120000, 'end_ms': 180000, 'label': 'Second'},
			{'start_ms': 10000, 'end_ms': 50000, 'label': 'First'},
		],
	)
	assert ok.status_code == 200
	segs = ok.json()
	assert [s['label'] for s in segs] == ['First', 'Second']
	assert WorkSourceSegment.objects.filter(source=src).count() == 2


def test_merge_works_preserves_chapters_and_assignments(member):
	w1 = MediaWork.objects.create(title='W1', rating=Rating.GENERAL)
	w2 = MediaWork.objects.create(title='W2', rating=Rating.GENERAL)
	src = _make_source(member, 'ytMerge0001', duration=120)
	src.media = w1
	src.save()
	tag = TagWork.objects.create(name='MergeTag', category=WorkTagCategory.GENERAL)

	ch_from = WorkChapter.objects.create(work=w2, name='From Ch', order=0)
	twi = w2.tagworkinstance_set.create(work_tag=tag)
	TagWorkChapterAssignment.objects.create(work=w2, tag_instance=twi, chapter=ch_from)

	MediaWork.merge(
		to_work=w1,
		from_work=w2,
		title='W1',
		description='',
		thumbnail_source=src,
		rating=Rating.GENERAL,
	)

	ch_from.refresh_from_db()
	assert ch_from.work_id == w1.pk
	assert TagWorkChapterAssignment.objects.filter(work=w1, chapter=ch_from).exists()


def test_collab_part_relation_auto_creates_chapter(member, work_client):
	comp = MediaWork.objects.create(title='Compilation X', rating=Rating.GENERAL)
	standalone_src = _make_source(member, 'ytAutoCh001', duration=90)

	# 1. Creating standalone work with COLLAB_PART relation (no target_chapter_id) auto-creates chapter
	res = work_client.post(
		'/create',
		json={
			'source_id': str(standalone_src.pk),
			'title': 'Standalone Track 1',
			'rating': Rating.GENERAL,
			'tags': [],
			'relations': [
				{
					'other_work_id': str(comp.pk),
					'swapped': True,
					'relation': WorkRelationTypes.COLLAB_PART,
				}
			],
		},
	)
	assert res.status_code == 200
	s1_id = res.json()
	ch1 = WorkChapter.objects.get(work=comp, linked_work_id=s1_id)
	assert ch1.name == 'Standalone Track 1'
	assert ch1.order == 0

	# 2. Linking an existing standalone work via POST /relation auto-creates chapter too
	standalone2 = MediaWork.objects.create(
		title='Standalone Track 2', rating=Rating.GENERAL
	)
	rel_res = work_client.post(
		f'/relation?this_id={standalone2.pk}',
		json=[
			{
				'A_id': str(standalone2.pk),
				'B_id': str(comp.pk),
				'relation': WorkRelationTypes.COLLAB_PART,
			}
		],
	)
	assert rel_res.status_code == 200
	ch2 = WorkChapter.objects.get(work=comp, linked_work_id=standalone2.pk)
	assert ch2.name == 'Standalone Track 2'
	assert ch2.order == 1

	# Re-saving the same relation does not duplicate chapters
	rel_res2 = work_client.post(
		f'/relation?this_id={standalone2.pk}',
		json=[
			{
				'A_id': str(standalone2.pk),
				'B_id': str(comp.pk),
				'relation': WorkRelationTypes.COLLAB_PART,
			}
		],
	)
	assert rel_res2.status_code == 200
	assert (
		WorkChapter.objects.filter(work=comp, linked_work_id=standalone2.pk).count()
		== 1
	)


def test_stem_relation_does_not_auto_create_chapter(member, work_client):
	original = MediaWork.objects.create(
		title='Original Full Work', rating=Rating.GENERAL
	)
	stem_src = _make_source(member, 'ytStemCh001', duration=90)

	# 1. Creating stem work via POST /create does not auto-create chapters
	res = work_client.post(
		'/create',
		json={
			'source_id': str(stem_src.pk),
			'title': 'Stem Track 1',
			'rating': Rating.GENERAL,
			'tags': [],
			'relations': [
				{
					'other_work_id': str(original.pk),
					'swapped': True,
					'relation': WorkRelationTypes.STEM,
				}
			],
		},
	)
	assert res.status_code == 200
	stem1_id = res.json()
	assert WorkRelation.objects.filter(
		A_id=stem1_id, B_id=original.pk, relation=WorkRelationTypes.STEM
	).exists()
	assert WorkChapter.objects.filter(work=original).count() == 0

	# 2. Linking an existing stem work via POST /relation does not auto-create chapters
	stem2 = MediaWork.objects.create(title='Stem Track 2', rating=Rating.GENERAL)
	rel_res = work_client.post(
		f'/relation?this_id={stem2.pk}',
		json=[
			{
				'A_id': str(stem2.pk),
				'B_id': str(original.pk),
				'relation': WorkRelationTypes.STEM,
			}
		],
	)
	assert rel_res.status_code == 200
	assert WorkChapter.objects.filter(work=original).count() == 0


def test_auto_created_chapter_can_be_cleared_and_stays_deleted(member, work_client):
	comp = MediaWork.objects.create(title='Comp Clear', rating=Rating.GENERAL)
	standalone = MediaWork.objects.create(
		title='Standalone Clear', rating=Rating.GENERAL
	)

	# Auto-create chapter on initial COLLAB_PART relation
	rel_res = work_client.post(
		f'/relation?this_id={comp.pk}',
		json=[
			{
				'A_id': str(standalone.pk),
				'B_id': str(comp.pk),
				'relation': WorkRelationTypes.COLLAB_PART,
			}
		],
	)
	assert rel_res.status_code == 200
	assert WorkChapter.objects.filter(work=comp, linked_work=standalone).count() == 1
	wr = WorkRelation.objects.get(A=standalone, B=comp)
	assert wr.B_chapter_id is not None

	# Clearing chapters to 0 deletes the auto-created chapter and clears B_chapter
	clear_res = work_client.put(f'/chapters?work_id={comp.pk}', json=[])
	assert clear_res.status_code == 200
	assert clear_res.json() == []
	assert WorkChapter.objects.filter(work=comp).count() == 0
	wr.refresh_from_db()
	assert wr.B_chapter_id is None

	# Re-saving the existing COLLAB_PART relation must not recreate the deleted chapter
	resave_res = work_client.post(
		f'/relation?this_id={comp.pk}',
		json=[
			{
				'A_id': str(standalone.pk),
				'B_id': str(comp.pk),
				'relation': WorkRelationTypes.COLLAB_PART,
			}
		],
	)
	assert resave_res.status_code == 200
	assert WorkChapter.objects.filter(work=comp).count() == 0

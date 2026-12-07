import asyncio
import json
import random
import string
import time
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from django.contrib.contenttypes.models import ContentType

from otodb.api.common import ApiError
from otodb.common import process_video_info
from otodb.models import (
	Comment,
	MediaWork,
	TagWork,
	TagWorkInstance,
	TagWorkParenthood,
	WorkRelation,
	WorkSource,
)
from otodb.models.enums import (
	ErrorCode,
	Platform,
	Rating,
	Status,
	WorkOrigin,
	WorkRelationTypes,
	WorkStatus,
)


def random_str(length):
	return ''.join(
		random.choice(string.ascii_uppercase + string.digits) for _ in range(length)
	)


def get_video_infos_mock():
	json_path = Path(__file__).parent / 'mocks' / 'video_info.json'
	with json_path.open(encoding='utf-8') as f:
		info = json.load(f)
		return process_video_info(info), info


def fuzz_video_infos(info_tuple):
	full_info = info_tuple[1].copy()
	new_id = random_str(10)
	while new_id == full_info['id']:
		new_id = random_str(10)
	full_info['id'] = new_id
	full_info['title'] = random_str(10)
	full_info['description'] = random_str(20)
	full_info['timestamp'] = int(time.time())
	full_info['url'] = 'https://youtu.be/' + new_id
	return process_video_info(full_info), full_info


# Fixtures specific to work tests


@pytest.fixture
def base_video_info():
	"""Load base video info mock data."""
	return get_video_infos_mock()


@pytest.fixture
def video_info_mock(base_video_info):
	"""Create a mock for video_info with fuzzed data."""
	fuzzed = fuzz_video_infos(base_video_info)
	with patch('otodb.api.source.video_info') as mock:
		mock.return_value = fuzzed
		yield mock, fuzzed


@pytest.fixture
def add_source(async_source_client):
	"""Helper to create a source via the source API."""

	def _add(
		is_reupload=False,
		work_id: str | None = None,
		user=None,
	):
		query_params = {
			'url': 'https://youtu.be/fakeUrl',
			'is_reupload': is_reupload,
		}
		if work_id is not None:
			query_params['work_id'] = work_id

		return asyncio.run(
			async_source_client.post(
				'/source?' + urlencode(query_params),
				user=user,
			)
		)

	return _add


@pytest.fixture
def create_work(work_client):
	"""Helper to create a work from a source via the work API."""

	def _create(source_id, rating=0, tags=None, user=None):
		return work_client.post(
			'/create',
			data=json.dumps(
				{
					'source_id': source_id,
					'title': None,
					'description': None,
					'rating': rating,
					'tags': tags or [],
				}
			),
			content_type='application/json',
			user=user,
		)

	return _create


# Tests
@pytest.mark.django_db(transaction=True, reset_sequences=True)
class TestWork:
	"""Work-related tests."""

	def test_source_creation_does_not_create_work(
		self, member, video_info_mock, add_source
	):
		"""Sources are created independently; no work is created."""
		res = add_source(user=member)
		assert res.status_code == 200
		result = res.json()
		assert 'source_id' in result
		assert MediaWork.objects.count() == 0
		assert WorkSource.objects.count() == 1

	def test_editor_can_create_work_from_source(
		self, editor, video_info_mock, add_source, create_work
	):
		"""Editor creates source, then creates work from it."""
		res = add_source(user=editor)
		assert res.status_code == 200
		source_id = res.json()['source_id']

		res = create_work(source_id=source_id, user=editor)
		assert res.status_code == 200
		assert MediaWork.objects.count() == 1
		assert WorkSource.objects.filter(media__isnull=False).count() == 1

	def test_member_work_is_pending(
		self, member, video_info_mock, add_source, create_work
	):
		"""Member-created work has PENDING status."""
		from otodb.models.enums import Status

		res = add_source(user=member)
		source_id = res.json()['source_id']

		res = create_work(source_id=source_id, user=member)
		assert res.status_code == 200
		work = MediaWork.objects.get(pk=res.json())
		assert work.status == Status.PENDING

	def test_editor_work_is_approved(
		self, editor, video_info_mock, add_source, create_work
	):
		"""Editor-created work has APPROVED status."""
		from otodb.models.enums import Status

		res = add_source(user=editor)
		source_id = res.json()['source_id']

		res = create_work(source_id=source_id, user=editor)
		assert res.status_code == 200
		work = MediaWork.objects.get(pk=res.json())
		assert work.status == Status.APPROVED

	def test_bind_source_to_existing_work(
		self, member, editor, video_info_mock, add_source, create_work, base_video_info
	):
		"""Bind a new source to an existing work."""
		mock, v_info = video_info_mock

		# Editor creates first source + work
		res = add_source(user=editor)
		source_id = res.json()['source_id']
		res = create_work(source_id=source_id, user=editor)
		work_id = res.json()

		# New source with different video info
		mock.return_value = fuzz_video_infos(v_info)

		# Bind to existing work
		res = add_source(work_id=work_id, user=editor)
		assert res.status_code == 200
		assert res.json()['work_id'] == work_id
		assert WorkSource.objects.filter(media=work_id).count() == 2

	def test_source_already_bound_returns_work_id(
		self, editor, video_info_mock, add_source, create_work
	):
		"""Adding a source that already has a work returns the work_id."""
		res = add_source(user=editor)
		source_id = res.json()['source_id']
		res = create_work(source_id=source_id, user=editor)
		work_id = res.json()

		# Try adding the same URL again
		res = add_source(user=editor)
		assert res.status_code == 200
		assert res.json()['work_id'] == work_id

	def test_merge_preserves_comments(self, editor):
		"""Test that comments are migrated when works are merged."""
		work_1 = MediaWork.objects.create(title='Work 1', rating=Rating.GENERAL)
		work_2 = MediaWork.objects.create(title='Work 2', rating=Rating.GENERAL)
		work_source = WorkSource.objects.create(
			media=work_1,
			platform=Platform.YOUTUBE,
			source_id='test123',
			url='https://youtube.com/test123',
			published_date=date.today(),
			title='Test Source',
			added_by=editor,
		)

		mediawork_ct = ContentType.objects.get_for_model(MediaWork)

		comment_1 = Comment.objects.create(
			content_type=mediawork_ct,
			object_pk=work_1.pk,
		)
		comment_2 = Comment.objects.create(
			content_type=mediawork_ct,
			object_pk=work_2.pk,
		)

		MediaWork.merge(
			to_work=work_1,
			from_work=work_2,
			title='Merged Work',
			description='',
			thumbnail_source=work_source,
			rating=Rating.GENERAL,
		)

		comment_1.refresh_from_db()
		comment_2.refresh_from_db()
		assert comment_1.object_pk == work_1.pk
		assert comment_2.object_pk == work_1.pk

	def test_merge_preserves_comments_with_chain(self, editor):
		"""Test that comments are migrated correctly with chained merges."""
		work_1 = MediaWork.objects.create(title='Work 1', rating=Rating.GENERAL)
		work_2 = MediaWork.objects.create(title='Work 2', rating=Rating.GENERAL)
		work_3 = MediaWork.objects.create(title='Work 3', rating=Rating.GENERAL)

		work_source = WorkSource.objects.create(
			media=work_1,
			platform=Platform.YOUTUBE,
			source_id='test123',
			url='https://youtube.com/test123',
			published_date=date.today(),
			title='Test Source',
			added_by=editor,
		)

		mediawork_ct = ContentType.objects.get_for_model(MediaWork)

		comment_1 = Comment.objects.create(
			content_type=mediawork_ct,
			object_pk=work_2.pk,
		)
		comment_2 = Comment.objects.create(
			content_type=mediawork_ct,
			object_pk=work_3.pk,
		)

		MediaWork.merge(
			to_work=work_1,
			from_work=work_2,
			title='Merged Work',
			description='',
			thumbnail_source=work_source,
			rating=Rating.GENERAL,
		)

		MediaWork.merge(
			to_work=work_1,
			from_work=work_3,
			title='Merged Work',
			description='',
			thumbnail_source=work_source,
			rating=Rating.GENERAL,
		)

		comment_1.refresh_from_db()
		comment_2.refresh_from_db()
		assert comment_1.object_pk == work_1.pk
		assert comment_2.object_pk == work_1.pk

	def test_merge_always_uses_lowest_id(self, editor):
		"""Test that merge always keeps the lower ID work."""
		work_1 = MediaWork.objects.create(title='Work 1', rating=Rating.GENERAL)
		work_2 = MediaWork.objects.create(title='Work 2', rating=Rating.GENERAL)

		work_source = WorkSource.objects.create(
			media=work_1,
			platform=Platform.YOUTUBE,
			source_id='test123',
			url='https://youtube.com/test123',
			published_date=date.today(),
			title='Test Source',
			added_by=editor,
		)

		MediaWork.merge(
			to_work=work_2,
			from_work=work_1,
			title='Merged',
			description='',
			thumbnail_source=work_source,
			rating=Rating.GENERAL,
		)

		work_1.refresh_from_db()
		work_2.refresh_from_db()
		assert work_2.moved_to == work_1
		assert work_1.title == 'Merged'

	def test_merge_with_self_is_rejected(self, editor, work_client):
		"""Merging a work into itself must not point it at itself or drop its tags."""
		work = MediaWork.objects.create(title='Work', rating=Rating.GENERAL)
		work_source = WorkSource.objects.create(
			media=work,
			platform=Platform.YOUTUBE,
			source_id='test123',
			url='https://youtube.com/test123',
			published_date=date.today(),
			title='Test Source',
			added_by=editor,
		)

		with pytest.raises(ApiError) as exc_info:
			work_client.post(
				f'/merge?{urlencode({"from_work_id": work.pk, "to_work_id": work.pk})}',
				json={
					'title': 'Merged',
					'description': '',
					'thumbnail_source_id': work_source.pk,
					'rating': Rating.GENERAL,
				},
				user=editor,
			)
		assert exc_info.value.code == ErrorCode.CANNOT_MERGE_WITH_SELF

		with pytest.raises(ValueError):
			MediaWork.merge(
				to_work=work,
				from_work=work,
				title='Merged',
				description='',
				thumbnail_source=work_source,
				rating=Rating.GENERAL,
			)

		work.refresh_from_db()
		assert work.moved_to is None
		assert work.title == 'Work'


@pytest.mark.django_db
class TestWorkSearch:
	"""Tests for work search sorting and filtering parameters."""

	def _create_work(self, editor, title, sources, *, created_at=None, tags=None):
		work = MediaWork.objects.create(title=title, rating=Rating.GENERAL)
		if created_at is not None:
			MediaWork.objects.filter(pk=work.pk).update(created_at=created_at)
			work.refresh_from_db()
		for i, src_spec in enumerate(sources):
			if len(src_spec) == 3:
				origin, pub_date, status = src_spec
			else:
				origin, pub_date = src_spec
				status = WorkStatus.AVAILABLE
			WorkSource.objects.create(
				media=work,
				platform=Platform.YOUTUBE,
				source_id=f'src_{work.pk}_{i}',
				url=f'https://youtube.com/watch?v=src_{work.pk}_{i}',
				work_origin=origin,
				work_status=status,
				published_date=pub_date,
				title=f'{title} src {i}',
				added_by=editor,
			)
		for tag in tags or []:
			TagWorkInstance.objects.create(work=work, work_tag=tag)
		return work

	def _search_ids(self, work_client, **params):
		params.setdefault('query', '')
		res = work_client.get('/search?' + urlencode(params))
		assert res.status_code == 200
		return [int(item['id']) for item in res.json()['items']]

	def test_sort_by_submitted_asc_and_desc(self, editor, work_client):
		w1 = self._create_work(
			editor,
			'First',
			[(WorkOrigin.AUTHOR, date(2020, 1, 1))],
			created_at=datetime(2024, 1, 1, tzinfo=UTC),
		)
		w2 = self._create_work(
			editor,
			'Second',
			[(WorkOrigin.AUTHOR, date(2019, 1, 1))],
			created_at=datetime(2024, 2, 1, tzinfo=UTC),
		)
		w3 = self._create_work(
			editor,
			'Third',
			[(WorkOrigin.AUTHOR, date(2021, 1, 1))],
			created_at=datetime(2024, 3, 1, tzinfo=UTC),
		)

		assert self._search_ids(work_client, order='submitted_asc') == [
			w1.pk,
			w2.pk,
			w3.pk,
		]
		assert self._search_ids(work_client, order='submitted_desc') == [
			w3.pk,
			w2.pk,
			w1.pk,
		]

	def test_sort_by_earliest_published_date(self, editor, work_client):
		# Multi-source work: oldest published_date is 2018-03-01 (even though reupload is 2023)
		w_multi = self._create_work(
			editor,
			'Multi',
			[
				(WorkOrigin.REUPLOAD, date(2023, 6, 1)),
				(WorkOrigin.AUTHOR, date(2018, 3, 1)),
			],
		)
		w_mid = self._create_work(
			editor, 'Mid', [(WorkOrigin.AUTHOR, date(2020, 5, 10))]
		)
		w_new = self._create_work(
			editor, 'New', [(WorkOrigin.AUTHOR, date(2022, 12, 1))]
		)
		# Work without published_date should be excluded when sorting by published date
		self._create_work(editor, 'NoDate', [(WorkOrigin.AUTHOR, None)])

		assert self._search_ids(work_client, order='published_asc') == [
			w_multi.pk,
			w_mid.pk,
			w_new.pk,
		]
		assert self._search_ids(work_client, order='published_desc') == [
			w_new.pk,
			w_mid.pk,
			w_multi.pk,
		]

	def test_filter_by_published_date_uses_oldest_source(self, editor, work_client):
		# Oldest date is 2018-03-01; newer reupload is 2021-07-01
		w_2018 = self._create_work(
			editor,
			'W2018',
			[
				(WorkOrigin.AUTHOR, date(2018, 3, 1)),
				(WorkOrigin.REUPLOAD, date(2021, 7, 1)),
			],
		)
		w_2020 = self._create_work(
			editor, 'W2020', [(WorkOrigin.AUTHOR, date(2020, 6, 15))]
		)
		w_2022 = self._create_work(
			editor, 'W2022', [(WorkOrigin.AUTHOR, date(2022, 11, 20))]
		)
		self._create_work(editor, 'NoDate', [(WorkOrigin.AUTHOR, None)])

		# 2020以降 -> excludes w_2018 even though it has a 2021 reupload
		assert set(self._search_ids(work_client, published_from='2020')) == {
			w_2020.pk,
			w_2022.pk,
		}
		# 2020以前 -> includes w_2018 and w_2020
		assert set(self._search_ids(work_client, published_to='2020')) == {
			w_2018.pk,
			w_2020.pk,
		}
		# 2019..2021 -> only w_2020
		assert self._search_ids(
			work_client, published_from='2019', published_to='2021'
		) == [w_2020.pk]
		# Month / exact day bounds and invalid date handling
		assert self._search_ids(
			work_client, published_from='2020-06', published_to='2020-06-30'
		) == [w_2020.pk]
		assert self._search_ids(work_client, published_from='not-a-date') == []

	def test_filter_by_origin(self, editor, work_client):
		w_author_only = self._create_work(
			editor, 'AuthorOnly', [(WorkOrigin.AUTHOR, date(2020, 1, 1))]
		)
		w_both = self._create_work(
			editor,
			'AuthorAndReupload',
			[
				(WorkOrigin.AUTHOR, date(2020, 1, 2)),
				(WorkOrigin.REUPLOAD, date(2020, 1, 3)),
			],
		)
		w_down_author_with_reupload = self._create_work(
			editor,
			'DownAuthorWithReupload',
			[
				(WorkOrigin.AUTHOR, date(2020, 1, 4), WorkStatus.DOWN),
				(WorkOrigin.REUPLOAD, date(2020, 1, 5), WorkStatus.AVAILABLE),
			],
		)
		self._create_work(
			editor,
			'DownAuthorOnly',
			[(WorkOrigin.AUTHOR, date(2020, 1, 6), WorkStatus.DOWN)],
		)
		w_reupload_only = self._create_work(
			editor, 'ReuploadOnly', [(WorkOrigin.REUPLOAD, date(2020, 1, 7))]
		)

		# Only works with at least one AVAILABLE author source count as author
		assert set(self._search_ids(work_client, origin='author')) == {
			w_author_only.pk,
			w_both.pk,
		}
		# Reupload includes works with a reupload and no AVAILABLE author source
		# (including works whose original author link is DOWN)
		assert set(self._search_ids(work_client, origin='reupload')) == {
			w_down_author_with_reupload.pk,
			w_reupload_only.pk,
		}

	def test_filter_by_include_and_exclude_tags_with_raw_query(
		self, editor, work_client
	):
		t_a = TagWork.objects.create(name='Tag Alpha')
		t_b = TagWork.objects.create(name='Tag Beta')
		t_c = TagWork.objects.create(name='Tag Gamma')

		w_ab = self._create_work(
			editor, 'AB', [(WorkOrigin.AUTHOR, date(2020, 1, 1))], tags=[t_a, t_b]
		)
		w_abc = self._create_work(
			editor, 'ABC', [(WorkOrigin.AUTHOR, date(2020, 1, 2))], tags=[t_a, t_b, t_c]
		)
		w_ac = self._create_work(
			editor, 'AC', [(WorkOrigin.AUTHOR, date(2020, 1, 3))], tags=[t_a, t_c]
		)

		# AND + NOT via UI params
		assert self._search_ids(
			work_client,
			include_tags=f'{t_a.slug} {t_b.slug}',
			exclude_tags=t_c.slug,
		) == [w_ab.pk]

		# Raw OR query combined with UI exclude_tags without precedence breakage
		assert set(
			self._search_ids(
				work_client,
				tags=f'{t_b.slug} | {t_c.slug}',
				exclude_tags=t_c.slug,
			)
		) == {w_ab.pk}

		# Existing raw order: syntax still works when UI order is unset
		assert self._search_ids(
			work_client,
			tags=f'{t_a.slug} order:published_desc',
		) == [w_ac.pk, w_abc.pk, w_ab.pk]

	def test_tag_search_matches_direct_tags_only(self, editor, work_client):
		t_parent = TagWork.objects.create(name='Direct Parent')
		t_child = TagWork.objects.create(name='Direct Child')
		TagWorkParenthood.objects.create(tag=t_child, parent=t_parent, primary=True)
		t_alias = TagWork.objects.create(
			name='Direct Parent Alias', aliased_to=t_parent
		)

		w_parent = self._create_work(
			editor,
			'ParentOnly',
			[(WorkOrigin.AUTHOR, date(2021, 1, 1))],
			tags=[t_parent],
		)
		w_child = self._create_work(
			editor, 'ChildOnly', [(WorkOrigin.AUTHOR, date(2021, 1, 2))], tags=[t_child]
		)
		w_both = self._create_work(
			editor,
			'Both',
			[(WorkOrigin.AUTHOR, date(2021, 1, 3))],
			tags=[t_parent, t_child],
		)

		expected_parent = {w_parent.pk, w_both.pk}

		# Advanced search (`tags`): does not expand descendants, keeps alias & `^` compat
		assert set(self._search_ids(work_client, tags=t_parent.slug)) == expected_parent
		assert (
			set(self._search_ids(work_client, tags=f'^{t_parent.slug}'))
			== expected_parent
		)
		assert set(self._search_ids(work_client, tags=t_alias.slug)) == expected_parent
		assert set(self._search_ids(work_client, tags=f'-{t_parent.slug}')) == {
			w_child.pk
		}

		# Simple search (`include_tags` / `exclude_tags`): direct match only
		assert (
			set(self._search_ids(work_client, include_tags=t_parent.slug))
			== expected_parent
		)
		assert (
			set(self._search_ids(work_client, include_tags=t_alias.slug))
			== expected_parent
		)
		assert set(self._search_ids(work_client, exclude_tags=t_parent.slug)) == {
			w_child.pk
		}

	def test_filter_by_stem_relation_metatags(self, editor, work_client):
		w_stem = self._create_work(
			editor, 'StemTrack', [(WorkOrigin.AUTHOR, date(2022, 1, 1))]
		)
		w_original = self._create_work(
			editor, 'FullWork', [(WorkOrigin.AUTHOR, date(2022, 1, 2))]
		)
		self._create_work(
			editor, 'UnrelatedWork', [(WorkOrigin.AUTHOR, date(2022, 1, 3))]
		)
		WorkRelation.objects.create(
			A=w_stem, B=w_original, relation=WorkRelationTypes.STEM
		)

		assert set(self._search_ids(work_client, tags='relation:stem')) == {
			w_stem.pk,
			w_original.pk,
		}
		assert self._search_ids(work_client, tags=f'stem:{w_original.pk}') == [
			w_stem.pk
		]
		assert self._search_ids(work_client, tags=f'stem:{w_stem.pk}') == [
			w_original.pk
		]
		assert self._search_ids(work_client, tags='stem_of:>0') == [w_stem.pk]
		assert self._search_ids(work_client, tags='stems:>0') == [w_original.pk]

	def test_filter_by_published_md_and_leap_year(self, editor, work_client):
		tag_anniv = TagWork.objects.create(name='Anniversary')

		# Two different years on May 4 (one with a later reupload on a different date)
		w_2015_may4 = self._create_work(
			editor,
			'May4_2015',
			[
				(WorkOrigin.AUTHOR, date(2015, 5, 4)),
				(WorkOrigin.REUPLOAD, date(2019, 8, 10)),
			],
			tags=[tag_anniv],
		)
		w_2020_may4 = self._create_work(
			editor,
			'May4_2020',
			[(WorkOrigin.AUTHOR, date(2020, 5, 4))],
		)
		# Another day in May
		w_2018_may15 = self._create_work(
			editor,
			'May15_2018',
			[(WorkOrigin.AUTHOR, date(2018, 5, 15))],
		)
		# Oldest date is April 1, reupload is May 4 -> should NOT match May 4
		self._create_work(
			editor,
			'ReuploadMay4Only',
			[
				(WorkOrigin.AUTHOR, date(2017, 4, 1)),
				(WorkOrigin.REUPLOAD, date(2021, 5, 4)),
			],
		)
		# Leap day work
		w_2020_feb29 = self._create_work(
			editor,
			'Feb29_2020',
			[(WorkOrigin.AUTHOR, date(2020, 2, 29))],
		)
		self._create_work(editor, 'NoDate', [(WorkOrigin.AUTHOR, None)])

		# Month + day across all years
		assert set(self._search_ids(work_client, published_md='05-04')) == {
			w_2015_may4.pk,
			w_2020_may4.pk,
		}
		assert set(self._search_ids(work_client, published_md='5-4')) == {
			w_2015_may4.pk,
			w_2020_may4.pk,
		}

		# Month only across all years
		assert set(self._search_ids(work_client, published_md='05')) == {
			w_2015_may4.pk,
			w_2020_may4.pk,
			w_2018_may15.pk,
		}

		# Leap day via published_md and via full-month date range
		assert self._search_ids(work_client, published_md='02-29') == [w_2020_feb29.pk]
		assert self._search_ids(
			work_client, published_from='2020-02-01', published_to='2020-02-29'
		) == [w_2020_feb29.pk]

		# Combined with range search and tag search
		assert self._search_ids(
			work_client,
			published_md='05-04',
			published_from='2018-01-01',
			published_to='2025-12-31',
		) == [w_2020_may4.pk]
		assert self._search_ids(
			work_client,
			published_md='05-04',
			tags=tag_anniv.slug,
		) == [w_2015_may4.pk]

		# Metatag syntax in advanced query
		assert set(self._search_ids(work_client, tags='published_md:05-04')) == {
			w_2015_may4.pk,
			w_2020_may4.pk,
		}
		assert set(self._search_ids(work_client, tags='published_md:05')) == {
			w_2015_may4.pk,
			w_2020_may4.pk,
			w_2018_may15.pk,
		}
		assert self._search_ids(
			work_client, tags=f'{tag_anniv.slug} published_md:05-04'
		) == [w_2015_may4.pk]

		# Invalid values return empty list
		assert self._search_ids(work_client, published_md='13-01') == []
		assert self._search_ids(work_client, published_md='02-30') == []
		assert self._search_ids(work_client, published_md='not-md') == []

	def _stats(self, work_client, **params):
		qs = urlencode({k: v for k, v in params.items() if v is not None})
		url = f'/stats?{qs}' if qs else '/stats'
		res = work_client.get(url)
		assert res.status_code == 200, res.content
		return res.json()

	def test_work_stats_granularities_and_tag_filtering(self, editor, work_client):
		t_parent = TagWork.objects.create(name='Stats Parent')
		t_child = TagWork.objects.create(name='Stats Child')
		TagWorkParenthood.objects.create(tag=t_child, parent=t_parent, primary=True)
		t_other = TagWork.objects.create(name='Stats Other')

		# 2021-02 (earliest source is 2021-02-10, later reupload in 2023 should not shift bucket)
		self._create_work(
			editor,
			'Work2021Feb',
			[
				(WorkOrigin.AUTHOR, date(2021, 2, 10)),
				(WorkOrigin.REUPLOAD, date(2023, 5, 1)),
			],
			tags=[t_child],
		)
		# 2023-01 (2 works, one with both parent/other)
		self._create_work(
			editor,
			'Work2023JanA',
			[(WorkOrigin.AUTHOR, date(2023, 1, 5))],
			tags=[t_parent, t_other],
		)
		self._create_work(
			editor,
			'Work2023JanB',
			[(WorkOrigin.AUTHOR, date(2023, 1, 20))],
			tags=[t_other],
		)
		# 2023-03
		self._create_work(
			editor,
			'Work2023Mar',
			[(WorkOrigin.AUTHOR, date(2023, 3, 15))],
			tags=[t_child, t_other],
		)
		# Undated work (still counts in all_matching_count and undated_count)
		self._create_work(
			editor,
			'WorkUndated',
			[(WorkOrigin.AUTHOR, None)],
			tags=[t_parent],
		)
		# Delisted work (excluded)
		delisted = self._create_work(
			editor,
			'WorkDelisted',
			[(WorkOrigin.AUTHOR, date(2022, 6, 1))],
			tags=[t_parent],
		)
		delisted.status = Status.DELISTED
		delisted.save(update_fields=['status'])

		# Yearly (all works) -> 2021..2023 with 2022 zero-filled
		yearly = self._stats(work_client, granularity='yearly')
		assert yearly['granularity'] == 'yearly'
		assert yearly['selected_year'] is None
		assert yearly['available_years'] == [2021, 2023]
		assert yearly['total_count'] == 4
		assert yearly['all_matching_count'] == 5
		assert yearly['undated_count'] == 1
		assert yearly['points'] == [
			{'label': '2021', 'year': 2021, 'month': None, 'count': 1},
			{'label': '2022', 'year': 2022, 'month': None, 'count': 0},
			{'label': '2023', 'year': 2023, 'month': None, 'count': 3},
		]

		# Monthly (all works) -> 2021-02..2023-03 inclusive (26 months)
		monthly = self._stats(work_client, granularity='monthly')
		assert len(monthly['points']) == 26
		assert monthly['points'][0] == {
			'label': '2021-02',
			'year': 2021,
			'month': 2,
			'count': 1,
		}
		assert monthly['points'][-3:] == [
			{'label': '2023-01', 'year': 2023, 'month': 1, 'count': 2},
			{'label': '2023-02', 'year': 2023, 'month': 2, 'count': 0},
			{'label': '2023-03', 'year': 2023, 'month': 3, 'count': 1},
		]

		# Year-monthly (default year -> latest available year = 2023, 12 months)
		ym_default = self._stats(work_client, granularity='year_monthly')
		assert ym_default['selected_year'] == 2023
		assert ym_default['total_count'] == 3
		assert len(ym_default['points']) == 12
		assert ym_default['points'][0] == {
			'label': '2023-01',
			'year': 2023,
			'month': 1,
			'count': 2,
		}
		assert ym_default['points'][2] == {
			'label': '2023-03',
			'year': 2023,
			'month': 3,
			'count': 1,
		}
		assert ym_default['points'][11] == {
			'label': '2023-12',
			'year': 2023,
			'month': 12,
			'count': 0,
		}

		# Year-monthly with explicit year that has no works -> 12 zero buckets
		ym_empty = self._stats(work_client, granularity='year_monthly', year=2022)
		assert ym_empty['selected_year'] == 2022
		assert ym_empty['total_count'] == 0
		assert len(ym_empty['points']) == 12
		assert all(p['count'] == 0 for p in ym_empty['points'])

		# Tag filtering: parent tag matches direct assignments only (not descendants)
		by_parent = self._stats(
			work_client, granularity='yearly', include_tags=t_parent.slug
		)
		assert by_parent['total_count'] == 1
		assert by_parent['all_matching_count'] == 2
		assert by_parent['undated_count'] == 1
		assert by_parent['points'] == [
			{'label': '2023', 'year': 2023, 'month': None, 'count': 1},
		]

		# Excluding parent tag does not exclude works tagged only with a child tag
		excl_parent = self._stats(
			work_client, granularity='yearly', exclude_tags=t_parent.slug
		)
		assert excl_parent['total_count'] == 3
		assert excl_parent['all_matching_count'] == 3
		assert excl_parent['undated_count'] == 0

		# Multiple include_tags (AND)
		by_both = self._stats(
			work_client,
			granularity='yearly',
			include_tags=f'{t_parent.slug} {t_other.slug}',
		)
		assert by_both['total_count'] == 1
		assert by_both['all_matching_count'] == 1
		assert by_both['undated_count'] == 0
		assert by_both['points'] == [
			{'label': '2023', 'year': 2023, 'month': None, 'count': 1},
		]

		# Non-existent tag -> empty points
		missing = self._stats(
			work_client, granularity='yearly', include_tags='no_such_tag_slug'
		)
		assert missing['total_count'] == 0
		assert missing['all_matching_count'] == 0
		assert missing['available_years'] == []
		assert missing['points'] == []

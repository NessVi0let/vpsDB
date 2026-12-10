"""Tests for work stats tag rankings and yearly hit chart endpoints."""

from datetime import date

import pytest
from django.test import Client

from otodb.account.models import Account
from otodb.models import (
	MediaWork,
	TagWork,
	TagWorkInstance,
	TagWorkParenthood,
	WorkSource,
)
from otodb.models.enums import Platform, Status, WorkTagCategory


def _create_work(
	title: str, pub_date: date | None, tags: list[TagWork], user: Account
) -> MediaWork:
	work = MediaWork.objects.create(title=title, status=Status.APPROVED)
	if pub_date is not None:
		WorkSource.objects.create(
			media=work,
			url=f'https://example.com/{work.id}',
			source_id=f'src_{work.id}',
			platform=Platform.YOUTUBE,
			published_date=pub_date,
			added_by=user,
		)
	for tag in tags:
		TagWorkInstance.objects.create(work=work, work_tag=tag)
	return work


@pytest.mark.django_db
def test_tag_rankings_year_month_rising_distinctive_and_hide_tags():
	"""Rankings compute counts, shares, YoY deltas, NEW flags, distinctiveness, and hide_tags."""
	user = Account.objects.create_user('stats_tester_1', password='password12345')
	staple = TagWork.objects.create(name='HIKAKIN', category=WorkTagCategory.SOURCE)
	song_classic = TagWork.objects.create(
		name='Bad Apple!!', category=WorkTagCategory.SONG
	)
	song_new = TagWork.objects.create(
		name='New Trend Song', category=WorkTagCategory.SONG
	)
	mat_boom = TagWork.objects.create(
		name='2024 Boom Material', category=WorkTagCategory.SOURCE
	)

	# 2023 works: 3 works with staple + song_classic
	for i in range(3):
		_create_work(
			f'2023 work {i}', date(2023, 5, i + 1), [staple, song_classic], user
		)

	# 2024 works: 1 with classic, 2 with song_new + mat_boom (in Aug), 1 with mat_boom (in Sep)
	_create_work('2024 classic', date(2024, 1, 10), [staple, song_classic], user)
	_create_work('2024 boom 1', date(2024, 8, 1), [staple, song_new, mat_boom], user)
	_create_work('2024 boom 2', date(2024, 8, 15), [staple, song_new, mat_boom], user)
	_create_work('2024 boom 3', date(2024, 9, 2), [staple, mat_boom], user)

	client = Client()

	# Year 2024 rankings across all categories, hiding staple tag
	res = client.get(
		'/api/work/stats/tag_rankings',
		{
			'period_mode': 'year',
			'year': 2024,
			'hide_tags': staple.slug,
		},
	)
	assert res.status_code == 200
	data = res.json()
	assert data['period_work_count'] == 4
	assert data['prev_work_count'] == 3
	assert data['prev_label'] == '2023'

	slugs = [item['tag']['slug'] for item in data['items']]
	assert staple.slug not in slugs
	assert slugs[0] == mat_boom.slug
	boom_item = data['items'][0]
	assert boom_item['count'] == 3
	assert boom_item['share'] == 75.0
	assert boom_item['prev_count'] == 0
	assert boom_item['delta'] == 3
	assert boom_item['is_new'] is True
	assert boom_item['distinctiveness'] is not None

	classic_item = next(
		i for i in data['items'] if i['tag']['slug'] == song_classic.slug
	)
	assert classic_item['count'] == 1
	assert classic_item['prev_count'] == 3
	assert classic_item['delta'] == -2
	assert classic_item['is_new'] is False
	assert classic_item['distinctiveness'] < boom_item['distinctiveness']

	# Rising sort puts +3 boom above -2 classic
	res_rising = client.get(
		'/api/work/stats/tag_rankings',
		{
			'period_mode': 'year',
			'year': 2024,
			'hide_tags': staple.slug,
			'sort': 'rising',
		},
	)
	assert res_rising.status_code == 200
	rising_slugs = [item['tag']['slug'] for item in res_rising.json()['items']]
	assert rising_slugs[0] == mat_boom.slug
	assert rising_slugs[-1] == song_classic.slug

	# Distinctive sort puts boom above classic
	res_dist = client.get(
		'/api/work/stats/tag_rankings',
		{
			'period_mode': 'year',
			'year': 2024,
			'hide_tags': staple.slug,
			'sort': 'distinctive',
		},
	)
	assert res_dist.status_code == 200
	dist_slugs = [item['tag']['slug'] for item in res_dist.json()['items']]
	assert dist_slugs[0] == mat_boom.slug
	assert dist_slugs[-1] == song_classic.slug

	# Month mode (2024-08) with song category filter
	res_month = client.get(
		'/api/work/stats/tag_rankings',
		{
			'period_mode': 'month',
			'year': 2024,
			'month': 8,
			'category': int(WorkTagCategory.SONG),
		},
	)
	assert res_month.status_code == 200
	mdata = res_month.json()
	assert mdata['selected_year'] == 2024
	assert mdata['selected_month'] == 8
	assert mdata['prev_label'] == '2024-07'
	assert len(mdata['items']) == 1
	assert mdata['items'][0]['tag']['slug'] == song_new.slug
	assert mdata['items'][0]['is_new'] is True


@pytest.mark.django_db
def test_parent_tag_descendant_ranking_and_yearly_chart():
	"""Parent tag restricts rankings and yearly chart to descendants (including grandchildren)."""
	user = Account.objects.create_user('stats_tester_2', password='password12345')
	root = TagWork.objects.create(name='HIKAKIN側', category=WorkTagCategory.SOURCE)
	child_a = TagWork.objects.create(name='Normal H', category=WorkTagCategory.SOURCE)
	child_b = TagWork.objects.create(name='Another H', category=WorkTagCategory.SOURCE)
	grandchild = TagWork.objects.create(
		name='Another H2', category=WorkTagCategory.SOURCE
	)
	unrelated = TagWork.objects.create(
		name='Other Mat', category=WorkTagCategory.SOURCE
	)

	TagWorkParenthood.objects.create(tag=child_a, parent=root, primary=True)
	TagWorkParenthood.objects.create(tag=child_b, parent=root, primary=True)
	TagWorkParenthood.objects.create(tag=grandchild, parent=child_b, primary=True)

	_create_work('w1', date(2022, 3, 1), [root, child_a, unrelated], user)
	_create_work('w2', date(2022, 4, 1), [root, child_a, unrelated], user)
	_create_work('w3', date(2023, 6, 1), [root, child_b, unrelated], user)
	_create_work('w4', date(2023, 7, 1), [root, grandchild, unrelated], user)
	_create_work('w5', date(2023, 8, 1), [root, grandchild, unrelated], user)

	client = Client()

	# Parent tag ranking (all time): should only include descendants (not root, not unrelated)
	res = client.get(
		'/api/work/stats/tag_rankings',
		{'period_mode': 'all', 'parent_tag': root.slug},
	)
	assert res.status_code == 200
	data = res.json()
	assert data['parent_tag']['slug'] == root.slug
	assert data['parent_tag_not_found'] is False
	slugs = [item['tag']['slug'] for item in data['items']]
	assert set(slugs) == {child_a.slug, child_b.slug, grandchild.slug}
	assert root.slug not in slugs
	assert unrelated.slug not in slugs

	# Unknown parent tag returns empty + flag
	res_missing = client.get(
		'/api/work/stats/tag_rankings',
		{'period_mode': 'all', 'parent_tag': 'nonexistent_parent_xyz'},
	)
	assert res_missing.status_code == 200
	assert res_missing.json()['parent_tag_not_found'] is True
	assert res_missing.json()['items'] == []

	# Yearly chart scoped to parent tag
	res_chart = client.get(
		'/api/work/stats/yearly_chart',
		{'parent_tag': root.slug, 'top_n': 2},
	)
	assert res_chart.status_code == 200
	cdata = res_chart.json()
	assert cdata['parent_tag']['slug'] == root.slug
	assert [row['year'] for row in cdata['years']] == [2023, 2022]

	row_2023 = cdata['years'][0]
	assert row_2023['work_count'] == 3
	assert row_2023['top_tags'][0]['tag']['slug'] == grandchild.slug
	assert row_2023['top_tags'][0]['count'] == 2
	assert row_2023['top_tags'][0]['is_new'] is True

	row_2022 = cdata['years'][1]
	assert row_2022['work_count'] == 2
	assert row_2022['top_tags'][0]['tag']['slug'] == child_a.slug
	assert row_2022['top_tags'][0]['count'] == 2
	assert row_2022['top_tags'][0]['is_new'] is True

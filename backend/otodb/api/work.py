import calendar
import re
from datetime import date
from functools import reduce
from typing import Annotated, Literal

import lark
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import (
	Case,
	Count,
	Exists,
	F,
	IntegerField,
	Min,
	OuterRef,
	Q,
	Subquery,
	Value,
	When,
)
from django.db.models.functions import Coalesce, ExtractMonth, ExtractYear
from django.shortcuts import get_object_or_404
from ninja import Field, ModelSchema, Schema
from ninja.pagination import paginate
from ninja.security import django_auth
from ninja.throttling import AuthRateThrottle

from otodb.account.models import Account
from otodb.common import (
	NFKC,
	process_tag_for_display,
	slugify_tag,
)
from otodb.models import (
	Comment,
	MediaWork,
	ModerationEvent,
	PoolItem,
	RevisionChange,
	RevisionChangeEntity,
	TagWork,
	TagWorkChapterAssignment,
	TagWorkInstance,
	WorkChapter,
	WorkRelation,
	WorkSource,
)
from otodb.models.enums import (
	ErrorCode,
	FlagStatus,
	MediaType,
	ModerationEventType,
	ModQueueCategory,
	OtodbIntegerEnum,
	Platform,
	Rating,
	Role,
	Route,
	Status,
	WorkOrigin,
	WorkRelationTypes,
	WorkStatus,
	WorkTagCategory,
)
from otodb.moderation import resolve_work

from .common import (
	AbstractTagTransformer,
	ApiError,
	AuthedHttpRequest,
	BitmaskAttr,
	BoolAttr,
	CreateWorkPayload,
	EnumAttr,
	Error,
	MetatagSpec,
	OrderEnum,
	OtodbID,
	RouterWithRevision,
	SlimWorkSchema,
	SourceSuggestionsResponse,
	TagWorkInstanceInSchema,
	TagWorkInstanceSchema,
	TagWorkSchema,
	ThinWorkSchema,
	WorkChapterInSchema,
	WorkChapterSchema,
	WorkRelationSchema,
	WorkSchema,
	WorkSourceSchema,
	count_predicate_q,
	ensure_can_moderate,
	get_search_grammar,
	make_range_metatag,
	post_relations,
	user_is_editor,
	user_is_mod,
	user_is_trusted,
	with_revision_route,
)
from .source import apply_source_segments, extract_source_tag_suggestions

work_router = RouterWithRevision()


class ExternalQuery(Schema):
	work_id: int | None = None
	upload_id: int | None = None
	tags: list[TagWorkInstanceSchema] = []


def _resolve_and_apply_tags(
	work,
	payload: list[TagWorkInstanceInSchema],
	chapter_by_index: dict[int, WorkChapter] | None = None,
):
	tags = []
	for t in payload:
		try:
			tag = TagWork.objects.get(slug=slugify_tag(t.slug))
			tags.append(tag.aliased_to if tag.aliased_to else tag)
		except TagWork.DoesNotExist:
			name = process_tag_for_display(t.name or '') or t.slug.replace('_', ' ')
			tags.append(TagWork.objects.create(name=name))

	valid_chapter_ids = set(
		WorkChapter.objects.filter(work=work).values_list('id', flat=True)
	)

	for tag, p in zip(tags, payload):
		changes = {}
		if p.sample is not None and tag.category in WorkTagCategory.sampleable():
			changes['used_as_source'] = p.sample
		if p.roles is not None and tag.category == WorkTagCategory.CREATOR:
			changes['creator_roles'] = reduce(int.__or__, p.roles, 0) or None

		twi, _ = TagWorkInstance.objects.update_or_create(
			work=work, work_tag=tag, defaults=changes
		)

		keep_chapter_ids: set[int] = set()
		for ca in p.chapters:
			ch_id = None
			if ca.chapter_index is not None and chapter_by_index is not None:
				ch = chapter_by_index.get(ca.chapter_index)
				if ch is not None:
					ch_id = ch.pk
			elif ca.chapter_id is not None and ca.chapter_id in valid_chapter_ids:
				ch_id = ca.chapter_id
			if ch_id is None:
				continue
			keep_chapter_ids.add(ch_id)

			ca_sample = (
				ca.sample
				if (
					ca.sample is not None
					and tag.category in WorkTagCategory.sampleable()
				)
				else None
			)
			ca_roles = (
				(reduce(int.__or__, ca.roles, 0) or None)
				if (ca.roles is not None and tag.category == WorkTagCategory.CREATOR)
				else None
			)
			TagWorkChapterAssignment.objects.update_or_create(
				tag_instance=twi,
				chapter_id=ch_id,
				defaults={
					'work': work,
					'used_as_source': ca_sample,
					'creator_roles': ca_roles,
				},
			)

		TagWorkChapterAssignment.objects.filter(tag_instance=twi).exclude(
			chapter_id__in=keep_chapter_ids
		).delete()

	return tags


@work_router.get('query_external', response=ExternalQuery)
def query_external(
	request: AuthedHttpRequest,
	url: str | None = None,
	platform: str | None = None,
	id: str | None = None,
):
	if url:
		work = get_object_or_404(WorkSource.objects, url=url)
	elif platform and id:
		work = get_object_or_404(
			WorkSource.objects.filter(platform=Platform.from_str(platform)),
			Q(source_id=id) | Q(url__endswith=id),
		)
	else:
		raise ValueError(
			"Either 'url' or both 'platform' and 'id' parameters must be provided"
		)

	# Unbound upload
	if work.media is None:
		return {'upload_id': work.pk}

	return {'tags': work.media.tags_annotated, 'work_id': work.media.pk}


class WorkOrder(OtodbIntegerEnum):
	RANDOM = -1, 'random'
	ID = 0, 'id'
	ID_ASC = 1, 'id_asc'
	ID_DESC = 2, 'id_desc'
	SUBMITTED = 3, 'submitted'
	SUBMITTED_ASC = 4, 'submitted_asc'
	SUBMITTED_DESC = 5, 'submitted_desc'
	PUBLISHED = 6, 'published'
	PUBLISHED_ASC = 7, 'published_asc'
	PUBLISHED_DESC = 8, 'published_desc'
	COMMENT = 9, 'comment'
	COMMENT_ASC = 10, 'comment_asc'
	COMMENT_DESC = 11, 'comment_desc'
	RESOLUTION = 12, 'resolution'
	RESOLUTION_ASC = 13, 'resolution_asc'
	RESOLUTION_DESC = 14, 'resolution_desc'
	DURATION = 15, 'duration'
	DURATION_ASC = 16, 'duration_asc'
	DURATION_DESC = 17, 'duration_desc'
	TAGCOUNT = 18, 'tagcount'
	TAGCOUNT_ASC = 19, 'tagcount_asc'
	TAGCOUNT_DESC = 20, 'tagcount_desc'
	EVENTTAGS = 21, 'eventtags'
	EVENTTAGS_ASC = 22, 'eventtags_asc'
	EVENTTAGS_DESC = 23, 'eventtags_desc'
	CREATORTAGS = 24, 'creatortags'
	CREATORTAGS_ASC = 25, 'creatortags_asc'
	CREATORTAGS_DESC = 26, 'creatortags_desc'
	MEDIATAGS = 27, 'mediatags'
	MEDIATAGS_ASC = 28, 'mediatags_asc'
	MEDIATAGS_DESC = 29, 'mediatags_desc'
	SOURCETAGS = 30, 'sourcetags'
	SOURCETAGS_ASC = 31, 'sourcetags_asc'
	SOURCETAGS_DESC = 32, 'sourcetags_desc'
	SONGTAGS = 33, 'songtags'
	SONGTAGS_ASC = 34, 'songtags_asc'
	SONGTAGS_DESC = 35, 'songtags_desc'
	GENTAGS = 36, 'gentags'
	GENTAGS_ASC = 37, 'gentags_asc'
	GENTAGS_DESC = 38, 'gentags_desc'
	METATAGS = 39, 'metatags'
	METATAGS_ASC = 40, 'metatags_asc'
	METATAGS_DESC = 41, 'metatags_desc'
	UNCATTAGS = 42, 'uncattags'
	UNCATTAGS_ASC = 43, 'uncattags_asc'
	UNCATTAGS_DESC = 44, 'uncattags_desc'
	REVISION = 45, 'revision'
	REVISION_ASC = 46, 'revision_asc'
	REVISION_DESC = 47, 'revision_desc'


_WORK_TAG_CATEGORY_FILTERS = {
	'eventtags': Q(work_tag__category=WorkTagCategory.EVENT),
	'creatortags': Q(work_tag__category=WorkTagCategory.CREATOR, used_as_source=False),
	'mediatags': Q(work_tag__category=WorkTagCategory.MEDIA, used_as_source=False),
	'sourcetags': Q(work_tag__category=WorkTagCategory.SOURCE) | Q(used_as_source=True),
	'songtags': Q(work_tag__category=WorkTagCategory.SONG, used_as_source=False),
	'gentags': Q(work_tag__category=WorkTagCategory.GENERAL),
	'metatags': Q(work_tag__category=WorkTagCategory.META),
	'uncattags': Q(work_tag__category=WorkTagCategory.UNCATEGORIZED),
}


_WORK_TAG_COUNT_ORDERS: dict[WorkOrder, Q] = {
	WorkOrder.TAGCOUNT: Q(),
	**{WorkOrder[name.upper()]: q for name, q in _WORK_TAG_CATEGORY_FILTERS.items()},
}


def _resolve_work_order(v: WorkOrder) -> tuple[dict, Q, tuple[str, ...]]:
	"""
	Returns `(annotations, filter, order_by)`, applied by the search as:
	`qs.annotate(**annotations).filter(filter).order_by(*order_by)`

	For example, `order:duration` returns roughly:
	```
	(
		{'_duration': Subquery(<the work's longest source duration>)},
		Exists(<a source of the work that has a duration>),
		('-_duration',),
	)
	```
	"""
	if v.name.endswith('_ASC'):
		base, ascending = WorkOrder[v.name.removesuffix('_ASC')], True
	elif v.name.endswith('_DESC'):
		base, ascending = WorkOrder[v.name.removesuffix('_DESC')], False
	else:
		base, ascending = v, v is WorkOrder.ID

	def by(field: str) -> tuple[str, ...]:
		return (field if ascending else f'-{field}',)

	match base:
		case WorkOrder.RANDOM:
			return {}, Q(), ('?',)
		case WorkOrder.ID:
			return {}, Q(), by('id')
		case WorkOrder.SUBMITTED:
			return {}, Q(), (*by('created_at'), *by('id'))
		case WorkOrder.PUBLISHED:
			dates = WorkSource.objects.filter(
				media_id=OuterRef('id'), published_date__isnull=False
			)
			ann = {
				'_pub': Subquery(
					dates.order_by('published_date').values('published_date')[:1]
				)
			}
			return ann, Exists(dates), (*by('_pub'), *by('id'))
		case WorkOrder.RESOLUTION:
			resolutions = WorkSource.objects.filter(
				media_id=OuterRef('id'),
				work_width__isnull=False,
				work_height__isnull=False,
			).annotate(_mp=F('work_width') * F('work_height'))
			ann = {'_mpixels': Subquery(resolutions.order_by('-_mp').values('_mp')[:1])}
			return ann, Exists(resolutions), by('_mpixels')
		case WorkOrder.DURATION:
			durations = WorkSource.objects.filter(
				media_id=OuterRef('id'), work_duration__isnull=False
			)
			ann = {
				'_duration': Subquery(
					durations.order_by('-work_duration').values('work_duration')[:1]
				)
			}
			return ann, Exists(durations), by('_duration')
		case WorkOrder.COMMENT:
			comments = Comment.objects.filter(
				content_type=ContentType.objects.get_for_model(MediaWork),
				object_pk=OuterRef('id'),
				is_removed=False,
			)
			ann = {
				'_last_comment': Subquery(
					comments.order_by('-submit_date').values('submit_date')[:1]
				)
			}
			return ann, Exists(comments), by('_last_comment')
		case WorkOrder.REVISION:
			changes = RevisionChangeEntity.objects.filter(
				entity_type=ContentType.objects.get_for_model(MediaWork),
				entity_id=OuterRef('id'),
			)
			ann = {
				'_last_rev': Subquery(
					changes.order_by('-change_id').values('change_id')[:1]
				)
			}
			return ann, Exists(changes), by('_last_rev')
		case _ if base in _WORK_TAG_COUNT_ORDERS:
			sub = TagWorkInstance.objects.filter(
				_WORK_TAG_COUNT_ORDERS[base], work_id=OuterRef('id')
			)
			ann = {
				'_tagcount': Coalesce(
					Subquery(sub.values('work_id').annotate(c=Count('*')).values('c')),
					0,
				)
			}
			return ann, Q(), by('_tagcount')
		case _:
			raise ValueError(f'unrecognized WorkOrder: {v!r}')


def _submitter_to_q(username):
	"""Match works whose submitter (their 'first user') is `username`.

	The submitter is the author of the earliest non-system revision targeting
	the work; for works with no non-system revisions (e.g. those created before
	the revision model existed) it falls back to a `WorkSource.added_by` match.
	"""
	mediawork_ct = ContentType.objects.get_for_model(MediaWork)
	non_system_rev = RevisionChange.objects.filter(target_type=mediawork_ct).exclude(
		rev__user__username=settings.OTODB_SYSTEM_BOT_USERNAME
	)
	earlier_rev = non_system_rev.filter(
		target_id=OuterRef('target_id'), rev__date__lt=OuterRef('rev__date')
	)
	rev_match_ids = (
		non_system_rev.filter(rev__user__username__iexact=username)
		.exclude(Exists(earlier_rev))
		.values('target_id')
	)
	src_match_ids = (
		WorkSource.objects.filter(
			added_by__username__iexact=username, media_id__isnull=False
		)
		.exclude(Exists(non_system_rev.filter(target_id=OuterRef('media_id'))))
		.values('media_id')
	)
	return Q(id__in=rev_match_ids) | Q(id__in=src_match_ids)


def _contributor_to_q(username):
	"""Match works `username` contributed to but did *not* submit.

	A contribution is any non-system revision affecting the work entity (its own
	fields, tags, sources, relations, ...), or a `WorkSource.added_by` match for
	works that predate the revision model. `submitter:` and `contributor:` are
	disjoint roles, so everyone who ever touched a work is the union
	`submitter:X | contributor:X`.
	"""
	mediawork_ct = ContentType.objects.get_for_model(MediaWork)
	rev_match_ids = (
		RevisionChangeEntity.objects.filter(
			entity_type=mediawork_ct, change__rev__user__username__iexact=username
		)
		.exclude(change__rev__user__username=settings.OTODB_SYSTEM_BOT_USERNAME)
		.values('entity_id')
	)
	src_match_ids = WorkSource.objects.filter(
		added_by__username__iexact=username, media_id__isnull=False
	).values('media_id')
	touched = Q(id__in=rev_match_ids) | Q(id__in=src_match_ids)
	return touched & ~_submitter_to_q(username)


work_metatag_grammars = {
	'rating': MetatagSpec(Rating, lambda v: Q(rating=v)),
	'status': MetatagSpec(Status, lambda v: Q(status=v)),
	'availability': MetatagSpec(
		WorkStatus,
		lambda v: Exists(
			WorkSource.objects.filter(media_id=OuterRef('id'), work_status=v)
		),
	),
	'platform': MetatagSpec(
		Platform,
		lambda v: Exists(
			WorkSource.objects.filter(media_id=OuterRef('id'), platform=v)
		),
	),
	'origin': MetatagSpec(
		WorkOrigin,
		lambda v: Exists(
			WorkSource.objects.filter(media_id=OuterRef('id'), work_origin=v)
		),
	),
	'submitter': MetatagSpec(str, _submitter_to_q),
	'contributor': MetatagSpec(str, _contributor_to_q),
	'contributors': MetatagSpec(
		int,
		lambda op, value: count_predicate_q(
			RevisionChangeEntity.objects.filter(
				entity_type=ContentType.objects.get_for_model(MediaWork),
				change__rev__user__isnull=False,
			).exclude(change__rev__user__username=settings.OTODB_SYSTEM_BOT_USERNAME),
			'entity_id',
			op,
			value,
			distinct_field='change__rev__user_id',
		),
	),
	'revisions': MetatagSpec(
		int,
		lambda op, value: count_predicate_q(
			RevisionChangeEntity.objects.filter(
				entity_type=ContentType.objects.get_for_model(MediaWork),
			).exclude(change__rev__user__username=settings.OTODB_SYSTEM_BOT_USERNAME),
			'entity_id',
			op,
			value,
			distinct_field='change__rev_id',
		),
	),
	'id': MetatagSpec(int, make_range_metatag('id')),
	'list': MetatagSpec(
		str,
		lambda v: (
			Exists(PoolItem.objects.filter(work_id=OuterRef('id'), pool_id=v))
			if v.isdigit()
			else Q(pk__in=[])
		),
	),
	'width': MetatagSpec(
		int,
		make_range_metatag('work_width', model=WorkSource, fk_field='media_id'),
	),
	'height': MetatagSpec(
		int,
		make_range_metatag('work_height', model=WorkSource, fk_field='media_id'),
	),
	'duration': MetatagSpec(
		int,
		make_range_metatag('work_duration', model=WorkSource, fk_field='media_id'),
	),
	'bpm': MetatagSpec(
		int,
		make_range_metatag(
			'work_tag__mediasong__bpm',
			model=TagWorkInstance,
			fk_field='work_id',
		),
	),
	'sources': MetatagSpec(
		int,
		make_range_metatag(model=WorkSource, fk_field='media_id', count=True),
	),
	'origins': MetatagSpec(
		int,
		make_range_metatag(
			model=WorkSource,
			fk_field='media_id',
			count=True,
			work_origin=WorkOrigin.AUTHOR,
		),
	),
	'reuploads': MetatagSpec(
		int,
		make_range_metatag(
			model=WorkSource,
			fk_field='media_id',
			count=True,
			work_origin=WorkOrigin.REUPLOAD,
		),
	),
	'available_sources': MetatagSpec(
		int,
		make_range_metatag(
			model=WorkSource,
			fk_field='media_id',
			count=True,
			work_status=WorkStatus.AVAILABLE,
		),
	),
	'available_origins': MetatagSpec(
		int,
		make_range_metatag(
			model=WorkSource,
			fk_field='media_id',
			count=True,
			work_origin=WorkOrigin.AUTHOR,
			work_status=WorkStatus.AVAILABLE,
		),
	),
	'available_reuploads': MetatagSpec(
		int,
		make_range_metatag(
			model=WorkSource,
			fk_field='media_id',
			count=True,
			work_origin=WorkOrigin.REUPLOAD,
			work_status=WorkStatus.AVAILABLE,
		),
	),
	'comments': MetatagSpec(
		int,
		lambda op, value: count_predicate_q(
			Comment.objects.filter(
				content_type=ContentType.objects.get_for_model(MediaWork),
				is_removed=False,
			),
			'object_pk',
			op,
			value,
		),
	),
	'mediatype': MetatagSpec(
		MediaType,
		lambda v: Exists(
			TagWorkInstance.objects.filter(
				work_id=OuterRef('id'),
				work_tag__category=WorkTagCategory.MEDIA,
			)
			.annotate(_mt=F('work_tag__media_type').bitand(int(v)))
			.filter(_mt__gt=0)
		),
	),
	'role': MetatagSpec(
		Role,
		lambda v: Exists(
			TagWorkInstance.objects.filter(
				work_id=OuterRef('id'),
				work_tag__category=WorkTagCategory.CREATOR,
			)
			.annotate(_r=F('creator_roles').bitand(int(v)))
			.filter(_r__gt=0)
		),
	),
	'tagcount': MetatagSpec(
		int,
		make_range_metatag(model=TagWorkInstance, fk_field='work_id', count=True),
	),
	**{
		name: MetatagSpec(
			int,
			lambda op, value, q=q: count_predicate_q(
				TagWorkInstance.objects.filter(q), 'work_id', op, value
			),
		)
		for name, q in _WORK_TAG_CATEGORY_FILTERS.items()
	},
	'relations': MetatagSpec(
		int,
		lambda op, value: Q(
			id__in=MediaWork.objects.alias(
				_n=Count('relation_A', distinct=True)
				+ Count('relation_B', distinct=True)
			)
			.filter(**{f'_n__{op}': value})
			.values('id')
		),
	),
	'relation': MetatagSpec(
		WorkRelationTypes,
		lambda v: (
			Exists(WorkRelation.objects.filter(A_id=OuterRef('id'), relation=v))
			| Exists(WorkRelation.objects.filter(B_id=OuterRef('id'), relation=v))
		),
	),
	**{
		name: MetatagSpec(
			int,
			lambda op, value, r=rel_type: Exists(
				WorkRelation.objects.filter(
					Q(A_id=OuterRef('id')) & Q(**{f'B__id__{op}': value})
					| Q(B_id=OuterRef('id')) & Q(**{f'A__id__{op}': value}),
					relation=r,
				)
			),
		)
		for name, rel_type in {
			'sequel': WorkRelationTypes.SEQUEL,
			'sample': WorkRelationTypes.SAMPLE,
			'respect': WorkRelationTypes.RESPECT,
			'collab': WorkRelationTypes.COLLAB_PART,
			'alternative': WorkRelationTypes.ALTERNATIVE,
			'stem': WorkRelationTypes.STEM,
		}.items()
	},
	**{
		name: MetatagSpec(
			int,
			make_range_metatag(
				model=WorkRelation,
				fk_field=fk_field,
				count=True,
				relation=rel_type,
			),
		)
		for name, (fk_field, rel_type) in {
			'sequels': ('A_id', WorkRelationTypes.SEQUEL),
			'prequels': ('B_id', WorkRelationTypes.SEQUEL),
			'samples': ('A_id', WorkRelationTypes.SAMPLE),
			'sampled_by': ('B_id', WorkRelationTypes.SAMPLE),
			'respects': ('A_id', WorkRelationTypes.RESPECT),
			'respected_by': ('B_id', WorkRelationTypes.RESPECT),
			'collabs': ('A_id', WorkRelationTypes.COLLAB_PART),
			'collab_parts': ('B_id', WorkRelationTypes.COLLAB_PART),
			'originals': ('A_id', WorkRelationTypes.ALTERNATIVE),
			'alternatives': ('B_id', WorkRelationTypes.ALTERNATIVE),
			'stem_of': ('A_id', WorkRelationTypes.STEM),
			'stems': ('B_id', WorkRelationTypes.STEM),
		}.items()
	},
	'order': MetatagSpec(OrderEnum(WorkOrder), _resolve_work_order),
	'published_md': MetatagSpec(str, lambda v: _published_md_to_q(v)),
}
work_search_grammar = get_search_grammar(work_metatag_grammars)


class WorkTagTransformer(AbstractTagTransformer):
	TagModel = TagWork
	TagInstanceModel = TagWorkInstance
	tag_join_name = 'work_tag'
	tagged_join_name = 'work'
	metatag_grammars = work_metatag_grammars
	attribute_handlers = {
		'sample': BoolAttr('used_as_source'),
		'role': BitmaskAttr('creator_roles', Role),
		'category': EnumAttr('work_tag__category', WorkTagCategory),
	}


_PUBLISHED_DATE_RE = re.compile(r'^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$')
_PUBLISHED_MD_RE = re.compile(r'^(\d{1,2})(?:-(\d{1,2}))?$')


def _parse_published_bound(raw: str, *, is_end: bool) -> date | None:
	"""Parse YYYY, YYYY-MM, or YYYY-MM-DD (also allowing slashes / full-width digits)."""
	normalized = NFKC(raw).strip().replace('/', '-')
	match = _PUBLISHED_DATE_RE.match(normalized)
	if not match:
		return None
	year = int(match.group(1))
	month_str, day_str = match.group(2), match.group(3)
	try:
		if month_str is None:
			return date(year, 12, 31) if is_end else date(year, 1, 1)
		month = int(month_str)
		if day_str is None:
			last_day = calendar.monthrange(year, month)[1]
			return date(year, month, last_day) if is_end else date(year, month, 1)
		return date(year, month, int(day_str))
	except ValueError:
		return None


def _parse_published_md(raw: str) -> tuple[int, int | None] | None:
	"""Parse MM or MM-DD (also allowing slashes / full-width digits) without year."""
	normalized = NFKC(raw).strip().replace('/', '-')
	match = _PUBLISHED_MD_RE.match(normalized)
	if not match:
		return None
	month = int(match.group(1))
	day_str = match.group(2)
	if not (1 <= month <= 12):
		return None
	if day_str is None:
		return (month, None)
	day = int(day_str)
	try:
		# Validate against a leap year so 02-29 is accepted
		date(2000, month, day)
	except ValueError:
		return None
	return (month, day)


def _published_md_to_q(raw: str) -> Q:
	parsed = _parse_published_md(raw)
	if parsed is None:
		return Q(pk__in=[])
	month, day = parsed
	pub_filters: dict[str, int] = {'min_pub__month': month}
	if day is not None:
		pub_filters['min_pub__day'] = day
	earliest_pub_ids = (
		WorkSource.objects.filter(media_id__isnull=False, published_date__isnull=False)
		.values('media_id')
		.annotate(min_pub=Min('published_date'))
		.filter(**pub_filters)
		.values('media_id')
	)
	return Q(id__in=earliest_pub_ids)


def _tag_slug_to_q(slug: str) -> Q:
	"""Build a tag match Q (resolving aliases, direct tag match only)."""
	cleaned = slugify_tag(NFKC(slug))
	if not cleaned:
		return Q(pk__in=[])
	try:
		tag = TagWork.objects.get(slug=cleaned)
	except TagWork.DoesNotExist:
		return Q(pk__in=[])
	if tag.aliased_to:
		tag = tag.aliased_to
	return Exists(TagWorkInstance.objects.filter(work=OuterRef('id'), work_tag=tag))


@work_router.get('search', response=list[ThinWorkSchema], exclude_none=True)
@paginate
def search(
	request: AuthedHttpRequest,
	query: str,
	tags: str | None = None,
	order: Literal['submitted_asc', 'submitted_desc', 'published_asc', 'published_desc']
	| None = None,
	published_from: str | None = None,
	published_to: str | None = None,
	published_md: str | None = None,
	origin: Literal['author', 'reupload'] | None = None,
	include_tags: str | None = None,
	exclude_tags: str | None = None,
):
	search_id = int(query) if query.isdigit() else -1
	if query:
		q = (
			Q(title__icontains=query)
			| Q(description__icontains=query)
			| Q(worksource__title__icontains=query)
		)
	else:
		q = Q()

	uses_status_metatag = False
	tag_orderings: list = []
	if tags:
		try:
			parsed = work_search_grammar.parse(tags.strip())
		except lark.exceptions.UnexpectedInput:
			return []
		uses_status_metatag = any(parsed.find_data('status_meta'))
		tx = WorkTagTransformer()
		if tags_parse := tx.transform(parsed):
			q = q & tags_parse
		tag_orderings = tx.orderings
	elif query:
		q = q | Q(worksource__source_id=query)
		if query.startswith('https'):
			q = q | Q(worksource__url=query)
		if search_id > 0:
			q = q | Q(id=search_id)

	if include_tags:
		for slug in include_tags.split():
			q = q & _tag_slug_to_q(slug)

	if exclude_tags:
		for slug in exclude_tags.split():
			q = q & ~_tag_slug_to_q(slug)

	if origin == 'author':
		q = q & Exists(
			WorkSource.objects.filter(
				media_id=OuterRef('id'),
				work_origin=WorkOrigin.AUTHOR,
				work_status=WorkStatus.AVAILABLE,
			)
		)
	elif origin == 'reupload':
		q = (
			q
			& ~Exists(
				WorkSource.objects.filter(
					media_id=OuterRef('id'),
					work_origin=WorkOrigin.AUTHOR,
					work_status=WorkStatus.AVAILABLE,
				)
			)
			& Exists(
				WorkSource.objects.filter(
					media_id=OuterRef('id'), work_origin=WorkOrigin.REUPLOAD
				)
			)
		)

	pub_start = None
	if published_from and published_from.strip():
		pub_start = _parse_published_bound(published_from, is_end=False)
		if pub_start is None:
			return []

	pub_end = None
	if published_to and published_to.strip():
		pub_end = _parse_published_bound(published_to, is_end=True)
		if pub_end is None:
			return []

	pub_md = None
	if published_md and published_md.strip():
		pub_md = _parse_published_md(published_md)
		if pub_md is None:
			return []

	if pub_start is not None or pub_end is not None or pub_md is not None:
		if pub_start is not None and pub_end is not None and pub_start > pub_end:
			return []
		pub_filters: dict[str, object] = {}
		if pub_start is not None:
			pub_filters['min_pub__gte'] = pub_start
		if pub_end is not None:
			pub_filters['min_pub__lte'] = pub_end
		if pub_md is not None:
			md_month, md_day = pub_md
			pub_filters['min_pub__month'] = md_month
			if md_day is not None:
				pub_filters['min_pub__day'] = md_day
		earliest_pub_ids = (
			WorkSource.objects.filter(
				media_id__isnull=False, published_date__isnull=False
			)
			.values('media_id')
			.annotate(min_pub=Min('published_date'))
			.filter(**pub_filters)
			.values('media_id')
		)
		q = q & Q(id__in=earliest_pub_ids)

	if uses_status_metatag:
		qs = MediaWork.active_objects.filter(q)
	else:
		qs = MediaWork.active_objects.filter(q).visible()

	if order is not None:
		ann, filter_q, order_fields = _resolve_work_order(WorkOrder[order.upper()])
		if ann:
			qs = qs.annotate(**ann)
		qs = qs.filter(filter_q).order_by(*order_fields)
	elif tag_orderings:
		ann, filter_q, order_fields = tag_orderings[-1]
		if ann:
			qs = qs.annotate(**ann)
		qs = qs.filter(filter_q).order_by(*order_fields)
	elif query:
		sources = WorkSource.objects.filter(media_id=OuterRef('id'))
		qs = qs.annotate(
			priority=Case(
				When(id=search_id, then=Value(0)),
				When(Exists(sources.filter(url=query)), then=Value(1)),
				When(Exists(sources.filter(source_id=query)), then=Value(2)),
				When(title__icontains=query, then=Value(100)),
				When(Exists(sources.filter(title__icontains=query)), then=Value(101)),
				When(description__icontains=query, then=Value(102)),
				default=Value(1000),
				output_field=IntegerField(),
			),
		).order_by('priority', '-id')
	else:
		qs = qs.order_by('-id')

	# Only the text query does joins to sources and thus could cause repeats
	return qs.distinct() if query else qs


class WorkStatsPointSchema(Schema):
	label: str
	year: int
	month: int | None = None
	count: int


class WorkStatsResponseSchema(Schema):
	granularity: Literal['yearly', 'monthly', 'year_monthly']
	selected_year: int | None = None
	available_years: list[int]
	total_count: int
	all_matching_count: int
	undated_count: int
	points: list[WorkStatsPointSchema]


@work_router.get('stats', response=WorkStatsResponseSchema)
def stats(
	request: AuthedHttpRequest,
	granularity: Literal['yearly', 'monthly', 'year_monthly'] = 'yearly',
	year: int | None = None,
	include_tags: str | None = None,
	exclude_tags: str | None = None,
):
	q = Q()
	if include_tags:
		for slug in include_tags.split():
			q = q & _tag_slug_to_q(slug)
	if exclude_tags:
		for slug in exclude_tags.split():
			q = q & ~_tag_slug_to_q(slug)

	base_qs = MediaWork.objects.filter(moved_to__isnull=True).visible().filter(q)
	all_matching_count = base_qs.count()

	earliest_pub_subquery = Subquery(
		WorkSource.objects.filter(media_id=OuterRef('id'), published_date__isnull=False)
		.order_by('published_date')
		.values('published_date')[:1]
	)
	rows = (
		base_qs.annotate(_pub=earliest_pub_subquery)
		.filter(_pub__isnull=False)
		.annotate(_year=ExtractYear('_pub'), _month=ExtractMonth('_pub'))
		.values('_year', '_month')
		.annotate(count=Count('id'))
		.order_by('_year', '_month')
	)

	ym_counts: dict[tuple[int, int], int] = {}
	year_counts: dict[int, int] = {}
	dated_total = 0
	for row in rows:
		y = int(row['_year'])
		m = int(row['_month'])
		c = int(row['count'])
		ym_counts[(y, m)] = c
		year_counts[y] = year_counts.get(y, 0) + c
		dated_total += c

	undated_count = max(0, all_matching_count - dated_total)
	available_years = sorted(year_counts.keys())

	points: list[dict] = []
	selected_year: int | None = None

	if granularity == 'yearly':
		if available_years:
			for y in range(available_years[0], available_years[-1] + 1):
				points.append(
					{
						'label': str(y),
						'year': y,
						'month': None,
						'count': year_counts.get(y, 0),
					}
				)
		total_count = dated_total
	elif granularity == 'monthly':
		if ym_counts:
			min_y, min_m = min(ym_counts.keys())
			max_y, max_m = max(ym_counts.keys())
			cur_y, cur_m = min_y, min_m
			while (cur_y, cur_m) <= (max_y, max_m):
				points.append(
					{
						'label': f'{cur_y:04d}-{cur_m:02d}',
						'year': cur_y,
						'month': cur_m,
						'count': ym_counts.get((cur_y, cur_m), 0),
					}
				)
				if cur_m == 12:
					cur_y += 1
					cur_m = 1
				else:
					cur_m += 1
		total_count = dated_total
	else:
		if year is not None:
			selected_year = year
		elif available_years:
			selected_year = available_years[-1]

		if selected_year is not None:
			for m in range(1, 13):
				points.append(
					{
						'label': f'{selected_year:04d}-{m:02d}',
						'year': selected_year,
						'month': m,
						'count': ym_counts.get((selected_year, m), 0),
					}
				)
			total_count = year_counts.get(selected_year, 0)
		else:
			total_count = 0

	return {
		'granularity': granularity,
		'selected_year': selected_year,
		'available_years': available_years,
		'total_count': total_count,
		'all_matching_count': all_matching_count,
		'undated_count': undated_count,
		'points': points,
	}


def _resolve_tag_by_slug(slug: str) -> TagWork | None:
	cleaned = slugify_tag(NFKC(slug))
	if not cleaned:
		return None
	try:
		tag = TagWork.objects.get(slug=cleaned)
	except TagWork.DoesNotExist:
		return None
	return tag.aliased_to or tag


def _build_stats_work_and_tag_filters(
	include_tags: str | None,
	hide_tags: str | None,
	category: WorkTagCategory | None,
	parent_tag: str | None,
):
	q = Q()
	excluded_ranking_tag_ids: set[int] = set()
	if include_tags:
		for slug in include_tags.split():
			q = q & _tag_slug_to_q(slug)
			resolved = _resolve_tag_by_slug(slug)
			if resolved is not None:
				excluded_ranking_tag_ids.add(resolved.id)
	if hide_tags:
		for slug in hide_tags.split():
			resolved = _resolve_tag_by_slug(slug)
			if resolved is not None:
				excluded_ranking_tag_ids.add(resolved.id)

	base_qs = MediaWork.objects.filter(moved_to__isnull=True).visible().filter(q)

	resolved_parent: TagWork | None = None
	parent_tag_not_found = False
	descendant_ids: set[int] | None = None
	if parent_tag and parent_tag.strip():
		resolved_parent = _resolve_tag_by_slug(parent_tag.strip())
		if resolved_parent is None:
			parent_tag_not_found = True
			descendant_ids = set()
		else:
			descendant_ids = set(
				resolved_parent.get_descendants().values_list('id', flat=True)
			)

	twi_qs = TagWorkInstance.objects.filter(
		work__in=base_qs,
		work_tag__deprecated=False,
		work_tag__aliased_to__isnull=True,
	)
	if category is not None:
		twi_qs = twi_qs.filter(work_tag__category=category)
	if descendant_ids is not None:
		twi_qs = twi_qs.filter(work_tag_id__in=descendant_ids)
	if excluded_ranking_tag_ids:
		twi_qs = twi_qs.exclude(work_tag_id__in=excluded_ranking_tag_ids)

	return base_qs, twi_qs, resolved_parent, parent_tag_not_found


def _get_work_period_counts(base_qs):
	earliest_pub_subquery = Subquery(
		WorkSource.objects.filter(media_id=OuterRef('id'), published_date__isnull=False)
		.order_by('published_date')
		.values('published_date')[:1]
	)
	rows = (
		base_qs.annotate(_pub=earliest_pub_subquery)
		.filter(_pub__isnull=False)
		.annotate(_year=ExtractYear('_pub'), _month=ExtractMonth('_pub'))
		.values('_year', '_month')
		.annotate(count=Count('id'))
		.order_by('_year', '_month')
	)
	ym_counts: dict[tuple[int, int], int] = {}
	year_counts: dict[int, int] = {}
	dated_total = 0
	for row in rows:
		y = int(row['_year'])
		m = int(row['_month'])
		c = int(row['count'])
		ym_counts[(y, m)] = c
		year_counts[y] = year_counts.get(y, 0) + c
		dated_total += c
	return ym_counts, year_counts, dated_total


def _compute_competition_ranks(counts: dict[int, int]) -> dict[int, int]:
	sorted_items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
	ranks: dict[int, int] = {}
	prev_count: int | None = None
	current_rank = 0
	for idx, (tag_id, c) in enumerate(sorted_items, start=1):
		if c != prev_count:
			current_rank = idx
			prev_count = c
		ranks[tag_id] = current_rank
	return ranks


class TagRankingItemSchema(Schema):
	rank: int
	tag: TagWorkSchema
	count: int
	share: float
	prev_count: int | None = None
	prev_rank: int | None = None
	delta: int | None = None
	is_new: bool = False
	all_time_count: int
	distinctiveness: float | None = None


class TagRankingResponseSchema(Schema):
	period_mode: Literal['all', 'year', 'month']
	sort: Literal['count', 'rising', 'distinctive']
	selected_year: int | None = None
	selected_month: int | None = None
	prev_label: str | None = None
	available_years: list[int]
	available_months: list[int]
	period_work_count: int
	prev_work_count: int | None = None
	parent_tag: TagWorkSchema | None = None
	parent_tag_not_found: bool = False
	items: list[TagRankingItemSchema]


@work_router.get('stats/tag_rankings', response=TagRankingResponseSchema)
def stats_tag_rankings(
	request: AuthedHttpRequest,
	period_mode: Literal['all', 'year', 'month'] = 'all',
	year: int | None = None,
	month: int | None = None,
	category: WorkTagCategory | None = None,
	parent_tag: str | None = None,
	include_tags: str | None = None,
	hide_tags: str | None = None,
	sort: Literal['count', 'rising', 'distinctive'] = 'count',
	limit: Annotated[int, Field(ge=1, le=100)] = 30,
):
	base_qs, twi_qs, resolved_parent, parent_tag_not_found = (
		_build_stats_work_and_tag_filters(include_tags, hide_tags, category, parent_tag)
	)
	ym_work_counts, year_work_counts, dated_work_total = _get_work_period_counts(
		base_qs
	)
	available_years = sorted(year_work_counts.keys())
	effective_sort: Literal['count', 'rising', 'distinctive'] = (
		'count' if period_mode == 'all' else sort
	)

	selected_year: int | None = None
	selected_month: int | None = None
	available_months: list[int] = []
	prev_label: str | None = None
	prev_work_count: int | None = None

	if period_mode == 'all':
		period_work_count = base_qs.count()
	else:
		selected_year = (
			year
			if year is not None
			else (available_years[-1] if available_years else None)
		)
		if period_mode == 'year':
			period_work_count = (
				year_work_counts.get(selected_year, 0)
				if selected_year is not None
				else 0
			)
			if selected_year is not None:
				prev_year = selected_year - 1
				prev_label = str(prev_year)
				prev_work_count = year_work_counts.get(prev_year, 0)
		else:
			if selected_year is not None:
				available_months = sorted(
					m for (y, m) in ym_work_counts if y == selected_year
				)
				if month is not None and 1 <= month <= 12:
					selected_month = month
				elif available_months:
					selected_month = available_months[-1]
				else:
					selected_month = 1
				period_work_count = ym_work_counts.get(
					(selected_year, selected_month), 0
				)
				prev_y, prev_m = (
					(selected_year - 1, 12)
					if selected_month == 1
					else (selected_year, selected_month - 1)
				)
				prev_label = f'{prev_y:04d}-{prev_m:02d}'
				prev_work_count = ym_work_counts.get((prev_y, prev_m), 0)
			else:
				period_work_count = 0

	if parent_tag_not_found or period_work_count == 0:
		return {
			'period_mode': period_mode,
			'sort': effective_sort,
			'selected_year': selected_year,
			'selected_month': selected_month,
			'prev_label': prev_label,
			'available_years': available_years,
			'available_months': available_months,
			'period_work_count': period_work_count,
			'prev_work_count': prev_work_count,
			'parent_tag': resolved_parent,
			'parent_tag_not_found': parent_tag_not_found,
			'items': [],
		}

	raw_entries: list[dict] = []

	if period_mode == 'all':
		rows = (
			twi_qs.values('work_tag_id')
			.annotate(count=Count('work_id', distinct=True))
			.order_by('-count', 'work_tag_id')[:limit]
		)
		for row in rows:
			c = int(row['count'])
			raw_entries.append(
				{
					'tag_id': int(row['work_tag_id']),
					'count': c,
					'share': round((c / period_work_count) * 100.0, 1),
					'prev_count': None,
					'prev_rank': None,
					'delta': None,
					'is_new': False,
					'all_time_count': c,
					'distinctiveness': None,
				}
			)
	else:
		earliest_pub_for_twi = Subquery(
			WorkSource.objects.filter(
				media_id=OuterRef('work_id'), published_date__isnull=False
			)
			.order_by('published_date')
			.values('published_date')[:1]
		)
		twi_dated = twi_qs.annotate(_pub=earliest_pub_for_twi).filter(
			_pub__isnull=False
		)

		cur_counts: dict[int, int] = {}
		prev_counts: dict[int, int] = {}
		all_time_counts: dict[int, int] = {}

		if period_mode == 'year':
			assert selected_year is not None
			prev_year = selected_year - 1
			first_year: dict[int, int] = {}
			rows = (
				twi_dated.annotate(_year=ExtractYear('_pub'))
				.values('work_tag_id', '_year')
				.annotate(count=Count('work_id', distinct=True))
			)
			for row in rows:
				tid = int(row['work_tag_id'])
				y = int(row['_year'])
				c = int(row['count'])
				all_time_counts[tid] = all_time_counts.get(tid, 0) + c
				if tid not in first_year or y < first_year[tid]:
					first_year[tid] = y
				if y == selected_year:
					cur_counts[tid] = c
				elif y == prev_year:
					prev_counts[tid] = c

			prev_ranks = _compute_competition_ranks(prev_counts)
			alpha = 3.0
			for tid, c in cur_counts.items():
				pc = prev_counts.get(tid, 0)
				atc = all_time_counts.get(tid, c)
				period_ratio = c / period_work_count
				bg_ratio = (atc + alpha) / (dated_work_total + alpha)
				dist = round(period_ratio / bg_ratio, 2) if bg_ratio > 0 else None
				raw_entries.append(
					{
						'tag_id': tid,
						'count': c,
						'share': round(period_ratio * 100.0, 1),
						'prev_count': pc,
						'prev_rank': prev_ranks.get(tid),
						'delta': c - pc,
						'is_new': first_year.get(tid) == selected_year,
						'all_time_count': atc,
						'distinctiveness': dist,
					}
				)
		else:
			assert selected_year is not None and selected_month is not None
			cur_ym = (selected_year, selected_month)
			prev_ym = (
				(selected_year - 1, 12)
				if selected_month == 1
				else (selected_year, selected_month - 1)
			)
			first_ym: dict[int, tuple[int, int]] = {}
			rows = (
				twi_dated.annotate(
					_year=ExtractYear('_pub'), _month=ExtractMonth('_pub')
				)
				.values('work_tag_id', '_year', '_month')
				.annotate(count=Count('work_id', distinct=True))
			)
			for row in rows:
				tid = int(row['work_tag_id'])
				ym = (int(row['_year']), int(row['_month']))
				c = int(row['count'])
				all_time_counts[tid] = all_time_counts.get(tid, 0) + c
				if tid not in first_ym or ym < first_ym[tid]:
					first_ym[tid] = ym
				if ym == cur_ym:
					cur_counts[tid] = c
				elif ym == prev_ym:
					prev_counts[tid] = c

			prev_ranks = _compute_competition_ranks(prev_counts)
			alpha = 3.0
			for tid, c in cur_counts.items():
				pc = prev_counts.get(tid, 0)
				atc = all_time_counts.get(tid, c)
				period_ratio = c / period_work_count
				bg_ratio = (atc + alpha) / (dated_work_total + alpha)
				dist = round(period_ratio / bg_ratio, 2) if bg_ratio > 0 else None
				raw_entries.append(
					{
						'tag_id': tid,
						'count': c,
						'share': round(period_ratio * 100.0, 1),
						'prev_count': pc,
						'prev_rank': prev_ranks.get(tid),
						'delta': c - pc,
						'is_new': first_ym.get(tid) == cur_ym,
						'all_time_count': atc,
						'distinctiveness': dist,
					}
				)

		if effective_sort == 'rising':
			raw_entries.sort(
				key=lambda e: (
					-(e['delta'] or 0),
					-e['count'],
					0 if e['is_new'] else 1,
					e['tag_id'],
				)
			)
		elif effective_sort == 'distinctive':
			raw_entries.sort(
				key=lambda e: (
					-(e['distinctiveness'] or 0.0),
					-e['count'],
					e['tag_id'],
				)
			)
		else:
			raw_entries.sort(
				key=lambda e: (
					-e['count'],
					-(e['prev_count'] or 0),
					e['tag_id'],
				)
			)
		raw_entries = raw_entries[:limit]

	tag_ids = [e['tag_id'] for e in raw_entries]
	tags_by_id = {t.id: t for t in TagWork.objects.filter(id__in=tag_ids)}
	items: list[dict] = []
	for idx, entry in enumerate(raw_entries, start=1):
		tag_obj = tags_by_id.get(entry['tag_id'])
		if tag_obj is None:
			continue
		items.append(
			{
				'rank': idx,
				'tag': tag_obj,
				'count': entry['count'],
				'share': entry['share'],
				'prev_count': entry['prev_count'],
				'prev_rank': entry['prev_rank'],
				'delta': entry['delta'],
				'is_new': entry['is_new'],
				'all_time_count': entry['all_time_count'],
				'distinctiveness': entry['distinctiveness'],
			}
		)

	return {
		'period_mode': period_mode,
		'sort': effective_sort,
		'selected_year': selected_year,
		'selected_month': selected_month,
		'prev_label': prev_label,
		'available_years': available_years,
		'available_months': available_months,
		'period_work_count': period_work_count,
		'prev_work_count': prev_work_count,
		'parent_tag': resolved_parent,
		'parent_tag_not_found': parent_tag_not_found,
		'items': items,
	}


class YearlyTagChartEntrySchema(Schema):
	rank: int
	tag: TagWorkSchema
	count: int
	share: float
	is_new: bool = False


class YearlyTagChartRowSchema(Schema):
	year: int
	work_count: int
	top_tags: list[YearlyTagChartEntrySchema]


class YearlyTagChartResponseSchema(Schema):
	top_n: int
	parent_tag: TagWorkSchema | None = None
	parent_tag_not_found: bool = False
	years: list[YearlyTagChartRowSchema]


@work_router.get('stats/yearly_chart', response=YearlyTagChartResponseSchema)
def stats_yearly_chart(
	request: AuthedHttpRequest,
	category: WorkTagCategory | None = None,
	parent_tag: str | None = None,
	include_tags: str | None = None,
	hide_tags: str | None = None,
	top_n: Annotated[int, Field(ge=1, le=10)] = 3,
):
	base_qs, twi_qs, resolved_parent, parent_tag_not_found = (
		_build_stats_work_and_tag_filters(include_tags, hide_tags, category, parent_tag)
	)
	_, year_work_counts, _ = _get_work_period_counts(base_qs)
	available_years = sorted(year_work_counts.keys(), reverse=True)

	if parent_tag_not_found or not available_years:
		return {
			'top_n': top_n,
			'parent_tag': resolved_parent,
			'parent_tag_not_found': parent_tag_not_found,
			'years': [],
		}

	earliest_pub_for_twi = Subquery(
		WorkSource.objects.filter(
			media_id=OuterRef('work_id'), published_date__isnull=False
		)
		.order_by('published_date')
		.values('published_date')[:1]
	)
	rows = (
		twi_qs.annotate(_pub=earliest_pub_for_twi)
		.filter(_pub__isnull=False)
		.annotate(_year=ExtractYear('_pub'))
		.values('work_tag_id', '_year')
		.annotate(count=Count('work_id', distinct=True))
	)

	by_year: dict[int, list[tuple[int, int]]] = {}
	first_year: dict[int, int] = {}
	for row in rows:
		tid = int(row['work_tag_id'])
		y = int(row['_year'])
		c = int(row['count'])
		by_year.setdefault(y, []).append((tid, c))
		if tid not in first_year or y < first_year[tid]:
			first_year[tid] = y

	selected_by_year: dict[int, list[tuple[int, int]]] = {}
	needed_tag_ids: set[int] = set()
	for y in available_years:
		entries = sorted(by_year.get(y, []), key=lambda kv: (-kv[1], kv[0]))[:top_n]
		selected_by_year[y] = entries
		for tid, _ in entries:
			needed_tag_ids.add(tid)

	tags_by_id = {t.id: t for t in TagWork.objects.filter(id__in=needed_tag_ids)}
	year_rows: list[dict] = []
	for y in available_years:
		wc = year_work_counts.get(y, 0)
		top_tags: list[dict] = []
		for idx, (tid, c) in enumerate(selected_by_year[y], start=1):
			tag_obj = tags_by_id.get(tid)
			if tag_obj is None:
				continue
			top_tags.append(
				{
					'rank': idx,
					'tag': tag_obj,
					'count': c,
					'share': round((c / wc) * 100.0, 1) if wc > 0 else 0.0,
					'is_new': first_year.get(tid) == y,
				}
			)
		year_rows.append(
			{
				'year': y,
				'work_count': wc,
				'top_tags': top_tags,
			}
		)

	return {
		'top_n': top_n,
		'parent_tag': resolved_parent,
		'parent_tag_not_found': parent_tag_not_found,
		'years': year_rows,
	}


@work_router.get('work', response=WorkSchema)
def work(request: AuthedHttpRequest, work_id: OtodbID):
	work = get_object_or_404(
		MediaWork.objects.with_pending_moderation().prefetch_related('wikipage_set'),
		id=work_id,
	)
	if work.moved_to:
		work = work.moved_to

	is_editor = (
		request.user.is_authenticated and request.user.level >= Account.Levels.EDITOR
	)
	if work.pending_flag:
		is_own = (
			request.user.is_authenticated and work.pending_flag.by_id == request.user.pk
		)
		if not is_editor and not is_own:
			work.pending_flag.by_id = None

	return work


@work_router.delete('work', auth=django_auth)
@user_is_mod
@with_revision_route(Route.MEDIAWORK_DELETE)
def delete_work(request: AuthedHttpRequest, work_id: OtodbID):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	work.worksource_set.update(media=None, is_pending=False, pending_since=None)
	work.delete()


@work_router.put('set_tags', auth=django_auth)
@user_is_trusted
@with_revision_route(Route.MEDIAWORK_SET_TAGS)
def set_tags(
	request: AuthedHttpRequest, work_id: OtodbID, payload: list[TagWorkInstanceInSchema]
):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	tags = _resolve_and_apply_tags(work, payload)
	work.tags.remove(*work.tags.exclude(id__in=[t.id for t in tags]))
	return 200


@work_router.get(
	'tag_suggestions', auth=django_auth, response=SourceSuggestionsResponse
)
@user_is_trusted
def tag_suggestions(request: AuthedHttpRequest, work_id: OtodbID):
	"""Aggregates tag suggestions from every source bound to a work."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)

	source_tags: dict[str, object] = {}
	new_tags: dict[str, object] = {}
	creator_tags: dict[str, object] = {}
	for src in work.worksource_set.all():
		s_existing, s_new, s_creator = extract_source_tag_suggestions(src)
		for t in s_existing:
			source_tags.setdefault(t.slug, t)
		for t in s_new:
			new_tags.setdefault(t.slug, t)
		for t in s_creator:
			creator_tags.setdefault(t.slug, t)

	return {
		'source_tags': list(source_tags.values()),
		'new_tags': list(new_tags.values()),
		'creator_tags': list(creator_tags.values()),
	}


@work_router.get('random', response=list[ThinWorkSchema], exclude_none=True)
def random(request: AuthedHttpRequest, n: int = 1):
	return (
		MediaWork.active_objects.visible()
		.filter(rating=Rating.GENERAL)
		.order_by('?')[: min(n, 20)]
	)


@work_router.get('recent', response=list[ThinWorkSchema], exclude_none=True)
def recent(request: AuthedHttpRequest, n: int = 1):
	return MediaWork.active_objects.visible().order_by('-id')[: min(n, 20)]


@work_router.get(
	'relations', response=tuple[list[WorkRelationSchema], list[SlimWorkSchema]]
)
def relations(request: AuthedHttpRequest, work_id: OtodbID):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	relations = list(
		WorkRelation.get_component(work.id).select_related(
			'A_chapter',
			'A_chapter__linked_work',
			'B_chapter',
			'B_chapter__linked_work',
		)
	)
	work_ids = {x_id for r in relations for x_id in (r.A_id, r.B_id)}
	works = (
		MediaWork.objects.filter(id__in=work_ids, moved_to__isnull=True)
		.select_related('thumbnail_source')
		.prefetch_related('worksource_set')
	)
	return 200, (relations, works)


@work_router.post('relation', auth=django_auth)
@user_is_trusted
@with_revision_route(Route.WORKRELATION_CREATE)
def relation(
	request: AuthedHttpRequest, this_id: OtodbID, payload: list[WorkRelationSchema]
):
	existing_collab_pairs = set(
		WorkRelation.objects.filter(
			Q(A_id=this_id) | Q(B_id=this_id),
			relation=WorkRelationTypes.COLLAB_PART,
		).values_list('A_id', 'B_id')
	)
	post_relations(MediaWork, this_id, payload)
	for rel in payload:
		if (
			rel.relation == WorkRelationTypes.COLLAB_PART
			and (rel.A_id, rel.B_id) not in existing_collab_pairs
		):
			standalone = MediaWork.objects.filter(id=rel.A_id).first()
			compilation = MediaWork.objects.filter(id=rel.B_id).first()
			if standalone and compilation:
				ensured_ch = _ensure_chapter_for_collab_part(
					standalone, compilation, target_chapter_id=rel.B_chapter_id
				)
				if ensured_ch is not None:
					WorkRelation.objects.filter(
						A_id=rel.A_id, B_id=rel.B_id, B_chapter__isnull=True
					).update(B_chapter=ensured_ch)


class WorkEditSchema(ModelSchema):
	thumbnail_source_id: OtodbID | None

	class Meta:
		model = MediaWork
		fields = ['title', 'description', 'rating']


@work_router.post('merge', auth=django_auth)
@user_is_editor
@with_revision_route(Route.MEDIAWORK_MERGE)
def merge_works(
	request: AuthedHttpRequest,
	from_work_id: str,
	to_work_id: str,
	payload: WorkEditSchema,
):
	if payload.thumbnail_source_id is None:
		raise ApiError(400, ErrorCode.THUMBNAIL_SOURCE_REQUIRED)
	to_work = get_object_or_404(MediaWork.active_objects, id=to_work_id)
	from_work = get_object_or_404(MediaWork.active_objects, id=from_work_id)
	if to_work.pk == from_work.pk:
		raise ApiError(400, ErrorCode.CANNOT_MERGE_WITH_SELF)
	MediaWork.merge(
		to_work=to_work,
		from_work=from_work,
		title=payload.title,
		description=payload.description,
		thumbnail_source=get_object_or_404(
			WorkSource.objects, id=payload.thumbnail_source_id
		),
		rating=payload.rating,
	)


@work_router.put('work', auth=django_auth)
@user_is_trusted
@with_revision_route(Route.MEDIAWORK_UPDATE)
def update_work(
	request: AuthedHttpRequest, work_id: OtodbID, payload: WorkEditSchema, reason: str
):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	for attr, value in payload.dict().items():
		if attr == 'thumbnail_source_id' and value is not None:
			work.thumbnail_source = get_object_or_404(WorkSource.objects, id=value)
		# Special handling for title: if current is NULL and new is blank, keep NULL
		elif attr == 'title' and work.title is None and value == '':
			continue
		else:
			setattr(work, attr, value)
	work.save()


def _ensure_collab_part_relation(
	standalone_work: MediaWork,
	compilation_work: MediaWork,
	b_chapter: WorkChapter | None = None,
):
	"""Ensure a COLLAB_PART relation exists between standalone_work and compilation_work."""
	if standalone_work.pk == compilation_work.pk:
		return
	existing = WorkRelation.objects.filter(
		Q(A=standalone_work, B=compilation_work)
		| Q(A=compilation_work, B=standalone_work)
	).first()
	if existing is None:
		WorkRelation.objects.create(
			A=standalone_work,
			B=compilation_work,
			relation=WorkRelationTypes.COLLAB_PART,
			B_chapter=b_chapter,
		)
	elif (
		b_chapter is not None
		and existing.A_id == standalone_work.pk
		and existing.B_id == compilation_work.pk
		and existing.B_chapter_id is None
	):
		existing.B_chapter = b_chapter
		existing.save(update_fields=['B_chapter'])


def _ensure_chapter_for_collab_part(
	standalone_work: MediaWork,
	compilation_work: MediaWork,
	target_chapter_id: int | None = None,
) -> WorkChapter | None:
	"""Ensure `compilation_work` has a WorkChapter linked to `standalone_work`."""
	if standalone_work.pk == compilation_work.pk:
		return None
	existing = WorkChapter.objects.filter(
		work=compilation_work, linked_work=standalone_work
	).first()
	if existing is not None:
		return existing

	if target_chapter_id is not None:
		target_ch = WorkChapter.objects.filter(
			id=target_chapter_id, work=compilation_work, linked_work__isnull=True
		).first()
		if target_ch is not None:
			target_ch.linked_work = standalone_work
			if not target_ch.name and standalone_work.title:
				target_ch.name = standalone_work.title[:500]
			target_ch.save()
			return target_ch

	next_order = WorkChapter.objects.filter(work=compilation_work).count()
	return WorkChapter.objects.create(
		work=compilation_work,
		name=(standalone_work.title or '')[:500],
		order=next_order,
		linked_work=standalone_work,
	)


class GraphChapterSchema(Schema):
	work_id: OtodbID
	id: OtodbID
	name: str
	order: int
	linked_work_id: OtodbID | None = None
	start_ms: int | None = None
	end_ms: int | None = None


@work_router.get('relation_chapters', response=list[GraphChapterSchema])
def relation_chapters(request: AuthedHttpRequest, work_id: OtodbID):
	"""Return chapters (and representative segment times) across the work's relation component."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	rels = list(WorkRelation.get_component(work.id))
	work_ids = {work.id} | {x_id for r in rels for x_id in (r.A_id, r.B_id)}
	chapters = (
		WorkChapter.objects.filter(work_id__in=work_ids)
		.prefetch_related('segments')
		.order_by('work_id', 'order', 'id')
	)
	out = []
	for ch in chapters:
		first_seg = next(iter(ch.segments.all()), None)
		out.append(
			{
				'work_id': ch.work_id,
				'id': ch.id,
				'name': ch.name,
				'order': ch.order,
				'linked_work_id': ch.linked_work_id,
				'start_ms': first_seg.start_ms if first_seg else None,
				'end_ms': first_seg.end_ms if first_seg else None,
			}
		)
	return out


@work_router.put(
	'chapters',
	auth=django_auth,
	response={200: list[WorkChapterSchema], 400: Error},
)
@user_is_trusted
@transaction.atomic
@with_revision_route(Route.MEDIAWORK_SET_CHAPTERS)
def set_chapters(
	request: AuthedHttpRequest,
	work_id: OtodbID,
	payload: list[WorkChapterInSchema],
):
	"""Replace/update WorkChapter rows for a MediaWork, preserving existing IDs."""
	if len(payload) > 50:
		raise ApiError(400, ErrorCode.VALIDATION_ERROR)

	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	existing = {ch.pk: ch for ch in WorkChapter.objects.filter(work=work)}
	keep_ids: set[int] = set()
	result: list[WorkChapter] = []

	for idx, item in enumerate(payload):
		linked_work = None
		if item.linked_work_id is not None:
			linked_work = MediaWork.objects.filter(id=item.linked_work_id).first()
			if linked_work and linked_work.moved_to:
				linked_work = linked_work.moved_to
			if linked_work is None or linked_work.pk == work.pk:
				raise ApiError(400, ErrorCode.VALIDATION_ERROR)

		name = (item.name or '').strip()[:500]
		if item.id is not None and item.id in existing:
			ch = existing[item.id]
			ch.name = name
			ch.order = idx
			ch.linked_work = linked_work
			ch.save()
		else:
			ch = WorkChapter.objects.create(
				work=work,
				name=name,
				order=idx,
				linked_work=linked_work,
			)
		keep_ids.add(ch.pk)
		result.append(ch)
		if linked_work is not None:
			_ensure_collab_part_relation(linked_work, work, b_chapter=ch)

	WorkChapter.objects.filter(work=work).exclude(pk__in=keep_ids).delete()
	return list(WorkChapter.objects.filter(work=work).select_related('linked_work'))


@work_router.get('sources', response=list[WorkSourceSchema])
def sources(request: AuthedHttpRequest, work_id: OtodbID):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	return work.worksource_set.prefetch_related('segments')


@work_router.post('create', auth=django_auth, response={200: OtodbID, 409: Error})
@user_is_trusted
@transaction.atomic
@with_revision_route(Route.MEDIAWORK_CREATE)
def create_work(request: AuthedHttpRequest, payload: CreateWorkPayload):
	"""Creates a MediaWork from a source with user-chosen metadata, chapters, segments, relations, and tags."""
	src = get_object_or_404(
		WorkSource.objects.select_for_update(of=('self',)), id=payload.source_id
	)
	if src.media is not None:
		raise ApiError(409, ErrorCode.SOURCE_HAS_WORK)

	is_editor = request.user.level >= Account.Levels.EDITOR

	# Upload limit check (members only)
	if not is_editor:
		pending_uploads = (
			MediaWork.active_objects.filter(
				worksource__added_by=request.user,
				status=Status.PENDING,
			)
			.exclude(
				moderation_events__event_type=ModerationEventType.APPEAL,
				moderation_events__status=FlagStatus.PENDING,
			)
			.distinct()
			.count()
		)
		pending_appeals = ModerationEvent.objects.filter(
			event_type=ModerationEventType.APPEAL,
			by=request.user,
			status=FlagStatus.PENDING,
		).count()
		total_slots_used = pending_uploads + (pending_appeals * 3)
		if total_slots_used >= settings.OTODB_MAX_PENDING_WORKS:
			raise ApiError(429, ErrorCode.NO_MORE_UPLOAD_SLOTS)

	work = MediaWork.objects.create(
		title=payload.title or src.title,
		description=payload.description or src.description,
		thumbnail_source=src,
		rating=payload.rating,
		status=Status.PENDING if not is_editor else Status.APPROVED,
	)

	src.media = work
	src.save()

	chapter_by_index: dict[int, WorkChapter] = {}
	for idx, ch_in in enumerate(payload.chapters[:50]):
		linked_work = None
		if ch_in.linked_work_id is not None:
			lw = MediaWork.objects.filter(id=ch_in.linked_work_id).first()
			if lw and lw.moved_to:
				lw = lw.moved_to
			if lw and lw.pk != work.pk:
				linked_work = lw
		ch = WorkChapter.objects.create(
			work=work,
			name=(ch_in.name or '').strip()[:500],
			order=idx,
			linked_work=linked_work,
		)
		chapter_by_index[idx] = ch
		if linked_work is not None:
			_ensure_collab_part_relation(linked_work, work, b_chapter=ch)

	_resolve_and_apply_tags(work, payload.tags, chapter_by_index=chapter_by_index)

	if payload.segments:
		apply_source_segments(src, payload.segments, chapter_by_index=chapter_by_index)

	for rel in payload.relations:
		other = MediaWork.objects.filter(id=rel.other_work_id).first()
		if other and other.moved_to:
			other = other.moved_to
		if other is None or other.pk == work.pk:
			continue
		a_work = work if rel.swapped else other
		b_work = other if rel.swapped else work
		other_ch = (
			WorkChapter.objects.filter(id=rel.target_chapter_id, work=other).first()
			if rel.target_chapter_id is not None
			else None
		)
		self_ch = (
			chapter_by_index.get(rel.chapter_index)
			if rel.chapter_index is not None
			else None
		)
		a_chapter = self_ch if rel.swapped else other_ch
		b_chapter = other_ch if rel.swapped else self_ch

		wr = WorkRelation.objects.filter(
			Q(A=a_work, B=b_work) | Q(A=b_work, B=a_work)
		).first()
		if wr is None:
			wr = WorkRelation.objects.create(
				A=a_work,
				B=b_work,
				relation=rel.relation,
				A_chapter=a_chapter,
				B_chapter=b_chapter,
			)
		elif wr.A_id == a_work.pk and wr.B_id == b_work.pk:
			updated_fields = []
			if a_chapter is not None and wr.A_chapter_id is None:
				wr.A_chapter = a_chapter
				updated_fields.append('A_chapter')
			if b_chapter is not None and wr.B_chapter_id is None:
				wr.B_chapter = b_chapter
				updated_fields.append('B_chapter')
			if updated_fields:
				wr.save(update_fields=updated_fields)

		if rel.relation == WorkRelationTypes.COLLAB_PART:
			if rel.swapped:
				# New work is a standalone part of existing compilation `other`
				ensured_ch = _ensure_chapter_for_collab_part(
					standalone_work=work,
					compilation_work=other,
					target_chapter_id=rel.target_chapter_id,
				)
				if (
					ensured_ch is not None
					and wr.A_id == work.pk
					and wr.B_id == other.pk
					and wr.B_chapter_id is None
				):
					wr.B_chapter = ensured_ch
					wr.save(update_fields=['B_chapter'])
			elif rel.chapter_index is not None:
				# Existing work `other` is a standalone part of new compilation `work`
				ch = chapter_by_index.get(rel.chapter_index)
				if ch is not None and ch.linked_work_id is None:
					ch.linked_work = other
					if not ch.name and other.title:
						ch.name = other.title[:500]
					ch.save()
				if (
					ch is not None
					and wr.A_id == other.pk
					and wr.B_id == work.pk
					and wr.B_chapter_id is None
				):
					wr.B_chapter = ch
					wr.save(update_fields=['B_chapter'])
			else:
				ensured_ch = _ensure_chapter_for_collab_part(
					standalone_work=other, compilation_work=work
				)
				if (
					ensured_ch is not None
					and wr.A_id == other.pk
					and wr.B_id == work.pk
					and wr.B_chapter_id is None
				):
					wr.B_chapter = ensured_ch
					wr.save(update_fields=['B_chapter'])

	# Pool assignments
	for pool in src.pool_set.all():
		pool.add_work(work.pk)
		pool.pending_items.remove(src)

	return work.pk


@work_router.post('approve', auth=django_auth, response={200: None, 403: Error})
@user_is_editor
def approve_work(request: AuthedHttpRequest, work_id: OtodbID):
	"""Approve a pending or flagged work, making it active."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	ensure_can_moderate(request.user, work)

	work.status = Status.APPROVED
	work.save(update_fields=['status'])

	work.moderation_events.filter(
		event_type=ModerationEventType.FLAG, status=FlagStatus.PENDING
	).update(status=FlagStatus.REJECTED)
	work.moderation_events.filter(
		event_type=ModerationEventType.APPEAL, status=FlagStatus.PENDING
	).update(status=FlagStatus.SUCCEEDED)
	work.moderation_events.filter(event_type=ModerationEventType.DISAPPROVAL).delete()

	ModerationEvent.objects.create(
		work=work, event_type=ModerationEventType.APPROVAL, by=request.user
	)


@work_router.post('disapprove', auth=django_auth, response={200: None, 403: Error})
@user_is_editor
def disapprove_work(request: AuthedHttpRequest, work_id: OtodbID, reason: str):
	"""Record that a user reviewed a work and chose not to approve it."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	ensure_can_moderate(request.user, work)
	ModerationEvent.objects.update_or_create(
		work=work,
		by=request.user,
		event_type=ModerationEventType.DISAPPROVAL,
		defaults={'reason': reason},
	)


@work_router.post('resolve', auth=django_auth)
@user_is_mod
def resolve_work_mod(request: AuthedHttpRequest, work_id: OtodbID):
	"""Immediate resolution by mods - same as expiry, skips the waiting period."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	resolve_work(work, by=request.user)


@work_router.post(
	'flag',
	auth=django_auth,
	throttle=[AuthRateThrottle(f'{settings.OTODB_MAX_FLAGGED_WORKS}/h')],
	response={200: None, 400: Error, 429: Error},
)
@user_is_trusted
def flag_work(request: AuthedHttpRequest, work_id: OtodbID, reason: str):
	"""Flag an active work for re-review."""
	work = get_object_or_404(MediaWork.active_objects, id=work_id)

	if work.status != Status.APPROVED:
		raise ApiError(400, ErrorCode.FLAG_NOT_APPROVED)
	if work.moderation_events.filter(
		event_type=ModerationEventType.FLAG, status=FlagStatus.PENDING
	).exists():
		raise ApiError(400, ErrorCode.FLAG_PENDING_FLAG)
	if work.moderation_events.filter(
		event_type=ModerationEventType.APPEAL, status=FlagStatus.PENDING
	).exists():
		raise ApiError(400, ErrorCode.FLAG_PENDING_APPEAL)

	is_editor = request.user.level >= Account.Levels.EDITOR
	if not is_editor:
		active_flags = ModerationEvent.objects.filter(
			event_type=ModerationEventType.FLAG,
			by=request.user,
			status=FlagStatus.PENDING,
		).count()
		if active_flags >= settings.OTODB_MAX_FLAGGED_WORKS:
			raise ApiError(429, ErrorCode.FLAG_LIMIT_REACHED)

	ModerationEvent.objects.create(
		work=work,
		event_type=ModerationEventType.FLAG,
		by=request.user,
		reason=reason,
		status=FlagStatus.PENDING,
	)


@work_router.post(
	'appeal',
	auth=django_auth,
	throttle=[AuthRateThrottle(f'{settings.OTODB_MAX_PENDING_WORKS}/h')],
	response={200: None, 400: Error, 429: Error},
)
@user_is_trusted
def appeal_work(request: AuthedHttpRequest, work_id: OtodbID, reason: str):
	"""Appeal a delisted work to send it back to the mod queue."""
	work = get_object_or_404(
		MediaWork.objects.filter(status=Status.DELISTED), id=work_id
	)
	if work.moderation_events.filter(
		event_type=ModerationEventType.APPEAL, status=FlagStatus.PENDING
	).exists():
		raise ApiError(400, ErrorCode.APPEAL_PENDING)

	is_editor = request.user.level >= Account.Levels.EDITOR
	if not is_editor:
		pending_uploads = (
			MediaWork.active_objects.filter(
				worksource__added_by=request.user,
				status=Status.PENDING,
			)
			.exclude(
				moderation_events__event_type=ModerationEventType.APPEAL,
				moderation_events__status=FlagStatus.PENDING,
			)
			.distinct()
			.count()
		)
		pending_appeals = ModerationEvent.objects.filter(
			event_type=ModerationEventType.APPEAL,
			by=request.user,
			status=FlagStatus.PENDING,
		).count()
		total_slots_used = pending_uploads + (pending_appeals * 3)
		if total_slots_used + 3 > settings.OTODB_MAX_PENDING_WORKS:
			raise ApiError(429, ErrorCode.NO_MORE_APPEAL_SLOTS)

	ModerationEvent.objects.create(
		work=work,
		event_type=ModerationEventType.APPEAL,
		by=request.user,
		reason=reason,
		status=FlagStatus.PENDING,
	)


@work_router.get('queue', auth=django_auth, response=list[ThinWorkSchema])
@user_is_editor
@paginate
def mod_queue(
	request: AuthedHttpRequest,
	mode: str = 'unseen',
	category: ModQueueCategory | None = None,
):
	"""List works pending moderation: pending, flagged, or appealed."""
	base = MediaWork.active_objects.all()

	def pending_event_work_ids(event_type):
		return ModerationEvent.objects.filter(
			event_type=event_type, status=FlagStatus.PENDING
		).values_list('work_id', flat=True)

	if category == ModQueueCategory.PENDING:
		qs = base.filter(status=Status.PENDING)
	elif category == ModQueueCategory.FLAGGED:
		qs = base.filter(id__in=pending_event_work_ids(ModerationEventType.FLAG))
	elif category == ModQueueCategory.APPEALED:
		qs = base.filter(id__in=pending_event_work_ids(ModerationEventType.APPEAL))
	else:
		pending = base.filter(status=Status.PENDING)
		pending_flag_or_appeal_ids = ModerationEvent.objects.filter(
			event_type__in=[ModerationEventType.FLAG, ModerationEventType.APPEAL],
			status=FlagStatus.PENDING,
		).values_list('work_id', flat=True)
		qs = base.filter(
			Q(id__in=pending) | Q(id__in=pending_flag_or_appeal_ids)
		).distinct()

	if mode == 'unseen':
		qs = qs.exclude(
			id__in=ModerationEvent.objects.filter(
				event_type=ModerationEventType.DISAPPROVAL,
				by=request.user,
				work_id__isnull=False,
			).values_list('work_id', flat=True)
		)

	return qs.order_by('-id')


@work_router.get('similar', response=list[ThinWorkSchema])
def similar(request: AuthedHttpRequest, work_id: OtodbID):
	work = get_object_or_404(MediaWork.active_objects, id=work_id)
	wt = work.tags.filter(deprecated=False).values_list('id', flat=True)
	return (
		MediaWork.active_objects.visible()
		.exclude(id=work_id)
		.filter(tags__in=Subquery(wt))
		.annotate(shared_tags_count=Count('tags', filter=Q(tags__in=Subquery(wt))))
		.order_by('-shared_tags_count')
	)[:6]

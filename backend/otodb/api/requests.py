from datetime import datetime
from typing import Union

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Schema
from ninja.pagination import paginate
from ninja.security import django_auth

from otodb.common import NFKC, slugify_tag
from otodb.models import (
	BulkRequest,
	MediaWork,
	Subscription,
	TagWork,
	TagWorkInstance,
	TagWorkParenthood,
	UserRequest,
)
from otodb.models.enums import ErrorCode, RequestActions, Route, Status

from .common import (
	ApiError,
	AuthedHttpRequest,
	Error,
	OtodbID,
	ProfileSchema,
	RouterWithRevision,
	SlimWorkSchema,
	TagWorkSchema,
	add_revision_message,
	user_is_trusted,
	with_revision_route,
)

ENTITY_SCHEMAS = [TagWorkSchema, SlimWorkSchema]
MAX_BULK_ITEMS = 200


def _invalid_request(line: int, detail: str) -> ApiError:
	return ApiError(
		400,
		ErrorCode.INVALID_BULK_REQUEST,
		data={'line': line, 'detail': detail},
	)


def _resolve_tag(raw: str, *, line: int, resolve_alias: bool = True) -> TagWork:
	slug = slugify_tag(NFKC(raw))
	if not slug:
		raise _invalid_request(line, f'Invalid tag: {raw}')
	try:
		tag = TagWork.objects.select_related('aliased_to').get(slug=slug)
	except TagWork.DoesNotExist:
		raise _invalid_request(line, f'Tag not found: {raw}')
	if resolve_alias and tag.aliased_to:
		tag = tag.aliased_to
	return tag


def _resolve_work(raw: str, *, line: int) -> MediaWork:
	cleaned = NFKC(raw).strip()
	if cleaned.startswith(('w', 'W')) and cleaned[1:].isdigit():
		cleaned = cleaned[1:]
	if not cleaned.isdigit():
		raise _invalid_request(line, f'Invalid work ID: {raw}')
	try:
		work = MediaWork.objects.select_related('moved_to').get(id=int(cleaned))
	except MediaWork.DoesNotExist:
		raise _invalid_request(line, f'Work not found: {raw}')
	if work.moved_to:
		work = work.moved_to
	return work


COMMAND_TO_ACTION: dict[str, RequestActions] = {
	'worktag:alias': RequestActions.TAGWORK_ALIAS,
	'worktag:unalias': RequestActions.TAGWORK_UNALIAS,
	'worktag:deprecate': RequestActions.TAGWORK_DEPRECATE,
	'worktag:undeprecate': RequestActions.TAGWORK_UNDEPRECATE,
	'worktag:parent': RequestActions.TAGWORK_PARENT,
	'worktag:unparent': RequestActions.TAGWORK_UNPARENT,
	'work:attach-tag': RequestActions.MEDIAWORK_ATTACHTAG,
	'work:detach-tag': RequestActions.MEDIAWORK_DETACHTAG,
	'worktag:mass-attach': RequestActions.TAGWORK_MASS_ATTACH,
	'worktag:mass-detach': RequestActions.TAGWORK_MASS_DETACH,
}

ACTION_TO_COMMAND: dict[RequestActions, str] = {
	v: k for k, v in COMMAND_TO_ACTION.items()
}

UNARY_ACTIONS = frozenset(
	{
		RequestActions.TAGWORK_UNALIAS,
		RequestActions.TAGWORK_DEPRECATE,
		RequestActions.TAGWORK_UNDEPRECATE,
	}
)

WORK_A_ACTIONS = frozenset(
	{
		RequestActions.MEDIAWORK_ATTACHTAG,
		RequestActions.MEDIAWORK_DETACHTAG,
	}
)


def _exec_alias(A: TagWork, B: TagWork | None):
	if A is None or B is None:
		return
	into = A.aliased_to or A
	src = B.aliased_to or B
	if into.pk != src.pk:
		TagWork.alias([src], into)


def _exec_unalias(A: TagWork, _B):
	if A is None:
		return
	TagWork.objects.filter(id=A.id).update(aliased_to=None)


def _exec_deprecate(A: TagWork, _B):
	if A is None:
		return
	target = A.aliased_to or A
	TagWork.objects.filter(id=target.id).update(deprecated=True)


def _exec_undeprecate(A: TagWork, _B):
	if A is None:
		return
	target = A.aliased_to or A
	TagWork.objects.filter(id=target.id).update(deprecated=False)


def _exec_parent(A: TagWork, B: TagWork | None):
	if A is None or B is None:
		return
	child = A.aliased_to or A
	parent = B.aliased_to or B
	if child.pk == parent.pk:
		return
	if child.get_descendants().filter(id=parent.pk).exists():
		return
	TagWorkParenthood.objects.get_or_create(tag=child, parent=parent)


def _exec_unparent(A: TagWork, B: TagWork | None):
	if A is None or B is None:
		return
	child = A.aliased_to or A
	parent = B.aliased_to or B
	TagWorkParenthood.objects.filter(tag=child, parent=parent).delete()


def _exec_work_attach(A: MediaWork, B: TagWork | None):
	if A is None or B is None:
		return
	work = A.moved_to or A
	tag = B.aliased_to or B
	TagWorkInstance.objects.get_or_create(work=work, work_tag=tag)


def _exec_work_detach(A: MediaWork, B: TagWork | None):
	if A is None or B is None:
		return
	work = A.moved_to or A
	tag = B.aliased_to or B
	TagWorkInstance.objects.filter(work=work, work_tag=tag).delete()


def _exec_mass_attach(A: TagWork, B: TagWork | None):
	if A is None or B is None:
		return
	source = A.aliased_to or A
	target = B.aliased_to or B
	if source.pk == target.pk:
		return
	work_ids = list(
		MediaWork.active_objects.filter(tags=source)
		.exclude(tags=target)
		.values_list('id', flat=True)
	)
	if work_ids:
		TagWorkInstance.objects.bulk_create(
			[TagWorkInstance(work_id=wid, work_tag=target) for wid in work_ids],
			ignore_conflicts=True,
		)


def _exec_mass_detach(A: TagWork, B: TagWork | None):
	if A is None or B is None:
		return
	source = A.aliased_to or A
	target = B.aliased_to or B
	work_ids = MediaWork.active_objects.filter(tags=source).values_list('id', flat=True)
	TagWorkInstance.objects.filter(work_id__in=work_ids, work_tag=target).delete()


ACTIONS = {
	RequestActions.TAGWORK_ALIAS: _exec_alias,
	RequestActions.TAGWORK_UNALIAS: _exec_unalias,
	RequestActions.TAGWORK_DEPRECATE: _exec_deprecate,
	RequestActions.TAGWORK_UNDEPRECATE: _exec_undeprecate,
	RequestActions.TAGWORK_PARENT: _exec_parent,
	RequestActions.TAGWORK_UNPARENT: _exec_unparent,
	RequestActions.MEDIAWORK_ATTACHTAG: _exec_work_attach,
	RequestActions.MEDIAWORK_DETACHTAG: _exec_work_detach,
	RequestActions.TAGWORK_MASS_ATTACH: _exec_mass_attach,
	RequestActions.TAGWORK_MASS_DETACH: _exec_mass_detach,
}


def _parse_script(script: str) -> list[tuple[RequestActions, object, object | None]]:
	parsed: list[tuple[RequestActions, object, object | None]] = []
	seen: set[tuple[int, int, int, int | None, int | None]] = set()

	for line_no, raw_line in enumerate(script.splitlines(), start=1):
		line = raw_line.strip()
		if not line or line.startswith('#'):
			continue
		tokens = line.split()
		cmd_name = tokens[0].lower()
		action = COMMAND_TO_ACTION.get(cmd_name)
		if action is None:
			raise _invalid_request(line_no, f'Unknown command: {tokens[0]}')
		if len(tokens) < 2:
			raise _invalid_request(line_no, f'Missing argument for {cmd_name}')

		if action in UNARY_ACTIONS:
			if len(tokens) != 2:
				raise _invalid_request(
					line_no, f'{cmd_name} expects exactly 1 argument'
				)
			resolve_alias = action != RequestActions.TAGWORK_UNALIAS
			A = _resolve_tag(tokens[1], line=line_no, resolve_alias=resolve_alias)
			if action == RequestActions.TAGWORK_UNALIAS and A.aliased_to_id is None:
				raise _invalid_request(line_no, f'Tag is not an alias: {tokens[1]}')
			a_ct = ContentType.objects.get_for_model(A).pk
			key = (int(action), a_ct, A.pk, None, None)
			if key not in seen:
				seen.add(key)
				parsed.append((action, A, None))
			continue

		if len(tokens) < 3:
			raise _invalid_request(line_no, f'{cmd_name} expects at least 2 arguments')

		if action in WORK_A_ACTIONS:
			A = _resolve_work(tokens[1], line=line_no)
		else:
			A = _resolve_tag(tokens[1], line=line_no, resolve_alias=True)

		a_ct = ContentType.objects.get_for_model(A).pk
		for raw_b in tokens[2:]:
			B = _resolve_tag(raw_b, line=line_no, resolve_alias=True)
			if (
				action
				in (
					RequestActions.TAGWORK_ALIAS,
					RequestActions.TAGWORK_PARENT,
					RequestActions.TAGWORK_MASS_ATTACH,
				)
				and A.pk == B.pk
			):
				raise _invalid_request(
					line_no, f'Target and source tag cannot be the same: {raw_b}'
				)
			if (
				action == RequestActions.TAGWORK_PARENT
				and A.get_descendants().filter(id=B.pk).exists()
			):
				raise _invalid_request(
					line_no,
					f'Circular parent relation between {A.slug} and {B.slug}',
				)
			b_ct = ContentType.objects.get_for_model(B).pk
			key = (int(action), a_ct, A.pk, b_ct, B.pk)
			if key not in seen:
				seen.add(key)
				parsed.append((action, A, B))

		if len(parsed) > MAX_BULK_ITEMS:
			raise _invalid_request(
				line_no, f'Too many operations (max {MAX_BULK_ITEMS})'
			)

	if not parsed:
		raise _invalid_request(1, 'No commands provided')

	return parsed


def _entity_to_token(entity) -> str:
	if isinstance(entity, TagWork):
		return entity.slug
	if isinstance(entity, MediaWork):
		return str(entity.pk)
	return ''


def _reconstruct_script(requests_list: list[UserRequest]) -> str:
	lines: list[str] = []
	grouped: list[tuple[RequestActions, str, list[str]]] = []
	for r in requests_list:
		if r.A is None:
			continue
		cmd = RequestActions(r.command)
		a_tok = _entity_to_token(r.A)
		b_tok = _entity_to_token(r.B) if r.B is not None else None
		if b_tok is None:
			grouped.append((cmd, a_tok, []))
		elif grouped and grouped[-1][0] == cmd and grouped[-1][1] == a_tok:
			grouped[-1][2].append(b_tok)
		else:
			grouped.append((cmd, a_tok, [b_tok]))

	for cmd, a_tok, b_toks in grouped:
		prefix = ACTION_TO_COMMAND[cmd]
		if b_toks:
			lines.append(f'{prefix} {a_tok} {" ".join(b_toks)}')
		else:
			lines.append(f'{prefix} {a_tok}')
	return '\n'.join(lines)


def _compute_affected_work_count(r: UserRequest) -> int | None:
	if r.A is None or r.B is None:
		return None
	cmd = RequestActions(r.command)
	if cmd == RequestActions.TAGWORK_MASS_ATTACH:
		src = r.A.aliased_to or r.A
		dst = r.B.aliased_to or r.B
		if src.pk == dst.pk:
			return 0
		return MediaWork.active_objects.filter(tags=src).exclude(tags=dst).count()
	if cmd == RequestActions.TAGWORK_MASS_DETACH:
		src = r.A.aliased_to or r.A
		dst = r.B.aliased_to or r.B
		return MediaWork.active_objects.filter(tags=src).filter(tags=dst).count()
	if cmd == RequestActions.TAGWORK_ALIAS:
		src = r.B.aliased_to or r.B
		return MediaWork.active_objects.filter(tags=src).count()
	return None


request_router = RouterWithRevision()


class CreateBulkRequestPayload(Schema):
	script: str
	description: str = ''


@request_router.post('new', auth=django_auth, response={200: OtodbID, 400: Error})
@user_is_trusted
@with_revision_route(Route.BULK_REQUEST)
@transaction.atomic
def make_bulk(request: AuthedHttpRequest, payload: CreateBulkRequestPayload):
	parsed = _parse_script(payload.script)
	is_admin = request.user.is_admin
	now = timezone.now()
	bulk = BulkRequest.objects.create(
		user=request.user,
		description=payload.description.strip()[:2000],
		status=Status.APPROVED if is_admin else Status.PENDING,
		processed_by=request.user if is_admin else None,
		processed_at=now if is_admin else None,
	)
	reqs = [UserRequest(bulk=bulk, command=cmd, A=A, B=B) for cmd, A, B in parsed]
	UserRequest.objects.bulk_create(reqs)
	Subscription.objects.get_or_create(
		entity_type=ContentType.objects.get_for_model(BulkRequest),
		entity_id=bulk.pk,
		subscriber=request.user,
	)
	if is_admin:
		add_revision_message(f'Via request #{bulk.id} from {request.user.username}')
		for r in bulk.requests.all().order_by('id'):
			ACTIONS[RequestActions(r.command)](r.A, r.B)
	return bulk.id


@request_router.post(
	'confirm', auth=django_auth, response={200: None, 400: Error, 403: Error}
)
@user_is_trusted
@with_revision_route(Route.BULK_REQUEST)
@transaction.atomic
def confirm(request: AuthedHttpRequest, request_id: OtodbID, status: Status):
	bulk = get_object_or_404(
		BulkRequest.objects.select_for_update(),
		id=request_id,
		status=Status.PENDING,
	)
	if status == Status.APPROVED:
		if not request.user.is_editor:
			raise ApiError(403, ErrorCode.EDITOR_ONLY)
		add_revision_message(f'Via request #{bulk.id} from {bulk.user.username}')
		for r in bulk.requests.all().order_by('id'):
			ACTIONS[RequestActions(r.command)](r.A, r.B)
	elif status == Status.DELISTED:
		if not request.user.is_editor and bulk.user_id != request.user.pk:
			raise ApiError(403, ErrorCode.EDITOR_ONLY)
	else:
		raise ApiError(400, ErrorCode.VALIDATION_ERROR)

	bulk.status = status
	bulk.processed_by = request.user
	bulk.processed_at = timezone.now()
	bulk.save(update_fields=['status', 'processed_by', 'processed_at'])


class RequestSchema(Schema):
	command: RequestActions
	A: tuple[str, Union[*ENTITY_SCHEMAS]] | None
	B: tuple[str, Union[*ENTITY_SCHEMAS]] | None = None
	affected_work_count: int | None = None


class BulkRequestSchema(Schema):
	id: OtodbID
	requests: list[RequestSchema]
	user: ProfileSchema
	processed_by: ProfileSchema | None
	status: Status
	description: str
	created_at: datetime
	processed_at: datetime | None
	script: str


class BulkRequestListItemSchema(Schema):
	id: OtodbID
	user: ProfileSchema
	processed_by: ProfileSchema | None
	status: Status
	description: str
	created_at: datetime
	processed_at: datetime | None
	item_count: int
	commands: list[RequestActions]

	@staticmethod
	def resolve_commands(obj: BulkRequest) -> list[RequestActions]:
		seen: list[RequestActions] = []
		for r in obj.requests.all():
			cmd = RequestActions(r.command)
			if cmd not in seen:
				seen.append(cmd)
		return seen


@request_router.get('list', response=list[BulkRequestListItemSchema])
@paginate
def list_requests(
	request: HttpRequest,
	status: Status | None = None,
	username: str | None = None,
):
	qs = (
		BulkRequest.objects.select_related('user', 'processed_by')
		.prefetch_related('requests')
		.annotate(item_count=Count('requests'))
		.order_by('-id')
	)
	if status is not None:
		qs = qs.filter(status=status)
	if username:
		qs = qs.filter(user__username__iexact=username)
	return qs


def _serialize_entity(value):
	if value is None:
		return None
	return ContentType.objects.get_for_model(value).model, value


@request_router.get('request', response=BulkRequestSchema)
def user_request(request: HttpRequest, request_id: OtodbID):
	bulk = get_object_or_404(
		BulkRequest.objects.select_related('user', 'processed_by').prefetch_related(
			'requests'
		),
		id=request_id,
	)
	reqs = list(bulk.requests.all().order_by('id'))
	include_counts = bulk.status == Status.PENDING
	serialized_reqs = [
		{
			'command': RequestActions(r.command),
			'A': _serialize_entity(r.A),
			'B': _serialize_entity(r.B),
			'affected_work_count': (
				_compute_affected_work_count(r) if include_counts else None
			),
		}
		for r in reqs
	]
	return {
		'id': bulk.id,
		'requests': serialized_reqs,
		'user': bulk.user,
		'processed_by': bulk.processed_by,
		'status': bulk.status,
		'description': bulk.description,
		'created_at': bulk.created_at,
		'processed_at': bulk.processed_at,
		'script': _reconstruct_script(reqs),
	}

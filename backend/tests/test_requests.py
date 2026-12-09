import pytest

from otodb.api.common import ApiError
from otodb.api.requests import request_router
from otodb.models import (
	BulkRequest,
	MediaWork,
	Revision,
	RevisionChangeEntity,
	TagWork,
	TagWorkInstance,
	TagWorkParenthood,
)
from otodb.models.enums import ErrorCode, RequestActions, Route, Status
from tests.conftest import AuthenticatedTestClient


@pytest.fixture
def request_client(member):
	return AuthenticatedTestClient(request_router, member)


@pytest.mark.django_db(transaction=True, reset_sequences=True)
class TestBulkRequests:
	def test_mass_attach_and_mass_detach(self, member, editor, request_client):
		tag_a = TagWork.objects.create(name='source_tag')
		tag_b = TagWork.objects.create(name='added_tag')
		tag_c = TagWork.objects.create(name='other_tag')

		w1 = MediaWork.objects.create(title='Work 1')
		w2 = MediaWork.objects.create(title='Work 2')
		w3 = MediaWork.objects.create(title='Work 3')

		w1.tags.add(tag_a)
		w2.tags.add(tag_a, tag_b)
		w3.tags.add(tag_c)

		# Create mass-attach request as member
		resp = request_client.post(
			'/new',
			json={
				'script': '# attach tag_b to all works with tag_a\nworktag:mass-attach source_tag added_tag',
				'description': 'Add tag B to all tag A works',
			},
			user=member,
		)
		assert resp.status_code == 200
		req_id = resp.json()

		# Verify detail & affected_work_count (only w1 lacks tag_b)
		detail = request_client.get(f'/request?request_id={req_id}').json()
		assert detail['status'] == Status.PENDING
		assert detail['description'] == 'Add tag B to all tag A works'
		assert len(detail['requests']) == 1
		assert detail['requests'][0]['command'] == RequestActions.TAGWORK_MASS_ATTACH
		assert detail['requests'][0]['affected_work_count'] == 1
		assert detail['script'] == 'worktag:mass-attach source_tag added_tag'

		# Member cannot approve
		with pytest.raises(ApiError) as exc_info:
			request_client.post(
				f'/confirm?request_id={req_id}&status={Status.APPROVED}',
				user=member,
			)
		assert exc_info.value.code == ErrorCode.EDITOR_ONLY

		# Editor approves
		resp = request_client.post(
			f'/confirm?request_id={req_id}&status={Status.APPROVED}',
			user=editor,
		)
		assert resp.status_code == 200

		assert TagWorkInstance.objects.filter(work=w1, work_tag=tag_b).exists()
		assert TagWorkInstance.objects.filter(work=w2, work_tag=tag_b).exists()
		assert not TagWorkInstance.objects.filter(work=w3, work_tag=tag_b).exists()

		# Verify revision recorded with BULK_REQUEST route
		rev = Revision.objects.order_by('-id').first()
		assert rev is not None
		assert f'#{req_id}' in rev.message
		assert RevisionChangeEntity.objects.filter(
			change__rev=rev, route=Route.BULK_REQUEST
		).exists()

		# Now test mass-detach
		resp2 = request_client.post(
			'/new',
			json={'script': 'worktag:mass-detach source_tag added_tag'},
			user=member,
		)
		assert resp2.status_code == 200
		req_id2 = resp2.json()
		detail2 = request_client.get(f'/request?request_id={req_id2}').json()
		assert detail2['requests'][0]['affected_work_count'] == 2

		resp2_ok = request_client.post(
			f'/confirm?request_id={req_id2}&status={Status.APPROVED}',
			user=editor,
		)
		assert resp2_ok.status_code == 200
		assert not TagWorkInstance.objects.filter(work=w1, work_tag=tag_b).exists()
		assert not TagWorkInstance.objects.filter(work=w2, work_tag=tag_b).exists()

	def test_unary_commands_work(self, member, editor, request_client):
		base = TagWork.objects.create(name='base_tag')
		alias = TagWork.objects.create(name='alias_tag', aliased_to=base)
		dep_tag = TagWork.objects.create(name='old_tag', deprecated=False)

		script = 'worktag:unalias alias_tag\nworktag:deprecate old_tag'
		resp = request_client.post('/new', json={'script': script}, user=member)
		assert resp.status_code == 200
		req_id = resp.json()

		detail = request_client.get(f'/request?request_id={req_id}').json()
		assert len(detail['requests']) == 2
		assert detail['requests'][0]['B'] is None
		assert detail['requests'][1]['B'] is None

		resp = request_client.post(
			f'/confirm?request_id={req_id}&status={Status.APPROVED}',
			user=editor,
		)
		assert resp.status_code == 200

		alias.refresh_from_db()
		dep_tag.refresh_from_db()
		assert alias.aliased_to is None
		assert dep_tag.deprecated is True

		# Test undeprecate
		resp2 = request_client.post(
			'/new', json={'script': 'worktag:undeprecate old_tag'}, user=member
		)
		assert resp2.status_code == 200
		request_client.post(
			f'/confirm?request_id={resp2.json()}&status={Status.APPROVED}',
			user=editor,
		)
		dep_tag.refresh_from_db()
		assert dep_tag.deprecated is False

	def test_work_attach_and_detach_tag(self, member, editor, request_client):
		work = MediaWork.objects.create(title='Target Work')
		tag1 = TagWork.objects.create(name='tag_one')
		tag2 = TagWork.objects.create(name='tag_two')

		resp = request_client.post(
			'/new',
			json={'script': f'work:attach-tag {work.id} tag_one tag_two'},
			user=member,
		)
		assert resp.status_code == 200
		req_id = resp.json()

		request_client.post(
			f'/confirm?request_id={req_id}&status={Status.APPROVED}',
			user=editor,
		)
		assert TagWorkInstance.objects.filter(work=work, work_tag=tag1).exists()
		assert TagWorkInstance.objects.filter(work=work, work_tag=tag2).exists()

		resp2 = request_client.post(
			'/new',
			json={'script': f'work:detach-tag w{work.id} tag_one'},
			user=member,
		)
		assert resp2.status_code == 200
		request_client.post(
			f'/confirm?request_id={resp2.json()}&status={Status.APPROVED}',
			user=editor,
		)
		assert not TagWorkInstance.objects.filter(work=work, work_tag=tag1).exists()
		assert TagWorkInstance.objects.filter(work=work, work_tag=tag2).exists()

	def test_alias_and_parent_commands(self, member, editor, request_client):
		t_into = TagWork.objects.create(name='canon_tag')
		t_from = TagWork.objects.create(name='dup_tag')
		t_parent = TagWork.objects.create(name='parent_tag')
		work = MediaWork.objects.create(title='Aliased Work')
		work.tags.add(t_from)

		script = 'worktag:alias canon_tag dup_tag\nworktag:parent canon_tag parent_tag'
		resp = request_client.post('/new', json={'script': script}, user=member)
		assert resp.status_code == 200
		req_id = resp.json()

		request_client.post(
			f'/confirm?request_id={req_id}&status={Status.APPROVED}',
			user=editor,
		)
		t_from.refresh_from_db()
		assert t_from.aliased_to_id == t_into.id
		assert TagWorkInstance.objects.filter(work=work, work_tag=t_into).exists()
		assert TagWorkParenthood.objects.filter(tag=t_into, parent=t_parent).exists()

		# Test unparent
		resp2 = request_client.post(
			'/new',
			json={'script': 'worktag:unparent canon_tag parent_tag'},
			user=member,
		)
		assert resp2.status_code == 200
		request_client.post(
			f'/confirm?request_id={resp2.json()}&status={Status.APPROVED}',
			user=editor,
		)
		assert not TagWorkParenthood.objects.filter(
			tag=t_into, parent=t_parent
		).exists()

	def test_author_can_withdraw_and_list_filters(self, member, editor, request_client):
		TagWork.objects.create(name='alpha_tag')
		resp = request_client.post(
			'/new', json={'script': 'worktag:deprecate alpha_tag'}, user=member
		)
		req_id = resp.json()

		# Author withdraws (DELISTED)
		resp = request_client.post(
			f'/confirm?request_id={req_id}&status={Status.DELISTED}',
			user=member,
		)
		assert resp.status_code == 200
		bulk = BulkRequest.objects.get(id=req_id)
		assert bulk.status == Status.DELISTED
		assert bulk.processed_by_id == member.id
		assert bulk.processed_at is not None

		# List filtering
		all_res = request_client.get('/list').json()
		assert all_res['count'] == 1
		assert all_res['items'][0]['item_count'] == 1
		assert all_res['items'][0]['commands'] == [RequestActions.TAGWORK_DEPRECATE]

		pending_res = request_client.get(f'/list?status={Status.PENDING}').json()
		assert pending_res['count'] == 0

		delisted_res = request_client.get(f'/list?status={Status.DELISTED}').json()
		assert delisted_res['count'] == 1

	def test_validation_errors(self, member, request_client):
		TagWork.objects.create(name='same_tag')

		with pytest.raises(ApiError) as e1:
			request_client.post('/new', json={'script': '   \n# comment'}, user=member)
		assert e1.value.code == ErrorCode.INVALID_BULK_REQUEST

		with pytest.raises(ApiError) as e2:
			request_client.post(
				'/new', json={'script': 'worktag:bogus same_tag'}, user=member
			)
		assert e2.value.code == ErrorCode.INVALID_BULK_REQUEST
		assert e2.value.data['line'] == 1

		with pytest.raises(ApiError) as e3:
			request_client.post(
				'/new',
				json={'script': 'worktag:mass-attach same_tag same_tag'},
				user=member,
			)
		assert e3.value.code == ErrorCode.INVALID_BULK_REQUEST

		with pytest.raises(ApiError) as e4:
			request_client.post(
				'/new', json={'script': 'worktag:unalias same_tag'}, user=member
			)
		assert e4.value.code == ErrorCode.INVALID_BULK_REQUEST

	def test_admin_request_executes_immediately(self, admin, request_client):
		tag_a = TagWork.objects.create(name='admin_src')
		tag_b = TagWork.objects.create(name='admin_dst')
		w = MediaWork.objects.create(title='Admin Target Work')
		w.tags.add(tag_a)

		resp = request_client.post(
			'/new',
			json={'script': 'worktag:mass-attach admin_src admin_dst'},
			user=admin,
		)
		assert resp.status_code == 200
		req_id = resp.json()

		bulk = BulkRequest.objects.get(id=req_id)
		assert bulk.status == Status.APPROVED
		assert bulk.processed_by_id == admin.id
		assert bulk.processed_at is not None
		assert TagWorkInstance.objects.filter(work=w, work_tag=tag_b).exists()

		rev = Revision.objects.order_by('-id').first()
		assert rev is not None
		assert f'#{req_id}' in rev.message
		assert RevisionChangeEntity.objects.filter(
			change__rev=rev, route=Route.BULK_REQUEST
		).exists()

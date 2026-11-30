from django.db import models

from .enums import RevisionChain, Role
from .media import MediaWork, TagWorkInstance
from .revision import RevisionTrackedModel
from .work_source import WorkSource


class WorkChapter(RevisionTrackedModel):
	"""A chapter / part inside a MediaWork (e.g. a compilation or omnibus collab).

	When `linked_work` is NULL, this represents an "empty work" (a part that has no
	standalone MediaWork page). When `linked_work` is set, it links to the standalone
	MediaWork corresponding to this chapter.
	"""

	work = models.ForeignKey(
		MediaWork, on_delete=models.CASCADE, related_name='chapters'
	)
	name = models.CharField(max_length=500, blank=True, default='')
	order = models.PositiveIntegerField(default=0)
	linked_work = models.ForeignKey(
		MediaWork,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='linked_chapters',
	)

	class RevisionMeta:
		tracked_fields = ['work', 'name', 'order', 'linked_work']
		entity_attrs = ['work', 'linked_work']
		chain = RevisionChain.WEAK

	class Meta:
		verbose_name = 'Work chapter'
		verbose_name_plural = 'Work chapters'
		ordering = ['order', 'id']
		constraints = [
			models.CheckConstraint(
				name='workchapter_nonreflexive',
				condition=models.Q(linked_work__isnull=True)
				| ~models.Q(work=models.F('linked_work')),
				violation_error_message='A chapter cannot link to its own work',
			),
		]

	def __str__(self) -> str:
		label = self.name or (
			self.linked_work.title if self.linked_work else f'Chapter {self.order + 1}'
		)
		return f'#{self.work_id} ch{self.order + 1}: {label}'


class WorkSourceSegment(RevisionTrackedModel):
	"""A playable time segment within a specific WorkSource."""

	source = models.ForeignKey(
		WorkSource, on_delete=models.CASCADE, related_name='segments'
	)
	start_ms = models.PositiveIntegerField()
	end_ms = models.PositiveIntegerField()
	label = models.CharField(max_length=200, blank=True, default='')
	chapter = models.ForeignKey(
		WorkChapter,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='segments',
	)

	class RevisionMeta:
		tracked_fields = ['source', 'start_ms', 'end_ms', 'label', 'chapter']
		entity_attrs = ['source']
		chain = RevisionChain.WEAK

	class Meta:
		verbose_name = 'Work source segment'
		verbose_name_plural = 'Work source segments'
		ordering = ['start_ms', 'end_ms', 'id']
		constraints = [
			models.CheckConstraint(
				name='worksourcesegment_valid_range',
				condition=models.Q(end_ms__gt=models.F('start_ms')),
				violation_error_message='Segment end time must be greater than start time',
			),
		]

	def __str__(self) -> str:
		return f'Source #{self.source_id} [{self.start_ms}-{self.end_ms}ms]'


class TagWorkChapterAssignment(RevisionTrackedModel):
	"""Associates a TagWorkInstance with a WorkChapter, with optional per-chapter overrides.

	When `used_as_source` or `creator_roles` is NULL, the chapter inherits the
	parent TagWorkInstance's value.
	"""

	work = models.ForeignKey(
		MediaWork, on_delete=models.CASCADE, related_name='tag_chapter_assignments'
	)
	tag_instance = models.ForeignKey(
		TagWorkInstance,
		on_delete=models.CASCADE,
		related_name='chapter_assignments',
	)
	chapter = models.ForeignKey(
		WorkChapter, on_delete=models.CASCADE, related_name='tag_assignments'
	)
	used_as_source = models.BooleanField(null=True, blank=True)
	creator_roles = models.IntegerField(
		null=True, blank=True, help_text='Optional per-chapter creator role bitmask'
	)

	class RevisionMeta:
		tracked_fields = [
			'work',
			'tag_instance',
			'chapter',
			'used_as_source',
			'creator_roles',
		]
		entity_attrs = ['work']
		chain = RevisionChain.WEAK

	class Meta:
		verbose_name = 'Tag work chapter assignment'
		verbose_name_plural = 'Tag work chapter assignments'
		constraints = [
			models.UniqueConstraint(
				fields=['tag_instance', 'chapter'],
				name='unique_tag_instance_chapter',
			),
		]

	def set_creator_roles(self, roles: list[Role | int] | None):
		if roles is None:
			self.creator_roles = None
			return
		role_value = 0
		for role in roles:
			role_value |= role.value if isinstance(role, Role) else role
		self.creator_roles = role_value if role_value > 0 else None

	def __str__(self) -> str:
		return (
			f'Work #{self.work_id} tag {self.tag_instance_id} -> ch {self.chapter_id}'
		)

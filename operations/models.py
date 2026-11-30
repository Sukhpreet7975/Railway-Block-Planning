from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db.models import Q


class RailwayZone(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.code} - {self.name}"


class RailwayDivision(models.Model):
    zone = models.ForeignKey(
        RailwayZone,
        on_delete=models.PROTECT,
        related_name='divisions',
    )
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = ('zone', 'code')

    def __str__(self):
        return f"{self.code} - {self.name}"


class RailwayStation(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    division = models.ForeignKey(
        RailwayDivision,
        on_delete=models.PROTECT,
        related_name='stations',
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"{self.code} - {self.name}"


# 1. Railway Section Model
class RailwaySection(models.Model):

    section_code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    from_station = models.CharField(max_length=100)
    to_station = models.CharField(max_length=100)
    distance_km = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True
    )
    is_active = models.BooleanField(default=True)
    zone = models.ForeignKey(
        RailwayZone,
        on_delete=models.PROTECT,
        related_name='sections',
        null=True,
        blank=True,
    )
    division = models.ForeignKey(
        RailwayDivision,
        on_delete=models.PROTECT,
        related_name='sections',
        null=True,
        blank=True,
    )
    track_line = models.CharField(max_length=100, blank=True)
    line_information = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['is_active', 'section_code'], name='rail_section_active_code_idx'),
        ]

    def __str__(self):
        return f"{self.section_code} - {self.name}"


# 2. Train Model
class Train(models.Model):

    train_number = models.CharField(max_length=20, unique=True)
    train_name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.train_number} - {self.train_name}"


class RailwayAsset(models.Model):
    ASSET_TYPES = [
        ('TRACK', 'Railway Track'),
        ('SIGNAL', 'Railway Signal'),
        ('OHE', 'Overhead Electrical Equipment'),
        ('BRIDGE', 'Railway Bridge'),
        ('SWITCH', 'Track Switch'),
        ('OTHER', 'Other Railway Infrastructure'),
    ]
    section = models.ForeignKey(
        RailwaySection,
        on_delete=models.PROTECT,
        related_name='assets',
    )
    asset_code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=100)
    asset_type = models.CharField(max_length=20, choices=ASSET_TYPES)
    location = models.CharField(max_length=150, blank=True)
    condition = models.CharField(max_length=20, default='UNKNOWN')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['section', 'is_active'], name='rail_asset_section_active_idx'),
        ]

    def __str__(self):
        return f"{self.asset_code} - {self.name}"


class StaffSectionAssignment(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='section_assignments',
    )
    section = models.ForeignKey(
        RailwaySection,
        on_delete=models.CASCADE,
        related_name='staff_assignments',
    )
    is_available = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'section')

    def __str__(self):
        return f"{self.user.username} - {self.section.section_code}"


# 3. Train Schedule Model
class TrainSchedule(models.Model):

    train = models.ForeignKey(
        Train,
        on_delete=models.PROTECT,
        related_name='schedules'
    )

    section = models.ForeignKey(
        RailwaySection,
        on_delete=models.PROTECT,
        related_name='train_schedules'
    )

    start_time = models.DateTimeField()
    end_time = models.DateTimeField()

    direction = models.CharField(
        max_length=50,
        blank=True
    )

    class Meta:
        indexes = [
            models.Index(fields=['section', 'start_time', 'end_time'], name='rail_schedule_window_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F('start_time')),
                name='train_schedule_end_after_start',
            ),
        ]

    def clean(self):
        super().clean()
        if self.end_time and self.start_time and self.end_time <= self.start_time:
            raise ValidationError({'end_time': 'The schedule end time must be after its start time.'})

    def __str__(self):
        return f"{self.train} - {self.section}"


def validate_supporting_document(uploaded_file):
    if uploaded_file.size > 5 * 1024 * 1024:
        raise ValidationError('Supporting files must be 5 MB or smaller.')
    extension = uploaded_file.name.rsplit('.', 1)[-1].lower()
    if extension not in {'jpg', 'jpeg', 'png', 'pdf'}:
        raise ValidationError('Only JPG, PNG, and PDF supporting files are allowed.')
    uploaded_file.seek(0)
    header = uploaded_file.read(8)
    uploaded_file.seek(0)
    signatures = {
        'jpg': b'\xff\xd8\xff',
        'jpeg': b'\xff\xd8\xff',
        'png': b'\x89PNG\r\n\x1a\n',
        'pdf': b'%PDF-',
    }
    if not header.startswith(signatures[extension]):
        raise ValidationError('The supporting file content does not match its extension.')


# 4. Maintenance Request Model
class MaintenanceRequest(models.Model):

    WORK_TYPES = [
        ('TRACK_REPAIR', 'Track Repair'),
        ('SIGNAL', 'Signal Maintenance'),
        ('ELECTRICAL', 'Electrical Inspection'),
        ('TRACK_INSPECTION', 'Track Inspection'),
        ('OTHER', 'Other'),
    ]

    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('UNDER_REVIEW', 'Under Review'),
        ('AI_PLANNING', 'AI Planning'),
        ('AWAITING_APPROVAL', 'Awaiting Approval'),
        ('PLANNED', 'Planned'),
        ('SCHEDULED', 'Scheduled'),
        ('MAINTENANCE_IN_PROGRESS', 'Maintenance in Progress'),
        ('COMPLETED', 'Completed'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
    ]

    section = models.ForeignKey(
        RailwaySection,
        on_delete=models.PROTECT,
        related_name='maintenance_requests'
    )

    work_type = models.CharField(
        max_length=30,
        choices=WORK_TYPES
    )

    description = models.TextField()

    duration_minutes = models.PositiveIntegerField()

    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='MEDIUM'
    )

    preferred_start = models.DateTimeField(
        null=True,
        blank=True
    )
    requested_date = models.DateField(null=True, blank=True)
    asset = models.ForeignKey(
        RailwayAsset,
        on_delete=models.PROTECT,
        related_name='maintenance_requests',
        null=True,
        blank=True,
    )
    track_line = models.CharField(max_length=100, blank=True)
    workers_required = models.PositiveIntegerField(default=1)
    equipment_required = models.TextField(blank=True)
    safety_requirements = models.TextField(blank=True)
    supporting_document = models.FileField(
        upload_to='maintenance-support/%Y/%m/',
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'pdf']), validate_supporting_document],
        null=True,
        blank=True,
    )
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    work_delay_minutes = models.PositiveIntegerField(default=0)
    completion_details = models.TextField(blank=True)

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='PENDING'
    )

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='submitted_maintenance_requests',
        null=True,
        blank=True,
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_maintenance_requests',
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['status', 'section'], name='req_status_section_idx'),
            models.Index(fields=['priority', '-created_at'], name='req_priority_created_idx'),
        ]

    def clean(self):
        super().clean()
        if self.workers_required is not None and self.workers_required < 1:
            raise ValidationError({'workers_required': 'At least one worker is required.'})
        if self.asset and self.asset.section_id != self.section_id:
            raise ValidationError({'asset': 'The selected asset must belong to the selected railway section.'})
        if self.requested_date and self.preferred_start:
            from django.utils import timezone
            if timezone.localtime(self.preferred_start).date() != self.requested_date:
                raise ValidationError({
                    'preferred_start': 'Preferred start date must match the requested maintenance date.',
                })

    def __str__(self):
        return f"Request #{self.id} - {self.section}"


class BlockPlan(models.Model):

    STATUS_CHOICES = [
        ('PROPOSED', 'Proposed'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('RESCHEDULED', 'Rescheduled'),
        ('CANCELLED', 'Cancelled'),
        ('COMPLETED', 'Completed'),
    ]

    maintenance_request = models.ForeignKey(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name='block_plan'
    )

    start_time = models.DateTimeField()

    end_time = models.DateTimeField()

    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='PROPOSED'
    )

    decision_reason = models.TextField(blank=True)

    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='decided_block_plans',
        null=True,
        blank=True,
    )

    decided_at = models.DateTimeField(null=True, blank=True)
    reschedule_reason = models.TextField(blank=True)
    rescheduled_from = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='replacement_plans',
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return (
            f"Block Plan #{self.id} - "
            f"{self.maintenance_request.section}"
        )

    class Meta:
        ordering = ['start_time']
        indexes = [
            models.Index(fields=['status', 'start_time', 'end_time'], name='rail_plan_status_window_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F('start_time')),
                name='block_plan_end_after_start',
            ),
        ]

    def clean(self):
        super().clean()
        if self.end_time and self.start_time and self.end_time <= self.start_time:
            raise ValidationError({'end_time': 'Block plan end time must be after its start time.'})


class MaintenanceExecution(models.Model):
    STATUS_CHOICES = [
        ('NOT_STARTED', 'Not Started'),
        ('TEAM_ARRIVED', 'Team Arrived'),
        ('SAFETY_CHECKED', 'Safety Checks Completed'),
        ('IN_PROGRESS', 'Maintenance In Progress'),
        ('COMPLETED', 'Maintenance Completed'),
        ('INSPECTION_PENDING', 'Inspection Pending'),
        ('VERIFIED', 'Work Verified'),
        ('RELEASED', 'Block Released'),
    ]

    maintenance_request = models.OneToOneField(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name='execution',
    )
    status = models.CharField(
        max_length=24,
        choices=STATUS_CHOICES,
        default='NOT_STARTED',
    )
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='maintenance_execution_updates',
        null=True,
        blank=True,
    )
    inspected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='inspected_maintenance_executions',
        null=True,
        blank=True,
    )
    inspected_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='released_maintenance_executions',
        null=True,
        blank=True,
    )
    released_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Execution for Request #{self.maintenance_request_id}"


class MaintenanceProgressEvent(models.Model):
    execution = models.ForeignKey(
        MaintenanceExecution,
        on_delete=models.CASCADE,
        related_name='events',
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(
        max_length=24,
        choices=MaintenanceExecution.STATUS_CHOICES,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='maintenance_progress_events',
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']


def validate_maintenance_evidence(uploaded_file):
    max_size = 5 * 1024 * 1024
    if uploaded_file.size > max_size:
        raise ValidationError('Evidence files must be 5 MB or smaller.')

    extension = uploaded_file.name.rsplit('.', 1)[-1].lower()
    signatures = {
        'jpg': (b'\xff\xd8\xff',),
        'jpeg': (b'\xff\xd8\xff',),
        'png': (b'\x89PNG\r\n\x1a\n',),
        'pdf': (b'%PDF-',),
    }
    if extension not in signatures:
        raise ValidationError('Only JPG, PNG, and PDF evidence is allowed.')

    position = uploaded_file.tell()
    header = uploaded_file.read(8)
    uploaded_file.seek(position)
    if not any(header.startswith(signature) for signature in signatures[extension]):
        raise ValidationError('The file content does not match its extension.')


class MaintenanceEvidence(models.Model):
    EVIDENCE_TYPES = [
        ('BEFORE', 'Before Maintenance'),
        ('AFTER', 'After Maintenance'),
        ('INSPECTION', 'Inspection Document'),
        ('COMPLETION', 'Completion Report'),
    ]

    execution = models.ForeignKey(
        MaintenanceExecution,
        on_delete=models.CASCADE,
        related_name='evidence',
    )
    evidence_type = models.CharField(max_length=16, choices=EVIDENCE_TYPES)
    file = models.FileField(
        upload_to='maintenance-evidence/%Y/%m/',
        validators=[
            FileExtensionValidator(['jpg', 'jpeg', 'png', 'pdf']),
            validate_maintenance_evidence,
        ],
    )
    caption = models.CharField(max_length=250, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='maintenance_evidence_uploads',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_evidence_type_display()} - {self.execution}"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='railway_audit_events',
    )
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"{self.action}: {self.object_type} #{self.object_id}"


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='railway_notifications',
    )
    message = models.CharField(max_length=300)
    target_url = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['recipient', 'read_at', '-created_at'], name='rail_notify_recipient_read_idx'),
        ]

    def __str__(self):
        return f"Notification for {self.recipient_id}: {self.message}"


class LiveTrainSnapshot(models.Model):
    train_number = models.CharField(max_length=20, db_index=True)
    train_name = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=100, blank=True)
    is_stale = models.BooleanField(default=False)
    raw_data = models.JSONField(default=dict)
    fetched_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ['-fetched_at', '-id']
        indexes = [
            models.Index(fields=['train_number', '-fetched_at'], name='rail_live_train_fetched_idx'),
        ]

    def __str__(self):
        return f"Live status for train {self.train_number} at {self.fetched_at}"

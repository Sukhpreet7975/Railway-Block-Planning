from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator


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

    def __str__(self):
        return f"{self.section_code} - {self.name}"


# 2. Train Model
class Train(models.Model):

    train_number = models.CharField(max_length=20, unique=True)
    train_name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.train_number} - {self.train_name}"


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

    def __str__(self):
        return f"{self.train} - {self.section}"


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
        ('PLANNED', 'Planned'),
        ('COMPLETED', 'Completed'),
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

    status = models.CharField(
        max_length=15,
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

    def __str__(self):
        return f"Request #{self.id} - {self.section}"


class BlockPlan(models.Model):

    STATUS_CHOICES = [
        ('PROPOSED', 'Proposed'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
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

    def __str__(self):
        return f"Live status for train {self.train_number} at {self.fetched_at}"

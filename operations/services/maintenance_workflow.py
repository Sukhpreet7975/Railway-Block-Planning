from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from operations.models import MaintenanceProgressEvent
from operations.services.activity import (
    notify_request_participants,
    notify_roles,
    record_audit,
)


SUPERVISOR_TRANSITIONS = {
    'NOT_STARTED': 'TEAM_ARRIVED',
    'TEAM_ARRIVED': 'SAFETY_CHECKED',
    'SAFETY_CHECKED': 'IN_PROGRESS',
    'IN_PROGRESS': 'COMPLETED',
    'COMPLETED': 'INSPECTION_PENDING',
}


def transition_execution(execution, target_status, actor, note=''):
    expected_status = SUPERVISOR_TRANSITIONS.get(execution.status)
    if target_status != expected_status:
        raise ValidationError(
            'Maintenance progress must follow the required safety sequence.'
        )

    previous_status = execution.status
    now = timezone.now()

    if target_status == 'IN_PROGRESS':
        execution.actual_start = now
        maintenance_request = execution.maintenance_request
        maintenance_request.status = 'MAINTENANCE_IN_PROGRESS'
        maintenance_request.save(update_fields=['status'])
    elif target_status == 'COMPLETED':
        if not execution.actual_start:
            raise ValidationError(
                'Maintenance cannot be completed before it has started.'
            )
        execution.actual_end = now
    elif target_status == 'INSPECTION_PENDING' and not execution.actual_end:
        raise ValidationError(
            'Record the actual completion before requesting inspection.'
        )

    execution.status = target_status
    execution.notes = note.strip()
    execution.updated_by = actor
    execution.save(
        update_fields=[
            'status',
            'actual_start',
            'actual_end',
            'notes',
            'updated_by',
            'updated_at',
        ]
    )
    MaintenanceProgressEvent.objects.create(
        execution=execution,
        from_status=previous_status,
        to_status=target_status,
        actor=actor,
        note=note.strip(),
    )
    maintenance_request = execution.maintenance_request
    record_audit(
        actor,
        'maintenance_progress_changed',
        execution,
        {
            'from_status': previous_status,
            'to_status': target_status,
            'note': note.strip(),
        },
    )
    target_url = reverse(
        'maintenance_work',
        args=[maintenance_request.id],
    )
    notify_request_participants(
        maintenance_request,
        f'Maintenance request {maintenance_request.id} progressed to '
        f'{execution.get_status_display()}.',
        target_url,
        exclude_user=actor,
    )
    notify_roles(
        ('Operations Controller', 'Planner', 'Admin'),
        f'Maintenance request {maintenance_request.id} progressed to '
        f'{execution.get_status_display()}.',
        target_url,
        exclude_user=actor,
    )

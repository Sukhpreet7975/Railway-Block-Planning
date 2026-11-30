from django.contrib.auth import get_user_model
from django.db.models import Q

from operations.models import AuditLog, Notification


def record_audit(actor, action, instance, details=None):
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        object_type=instance._meta.label_lower,
        object_id=str(instance.pk),
        details=details or {},
    )


def notify_users(users, message, target_url=''):
    recipients = {
        user.pk: user
        for user in users
        if user and user.is_active
    }
    return Notification.objects.bulk_create(
        [
            Notification(
                recipient=user,
                message=message,
                target_url=target_url,
            )
            for user in recipients.values()
        ]
    )


def notify_roles(group_names, message, target_url='', exclude_user=None):
    User = get_user_model()
    users = User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(groups__name__in=group_names)
    ).distinct()
    if exclude_user is not None:
        users = users.exclude(pk=exclude_user.pk)
    return notify_users(users, message, target_url)


def notify_request_participants(
    maintenance_request,
    message,
    target_url='',
    exclude_user=None,
):
    users = [
        maintenance_request.submitted_by,
        maintenance_request.assigned_to,
    ]
    if exclude_user is not None:
        users = [
            user for user in users
            if user and user.pk != exclude_user.pk
        ]
    return notify_users(users, message, target_url)

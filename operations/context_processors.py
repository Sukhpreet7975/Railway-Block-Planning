from operations.decorators import (
    is_admin,
    is_controller,
    is_engineer,
    is_supervisor,
)
from operations.models import Notification


def user_roles(request):
    user = request.user
    admin = is_admin(user)
    controller = is_controller(user)
    engineer = is_engineer(user)
    supervisor = is_supervisor(user)
    unread_count = (
        Notification.objects.filter(
            recipient=user,
            read_at__isnull=True,
        ).count()
        if user.is_authenticated
        else 0
    )
    return {
        'user_roles': {
            'admin': admin,
            'controller': controller,
            'engineer': engineer,
            'supervisor': supervisor,
            'can_plan': admin or controller,
            'can_view_requests': admin or controller or engineer or supervisor,
            'can_view_live_status': admin or controller or engineer or supervisor,
            'can_suggest': admin or controller or engineer,
            'can_optimize': admin or controller,
            'unread_notifications': unread_count,
        }
    }

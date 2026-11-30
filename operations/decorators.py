from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


ROLE_GROUPS = {
    'admin': ('Admin',),
    'controller': ('Operations Controller', 'Planner'),
    'engineer': ('Maintenance Engineer',),
    'supervisor': ('Maintenance Supervisor',),
}


def has_role(user, role):
    if not user.is_authenticated:
        return False
    if role == 'admin' and user.is_superuser:
        return True
    return user.groups.filter(name__in=ROLE_GROUPS[role]).exists()


def is_admin(user):
    return has_role(user, 'admin')


def is_controller(user):
    return has_role(user, 'controller')


def is_engineer(user):
    return has_role(user, 'engineer')


def is_supervisor(user):
    return has_role(user, 'supervisor')


def is_planner_or_admin(user):
    return is_admin(user) or is_controller(user)


def is_maintenance_staff(user):
    return (
        is_admin(user)
        or is_controller(user)
        or is_engineer(user)
        or is_supervisor(user)
    )


def admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if is_admin(request.user):
            return view_func(request, *args, **kwargs)

        messages.error(
            request,
            'You do not have permission to perform this action.'
        )

        return redirect('dashboard')

    return wrapper


def planner_or_admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if is_planner_or_admin(request.user):
            return view_func(request, *args, **kwargs)

        messages.error(
            request,
            'You do not have permission to access this page.'
        )

        return redirect('dashboard')

    return wrapper


def maintenance_staff_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if is_maintenance_staff(request.user):
            return view_func(request, *args, **kwargs)

        messages.error(
            request,
            'You do not have permission to access this page.'
        )
        return redirect('dashboard')

    return wrapper
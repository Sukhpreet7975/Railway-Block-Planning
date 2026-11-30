from datetime import date, datetime, time, timedelta
import ipaddress
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .services.railway_engine import get_live_train_status
from .decorators import (
    admin_required,
    is_admin,
    is_controller,
    is_engineer,
    is_supervisor,
    maintenance_staff_required,
    planner_or_admin_required,
)
from .forms import (
    MaintenanceRequestForm,
    MaintenanceRequestAdminForm,
    MaintenanceEvidenceForm,
    MaintenanceProgressForm,
    RejectBlockPlanForm,
    RescheduleBlockPlanForm,
    RailwayZoneForm,
    RailwayDivisionForm,
    RailwayStationForm,
    RailwayAssetForm,
    STAFF_ROLE_CHOICES,
    RailwaySectionForm,
    StaffSignupForm,
    StaffUserCreateForm,
    StaffUserUpdateForm,
    SelectedUserPasswordResetForm,
    TrainForm,
    TrainScheduleForm,
)
from .models import (
    AuditLog,
    BlockPlan,
    MaintenanceEvidence,
    MaintenanceExecution,
    MaintenanceRequest,
    MaintenanceProgressEvent,
    Notification,
    LiveTrainSnapshot,
    RailwaySection,
    RailwayZone,
    RailwayDivision,
    RailwayStation,
    RailwayAsset,
    Train,
    TrainSchedule,
)
from .services.analytics import get_dashboard_analytics
from .services.block_planner import generate_block_recommendations
from .services.multi_request_optimizer import optimize_multiple_requests
from .services.maintenance_workflow import (
    SUPERVISOR_TRANSITIONS,
    transition_execution,
)
from .services.activity import (
    notify_users,
    notify_request_participants,
    notify_roles,
    record_audit,
)

User = get_user_model()


def demo_login_allowed(request):
    if not getattr(settings, 'DEMO_LOGIN_ENABLED', False):
        return False
    try:
        return ipaddress.ip_address(request.META.get('REMOTE_ADDR', '')).is_loopback
    except ValueError:
        return False


class ProjectLoginView(LoginView):
    template_name = 'registration/login.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['demo_login_available'] = demo_login_allowed(self.request)
        context['staff_form'] = StaffSignupForm()
        return context


def staff_signup(request):
    if request.method == 'POST':
        form = StaffSignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, 'Staff account created. You are now signed in.')
            return redirect('dashboard')
    else:
        form = StaffSignupForm()

    return render(
        request,
        'registration/login.html',
        {
            'staff_form': form,
            'staff_signup_active': True,
            'demo_login_available': demo_login_allowed(request),
            'next': request.GET.get('next', ''),
        },
    )


@require_POST
def demo_role_login(request, role):
    if not demo_login_allowed(request):
        return HttpResponseForbidden('Development demo login is only available locally.')
    if role not in ('admin', 'staff'):
        raise Http404

    username = 'Admin' if role == 'admin' else 'Rahul'
    legacy_username = 'demo_admin' if role == 'admin' else 'demo_staff'
    group_name = 'Admin' if role == 'admin' else 'Maintenance Engineer'
    first_name = 'Admin' if role == 'admin' else 'Rahul'

    with transaction.atomic():
        user = User.objects.select_for_update().filter(username=username).first()
        if user is None:
            user = User.objects.select_for_update().filter(
                username=legacy_username
            ).first()

        if user is not None and User.objects.filter(
            username__iexact=username
        ).exclude(pk=user.pk).exists():
            messages.error(
                request,
                f'The username {username} is already in use; the demo account was not changed.',
            )
            return redirect('login')

        if user is None:
            password = secrets.token_urlsafe(32)
            if role == 'admin':
                user = User.objects.create_superuser(
                    username=username,
                    email='',
                    password=password,
                    first_name=first_name,
                )
            else:
                user = User.objects.create_user(
                    username=username,
                    email='',
                    password=password,
                    first_name=first_name,
                )
        elif (
            not user.is_active
            or (role == 'admin' and not user.is_superuser)
            or (
                role == 'staff'
                and (
                    user.is_superuser
                    or not user.groups.filter(name=group_name).exists()
                )
            )
        ):
            messages.error(
                request,
                'The reserved demo account name is already assigned to another account.',
            )
            return redirect('login')

        if user.username != username or user.first_name != first_name:
            user.username = username
            user.first_name = first_name
            user.save(update_fields=['username', 'first_name'])
        Group.objects.get_or_create(name=group_name)[0].user_set.add(user)

    auth_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    account_label = 'Admin' if role == 'admin' else 'Rahul (Maintenance Engineer)'
    messages.info(
        request,
        f'Signed in as {account_label}.',
        extra_tags='auto-dismiss',
    )
    return redirect('dashboard')


def can_access_maintenance_request(user, maintenance_request):
    return (
        is_admin(user)
        or is_controller(user)
        or (
            is_engineer(user)
            and maintenance_request.submitted_by_id == user.id
        )
        or (
            is_supervisor(user)
            and maintenance_request.assigned_to_id == user.id
        )
    )


# ============================================================
# Helper functions
# ============================================================
@maintenance_staff_required
def live_train_status(request):
    result = None
    train_number = ""
    train_name = ""

    if request.method == "GET":
        train_number = request.GET.get("train_number", "").strip()
        train_name = request.GET.get("train_name", "").strip()

        if train_number:
            if not train_number.isdigit() or len(train_number) != 5:
                result = {
                    "success": False,
                    "message": "Please enter a valid 5-digit train number."
                }
            else:
                result = get_live_train_status(train_number)
        elif train_name:
            matching_trains = Train.objects.filter(
                train_name__icontains=train_name
            ).order_by("train_number")[:5]
            if not matching_trains:
                result = {
                    "success": False,
                    "message": "No registered train matched that train name.",
                }
            else:
                live_results = [
                    get_live_train_status(train.train_number)
                    for train in matching_trains
                ]
                result = {
                    "success": True,
                    "multiple": True,
                    "matches": [
                        {
                            "train_number": train.train_number,
                            "train_name": train.train_name,
                            "live": live_result,
                        }
                        for train, live_result in zip(matching_trains, live_results)
                    ],
                }

    return render(
        request,
        "operations/live_train_status.html",
        {
            "result": result,
            "train_number": train_number,
            "train_name": train_name,
        }
    )


@maintenance_staff_required
def notification_list(request):
    notifications = Notification.objects.filter(
        recipient=request.user,
    )
    return render(
        request,
        'operations/notification_list.html',
        {'notifications': notifications},
    )


@maintenance_staff_required
@require_POST
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user,
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
    return redirect('notification_list')


@admin_required
def audit_log_list(request):
    audit_entries = AuditLog.objects.select_related('actor').all()[:500]
    return render(
        request,
        'operations/audit_log_list.html',
        {'audit_entries': audit_entries},
    )


@admin_required
def user_management_list(request):
    users = User.objects.prefetch_related('groups').order_by('username')
    search = request.GET.get('q', '').strip()
    selected_role = request.GET.get('role', '').strip()

    if search:
        users = users.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
        )
    if selected_role in dict(STAFF_ROLE_CHOICES):
        users = users.filter(groups__name=selected_role).distinct()

    return render(
        request,
        'operations/user_management_list.html',
        {
            'managed_users': users,
            'search': search,
            'selected_role': selected_role,
            'role_choices': STAFF_ROLE_CHOICES,
        },
    )


@admin_required
def user_management_create(request):
    form = StaffUserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        managed_user = form.save()
        record_audit(
            request.user,
            'user_created',
            managed_user,
            {'role': form.cleaned_data['role']},
        )
        messages.success(request, 'User account created successfully.')
        return redirect('user_management_list')

    return render(
        request,
        'operations/user_management_form.html',
        {'form': form, 'page_title': 'Create User Account'},
    )


@admin_required
def user_management_update(request, user_id):
    managed_user = get_object_or_404(User, id=user_id)
    form = StaffUserUpdateForm(
        request.POST or None,
        instance=managed_user,
    )
    if request.method == 'POST' and form.is_valid():
        managed_user = form.save()
        record_audit(
            request.user,
            'user_updated',
            managed_user,
            {
                'role': form.cleaned_data['role'],
                'is_active': managed_user.is_active,
            },
        )
        notify_users(
            [managed_user],
            'Your Railway Block Planning account permissions were updated.',
            reverse('dashboard'),
        )
        messages.success(request, 'User account updated successfully.')
        return redirect('user_management_list')

    return render(
        request,
        'operations/user_management_form.html',
        {
            'form': form,
            'page_title': f'Edit User: {managed_user.username}',
            'managed_user': managed_user,
        },
    )


@admin_required
@require_POST
def send_user_password_reset(request, user_id):
    managed_user = get_object_or_404(User, id=user_id)
    if not managed_user.is_active or not managed_user.email:
        messages.error(
            request,
            'Password reset requires an active account with an email address.',
        )
        return redirect('user_management_list')

    reset_form = SelectedUserPasswordResetForm(
        managed_user,
        {'email': managed_user.email},
    )
    if not reset_form.is_valid():
        messages.error(request, 'A password reset email could not be prepared.')
        return redirect('user_management_list')

    reset_form.save(
        request=request,
        use_https=request.is_secure(),
        from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
        email_template_name='registration/admin_password_reset_email.html',
        subject_template_name='registration/admin_password_reset_subject.txt',
    )
    record_audit(
        request.user,
        'password_reset_link_sent',
        managed_user,
        {'email': managed_user.email},
    )
    messages.success(
        request,
        f'A password reset link was sent to {managed_user.email}.',
    )
    return redirect('user_management_list')

@maintenance_staff_required
def maintenance_work(request, request_id):
    maintenance_request = get_object_or_404(
        MaintenanceRequest.objects.select_related(
            'section',
            'assigned_to',
            'submitted_by',
        ),
        id=request_id,
    )
    if not can_access_maintenance_request(request.user, maintenance_request):
        messages.error(request, 'You cannot access this maintenance work.')
        return redirect('dashboard')

    execution = (
        MaintenanceExecution.objects.select_related(
            'updated_by',
            'inspected_by',
            'released_by',
        )
        .prefetch_related('events__actor', 'evidence__uploaded_by')
        .filter(maintenance_request=maintenance_request)
        .first()
    )
    if execution is None:
        messages.info(request, 'Work tracking begins after a block plan is approved.')
        return redirect('block_plan_list')

    approved_plan = BlockPlan.objects.filter(
        maintenance_request=maintenance_request,
        status='APPROVED',
    ).order_by('start_time').first()
    can_update = (
        is_supervisor(request.user)
        and maintenance_request.assigned_to_id == request.user.id
        and approved_plan is not None
        and execution.status in SUPERVISOR_TRANSITIONS
    )
    can_upload_evidence = (
        is_admin(request.user)
        or is_controller(request.user)
        or (
            is_engineer(request.user)
            and maintenance_request.submitted_by_id == request.user.id
        )
        or (
            is_supervisor(request.user)
            and maintenance_request.assigned_to_id == request.user.id
        )
    )

    if request.method == 'POST':
        if not can_update:
            messages.error(
                request,
                'Only the assigned supervisor can update this work at its current stage.',
            )
            return redirect('maintenance_work', request_id=request_id)

        next_status = SUPERVISOR_TRANSITIONS.get(execution.status)
        form = MaintenanceProgressForm(
            request.POST,
            allowed_statuses=[next_status] if next_status else [],
        )
        if form.is_valid():
            try:
                with transaction.atomic():
                    locked_execution = get_object_or_404(
                        MaintenanceExecution.objects.select_for_update(),
                        id=execution.id,
                    )
                    transition_execution(
                        locked_execution,
                        form.cleaned_data['to_status'],
                        request.user,
                        form.cleaned_data['note'],
                    )
            except ValidationError as error:
                messages.error(request, error.messages[0])
            else:
                messages.success(request, 'Maintenance progress was recorded.')
                return redirect('maintenance_work', request_id=request_id)
    else:
        next_status = SUPERVISOR_TRANSITIONS.get(execution.status)
        form = MaintenanceProgressForm(
            allowed_statuses=[next_status] if next_status else [],
        )

    can_verify = (
        (is_admin(request.user) or is_controller(request.user))
        and execution.status == 'INSPECTION_PENDING'
    )
    can_release = is_admin(request.user) and execution.status == 'VERIFIED'

    return render(
        request,
        'operations/maintenance_work.html',
        {
            'maintenance_request': maintenance_request,
            'execution': execution,
            'approved_plan': approved_plan,
            'progress_form': form,
            'event_history': execution.events.select_related('actor').all(),
            'evidence': execution.evidence.select_related('uploaded_by').all(),
            'evidence_form': MaintenanceEvidenceForm(),
            'can_update': can_update,
            'can_upload_evidence': can_upload_evidence,
            'can_verify': can_verify,
            'can_release': can_release,
        },
    )


@maintenance_staff_required
@require_POST
def upload_maintenance_evidence(request, request_id):
    maintenance_request = get_object_or_404(
        MaintenanceRequest.objects.select_related('assigned_to', 'submitted_by'),
        id=request_id,
    )
    if not can_access_maintenance_request(request.user, maintenance_request):
        messages.error(request, 'You cannot upload evidence for this request.')
        return redirect('dashboard')

    execution = get_object_or_404(
        MaintenanceExecution,
        maintenance_request=maintenance_request,
    )
    if execution.status == 'RELEASED':
        messages.error(request, 'Evidence cannot be changed after formal release.')
        return redirect('maintenance_work', request_id=request_id)

    form = MaintenanceEvidenceForm(request.POST, request.FILES)
    if form.is_valid():
        evidence = form.save(commit=False)
        evidence.execution = execution
        evidence.uploaded_by = request.user
        evidence.save()
        record_audit(
            request.user,
            'maintenance_evidence_uploaded',
            evidence,
            {'evidence_type': evidence.evidence_type},
        )
        notify_roles(
            ('Operations Controller', 'Planner', 'Admin'),
            f'Evidence was uploaded for maintenance request {request_id}.',
            reverse('maintenance_work', args=[request_id]),
            exclude_user=request.user,
        )
        messages.success(request, 'Maintenance evidence uploaded.')
    else:
        messages.error(request, 'Upload rejected. Check file type and size.')
    return redirect('maintenance_work', request_id=request_id)


@planner_or_admin_required
@require_POST
def verify_maintenance_work(request, request_id):
    with transaction.atomic():
        execution = get_object_or_404(
            MaintenanceExecution.objects.select_for_update().select_related(
                'maintenance_request'
            ),
            maintenance_request_id=request_id,
        )
        if execution.status != 'INSPECTION_PENDING':
            messages.error(
                request,
                'Only work awaiting inspection can be verified.',
            )
            return redirect('maintenance_work', request_id=request_id)

        has_completion_evidence = execution.evidence.filter(
            evidence_type__in=['AFTER', 'COMPLETION'],
        ).exists()
        has_inspection_evidence = execution.evidence.filter(
            evidence_type='INSPECTION',
        ).exists()
        if not has_completion_evidence or not has_inspection_evidence:
            messages.error(
                request,
                'Upload after-work/completion evidence and an inspection document before verification.',
            )
            return redirect('maintenance_work', request_id=request_id)

        previous_status = execution.status
        execution.status = 'VERIFIED'
        execution.inspected_by = request.user
        execution.inspected_at = timezone.now()
        execution.updated_by = request.user
        execution.save(
            update_fields=[
                'status',
                'inspected_by',
                'inspected_at',
                'updated_by',
                'updated_at',
            ]
        )
        MaintenanceProgressEvent.objects.create(
            execution=execution,
            from_status=previous_status,
            to_status='VERIFIED',
            actor=request.user,
            note='Inspection and evidence verified.',
        )
        record_audit(
            request.user,
            'maintenance_work_verified',
            execution,
        )
        notify_request_participants(
            execution.maintenance_request,
            f'Maintenance request {request_id} passed inspection.',
            reverse('maintenance_work', args=[request_id]),
            exclude_user=request.user,
        )
    messages.success(request, 'Maintenance work has been verified.')
    return redirect('maintenance_work', request_id=request_id)


@admin_required
@require_POST
def release_maintenance_block(request, request_id):
    with transaction.atomic():
        execution = get_object_or_404(
            MaintenanceExecution.objects.select_for_update().select_related(
                'maintenance_request'
            ),
            maintenance_request_id=request_id,
        )
        if execution.status != 'VERIFIED':
            messages.error(
                request,
                'Only verified maintenance work can be formally released.',
            )
            return redirect('maintenance_work', request_id=request_id)

        approved_plan = get_object_or_404(
            BlockPlan.objects.select_for_update(),
            maintenance_request=execution.maintenance_request,
            status='APPROVED',
        )
        previous_status = execution.status
        now = timezone.now()
        execution.status = 'RELEASED'
        execution.released_by = request.user
        execution.released_at = now
        execution.updated_by = request.user
        execution.save(
            update_fields=[
                'status',
                'released_by',
                'released_at',
                'updated_by',
                'updated_at',
            ]
        )
        MaintenanceProgressEvent.objects.create(
            execution=execution,
            from_status=previous_status,
            to_status='RELEASED',
            actor=request.user,
            note='Formal block release recorded by an administrator.',
        )
        approved_plan.status = 'COMPLETED'
        approved_plan.save(update_fields=['status'])
        maintenance_request = execution.maintenance_request
        maintenance_request.status = 'COMPLETED'
        maintenance_request.save(update_fields=['status'])
        record_audit(
            request.user,
            'maintenance_block_released',
            execution,
        )
        notify_request_participants(
            maintenance_request,
            f'Maintenance request {request_id} was formally released and completed.',
            reverse('maintenance_work', args=[request_id]),
            exclude_user=request.user,
        )

    messages.success(
        request,
        'Block formally released; the maintenance request is completed.',
    )
    return redirect('maintenance_work', request_id=request_id)


@maintenance_staff_required
def download_maintenance_evidence(request, evidence_id):
    evidence = get_object_or_404(
        MaintenanceEvidence.objects.select_related(
            'execution__maintenance_request__submitted_by',
            'execution__maintenance_request__assigned_to',
        ),
        id=evidence_id,
    )
    maintenance_request = evidence.execution.maintenance_request
    if not can_access_maintenance_request(request.user, maintenance_request):
        messages.error(request, 'You cannot access this evidence.')
        return redirect('dashboard')

    return FileResponse(
        evidence.file.open('rb'),
        as_attachment=True,
        filename=evidence.file.name.rsplit('/', 1)[-1],
    )


def get_candidate_times(candidate):
    """Support both recommendation key formats used by earlier versions."""
    start_time = candidate.get("start_time", candidate.get("start"))
    end_time = candidate.get("end_time", candidate.get("end"))
    return start_time, end_time


def candidate_has_conflict(
    maintenance_request,
    start_time,
    end_time,
    exclude_plan_id=None,
):
    """Check a proposed slot against train schedules and active block plans."""
    if not start_time or not end_time or end_time <= start_time:
        return "The selected time slot is invalid."

    train_conflict = TrainSchedule.objects.filter(
        section=maintenance_request.section,
        start_time__lt=end_time,
        end_time__gt=start_time,
    ).exists()

    if train_conflict:
        return "The selected time slot conflicts with a train schedule."

    active_plans = BlockPlan.objects.filter(
        maintenance_request__section=maintenance_request.section,
        status__in=["PROPOSED", "APPROVED"],
        start_time__lt=end_time,
        end_time__gt=start_time,
    )
    if exclude_plan_id is not None:
        active_plans = active_plans.exclude(id=exclude_plan_id)
    active_plan_conflict = active_plans.exists()

    if active_plan_conflict:
        return "The selected time slot conflicts with an existing block plan."

    already_active = BlockPlan.objects.filter(
        maintenance_request=maintenance_request,
        status__in=["PROPOSED", "APPROVED"],
    )
    if exclude_plan_id is not None:
        already_active = already_active.exclude(id=exclude_plan_id)
    already_has_active_plan = already_active.exists()

    if already_has_active_plan:
        return "This maintenance request already has an active block plan."

    expected_minutes = maintenance_request.duration_minutes
    actual_minutes = int((end_time - start_time).total_seconds() // 60)

    if actual_minutes != expected_minutes:
        return "The selected slot duration does not match the maintenance request."

    return None


# ============================================================
# 1. HOME PAGE / DASHBOARD
# ============================================================

def public_home(request):
    """Display the public landing page."""
    return render(request, 'operations/public_home.html')


@maintenance_staff_required
def home(request):
    """Display the main dashboard with live database analytics."""

    planning_date = timezone.localdate()

    if is_controller(request.user) and not is_admin(request.user):
        day_start = timezone.make_aware(
            datetime.combine(planning_date, time.min)
        )
        day_end = day_start + timedelta(days=1)
        movements = TrainSchedule.objects.filter(
            start_time__lt=day_end,
            end_time__gt=day_start,
        ).select_related(
            "train",
            "section",
        ).order_by("start_time")
        block_plans = BlockPlan.objects.filter(
            status__in=["PROPOSED", "APPROVED"],
            start_time__lt=day_end,
            end_time__gt=day_start,
        ).select_related(
            "maintenance_request",
            "maintenance_request__section",
        ).order_by("start_time")

        now = timezone.now()
        recent_snapshots = LiveTrainSnapshot.objects.filter(
            fetched_at__gte=now - timedelta(hours=6)
        ).order_by("-fetched_at")
        snapshot_by_train = {}
        for snapshot in recent_snapshots:
            snapshot_by_train.setdefault(snapshot.train_number, snapshot)
        delayed_trains = 0
        running_trains = 0
        for snapshot in snapshot_by_train.values():
            raw = snapshot.raw_data if isinstance(snapshot.raw_data, dict) else {}
            status_text = str(raw.get("status") or snapshot.status).lower()
            if "run" in status_text:
                running_trains += 1
            delay = raw.get("delay")
            delay_minutes = (
                delay.get("minutes", 0)
                if isinstance(delay, dict)
                else delay
            )
            try:
                if int(delay_minutes or 0) >= 30:
                    delayed_trains += 1
            except (TypeError, ValueError):
                pass
        approaching_movements = movements.filter(
            start_time__gte=now,
            start_time__lte=now + timedelta(hours=2),
        ).count()
        active_blocks_count = block_plans.filter(
            status="APPROVED",
            start_time__lte=now,
            end_time__gt=now,
        ).count()

        return render(
            request,
            "operations/controller_dashboard.html",
            {
                "planning_date": planning_date,
                "total_trains": Train.objects.count(),
                "scheduled_trains": movements.values(
                    "train_id"
                ).distinct().count(),
                "scheduled_movements": movements.count(),
                "pending_requests": MaintenanceRequest.objects.filter(
                    status="PENDING"
                ).count(),
                "proposed_blocks": block_plans.filter(
                    status="PROPOSED"
                ).count(),
                "approved_blocks": block_plans.filter(
                    status="APPROVED"
                ).count(),
                "running_trains": running_trains,
                "delayed_trains": delayed_trains,
                "approaching_maintenance_sections": approaching_movements,
                "active_blocks_now": active_blocks_count,
                "movements": movements[:50],
                "block_plans": block_plans,
            },
        )

    if not (is_admin(request.user) or is_controller(request.user)):
        if is_engineer(request.user):
            requests = MaintenanceRequest.objects.filter(
                submitted_by=request.user
            )
            role_label = "Maintenance Engineer"
        elif is_supervisor(request.user):
            requests = MaintenanceRequest.objects.filter(
                assigned_to=request.user
            )
            role_label = "Maintenance Supervisor"
        else:
            requests = MaintenanceRequest.objects.none()
            role_label = "Staff"

        return render(
            request,
            "operations/staff_dashboard.html",
            {
                "role_label": role_label,
                "can_submit": is_engineer(request.user),
                "maintenance_requests": requests.select_related(
                    "section"
                ).order_by("-created_at")[:10],
                "total_requests": requests.count(),
                "pending_requests": requests.filter(
                    status="PENDING"
                ).count(),
                "planned_requests": requests.filter(
                    status="PLANNED"
                ).count(),
                "completed_requests": requests.filter(
                    status="COMPLETED"
                ).count(),
                "approved_requests": requests.filter(
                    status__in=["PLANNED", "SCHEDULED", "MAINTENANCE_IN_PROGRESS", "COMPLETED"]
                ).count(),
                "rejected_requests": requests.filter(
                    status="REJECTED"
                ).count(),
                "scheduled_requests": requests.filter(
                    status__in=["SCHEDULED", "MAINTENANCE_IN_PROGRESS"]
                ).count(),
                "assigned_sections": requests.values(
                    "section_id"
                ).distinct().count(),
                "today_scheduled_requests": (
                    requests.filter(
                        block_plan__status="APPROVED",
                        block_plan__start_time__date=timezone.localdate(),
                    ).distinct().count()
                    if is_supervisor(request.user)
                    else 0
                ),
                "in_progress_requests": (
                    requests.filter(status="MAINTENANCE_IN_PROGRESS").count()
                    if is_supervisor(request.user)
                    else 0
                ),
            },
        )

    sections = RailwaySection.objects.all().order_by("id")

    maintenance_requests = (
        MaintenanceRequest.objects.select_related("section")
        .order_by("-created_at")[:5]
    )

    context = {
        "total_assets": RailwaySection.objects.filter(is_active=True).count(),
        "total_trains": Train.objects.count(),
        "pending_requests": MaintenanceRequest.objects.filter(
            status="PENDING"
        ).count(),
        "ai_status": "active",
        "sections": sections,
        "maintenance_requests": maintenance_requests,
        "planning_date": planning_date,
    }

    # Add calculated availability, block-plan counts and chart data.
    context.update(get_dashboard_analytics(planning_date))

    return render(request, "operations/dashboard.html", context)


# ============================================================
# 2. ABOUT PAGE
# ============================================================

def about(request):
    return render(
        request,
        'operations/about.html'
    )


def contact(request):
    return render(request, 'operations/contact.html')


# ============================================================
# 3. DASHBOARD PAGE
# ============================================================

@maintenance_staff_required
def dashboard(request):
    return home(request)


# ============================================================
# 4. RAILWAY SECTION CRUD OPERATIONS
# ============================================================

@planner_or_admin_required
def section_list(request):
    search = request.GET.get("q", "").strip()
    sections = RailwaySection.objects.select_related("zone", "division").all().order_by("section_code")
    if search:
        sections = sections.filter(
            Q(section_code__icontains=search)
            | Q(name__icontains=search)
            | Q(from_station__icontains=search)
            | Q(to_station__icontains=search)
        )
    sections = Paginator(sections, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "operations/section_list.html",
        {"sections": sections, "search": search},
    )


@admin_required
def section_create(request):
    if request.method == "POST":
        form = RailwaySectionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Railway section added successfully!")
            return redirect("section_list")
    else:
        form = RailwaySectionForm()

    return render(
        request,
        "operations/section_form.html",
        {"form": form, "title": "Add Railway Section"},
    )


@admin_required
def section_update(request, section_id):
    section = get_object_or_404(RailwaySection, id=section_id)

    if request.method == "POST":
        form = RailwaySectionForm(request.POST, instance=section)
        if form.is_valid():
            form.save()
            messages.success(request, "Railway section updated successfully!")
            return redirect("section_list")
    else:
        form = RailwaySectionForm(instance=section)

    return render(
        request,
        "operations/section_form.html",
        {"form": form, "title": "Update Railway Section"},
    )


@planner_or_admin_required
def railway_data(request):
    return render(
        request,
        "operations/railway_data.html",
        {
            "zones": RailwayZone.objects.prefetch_related("divisions").order_by("code"),
            "stations": RailwayStation.objects.select_related("division", "division__zone").order_by("code"),
            "divisions": RailwayDivision.objects.select_related("zone").order_by("zone__code", "code"),
        },
    )


@admin_required
@require_POST
def railway_zone_create(request):
    form = RailwayZoneForm(request.POST)
    if form.is_valid():
        zone = form.save()
        record_audit(request.user, "railway_zone_created", zone)
        messages.success(request, "Railway zone created.")
    else:
        messages.error(request, "Railway zone data is invalid.")
    return redirect("railway_data")


@admin_required
@require_POST
def railway_division_create(request):
    form = RailwayDivisionForm(request.POST)
    if form.is_valid():
        division = form.save()
        record_audit(request.user, "railway_division_created", division)
        messages.success(request, "Railway division created.")
    else:
        messages.error(request, "Railway division data is invalid.")
    return redirect("railway_data")


@admin_required
@require_POST
def railway_station_create(request):
    form = RailwayStationForm(request.POST)
    if form.is_valid():
        station = form.save()
        record_audit(request.user, "railway_station_created", station)
        messages.success(request, "Railway station created.")
    else:
        messages.error(request, "Railway station data is invalid.")
    return redirect("railway_data")


@admin_required
def section_delete(request, section_id):
    section = get_object_or_404(RailwaySection, id=section_id)

    if request.method == "POST":
        try:
            section.delete()
            messages.success(request, "Railway section deleted successfully!")
        except ProtectedError:
            messages.error(
                request,
                "Cannot delete this section because it has related records.",
            )
        return redirect("section_list")

    return render(
        request,
        "operations/section_confirm_delete.html",
        {"section": section},
    )


@planner_or_admin_required
def assets(request):
    search = request.GET.get("q", "").strip()
    assets = RailwayAsset.objects.select_related("section").order_by("asset_code")
    if search:
        assets = assets.filter(
            Q(asset_code__icontains=search)
            | Q(name__icontains=search)
            | Q(location__icontains=search)
        )
    assets = Paginator(assets, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "operations/asset_list.html",
        {"assets": assets, "search": search},
    )


@admin_required
def asset_create(request):
    form = RailwayAssetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        asset = form.save()
        record_audit(request.user, "railway_asset_created", asset)
        messages.success(request, "Railway asset added successfully.")
        return redirect("assets")
    return render(request, "operations/generic_form.html", {
        "form": form,
        "page_title": "Add Railway Asset",
        "cancel_url": reverse("assets"),
    })


@admin_required
def asset_update(request, asset_id):
    asset = get_object_or_404(RailwayAsset, id=asset_id)
    form = RailwayAssetForm(request.POST or None, instance=asset)
    if request.method == "POST" and form.is_valid():
        asset = form.save()
        record_audit(request.user, "railway_asset_updated", asset)
        messages.success(request, "Railway asset updated successfully.")
        return redirect("assets")
    return render(request, "operations/generic_form.html", {
        "form": form,
        "page_title": f"Edit Railway Asset: {asset.asset_code}",
        "cancel_url": reverse("assets"),
    })


@admin_required
@require_POST
def asset_delete(request, asset_id):
    asset = get_object_or_404(RailwayAsset, id=asset_id)
    try:
        record_audit(request.user, "railway_asset_deleted", asset)
        asset.delete()
        messages.success(request, "Railway asset deleted successfully.")
    except ProtectedError:
        messages.error(request, "Cannot delete an asset referenced by maintenance records.")
    return redirect("assets")


# ============================================================
# 5. TRAIN MANAGEMENT
# ============================================================

@planner_or_admin_required
def train_list(request):
    search = request.GET.get("q", "").strip()
    trains = Train.objects.all().order_by("id")
    if search:
        trains = trains.filter(
            Q(train_number__icontains=search)
            | Q(train_name__icontains=search)
        )
    trains = Paginator(trains, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "operations/train_list.html",
        {"trains": trains},
    )


@admin_required
def train_create(request):
    if request.method == "POST":
        form = TrainForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Train added successfully!")
            return redirect("train_list")
    else:
        form = TrainForm()

    return render(
        request,
        "operations/train_form.html",
        {"form": form, "page_title": "Add Train"},
    )


@admin_required
def train_update(request, train_id):
    train = get_object_or_404(Train, id=train_id)

    if request.method == "POST":
        form = TrainForm(request.POST, instance=train)
        if form.is_valid():
            form.save()
            messages.success(request, "Train updated successfully!")
            return redirect("train_list")
    else:
        form = TrainForm(instance=train)

    return render(
        request,
        "operations/train_form.html",
        {"form": form, "page_title": "Edit Train"},
    )


@admin_required
def train_delete(request, train_id):
    train = get_object_or_404(Train, id=train_id)

    if request.method == "POST":
        try:
            train.delete()
            messages.success(request, "Train deleted successfully!")
        except ProtectedError:
            messages.error(
                request,
                "This train cannot be deleted because it has existing schedules.",
            )
        return redirect("train_list")

    return render(
        request,
        "operations/train_confirm_delete.html",
        {"train": train},
    )


# ============================================================
# 6. TRAIN SCHEDULE CRUD
# ============================================================

@planner_or_admin_required
def train_schedule_list(request):
    search = request.GET.get("q", "").strip()
    schedules = TrainSchedule.objects.select_related(
        "train", "section"
    ).order_by("start_time")
    if search:
        schedules = schedules.filter(
            Q(train__train_number__icontains=search)
            | Q(train__train_name__icontains=search)
            | Q(section__section_code__icontains=search)
        )
    schedules = Paginator(schedules, 25).get_page(request.GET.get("page"))

    return render(
        request,
        "operations/train_schedule_list.html",
        {"schedules": schedules, "search": search},
    )


@admin_required
def train_schedule_create(request):
    if request.method == "POST":
        form = TrainScheduleForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Train schedule added successfully!")
            return redirect("train_schedule_list")
    else:
        form = TrainScheduleForm()

    return render(
        request,
        "operations/train_schedule_form.html",
        {"form": form, "page_title": "Add Train Schedule"},
    )


@admin_required
def train_schedule_update(request, schedule_id):
    schedule = get_object_or_404(TrainSchedule, id=schedule_id)

    if request.method == "POST":
        form = TrainScheduleForm(request.POST, instance=schedule)
        if form.is_valid():
            form.save()
            messages.success(request, "Train schedule updated successfully!")
            return redirect("train_schedule_list")
    else:
        form = TrainScheduleForm(instance=schedule)

    return render(
        request,
        "operations/train_schedule_form.html",
        {"form": form, "page_title": "Edit Train Schedule"},
    )


@admin_required
def train_schedule_delete(request, schedule_id):
    schedule = get_object_or_404(TrainSchedule, id=schedule_id)

    if request.method == "POST":
        schedule.delete()
        messages.success(request, "Train schedule deleted successfully!")
        return redirect("train_schedule_list")

    return render(
        request,
        "operations/train_schedule_confirm_delete.html",
        {"schedule": schedule},
    )


# ============================================================
# 7. MAINTENANCE REQUEST CRUD
# ============================================================

@maintenance_staff_required
def maintenance_request_list(request):
    search = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    maintenance_requests = MaintenanceRequest.objects.select_related(
        "section", "submitted_by", "assigned_to", "asset"
    ).order_by("-created_at")
    if search:
        maintenance_requests = maintenance_requests.filter(
            Q(description__icontains=search)
            | Q(section__section_code__icontains=search)
            | Q(section__name__icontains=search)
        )
    if selected_status in dict(MaintenanceRequest.STATUS_CHOICES):
        maintenance_requests = maintenance_requests.filter(status=selected_status)

    if not (is_admin(request.user) or is_controller(request.user)):
        if is_engineer(request.user):
            maintenance_requests = maintenance_requests.filter(
                submitted_by=request.user
            )
        elif is_supervisor(request.user):
            maintenance_requests = maintenance_requests.filter(
                assigned_to=request.user
            )
        else:
            maintenance_requests = maintenance_requests.none()
    maintenance_requests = Paginator(
        maintenance_requests,
        25,
    ).get_page(request.GET.get("page"))

    return render(
        request,
        "operations/maintenance_request_list.html",
        {
            "maintenance_requests": maintenance_requests,
            "can_manage_requests": is_admin(request.user),
            "can_submit_request": (
                is_admin(request.user)
                or is_controller(request.user)
                or is_engineer(request.user)
            ),
            "search": search,
            "selected_status": selected_status,
            "status_choices": MaintenanceRequest.STATUS_CHOICES,
        },
    )


@maintenance_staff_required
def maintenance_request_create(request):
    if is_supervisor(request.user) and not (
        is_admin(request.user)
        or is_controller(request.user)
        or is_engineer(request.user)
    ):
        messages.error(request, "Supervisors cannot submit maintenance requests.")
        return redirect("maintenance_request_list")

    if request.method == "POST":
        form = MaintenanceRequestForm(request.POST, request.FILES)
        if form.is_valid():
            duplicate = MaintenanceRequest.objects.filter(
                section=form.cleaned_data['section'],
                work_type=form.cleaned_data['work_type'],
                description__iexact=form.cleaned_data['description'].strip(),
                status__in=['PENDING', 'UNDER_REVIEW', 'AI_PLANNING', 'AWAITING_APPROVAL', 'PLANNED', 'SCHEDULED'],
            ).exists()
            if duplicate:
                form.add_error(
                    'description',
                    'A duplicate active maintenance request already exists for this section and work type.',
                )
            else:
                maintenance_request = form.save(commit=False)
                maintenance_request.submitted_by = request.user
                maintenance_request.status = "PENDING"
                maintenance_request.save()
                record_audit(
                    request.user,
                    'maintenance_request_submitted',
                    maintenance_request,
                    {
                        'section': maintenance_request.section.section_code,
                        'priority': maintenance_request.priority,
                        'asset': maintenance_request.asset.asset_code if maintenance_request.asset else None,
                    },
                )
                notify_roles(
                    ('Admin', 'Operations Controller', 'Planner'),
                    f'New maintenance request {maintenance_request.id} requires review.',
                    reverse('maintenance_request_list'),
                    exclude_user=request.user,
                )
                messages.success(
                    request,
                    "Maintenance request submitted successfully!",
                )
                return redirect("maintenance_request_list")
    else:
        form = MaintenanceRequestForm()

    return render(
        request,
        "operations/maintenance_request_form.html",
        {"form": form, "page_title": "Submit Maintenance Request"},
    )


@admin_required
def maintenance_request_update(request, request_id):
    maintenance_request = get_object_or_404(
        MaintenanceRequest,
        id=request_id,
    )

    if request.method == "POST":
        form = MaintenanceRequestAdminForm(
            request.POST,
            instance=maintenance_request,
        )
        if form.is_valid():
            previous_assignee = maintenance_request.assigned_to
            maintenance_request = form.save()
            record_audit(
                request.user,
                'maintenance_request_updated',
                maintenance_request,
                {
                    'status': maintenance_request.status,
                    'assigned_to': (
                        maintenance_request.assigned_to.username
                        if maintenance_request.assigned_to
                        else None
                    ),
                },
            )
            if (
                maintenance_request.assigned_to
                and maintenance_request.assigned_to_id
                != getattr(previous_assignee, 'id', None)
            ):
                notify_users(
                    [maintenance_request.assigned_to],
                    f'Maintenance request {maintenance_request.id} was assigned to you.',
                    reverse('maintenance_work', args=[maintenance_request.id]),
                )
            messages.success(
                request,
                "Maintenance request updated successfully!",
            )
            return redirect("maintenance_request_list")
    else:
        form = MaintenanceRequestAdminForm(instance=maintenance_request)

    return render(
        request,
        "operations/maintenance_request_form.html",
        {"form": form, "page_title": "Edit Maintenance Request"},
    )


@admin_required
def maintenance_request_delete(request, request_id):
    maintenance_request = get_object_or_404(
        MaintenanceRequest,
        id=request_id,
    )

    if request.method == "POST":
        try:
            with transaction.atomic():
                record_audit(
                    request.user,
                    'maintenance_request_deleted',
                    maintenance_request,
                    {'section': maintenance_request.section.section_code},
                )
                maintenance_request.delete()
            messages.success(
                request,
                "Maintenance request deleted successfully!",
            )
        except ProtectedError:
            messages.error(
                request,
                "Cannot delete this request because it has related block plans.",
            )
        return redirect("maintenance_request_list")

    return render(
        request,
        "operations/maintenance_request_confirm_delete.html",
        {"maintenance_request": maintenance_request},
    )


# ============================================================
# 8. RAILWAY SECTION DETAILS
# ============================================================

@planner_or_admin_required
def section_details(request, section_id):
    if section_id <= 0:
        raise Http404("Invalid Railway Section ID")

    section = get_object_or_404(RailwaySection, id=section_id)
    return HttpResponse(f"Railway Section: {section.name}")


# ============================================================
# 9. GET AND POST REQUEST DEMONSTRATION
# ============================================================

def request_demo(request):
    if request.method == "POST":
        return HttpResponse("POST Request Received!")

    return HttpResponse("This is a GET Request!")


# ============================================================
# 10. SINGLE-REQUEST AI RAILWAY BLOCK PLANNER
# ============================================================

@maintenance_staff_required
def ai_block_planner(request):
    pending_requests = MaintenanceRequest.objects.filter(
        status="PENDING"
    ).select_related("section").order_by("-created_at")

    if is_engineer(request.user) and not (
        is_admin(request.user) or is_controller(request.user)
    ):
        pending_requests = pending_requests.filter(
            submitted_by=request.user
        )
    elif is_supervisor(request.user) and not (
        is_admin(request.user) or is_controller(request.user)
    ):
        messages.error(request, "Supervisors can review assigned work, not generate plans.")
        return redirect("dashboard")

    planning_date = timezone.localdate()
    date_input = request.POST.get("planning_date") if request.method == "POST" else request.GET.get("planning_date")

    if date_input:
        try:
            planning_date = date.fromisoformat(date_input)
        except ValueError:
            messages.error(request, "Invalid planning date.")
            return redirect("ai_block_planner")

    request_id = (
        request.POST.get("request_id")
        if request.method == "POST"
        else request.GET.get("request_id")
    )

    if request_id:
        selected_request = get_object_or_404(
            pending_requests,
            id=request_id,
        )
    else:
        selected_request = pending_requests.first()

    planner_result = None

    if selected_request:
        planner_result = generate_block_recommendations(
            maintenance_request=selected_request,
            planning_date=planning_date,
        )

    if request.method == "POST":
        if not selected_request:
            messages.error(request, "There are no pending maintenance requests to plan.")
            return redirect("ai_block_planner")

        try:
            slot_index = int(request.POST.get("slot_index", ""))
            recommendations = planner_result["recommendations"]

            if slot_index < 0 or slot_index >= len(recommendations):
                messages.error(request, "Invalid recommendation selected.")
            else:
                selected_slot = recommendations[slot_index]
                start_time, end_time = get_candidate_times(selected_slot)

                with transaction.atomic():
                    locked_request = get_object_or_404(
                        MaintenanceRequest.objects.select_for_update(),
                        id=selected_request.id,
                        status="PENDING",
                    )

                    conflict_message = candidate_has_conflict(
                        locked_request,
                        start_time,
                        end_time,
                    )

                    if conflict_message:
                        messages.error(request, conflict_message)
                    else:
                        proposed_plan = BlockPlan.objects.create(
                            maintenance_request=locked_request,
                            start_time=start_time,
                            end_time=end_time,
                            status="PROPOSED",
                        )
                        record_audit(
                            request.user,
                            'block_plan_proposed',
                            proposed_plan,
                            {
                                'start_time': start_time.isoformat(),
                                'end_time': end_time.isoformat(),
                            },
                        )
                        notify_roles(
                            ('Admin',),
                            f'Block plan {proposed_plan.id} is awaiting approval.',
                            reverse('block_plan_list'),
                            exclude_user=request.user,
                        )

                        locked_request.status = "AWAITING_APPROVAL"
                        locked_request.save(update_fields=["status"])
                        notify_roles(
                            ('Admin',),
                            f'AI planning generated block plan {proposed_plan.id} for approval.',
                            reverse('block_plan_list'),
                            exclude_user=request.user,
                        )

                        messages.success(
                            request,
                            "Block plan saved successfully as Proposed!",
                        )
                        return redirect("block_plan_list")

        except (ValueError, TypeError, KeyError):
            messages.error(request, "Invalid recommendation selection.")

    context = {
        "pending_requests": pending_requests,
        "selected_request": selected_request,
        "planning_date": planning_date,
        "planner_result": planner_result,
    }

    return render(
        request,
        "operations/ai_block_planner.html",
        context,
    )


# ============================================================
# 11. SAVED BLOCK PLANS AND ADMIN WORKFLOW
# ============================================================

@maintenance_staff_required
def block_plan_list(request):
    search = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    block_plans = BlockPlan.objects.select_related(
        "maintenance_request",
        "maintenance_request__section",
        "decided_by",
    ).order_by("-created_at")
    if search:
        block_plans = block_plans.filter(
            Q(maintenance_request__section__section_code__icontains=search)
            | Q(maintenance_request__description__icontains=search)
        )
    if selected_status in dict(BlockPlan.STATUS_CHOICES):
        block_plans = block_plans.filter(status=selected_status)

    if not (is_admin(request.user) or is_controller(request.user)):
        if is_engineer(request.user):
            block_plans = block_plans.filter(
                maintenance_request__submitted_by=request.user
            )
        elif is_supervisor(request.user):
            block_plans = block_plans.filter(
                maintenance_request__assigned_to=request.user
            )
        else:
            block_plans = block_plans.none()
    approved_count = block_plans.filter(status="APPROVED").count()
    cancelled_count = block_plans.filter(status="CANCELLED").count()
    block_plans = Paginator(block_plans, 25).get_page(request.GET.get("page"))

    return render(
        request,
        "operations/block_plan_list.html",
        {
            "block_plans": block_plans,
            "can_approve": is_admin(request.user),
            "approved_count": approved_count,
            "cancelled_count": cancelled_count,
            "search": search,
            "selected_status": selected_status,
            "status_choices": BlockPlan.STATUS_CHOICES,
        },
    )


@admin_required
@require_POST
def approve_block_plan(request, plan_id):
    with transaction.atomic():
        plan = get_object_or_404(
            BlockPlan.objects.select_for_update(),
            id=plan_id,
        )

        if plan.status != "PROPOSED":
            messages.error(request, "Only proposed plans can be approved.")
            return redirect("block_plan_list")

        plan.status = "APPROVED"
        plan.decided_by = request.user
        plan.decided_at = timezone.now()
        plan.decision_reason = ""
        plan.save(
            update_fields=[
                "status",
                "decided_by",
                "decided_at",
                "decision_reason",
            ]
        )
        plan.maintenance_request.status = "SCHEDULED"
        plan.maintenance_request.save(update_fields=["status"])
        execution, created = MaintenanceExecution.objects.get_or_create(
            maintenance_request=plan.maintenance_request,
        )
        if created:
            MaintenanceProgressEvent.objects.create(
                execution=execution,
                to_status='NOT_STARTED',
                actor=request.user,
                note='Execution record created after plan approval.',
            )
        record_audit(
            request.user,
            'block_plan_approved',
            plan,
            {
                'start_time': plan.start_time.isoformat(),
                'end_time': plan.end_time.isoformat(),
            },
        )
        notify_request_participants(
            plan.maintenance_request,
            f'Block plan {plan.id} was approved.',
            reverse('block_plan_list'),
            exclude_user=request.user,
        )

    messages.success(request, "Block plan approved successfully.")
    return redirect("block_plan_list")


@admin_required
@require_POST
def reject_block_plan(request, plan_id):
    form = RejectBlockPlanForm(request.POST)

    if not form.is_valid():
        messages.error(
            request,
            "Provide a rejection reason of at least five characters.",
        )
        return redirect("block_plan_list")

    with transaction.atomic():
        plan = get_object_or_404(
            BlockPlan.objects.select_for_update().select_related(
                "maintenance_request"
            ),
            id=plan_id,
        )
        if plan.status != "PROPOSED":
            messages.error(request, "Only proposed plans can be rejected.")
            return redirect("block_plan_list")

        plan.status = "REJECTED"
        plan.decision_reason = form.cleaned_data["reason"]
        plan.decided_by = request.user
        plan.decided_at = timezone.now()
        plan.save(
            update_fields=[
                "status",
                "decision_reason",
                "decided_by",
                "decided_at",
            ]
        )
        record_audit(
            request.user,
            'block_plan_rejected',
            plan,
            {'reason': plan.decision_reason},
        )

        maintenance_request = plan.maintenance_request
        if not BlockPlan.objects.filter(
            maintenance_request=maintenance_request,
            status__in=["PROPOSED", "APPROVED"],
        ).exists():
            maintenance_request.status = "REJECTED"
            maintenance_request.save(update_fields=["status"])
        notify_request_participants(
            maintenance_request,
            f'Block plan {plan.id} was rejected: {plan.decision_reason}',
            reverse('block_plan_list'),
            exclude_user=request.user,
        )

    messages.success(request, "Block plan rejected and the reason recorded.")
    return redirect("block_plan_list")


@admin_required
@require_POST
def reschedule_block_plan(request, plan_id):
    form = RescheduleBlockPlanForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a valid replacement slot and rescheduling reason.")
        return redirect("block_plan_list")

    with transaction.atomic():
        plan = get_object_or_404(
            BlockPlan.objects.select_for_update().select_related(
                "maintenance_request",
            ),
            id=plan_id,
        )
        if plan.status not in ["PROPOSED", "APPROVED"]:
            messages.error(request, "Only proposed or approved plans can be rescheduled.")
            return redirect("block_plan_list")

        start_time = form.cleaned_data["start_time"]
        end_time = form.cleaned_data["end_time"]
        start_time = (
            timezone.make_aware(start_time)
            if timezone.is_naive(start_time)
            else start_time
        )
        end_time = (
            timezone.make_aware(end_time)
            if timezone.is_naive(end_time)
            else end_time
        )
        conflict_message = candidate_has_conflict(
            plan.maintenance_request,
            start_time,
            end_time,
            exclude_plan_id=plan.id,
        )
        if conflict_message:
            messages.error(request, conflict_message)
            return redirect("block_plan_list")

        plan.status = "RESCHEDULED"
        plan.reschedule_reason = form.cleaned_data["reason"]
        plan.decided_by = request.user
        plan.decided_at = timezone.now()
        plan.save(
            update_fields=[
                "status",
                "reschedule_reason",
                "decided_by",
                "decided_at",
            ]
        )
        replacement = BlockPlan.objects.create(
            maintenance_request=plan.maintenance_request,
            start_time=start_time,
            end_time=end_time,
            status="PROPOSED",
            rescheduled_from=plan,
            decision_reason="",
        )
        plan.maintenance_request.status = "AWAITING_APPROVAL"
        plan.maintenance_request.save(update_fields=["status"])
        record_audit(
            request.user,
            "block_plan_rescheduled",
            plan,
            {
                "reason": plan.reschedule_reason,
                "replacement_plan": replacement.id,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            },
        )
        notify_request_participants(
            plan.maintenance_request,
            f"Block plan {plan.id} was rescheduled. Replacement plan {replacement.id} requires approval.",
            reverse("block_plan_list"),
            exclude_user=request.user,
        )

    messages.success(request, "Block plan rescheduled; the replacement is proposed for approval.")
    return redirect("block_plan_list")


@admin_required
@require_POST
def cancel_block_plan(request, plan_id):
    with transaction.atomic():
        plan = get_object_or_404(
            BlockPlan.objects.select_for_update(),
            id=plan_id,
        )

        if plan.status not in ["PROPOSED", "APPROVED"]:
            messages.error(request, "This block plan cannot be cancelled.")
            return redirect("block_plan_list")

        plan.status = "CANCELLED"
        plan.save(update_fields=["status"])

        maintenance_request = plan.maintenance_request
        record_audit(request.user, 'block_plan_cancelled', plan)

        # Reopen the request only when it has no other active plan.
        another_active_plan_exists = BlockPlan.objects.filter(
            maintenance_request=maintenance_request,
            status__in=["PROPOSED", "APPROVED"],
        ).exists()

        if not another_active_plan_exists:
            maintenance_request.status = "PENDING"
            maintenance_request.save(update_fields=["status"])
        notify_request_participants(
            maintenance_request,
            f'Block plan {plan.id} was cancelled.',
            reverse('block_plan_list'),
            exclude_user=request.user,
        )

    messages.success(request, "Block plan cancelled successfully.")
    return redirect("block_plan_list")


# ============================================================
# 12. MULTIPLE-REQUEST OPTIMIZER
# ============================================================

@planner_or_admin_required
def optimize_all_requests(request):
    planning_date_value = request.GET.get(
        "planning_date",
        timezone.localdate().isoformat(),
    )

    try:
        planning_date = date.fromisoformat(planning_date_value)
    except ValueError:
        planning_date = timezone.localdate()
        messages.error(request, "Invalid planning date.")

    result = optimize_multiple_requests(planning_date)

    context = {
        "planning_date": planning_date,
        "scheduled": result["scheduled"],
        "unscheduled": result["unscheduled"],
        "solver_status": result["solver_status"],
        "live_context": result["live_context"],
    }

    return render(
        request,
        "operations/multi_request_optimizer.html",
        context,
    )


# ============================================================
# 13. SAVE MULTIPLE OPTIMIZED PLANS
# ============================================================

@planner_or_admin_required
@require_POST
def save_optimized_plans(request):
    planning_date_value = request.POST.get("planning_date", "")

    try:
        planning_date = date.fromisoformat(planning_date_value)
    except ValueError:
        messages.error(request, "Please select a valid planning date.")
        return redirect("optimize_all_requests")

    validated_slots = []
    errors = []

    with transaction.atomic():
        locked_requests = list(
            MaintenanceRequest.objects.select_for_update().filter(
                status="PENDING"
            )
        )
        pending_ids = {maintenance_request.id for maintenance_request in locked_requests}

        # Re-run the optimizer on the server; do not trust browser-submitted slots.
        result = optimize_multiple_requests(planning_date)
        scheduled = result["scheduled"]

        if not scheduled:
            messages.warning(
                request,
                "There are no requests to save for this planning date.",
            )
            return redirect(
                f"{reverse('optimize_all_requests')}?planning_date={planning_date}"
            )

        for item in scheduled:
            maintenance_request = item["request"]
            candidate = item["candidate"]
            start_time, end_time = get_candidate_times(candidate)

            if maintenance_request.id not in pending_ids:
                errors.append(
                    f"Request #{maintenance_request.id} is no longer pending."
                )
                continue

            conflict_message = candidate_has_conflict(
                maintenance_request,
                start_time,
                end_time,
            )

            if conflict_message:
                errors.append(
                    f"Request #{maintenance_request.id}: {conflict_message}"
                )
                continue

            # Check overlaps with other recommendations in this batch.
            batch_conflict = False

            for saved_item in validated_slots:
                saved_request = saved_item["request"]
                saved_start, saved_end = get_candidate_times(
                    saved_item["candidate"]
                )

                if saved_request.section_id != maintenance_request.section_id:
                    continue

                if start_time < saved_end and saved_start < end_time:
                    batch_conflict = True
                    break

            if batch_conflict:
                errors.append(
                    f"Request #{maintenance_request.id} overlaps another selected request."
                )
                continue

            validated_slots.append(item)

        # Save all selected plans or none of them.
        if errors:
            messages.error(
                request,
                "No plans were saved. " + " ".join(errors),
            )
            return redirect(
                f"{reverse('optimize_all_requests')}?planning_date={planning_date}"
            )

        for item in validated_slots:
            maintenance_request = item["request"]
            candidate = item["candidate"]
            start_time, end_time = get_candidate_times(candidate)

            proposed_plan = BlockPlan.objects.create(
                maintenance_request=maintenance_request,
                start_time=start_time,
                end_time=end_time,
                status="PROPOSED",
            )
            record_audit(
                request.user,
                'block_plan_proposed',
                proposed_plan,
                {
                    'start_time': start_time.isoformat(),
                    'end_time': end_time.isoformat(),
                    'source': 'multi_request_optimizer',
                },
            )
            notify_roles(
                ('Admin',),
                f'Block plan {proposed_plan.id} is awaiting approval.',
                reverse('block_plan_list'),
                exclude_user=request.user,
            )

            maintenance_request.status = "AWAITING_APPROVAL"
            maintenance_request.save(update_fields=["status"])

    messages.success(
        request,
        f"{len(validated_slots)} optimized block plans saved successfully as Proposed.",
    )
    return redirect("block_plan_list")

# ==========================================
# REPORTS PAGE
# ==========================================

@planner_or_admin_required
def train_conflict_analysis(request):
    section_id = request.GET.get("section")
    date_value = request.GET.get("date")
    selected_section = None
    try:
        planning_date = date.fromisoformat(date_value) if date_value else timezone.localdate()
    except ValueError:
        planning_date = timezone.localdate()
        messages.error(request, "Invalid conflict-analysis date.")

    day_start = timezone.make_aware(datetime.combine(planning_date, time.min))
    day_end = day_start + timedelta(days=1)
    sections = RailwaySection.objects.filter(is_active=True).order_by("section_code")
    if section_id:
        selected_section = sections.filter(id=section_id).first()

    schedules = TrainSchedule.objects.filter(
        start_time__lt=day_end,
        end_time__gt=day_start,
    ).select_related("train", "section").order_by("start_time")
    plans = BlockPlan.objects.filter(
        status__in=["PROPOSED", "APPROVED"],
        start_time__lt=day_end,
        end_time__gt=day_start,
    ).select_related("maintenance_request", "maintenance_request__section").order_by("start_time")
    if selected_section:
        schedules = schedules.filter(section=selected_section)
        plans = plans.filter(maintenance_request__section=selected_section)

    conflicts = []
    for plan in plans:
        affected = [
            schedule for schedule in schedules
            if schedule.start_time < plan.end_time
            and schedule.end_time > plan.start_time
        ]
        if affected:
            conflicts.append({
                "plan": plan,
                "affected": affected,
                "affected_count": len({schedule.train_id for schedule in affected}),
            })

    return render(
        request,
        "operations/train_conflict_analysis.html",
        {
            "sections": sections,
            "selected_section": selected_section,
            "planning_date": planning_date,
            "schedules": schedules,
            "plans": plans,
            "conflicts": conflicts,
            "potential_conflict_count": len(conflicts),
        },
    )


@planner_or_admin_required
def block_calendar(request):
    planning_date = timezone.localdate()
    date_value = request.GET.get("date")
    if date_value:
        try:
            planning_date = date.fromisoformat(date_value)
        except ValueError:
            messages.error(request, "Invalid calendar date.")
    day_start = timezone.make_aware(datetime.combine(planning_date, time.min))
    day_end = day_start + timedelta(days=1)
    plans = BlockPlan.objects.filter(
        status__in=["PROPOSED", "APPROVED", "RESCHEDULED", "COMPLETED"],
        start_time__lt=day_end,
        end_time__gt=day_start,
    ).select_related("maintenance_request", "maintenance_request__section").order_by("start_time")
    return render(
        request,
        "operations/block_calendar.html",
        {
            "planning_date": planning_date,
            "plans": plans,
        },
    )


@planner_or_admin_required
def reports(request):
    planning_date = timezone.localdate()
    period = request.GET.get('period', 'daily')
    if period not in {'daily', 'weekly', 'monthly'}:
        return HttpResponse("Invalid report period.", status=400)

    context = get_dashboard_analytics(planning_date, period)

    context.update({
        'block_plans': BlockPlan.objects.select_related(
            'maintenance_request',
            'maintenance_request__section'
        ).filter(
            start_time__lt=context['period_window_end'],
            end_time__gt=context['period_window_start'],
        ).order_by('-created_at'),

        'maintenance_requests': MaintenanceRequest.objects.select_related(
            'section'
        ).filter(
            created_at__gte=context['period_window_start'],
            created_at__lt=context['period_window_end'],
        ).order_by('-created_at'),

    })

    return render(
        request,
        'operations/reports.html',
        context
    )

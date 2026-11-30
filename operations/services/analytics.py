from datetime import date, datetime, time, timedelta

from django.utils import timezone

from operations.models import (
    RailwaySection,
    Train,
    MaintenanceRequest,
    BlockPlan,
    LiveTrainSnapshot,
)
from django.contrib.auth import get_user_model

User = get_user_model()


def merge_intervals(intervals):
    """
    Merge overlapping time intervals to avoid counting
    the same blocked time more than once.
    """

    if not intervals:
        return []

    intervals.sort(key=lambda item: item[0])

    merged = [intervals[0]]

    for current_start, current_end in intervals[1:]:

        previous_start, previous_end = merged[-1]

        if current_start <= previous_end:

            merged[-1] = (
                previous_start,
                max(previous_end, current_end)
            )

        else:
            merged.append((current_start, current_end))

    return merged


def get_report_period_bounds(planning_date, period):
    if period == 'weekly':
        start_date = planning_date - timedelta(days=planning_date.weekday())
        end_date = start_date + timedelta(days=7)
    elif period == 'monthly':
        start_date = planning_date.replace(day=1)
        if start_date.month == 12:
            end_date = date(start_date.year + 1, 1, 1)
        else:
            end_date = date(start_date.year, start_date.month + 1, 1)
    elif period == 'daily':
        start_date = planning_date
        end_date = start_date + timedelta(days=1)
    else:
        raise ValueError('Report period must be daily, weekly, or monthly.')

    return (
        timezone.make_aware(datetime.combine(start_date, time.min)),
        timezone.make_aware(datetime.combine(end_date, time.min)),
    )


def get_dashboard_analytics(planning_date, period='daily'):
    """
    Calculate dashboard statistics for the selected planning date.

    The availability window covers the selected daily, weekly, or monthly
    period in the current Django timezone.

    Proposed and approved block plans count as blocked time.
    Cancelled and completed plans are excluded.
    """

    window_start, window_end = get_report_period_bounds(
        planning_date,
        period,
    )

    total_window_minutes = int(
        (window_end - window_start).total_seconds() / 60
    )

    # Get all active railway sections.
    sections = RailwaySection.objects.filter(
        is_active=True
    )

    total_sections = sections.count()

    # Initialize availability calculations.
    total_available_minutes = 0
    total_blocked_minutes = 0

    section_labels = []
    section_block_hours = []

    # Calculate availability for each active section.
    for section in sections:

        # Find proposed and approved plans that overlap
        # the selected day's planning window.
        plans = BlockPlan.objects.filter(
            maintenance_request__section=section,
            status__in=['PROPOSED', 'APPROVED'],
            start_time__lt=window_end,
            end_time__gt=window_start
        )

        intervals = []

        for plan in plans:

            # Clip each plan to the planning window.
            clipped_start = max(
                plan.start_time,
                window_start
            )

            clipped_end = min(
                plan.end_time,
                window_end
            )

            if clipped_start < clipped_end:

                intervals.append(
                    (clipped_start, clipped_end)
                )

        # Merge overlapping intervals.
        merged_intervals = merge_intervals(intervals)

        # Calculate total blocked minutes.
        blocked_minutes = sum(
            int(
                (end - start).total_seconds() / 60
            )
            for start, end in merged_intervals
        )

        # Calculate available minutes for this section.
        available_minutes = max(
            0,
            total_window_minutes - blocked_minutes
        )

        # Update overall totals.
        total_blocked_minutes += blocked_minutes
        total_available_minutes += available_minutes

        # Store chart data.
        section_labels.append(section.section_code)

        section_block_hours.append(
            round(blocked_minutes / 60, 2)
        )

    # Calculate total possible section-hours.
    total_section_minutes = (
        total_sections * total_window_minutes
    )

    # Calculate planned availability percentage.
    if total_section_minutes > 0:

        availability_percent = round(
            (
                total_available_minutes
                / total_section_minutes
            ) * 100,
            2
        )

    else:
        availability_percent = 0

    # Count proposed plans overlapping the planning window.
    proposed_plans = BlockPlan.objects.filter(
        status='PROPOSED',
        start_time__lt=window_end,
        end_time__gt=window_start
    ).count()

    # Count approved plans overlapping the planning window.
    approved_plans = BlockPlan.objects.filter(
        status='APPROVED',
        start_time__lt=window_end,
        end_time__gt=window_start
    ).count()

    active_now = timezone.now()
    scheduled_blocks = BlockPlan.objects.filter(
        status__in=['PROPOSED', 'APPROVED'],
    ).count()
    active_blocks = BlockPlan.objects.filter(
        status='APPROVED',
        start_time__lte=active_now,
        end_time__gt=active_now,
    ).count()

    # Prepare dashboard context.
    context = {

        # General statistics.
        'planning_date': planning_date,
        'planning_period': period,
        'period_start': window_start.date(),
        'period_end': (window_end - timedelta(days=1)).date(),
        'period_window_start': window_start,
        'period_window_end': window_end,

        'total_sections': total_sections,

        'total_trains': Train.objects.count(),

        'total_registered_users': User.objects.count(),

        'total_railway_staff': User.objects.filter(
            groups__name__in=[
                'Operations Controller',
                'Planner',
                'Maintenance Engineer',
                'Maintenance Supervisor',
            ],
            is_active=True,
        ).distinct().count(),

        'total_maintenance_requests': MaintenanceRequest.objects.count(),

        'approved_requests': MaintenanceRequest.objects.filter(
            block_plan__status='APPROVED',
        ).distinct().count(),

        'pending_requests': MaintenanceRequest.objects.filter(
            status='PENDING'
        ).count(),

        # Block plan statistics for selected planning date.
        'proposed_plans': proposed_plans,

        'approved_plans': approved_plans,

        'scheduled_blocks': scheduled_blocks,

        'active_blocks': active_blocks,

        'cancelled_blocks': BlockPlan.objects.filter(
            status='CANCELLED'
        ).count(),
        'rescheduled_blocks': BlockPlan.objects.filter(
            status='RESCHEDULED'
        ).count(),
        'stale_train_snapshots': LiveTrainSnapshot.objects.filter(
            is_stale=True,
            fetched_at__gte=window_start,
            fetched_at__lt=window_end,
        ).count(),
        'completed_in_period': MaintenanceRequest.objects.filter(
            status='COMPLETED',
            created_at__gte=window_start,
            created_at__lt=window_end,
        ).count(),
        'ai_scheduled_plans': BlockPlan.objects.filter(
            created_at__gte=window_start,
            created_at__lt=window_end,
            status__in=['PROPOSED', 'APPROVED', 'COMPLETED'],
        ).count(),

        # Completed requests across all dates.
        'completed_requests': MaintenanceRequest.objects.filter(
            status='COMPLETED'
        ).count(),

        # Availability statistics.
        'availability_percent': availability_percent,

        'total_available_hours': round(
            total_available_minutes / 60,
            2
        ),

        'total_blocked_hours': round(
            total_blocked_minutes / 60,
            2
        ),

        # Chart data.
        'section_labels': section_labels,

        'section_block_hours': section_block_hours,

    }

    return context

from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

from operations.models import TrainSchedule, BlockPlan
from operations.services.railway_engine import get_live_train_status


def make_aware_datetime(date_value, time_value):
    """
    Combine a date and time into a timezone-aware datetime.
    """

    naive_datetime = datetime.combine(date_value, time_value)

    return timezone.make_aware(
        naive_datetime,
        timezone.get_current_timezone()
    )


def merge_intervals(intervals):
    """
    Merge overlapping occupied time intervals.
    """

    if not intervals:
        return []

    intervals.sort(key=lambda interval: interval[0])

    merged = [intervals[0]]

    for current_start, current_end in intervals[1:]:

        previous_start, previous_end = merged[-1]

        if current_start <= previous_end:

            merged[-1] = (
                previous_start,
                max(previous_end, current_end)
            )

        else:

            merged.append((
                current_start,
                current_end
            ))

    return merged


def get_live_planning_context(section, schedules):
    """
    Get cached live train information as supplementary planning context.

    Live information is intentionally not added to occupied_intervals.
    It does not prove that a track or section is clear.
    """
    live_trains = []
    warnings = []
    train_limit = getattr(settings, "LIVE_TRAIN_PLANNER_LIMIT", 5)

    unique_numbers = []
    for schedule in schedules:
        train_number = str(schedule.train.train_number).strip()
        if train_number and train_number not in unique_numbers:
            unique_numbers.append(train_number)

    for train_number in unique_numbers[:train_limit]:
        schedule = next(
            item for item in schedules
            if str(item.train.train_number).strip() == train_number
        )
        result = get_live_train_status(train_number)

        if not result["success"]:
            live_trains.append({
                "train_number": train_number,
                "train_name": schedule.train.train_name,
                "success": False,
                "message": result["message"],
                "cached": result.get("cached", False),
            })
            continue

        train = result["data"]
        delay = train.get("delay")
        if isinstance(delay, dict):
            delay_minutes = delay.get("minutes")
        else:
            delay_minutes = delay

        try:
            delay_minutes = int(delay_minutes or 0)
        except (TypeError, ValueError):
            delay_minutes = 0

        train_status = str(
            train.get("status") or "Information Available"
        )
        freshness = train.get("freshness") or {}
        if isinstance(freshness, dict):
            freshness_state = freshness.get("state") or "Unknown"
        else:
            freshness_state = str(freshness)

        if delay_minutes >= 30:
            warnings.append(
                f"Train {train_number} is reported delayed by "
                f"{delay_minutes} minutes. Review this slot."
            )

        if result.get("stale") or freshness_state.lower() in [
            "stale",
            "old",
            "unknown",
        ]:
            warnings.append(
                f"Live data for train {train_number} may be outdated "
                "and should not be used as a clearance signal."
            )

        live_trains.append({
            "train_number": train_number,
            "train_name": train.get("trainName") or schedule.train.train_name,
            "previous_station": get_station_name(
                train.get("previousStation")
            ),
            "current_station": get_station_name(
                train.get("currentStation")
            ),
            "next_station": get_station_name(
                train.get("nextStation")
            ),
            "status": train_status,
            "delay_minutes": delay_minutes,
            "freshness": freshness_state,
            "cached": result.get("cached", False),
            "stale": result.get("stale", False),
            "success": True,
        })

    if len(unique_numbers) > train_limit:
        warnings.append(
            f"Live checks are limited to {train_limit} trains per planning "
            "view to preserve the free API request allowance."
        )

    delayed_trains = [
        train for train in live_trains
        if train.get("success")
        and train.get("delay_minutes", 0) >= 30
    ]

    return {
        "trains": live_trains,
        "warnings": warnings,
        "delayed_train_count": len(delayed_trains),
        "maximum_reported_delay_minutes": max(
            (
                train.get("delay_minutes", 0)
                for train in live_trains
                if train.get("success")
            ),
            default=0,
        ),
    }


def get_station_name(station):
    if isinstance(station, dict):
        return station.get("name") or station.get("code") or "Not Available"
    if station:
        return str(station)
    return "Not Available"


def find_free_windows(window_start, window_end, occupied_intervals):
    """
    Find free time windows between occupied intervals.
    """

    free_windows = []

    current_time = window_start

    for occupied_start, occupied_end in occupied_intervals:

        if occupied_start > current_time:

            free_windows.append((
                current_time,
                occupied_start
            ))

        current_time = max(
            current_time,
            occupied_end
        )

    if current_time < window_end:

        free_windows.append((
            current_time,
            window_end
        ))

    return free_windows


def generate_block_recommendations(
    maintenance_request,
    planning_date,
    work_start=time(0, 0),
    work_end=None,
    include_live_status=True,
):
    """
    Generate available maintenance slots for one request,
    one railway section and one planning date.
    """

    # 1. Calculate planning window

    window_start = make_aware_datetime(
        planning_date,
        work_start
    )

    if work_end is None:
        window_end = make_aware_datetime(
            planning_date + timedelta(days=1),
            time(0, 0),
        )
    else:
        window_end = make_aware_datetime(planning_date, work_end)

    if window_end <= window_start:

        raise ValueError(
            "Planning end time must be after start time."
        )

    # 2. Calculate required maintenance duration

    required_duration = timedelta(
        minutes=maintenance_request.duration_minutes
    )

    # 3. Find overlapping train schedules

    schedules = TrainSchedule.objects.filter(
        section=maintenance_request.section,
        start_time__lt=window_end,
        end_time__gt=window_start
    ).order_by('start_time')
    schedules = list(schedules)

    # 4. Collect occupied intervals

    occupied_intervals = []

    # Train schedule intervals

    for schedule in schedules:

        occupied_start = max(
            schedule.start_time,
            window_start
        )

        occupied_end = min(
            schedule.end_time,
            window_end
        )

        occupied_intervals.append((
            occupied_start,
            occupied_end
        ))

    # 5. Include existing active block plans

    existing_plans = BlockPlan.objects.filter(
        maintenance_request__section=maintenance_request.section,
        status__in=['PROPOSED', 'APPROVED'],
        start_time__lt=window_end,
        end_time__gt=window_start
    ).exclude(
        maintenance_request=maintenance_request
    )

    for plan in existing_plans:

        occupied_start = max(
            plan.start_time,
            window_start
        )

        occupied_end = min(
            plan.end_time,
            window_end
        )

        occupied_intervals.append((
            occupied_start,
            occupied_end
        ))

    # 6. Merge overlapping occupied intervals

    merged_intervals = merge_intervals(
        occupied_intervals
    )

    # 7. Find available windows

    free_windows = find_free_windows(
        window_start,
        window_end,
        merged_intervals
    )

    # 8. Get preferred maintenance time

    preferred_start = None

    if maintenance_request.preferred_start:

        preferred_time = timezone.localtime(
            maintenance_request.preferred_start
        ).time()

        preferred_start = make_aware_datetime(
            planning_date,
            preferred_time
        )

    recommendations = []

    # 9. Check available windows

    for free_start, free_end in free_windows:

        available_duration = free_end - free_start

        # Check whether maintenance can fit

        if available_duration < required_duration:

            continue

        latest_possible_start = (
            free_end - required_duration
        )

        # Select the proposed start time

        if preferred_start:

            proposed_start = max(
                free_start,
                min(
                    preferred_start,
                    latest_possible_start
                )
            )

        else:

            proposed_start = free_start

        proposed_end = (
            proposed_start + required_duration
        )

        # Calculate difference from preferred time

        if preferred_start:

            difference_minutes = int(
                abs(
                    (
                        proposed_start - preferred_start
                    ).total_seconds()
                ) / 60
            )

        else:

            difference_minutes = 0

        affected_movements = [
            schedule for schedule in schedules
            if schedule.start_time < proposed_end
            and schedule.end_time > proposed_start
        ]
        affected_count = len(affected_movements)
        if affected_count == 0:
            traffic_intensity = 'Low'
        elif affected_count <= 2:
            traffic_intensity = 'Medium'
        else:
            traffic_intensity = 'High'
        reason = (
            f"The slot leaves a conflict-free gap of "
            f"{int(available_duration.total_seconds() // 60)} minutes "
            f"and avoids {affected_count} overlapping timetable movements."
        )
        if preferred_start:
            reason += (
                f" It is {difference_minutes} minutes from the requested "
                "preferred start time."
            )
        availability_impact_percent = round(
            required_duration.total_seconds() / (24 * 60 * 60) * 100,
            2,
        )

        # Store recommendation

        recommendations.append({

            'gap_start': free_start,

            'gap_end': free_end,

            'start': proposed_start,

            'end': proposed_end,

            'difference_minutes': difference_minutes,

            'available_minutes': int(
                available_duration.total_seconds() / 60
            ),
            'affected_trains': len({
                schedule.train_id for schedule in affected_movements
            }),
            'affected_movements': affected_count,
            'traffic_intensity': traffic_intensity,
            'reason': reason,
            'asset_availability_impact_percent': availability_impact_percent,

        })

    # 10. Sort recommendations

    recommendations.sort(
        key=lambda item: (
            item['difference_minutes'],
            item['start']
        )
    )

    scheduled_movements = [
        {
            'train_number': schedule.train.train_number,
            'train_name': schedule.train.train_name,
            'start': max(schedule.start_time, window_start),
            'end': min(schedule.end_time, window_end),
            'direction': schedule.direction,
        }
        for schedule in schedules
    ]

    existing_block_intervals = []
    for plan in existing_plans:
        existing_block_intervals.append({
            'start': max(plan.start_time, window_start),
            'end': min(plan.end_time, window_end),
            'status': plan.status,
            'plan_id': plan.id,
        })

    # 11. Return planning results
    live_context = (
        get_live_planning_context(maintenance_request.section, schedules)
        if include_live_status
        else {'trains': [], 'warnings': []}
    )

    return {

        'recommendations': recommendations,

        'total_schedules_checked': len(schedules),

        'occupied_intervals': merged_intervals,

        'free_windows': free_windows,

        'planning_start': window_start,

        'planning_end': window_end,

        'scheduled_movements': scheduled_movements,

        'existing_blocks': existing_block_intervals,

        'live_context': live_context,

    }

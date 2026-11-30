import secrets
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from operations.models import (
    BlockPlan,
    MaintenanceExecution,
    MaintenanceRequest,
    RailwayAsset,
    RailwayDivision,
    RailwaySection,
    RailwayStation,
    RailwayZone,
    StaffSectionAssignment,
    Train,
    TrainSchedule,
)


User = get_user_model()
DEMO_SCHEDULE_DIRECTION = 'DEMO SAMPLE'


def ensure_demo_user(username, legacy_username, group_name, is_admin=False):
    user = User.objects.filter(username=username).first()
    if user is None:
        user = User.objects.filter(username=legacy_username).first()

    if user is not None and User.objects.filter(
        username__iexact=username
    ).exclude(pk=user.pk).exists():
        raise CommandError(
            f'Cannot reserve demo username "{username}": it is already in use.'
        )

    if user is not None and (
        not user.is_active
        or (is_admin and not user.is_superuser)
        or (not is_admin and user.is_superuser)
    ):
        raise CommandError(
            f'Existing account "{user.username}" does not match the demo role.'
        )

    if user is None:
        password = secrets.token_urlsafe(32)
        if is_admin:
            user = User.objects.create_superuser(
                username=username,
                email='',
                password=password,
                first_name='Admin',
            )
        else:
            user = User.objects.create_user(
                username=username,
                email='',
                password=password,
                first_name='Rahul',
            )
    else:
        user.username = username
        user.first_name = 'Admin' if is_admin else 'Rahul'
        user.save(update_fields=['username', 'first_name'])

    Group.objects.get_or_create(name=group_name)[0].user_set.add(user)
    return user


class Command(BaseCommand):
    help = 'Create or refresh the fictional railway planning demonstration dataset.'

    @transaction.atomic
    def handle(self, *args, **options):
        admin = ensure_demo_user(
            'Admin',
            'demo_admin',
            'Admin',
            is_admin=True,
        )
        staff = ensure_demo_user(
            'Rahul',
            'demo_staff',
            'Maintenance Engineer',
        )

        zone, _ = RailwayZone.objects.get_or_create(
            code='DEMO-NR',
            defaults={'name': 'Demonstration Northern Railway Zone'},
        )
        division, _ = RailwayDivision.objects.get_or_create(
            zone=zone,
            code='DEMO-FZR',
            defaults={'name': 'Demonstration Firozpur Division'},
        )

        station_specs = (
            ('DEMO-LDH', 'Demo Ludhiana', division),
            ('DEMO-JUC', 'Demo Jalandhar', division),
            ('DEMO-ASR', 'Demo Amritsar', division),
        )
        for code, name, station_division in station_specs:
            RailwayStation.objects.get_or_create(
                code=code,
                defaults={'name': name, 'division': station_division},
            )

        section_specs = (
            {
                'section_code': 'DEMO-LDH-JUC',
                'name': 'Demo Ludhiana - Jalandhar',
                'from_station': 'Demo Ludhiana',
                'to_station': 'Demo Jalandhar',
                'distance_km': '60.00',
                'track_line': 'Demo Up Main',
            },
            {
                'section_code': 'DEMO-JUC-ASR',
                'name': 'Demo Jalandhar - Amritsar',
                'from_station': 'Demo Jalandhar',
                'to_station': 'Demo Amritsar',
                'distance_km': '80.00',
                'track_line': 'Demo Up Main',
            },
        )
        sections = {}
        for spec in section_specs:
            defaults = {
                **spec,
                'zone': zone,
                'division': division,
                'line_information': (
                    'Fictional data for software demonstration only; '
                    'not an operational railway section.'
                ),
                'is_active': True,
            }
            section, _ = RailwaySection.objects.get_or_create(
                section_code=spec['section_code'],
                defaults=defaults,
            )
            sections[spec['section_code']] = section

        asset_specs = (
            ('DEMO-TRK-001', 'Demo track segment 1', 'TRACK', sections['DEMO-LDH-JUC']),
            ('DEMO-SIG-001', 'Demo signal 1', 'SIGNAL', sections['DEMO-LDH-JUC']),
            ('DEMO-OHE-002', 'Demo overhead equipment 2', 'OHE', sections['DEMO-JUC-ASR']),
        )
        assets = {}
        for code, name, asset_type, section in asset_specs:
            asset, _ = RailwayAsset.objects.get_or_create(
                asset_code=code,
                defaults={
                    'name': name,
                    'asset_type': asset_type,
                    'section': section,
                    'location': 'Demonstration location',
                    'condition': 'UNKNOWN',
                    'is_active': True,
                },
            )
            assets[code] = asset

        train_specs = (
            ('D001', 'Demo Intercity Northbound'),
            ('D002', 'Demo Passenger Northbound'),
            ('D003', 'Demo Freight Service'),
            ('D004', 'Demo Regional Service'),
        )
        trains = {}
        for number, name in train_specs:
            train, _ = Train.objects.get_or_create(
                train_number=number,
                defaults={'train_name': name},
            )
            trains[number] = train

        planning_date = timezone.localdate() + timedelta(days=1)

        def at(hour, minute=0):
            return timezone.make_aware(
                datetime.combine(planning_date, time(hour, minute)),
                timezone.get_current_timezone(),
            )

        schedule_specs = (
            ('D001', 'DEMO-LDH-JUC', 2, 15, 2, 25),
            ('D002', 'DEMO-LDH-JUC', 5, 45, 6, 0),
            ('D003', 'DEMO-LDH-JUC', 10, 0, 10, 15),
            ('D004', 'DEMO-LDH-JUC', 16, 30, 16, 45),
            ('D002', 'DEMO-JUC-ASR', 3, 0, 3, 15),
            ('D003', 'DEMO-JUC-ASR', 8, 15, 8, 25),
            ('D001', 'DEMO-JUC-ASR', 12, 45, 13, 0),
        )
        for number, section_code, start_hour, start_minute, end_hour, end_minute in schedule_specs:
            schedule, created = TrainSchedule.objects.get_or_create(
                train=trains[number],
                section=sections[section_code],
                direction=DEMO_SCHEDULE_DIRECTION,
                defaults={
                    'start_time': at(start_hour, start_minute),
                    'end_time': at(end_hour, end_minute),
                },
            )
            if not created:
                schedule.start_time = at(start_hour, start_minute)
                schedule.end_time = at(end_hour, end_minute)
                schedule.save(update_fields=['start_time', 'end_time'])

        for section in sections.values():
            StaffSectionAssignment.objects.get_or_create(
                user=staff,
                section=section,
                defaults={'is_available': True},
            )

        request_specs = (
            {
                'key': 'track-repair',
                'section': sections['DEMO-LDH-JUC'],
                'asset': assets['DEMO-TRK-001'],
                'work_type': 'TRACK_REPAIR',
                'description': 'DEMO SAMPLE - Track repair on section 1',
                'duration_minutes': 90,
                'priority': 'HIGH',
                'preferred_hour': 7,
                'preferred_minute': 0,
                'status': 'PENDING',
            },
            {
                'key': 'signal-inspection',
                'section': sections['DEMO-LDH-JUC'],
                'asset': assets['DEMO-SIG-001'],
                'work_type': 'SIGNAL',
                'description': 'DEMO SAMPLE - Signal maintenance on section 1',
                'duration_minutes': 60,
                'priority': 'MEDIUM',
                'preferred_hour': 11,
                'preferred_minute': 0,
                'status': 'PENDING',
            },
            {
                'key': 'electrical-inspection',
                'section': sections['DEMO-JUC-ASR'],
                'asset': assets['DEMO-OHE-002'],
                'work_type': 'ELECTRICAL',
                'description': 'DEMO SAMPLE - Electrical inspection on section 2',
                'duration_minutes': 120,
                'priority': 'HIGH',
                'preferred_hour': 9,
                'preferred_minute': 0,
                'status': 'PENDING',
            },
            {
                'key': 'proposed-plan',
                'section': sections['DEMO-LDH-JUC'],
                'asset': assets['DEMO-TRK-001'],
                'work_type': 'TRACK_INSPECTION',
                'description': 'DEMO SAMPLE - Request with proposed plan',
                'duration_minutes': 60,
                'priority': 'MEDIUM',
                'preferred_hour': 10,
                'preferred_minute': 30,
                'status': 'AWAITING_APPROVAL',
            },
            {
                'key': 'approved-plan',
                'section': sections['DEMO-LDH-JUC'],
                'asset': assets['DEMO-SIG-001'],
                'work_type': 'SIGNAL',
                'description': 'DEMO SAMPLE - Request with approved plan',
                'duration_minutes': 60,
                'priority': 'LOW',
                'preferred_hour': 14,
                'preferred_minute': 0,
                'status': 'SCHEDULED',
            },
        )

        requests = {}
        for spec in request_specs:
            preferred_start = at(spec['preferred_hour'], spec['preferred_minute'])
            maintenance_request, created = MaintenanceRequest.objects.get_or_create(
                section=spec['section'],
                description=spec['description'],
                defaults={
                    'asset': spec['asset'],
                    'work_type': spec['work_type'],
                    'duration_minutes': spec['duration_minutes'],
                    'priority': spec['priority'],
                    'preferred_start': preferred_start,
                    'requested_date': planning_date,
                    'track_line': spec['section'].track_line,
                    'workers_required': 2,
                    'equipment_required': 'Demonstration tools only',
                    'safety_requirements': (
                        'Simulation only. Confirm all authorized safety '
                        'procedures outside this application.'
                    ),
                    'status': spec['status'],
                    'submitted_by': staff,
                    'assigned_to': staff,
                },
            )
            if not created:
                maintenance_request.preferred_start = preferred_start
                maintenance_request.requested_date = planning_date
                maintenance_request.save(
                    update_fields=['preferred_start', 'requested_date']
                )
            requests[spec['key']] = maintenance_request

        plan_specs = (
            {
                'key': 'proposed-plan',
                'start': at(10, 30),
                'end': at(11, 30),
                'status': 'PROPOSED',
                'reason': 'DEMO SAMPLE PLAN - Waiting for administrator review',
            },
            {
                'key': 'approved-plan',
                'start': at(14, 0),
                'end': at(15, 0),
                'status': 'APPROVED',
                'reason': 'DEMO SAMPLE PLAN - Approved for workflow demonstration',
            },
        )
        for spec in plan_specs:
            plan = BlockPlan.objects.filter(
                maintenance_request=requests[spec['key']],
            ).order_by('created_at', 'id').first()
            if plan is None:
                BlockPlan.objects.create(
                    maintenance_request=requests[spec['key']],
                    start_time=spec['start'],
                    end_time=spec['end'],
                    status=spec['status'],
                    decision_reason=spec['reason'],
                    decided_by=admin if spec['status'] == 'APPROVED' else None,
                    decided_at=timezone.now() if spec['status'] == 'APPROVED' else None,
                )
            else:
                plan.start_time = spec['start']
                plan.end_time = spec['end']
                plan.save(update_fields=['start_time', 'end_time'])

        MaintenanceExecution.objects.get_or_create(
            maintenance_request=requests['approved-plan'],
            defaults={'updated_by': admin},
        )

        self.stdout.write(self.style.SUCCESS(
            'Demonstration data is ready for '
            f'{planning_date}: '
            f'{RailwaySection.objects.filter(section_code__startswith="DEMO-").count()} sections, '
            f'{TrainSchedule.objects.filter(direction=DEMO_SCHEDULE_DIRECTION).count()} train schedules, '
            f'{MaintenanceRequest.objects.filter(description__startswith="DEMO SAMPLE").count()} maintenance requests.'
        ))
        self.stdout.write(
            'All schedules and records are fictional demonstrations, not verified railway data.'
        )

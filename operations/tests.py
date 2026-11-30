
from datetime import date, datetime, time, timedelta
import os
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.test import TestCase
from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from django.urls import reverse

from operations.models import (
    RailwaySection,
    RailwayAsset,
    RailwayZone,
    RailwayDivision,
    RailwayStation,
    MaintenanceRequest,
    BlockPlan,
    MaintenanceExecution,
    MaintenanceEvidence,
    AuditLog,
    Notification,
    LiveTrainSnapshot,
    Train,
    TrainSchedule,
)

from operations.services.analytics import (
    get_dashboard_analytics,
    merge_intervals,
)
from operations.services.block_planner import generate_block_recommendations
from operations.services.railway_engine import get_live_train_status
from operations.services.multi_request_optimizer import optimize_multiple_requests
from django.core.cache import cache


class DashboardAnalyticsTests(TestCase):

    def setUp(self):

        self.planning_date = date(2026, 11, 1)

        self.section = RailwaySection.objects.create(
            section_code='TEST001',
            name='Test Railway Section',
            from_station='Station A',
            to_station='Station B',
            distance_km=50,
            is_active=True,
        )

        self.maintenance_request = MaintenanceRequest.objects.create(
            section=self.section,
            work_type='TRACK_REPAIR',
            description='Test track maintenance',
            duration_minutes=60,
            priority='HIGH',
            status='PLANNED',
        )

    def make_datetime(self, hour, minute=0):

        return timezone.make_aware(
            datetime.combine(
                self.planning_date,
                time(hour, minute)
            )
        )

    def test_availability_without_block_plans(self):

        result = get_dashboard_analytics(
            self.planning_date
        )

        self.assertEqual(
            result['availability_percent'],
            100.0
        )

        self.assertEqual(
            result['total_blocked_hours'],
            0
        )

    def test_planner_includes_overnight_windows(self):
        result = generate_block_recommendations(
            self.maintenance_request,
            self.planning_date,
        )

        self.assertEqual(
            result['planning_end'],
            self.make_datetime(0) + timedelta(days=1),
        )
        self.assertEqual(
            result['recommendations'][0]['start'],
            self.make_datetime(0),
        )

    def test_dashboard_returns_staff_and_block_totals(self):
        staff_member = User.objects.create_user(username='dashboard-staff')
        Group.objects.get_or_create(
            name='Operations Controller'
        )[0].user_set.add(staff_member)
        now = timezone.now()
        BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(minutes=5),
            status='APPROVED',
        )

        result = get_dashboard_analytics(self.planning_date)

        self.assertEqual(result['total_registered_users'], 1)
        self.assertEqual(result['total_railway_staff'], 1)
        self.assertEqual(result['total_maintenance_requests'], 1)
        self.assertEqual(result['approved_requests'], 1)
        self.assertEqual(result['scheduled_blocks'], 1)
        self.assertEqual(result['active_blocks'], 1)

    def test_weekly_and_monthly_reports_use_period_boundaries(self):
        BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=timezone.make_aware(
                datetime(2026, 10, 31, 23, 0)
            ),
            end_time=timezone.make_aware(
                datetime(2026, 11, 1, 0, 0)
            ),
            status='PROPOSED',
        )

        weekly = get_dashboard_analytics(
            self.planning_date,
            'weekly',
        )
        monthly = get_dashboard_analytics(
            self.planning_date,
            'monthly',
        )

        self.assertEqual(weekly['period_start'], date(2026, 10, 26))
        self.assertEqual(weekly['period_end'], date(2026, 11, 1))
        self.assertEqual(weekly['total_blocked_hours'], 1.0)
        self.assertEqual(monthly['period_start'], date(2026, 11, 1))
        self.assertEqual(monthly['period_end'], date(2026, 11, 30))
        self.assertEqual(monthly['total_blocked_hours'], 0)

    def test_proposed_plan_reduces_availability(self):

        BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=self.make_datetime(8),
            end_time=self.make_datetime(9),
            status='PROPOSED',
        )

        result = get_dashboard_analytics(
            self.planning_date
        )

        self.assertEqual(
            result['availability_percent'],
            95.83
        )

        self.assertEqual(
            result['total_blocked_hours'],
            1.0
        )

        self.assertEqual(
            result['proposed_plans'],
            1
        )

    def test_approved_plan_counts_as_blocked_time(self):

        BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=self.make_datetime(8),
            end_time=self.make_datetime(10),
            status='APPROVED',
        )

        result = get_dashboard_analytics(
            self.planning_date
        )

        self.assertEqual(
            result['approved_plans'],
            1
        )

        self.assertEqual(
            result['total_blocked_hours'],
            2.0
        )

    def test_cancelled_plan_does_not_reduce_availability(self):

        BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=self.make_datetime(8),
            end_time=self.make_datetime(9),
            status='CANCELLED',
        )

        result = get_dashboard_analytics(
            self.planning_date
        )

        self.assertEqual(
            result['availability_percent'],
            100.0
        )

        self.assertEqual(
            result['total_blocked_hours'],
            0
        )

    def test_overlapping_intervals_are_merged(self):

        intervals = [
            (
                self.make_datetime(8),
                self.make_datetime(9),
            ),
            (
                self.make_datetime(8, 30),
                self.make_datetime(9, 30),
            ),
            (
                self.make_datetime(11),
                self.make_datetime(12),
            ),
        ]

        merged = merge_intervals(intervals)

        self.assertEqual(len(merged), 2)

        self.assertEqual(
            merged[0],
            (
                self.make_datetime(8),
                self.make_datetime(9, 30),
            )
        )

        self.assertEqual(
            merged[1],
            (
                self.make_datetime(11),
                self.make_datetime(12),
            )
        )

    def test_inactive_section_is_not_counted(self):

        self.section.is_active = False
        self.section.save()

        result = get_dashboard_analytics(
            self.planning_date
        )

        self.assertEqual(
            result['total_sections'],
            0
        )

        self.assertEqual(
            result['availability_percent'],
            0
        )


class RailwayEngineSnapshotTests(TestCase):

    def test_successful_fetch_is_persisted_and_cache_prevents_repeat_fetch(self):
        train_number = '12951'
        cache_key = f'railway-engine:train-status:{train_number}'
        cache.delete(cache_key)
        api_response = Mock(status_code=200)
        api_response.json.return_value = {
            'status': 'SUCCESS',
            'data': {
                'trainName': 'Test Express',
                'status': 'Running',
                'currentStation': {'name': 'Station A'},
            },
        }

        with patch.dict(os.environ, {'RAILWAY_API_KEY': 'test-key'}):
            with patch(
                'operations.services.railway_engine.requests.get',
                return_value=api_response,
            ) as request_get:
                first_result = get_live_train_status(train_number)
                second_result = get_live_train_status(train_number)

        snapshot = LiveTrainSnapshot.objects.get(train_number=train_number)
        self.assertTrue(first_result['success'])
        self.assertFalse(first_result['cached'])
        self.assertTrue(second_result['cached'])
        self.assertEqual(snapshot.train_name, 'Test Express')
        self.assertEqual(snapshot.status, 'Running')
        self.assertEqual(
            snapshot.raw_data['currentStation']['name'],
            'Station A',
        )
        self.assertEqual(request_get.call_count, 1)
        cache.delete(cache_key)


class MultiRequestOptimizerTests(TestCase):

    def create_section_request(self, section_code, priority='MEDIUM', preferred_start=None):
        section = RailwaySection.objects.create(
            section_code=section_code,
            name=f'{section_code} Section',
            from_station='Station A',
            to_station='Station B',
        )
        return MaintenanceRequest.objects.create(
            section=section,
            work_type='TRACK_REPAIR',
            description='Optimizer request',
            duration_minutes=30,
            priority=priority,
            preferred_start=preferred_start,
        )

    def test_preferred_start_is_compared_with_planning_day(self):
        maintenance_request = self.create_section_request(
            'OPT001',
            priority='LOW',
            preferred_start=timezone.make_aware(
                datetime(2025, 1, 1, 0, 0)
            ),
        )

        result = optimize_multiple_requests(date(2026, 1, 1))

        self.assertEqual(len(result['scheduled']), 1)
        self.assertEqual(
            result['scheduled'][0]['request'].id,
            maintenance_request.id,
        )

    @override_settings(LIVE_TRAIN_PLANNER_LIMIT=2)
    def test_live_status_limit_applies_across_all_requests(self):
        first_request = self.create_section_request('OPT002')
        second_request = self.create_section_request('OPT003')
        planning_date = date(2026, 1, 1)

        for index in range(3):
            train = Train.objects.create(
                train_number=f'2000{index}',
                train_name=f'Test Train {index}',
            )
            start_time = timezone.make_aware(
                datetime.combine(
                    planning_date,
                    time(2 + index, 0),
                )
            )
            TrainSchedule.objects.create(
                train=train,
                section=first_request.section,
                start_time=start_time,
                end_time=start_time + timedelta(minutes=20),
            )

        for index in range(3, 6):
            train = Train.objects.create(
                train_number=f'2000{index}',
                train_name=f'Test Train {index}',
            )
            start_time = timezone.make_aware(
                datetime.combine(
                    planning_date,
                    time(2 + index, 0),
                )
            )
            TrainSchedule.objects.create(
                train=train,
                section=second_request.section,
                start_time=start_time,
                end_time=start_time + timedelta(minutes=20),
            )

        live_result = {
            'success': True,
            'data': {
                'trainName': 'Test Train',
                'status': 'Running',
                'freshness': {'state': 'Fresh'},
            },
            'stale': False,
            'cached': False,
        }
        with patch(
            'operations.services.block_planner.get_live_train_status',
            return_value=live_result,
        ) as live_status:
            result = optimize_multiple_requests(planning_date)

        self.assertEqual(live_status.call_count, 2)
        self.assertEqual(len(result['live_context']['trains']), 2)


class OptimizedRailwayDataTests(TestCase):
    def test_asset_crud_and_railway_data_pages_render(self):
        admin = User.objects.create_user(
            username='optimized-admin',
            password='test-password',
        )
        Group.objects.get_or_create(name='Admin')[0].user_set.add(admin)
        section = RailwaySection.objects.create(
            section_code='OPT-DATA',
            name='Optimized Section',
            from_station='A',
            to_station='B',
        )
        zone = RailwayZone.objects.create(code='NR', name='Northern Railway')
        division = RailwayDivision.objects.create(
            zone=zone,
            code='LDH',
            name='Ludhiana Division',
        )
        RailwayStation.objects.create(
            division=division,
            code='LDH',
            name='Ludhiana Junction',
        )
        self.client.force_login(admin)

        data_response = self.client.get(reverse('railway_data'))
        asset_response = self.client.get(reverse('assets'))
        create_response = self.client.post(
            reverse('asset_create'),
            {
                'section': section.id,
                'asset_code': 'ASSET-001',
                'name': 'Track Sensor',
                'asset_type': 'TRACK',
                'location': 'KM 12',
                'condition': 'GOOD',
                'is_active': 'on',
            },
        )

        self.assertEqual(data_response.status_code, 200)
        self.assertEqual(asset_response.status_code, 200)
        self.assertRedirects(create_response, reverse('assets'))
        self.assertTrue(
            RailwayAsset.objects.filter(asset_code='ASSET-001').exists()
        )

    def test_schedule_and_block_constraints_reject_invalid_intervals(self):
        section = RailwaySection.objects.create(
            section_code='CONSTRAINT',
            name='Constraint Section',
            from_station='A',
            to_station='B',
        )
        train = Train.objects.create(
            train_number='12999',
            train_name='Constraint Express',
        )
        schedule = TrainSchedule(
            train=train,
            section=section,
            start_time=timezone.now(),
            end_time=timezone.now() - timedelta(minutes=1),
        )
        with self.assertRaises(ValidationError):
            schedule.full_clean()


class RoleWorkflowTests(TestCase):

    def setUp(self):
        self.section = RailwaySection.objects.create(
            section_code='ROLE01',
            name='Role Test Section',
            from_station='Station C',
            to_station='Station D',
        )
        self.engineer = User.objects.create_user(
            username='engineer',
            password='test-password',
        )
        Group.objects.get_or_create(name='Maintenance Engineer')[0].user_set.add(
            self.engineer
        )
        self.supervisor = User.objects.create_user(
            username='supervisor',
            password='test-password',
        )
        Group.objects.get_or_create(name='Maintenance Supervisor')[0].user_set.add(
            self.supervisor
        )
        self.admin = User.objects.create_user(
            username='rail-admin',
            password='test-password',
        )
        Group.objects.get_or_create(name='Admin')[0].user_set.add(self.admin)

    def make_request(self, submitted_by, assigned_to=None):
        return MaintenanceRequest.objects.create(
            section=self.section,
            work_type='TRACK_REPAIR',
            description='Role workflow test',
            duration_minutes=45,
            priority='HIGH',
            submitted_by=submitted_by,
            assigned_to=assigned_to,
        )

    def test_engineer_dashboard_and_request_list_are_scoped(self):
        own_request = self.make_request(self.engineer, self.supervisor)
        other_user = User.objects.create_user(username='other')
        self.make_request(other_user)
        self.client.force_login(self.engineer)

        dashboard_response = self.client.get(reverse('dashboard'))
        list_response = self.client.get(reverse('maintenance_request_list'))

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertContains(dashboard_response, 'YOUR RAILWAY WORKSPACE')
        self.assertContains(dashboard_response, 'staff-metric-card')
        self.assertContains(dashboard_response, 'staff-shortcut')
        self.assertContains(dashboard_response, 'How this workspace works')
        self.assertNotContains(dashboard_response, 'href="/about/"')
        self.assertNotContains(dashboard_response, 'public-top-navbar')
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(
            list(list_response.context['maintenance_requests']),
            [own_request],
        )

    def test_supervisor_dashboard_shows_assigned_work_workspace(self):
        assigned_request = self.make_request(self.engineer, self.supervisor)
        self.client.force_login(self.supervisor)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Maintenance Supervisor workspace')
        self.assertContains(response, 'Assigned maintenance work')
        self.assertContains(response, f'Request #{assigned_request.id}')
        self.assertContains(response, 'Record each stage')
        self.assertNotContains(response, 'href="/about/"')
        self.assertNotContains(response, 'public-top-navbar')

    def test_public_about_page_lists_protected_workspace_pages(self):
        response = self.client.get(reverse('about'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="Public navigation"')
        self.assertContains(response, 'href="/accounts/login/"')
        self.assertContains(response, 'href="/contact/"')
        self.assertContains(response, 'Operations Workspace Pages')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, 'Railway Operations Dashboard')
        self.assertContains(response, 'Maintenance Engineer Dashboard')
        self.assertContains(response, 'Page access is enforced by the server')

    def test_root_is_public_landing_page_for_visitors_and_admins(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'operations/public_home.html')
        self.assertContains(response, 'Plan maintenance around railway operations')
        self.assertContains(response, 'href="/accounts/login/"')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, 'href="/contact/"')

        self.client.force_login(self.admin)
        admin_response = self.client.get(reverse('home'))

        self.assertEqual(admin_response.status_code, 200)
        self.assertTemplateUsed(admin_response, 'operations/public_home.html')
        self.assertContains(admin_response, 'Open Dashboard')
        self.assertNotContains(admin_response, 'public-top-navbar')

    def test_public_contact_page_shows_demo_contact_details(self):
        response = self.client.get(reverse('contact'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Contact Us')
        self.assertContains(response, 'railway-block-planning@example.com')
        self.assertContains(response, 'Demo Campus, Ludhiana, Punjab')
        self.assertContains(response, 'fictional sample data')
        self.assertContains(response, 'href="/accounts/login/"')
        self.assertContains(response, 'href="/about/"')

    def test_controller_dashboard_shows_scheduled_movements(self):
        controller = User.objects.create_user(
            username='controller',
            password='test-password',
        )
        Group.objects.get_or_create(
            name='Operations Controller'
        )[0].user_set.add(controller)
        train = Train.objects.create(
            train_number='12951',
            train_name='Test Express',
        )
        today = timezone.localdate()
        start_time = timezone.make_aware(
            datetime.combine(today, time(10, 0))
        )
        TrainSchedule.objects.create(
            train=train,
            section=self.section,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=30),
        )
        self.client.force_login(controller)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            'operations/controller_dashboard.html',
        )
        self.assertEqual(response.context['scheduled_trains'], 1)
        self.assertEqual(response.context['scheduled_movements'], 1)

    def test_admin_dashboard_and_period_reports_render(self):
        self.client.force_login(self.admin)

        dashboard_response = self.client.get(reverse('dashboard'))
        report_response = self.client.get(
            reverse('reports'),
            {'period': 'monthly'},
        )
        invalid_period_response = self.client.get(
            reverse('reports'),
            {'period': 'yearly'},
        )

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertNotContains(dashboard_response, 'href="/about/"')
        self.assertNotContains(dashboard_response, 'public-top-navbar')
        self.assertEqual(
            dashboard_response.context['total_registered_users'],
            3,
        )
        self.assertEqual(report_response.status_code, 200)
        self.assertEqual(
            report_response.context['planning_period'],
            'monthly',
        )
        self.assertEqual(invalid_period_response.status_code, 400)

    def test_multi_request_optimizer_page_renders(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse('optimize_all_requests'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            'operations/multi_request_optimizer.html',
        )
        self.assertEqual(response.context['live_context']['trains'], [])

    def test_supervisor_sees_only_assigned_requests(self):
        assigned_request = self.make_request(None, self.supervisor)
        unassigned_request = self.make_request(None)
        self.client.force_login(self.supervisor)

        response = self.client.get(reverse('maintenance_request_list'))

        self.assertEqual(response.status_code, 200)
        request_page = response.context['maintenance_requests']
        request_rows = getattr(request_page, 'object_list', request_page)
        visible_ids = [
            row.id if hasattr(row, 'id') else row
            for row in request_rows
        ]
        self.assertIn(assigned_request.id, visible_ids)
        self.assertNotIn(unassigned_request.id, visible_ids)

    def test_engineer_cannot_set_workflow_status_when_submitting(self):
        self.client.force_login(self.engineer)

        response = self.client.post(
            reverse('maintenance_request_create'),
            {
                'section': self.section.id,
                'work_type': 'TRACK_REPAIR',
                'description': 'Cracked sleeper reported',
                'duration_minutes': 45,
                'priority': 'HIGH',
                'status': 'COMPLETED',
            },
        )

        self.assertRedirects(response, reverse('maintenance_request_list'))
        created_request = MaintenanceRequest.objects.get(
            description='Cracked sleeper reported'
        )
        self.assertEqual(created_request.submitted_by, self.engineer)
        self.assertEqual(created_request.status, 'PENDING')
        self.assertTrue(
            AuditLog.objects.filter(
                action='maintenance_request_submitted',
                object_id=str(created_request.id),
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.admin).exists()
        )

    def test_engineer_planner_is_limited_to_own_pending_requests(self):
        own_request = self.make_request(self.engineer)
        other_user = User.objects.create_user(username='another-engineer')
        self.make_request(other_user)
        self.client.force_login(self.engineer)

        response = self.client.get(reverse('ai_block_planner'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['pending_requests']),
            [own_request],
        )

    def test_admin_can_reject_proposed_plan_with_recorded_reason(self):
        maintenance_request = self.make_request(self.engineer)
        maintenance_request.status = 'PLANNED'
        maintenance_request.save(update_fields=['status'])
        plan_start = timezone.now() + timedelta(days=1)
        plan = BlockPlan.objects.create(
            maintenance_request=maintenance_request,
            start_time=plan_start,
            end_time=plan_start + timedelta(minutes=45),
        )
        self.client.force_login(self.admin)

        list_response = self.client.get(reverse('block_plan_list'))
        self.assertEqual(list_response.status_code, 200)
        self.assertContains(
            list_response,
            reverse('reject_block_plan', args=[plan.id]),
        )

        response = self.client.post(
            reverse('reject_block_plan', args=[plan.id]),
            {'reason': 'Conflicts with the updated operating plan.'},
        )

        plan.refresh_from_db()
        maintenance_request.refresh_from_db()
        self.assertRedirects(response, reverse('block_plan_list'))
        self.assertEqual(plan.status, 'REJECTED')
        self.assertEqual(
            plan.decision_reason,
            'Conflicts with the updated operating plan.',
        )
        self.assertEqual(plan.decided_by, self.admin)
        self.assertIsNotNone(plan.decided_at)
        self.assertEqual(maintenance_request.status, 'REJECTED')
        self.assertTrue(
            AuditLog.objects.filter(
                action='block_plan_rejected',
                object_id=str(plan.id),
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.engineer,
                message__contains='was rejected',
            ).exists()
        )

    def test_notification_reading_is_limited_to_recipient(self):
        notification = Notification.objects.create(
            recipient=self.engineer,
            message='A maintenance request needs review.',
            target_url=reverse('maintenance_request_list'),
        )
        self.client.force_login(self.supervisor)

        forbidden_response = self.client.post(
            reverse('mark_notification_read', args=[notification.id])
        )

        self.assertEqual(forbidden_response.status_code, 404)
        notification.refresh_from_db()
        self.assertIsNone(notification.read_at)

        self.client.force_login(self.engineer)
        response = self.client.post(
            reverse('mark_notification_read', args=[notification.id])
        )

        notification.refresh_from_db()
        self.assertRedirects(response, reverse('notification_list'))
        self.assertIsNotNone(notification.read_at)

    def test_admin_can_reschedule_and_create_replacement_plan(self):
        maintenance_request = self.make_request(self.engineer)
        maintenance_request.status = 'AWAITING_APPROVAL'
        maintenance_request.save(update_fields=['status'])
        plan_start = timezone.now() + timedelta(days=1)
        plan = BlockPlan.objects.create(
            maintenance_request=maintenance_request,
            start_time=plan_start,
            end_time=plan_start + timedelta(minutes=45),
            status='APPROVED',
        )
        self.client.force_login(self.admin)
        replacement_start = timezone.now() + timedelta(days=2)
        replacement_end = replacement_start + timedelta(minutes=45)

        response = self.client.post(
            reverse('reschedule_block_plan', args=[plan.id]),
            {
                'start_time': replacement_start.strftime('%Y-%m-%dT%H:%M'),
                'end_time': replacement_end.strftime('%Y-%m-%dT%H:%M'),
                'reason': 'Conflict with controlled train movement.',
            },
        )

        plan.refresh_from_db()
        maintenance_request.refresh_from_db()
        replacement = maintenance_request.block_plan.filter(status='PROPOSED').first()
        self.assertRedirects(response, reverse('block_plan_list'))
        self.assertEqual(plan.status, 'RESCHEDULED')
        self.assertIsNotNone(replacement)
        self.assertEqual(replacement.rescheduled_from, plan)
        self.assertEqual(maintenance_request.status, 'AWAITING_APPROVAL')
        self.assertTrue(
            AuditLog.objects.filter(
                action='block_plan_rescheduled',
                object_id=str(plan.id),
            ).exists()
        )

    def test_duplicate_active_request_is_rejected(self):
        first_request = self.make_request(self.engineer)
        first_request.description = 'Cracked rail section'
        first_request.status = 'PENDING'
        first_request.save(update_fields=['description', 'status'])
        self.client.force_login(self.engineer)

        response = self.client.post(
            reverse('maintenance_request_create'),
            {
                'section': self.section.id,
                'work_type': 'TRACK_REPAIR',
                'description': 'Cracked rail section',
                'duration_minutes': 45,
                'priority': 'HIGH',
                'workers_required': 2,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'duplicate active maintenance request')
        self.assertEqual(
            MaintenanceRequest.objects.filter(
                description='Cracked rail section'
            ).count(),
            1,
        )

    def test_controller_conflict_and_calendar_pages_render(self):
        self.client.force_login(
            User.objects.filter(username='controller').first()
            or self.admin
        )
        # The regular role setup has no controller user; Admin has controller access
        # and is valid for these read-only planning views.
        conflict_response = self.client.get(reverse('train_conflict_analysis'))
        calendar_response = self.client.get(reverse('block_calendar'))

        self.assertEqual(conflict_response.status_code, 200)
        self.assertTemplateUsed(
            conflict_response,
            'operations/train_conflict_analysis.html',
        )
        self.assertEqual(calendar_response.status_code, 200)
        self.assertTemplateUsed(
            calendar_response,
            'operations/block_calendar.html',
        )

    def test_non_admin_cannot_reject_plan(self):
        maintenance_request = self.make_request(self.engineer)
        plan_start = timezone.now() + timedelta(days=1)
        plan = BlockPlan.objects.create(
            maintenance_request=maintenance_request,
            start_time=plan_start,
            end_time=plan_start + timedelta(minutes=45),
        )
        self.client.force_login(self.engineer)

        self.client.post(
            reverse('reject_block_plan', args=[plan.id]),
            {'reason': 'Not authorized'},
        )

        plan.refresh_from_db()
        self.assertEqual(plan.status, 'PROPOSED')

    def test_admin_can_create_staff_account_with_role(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse('user_management_create'),
            {
                'username': 'new-supervisor',
                'first_name': 'New',
                'last_name': 'Supervisor',
                'email': 'new-supervisor@example.test',
                'is_active': 'on',
                'role': 'Maintenance Supervisor',
                'password1': 'Strong-test-password-2026!',
                'password2': 'Strong-test-password-2026!',
            },
        )

        new_user = User.objects.get(username='new-supervisor')
        self.assertRedirects(response, reverse('user_management_list'))
        self.assertTrue(new_user.check_password('Strong-test-password-2026!'))
        self.assertTrue(
            new_user.groups.filter(name='Maintenance Supervisor').exists()
        )

    def test_non_admin_cannot_manage_user_accounts(self):
        self.client.force_login(self.engineer)

        response = self.client.get(reverse('user_management_list'))

        self.assertRedirects(response, reverse('dashboard'))

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_admin_password_reset_sends_single_user_one_time_link(self):
        target = User.objects.create_user(
            username='reset-target',
            email='reset-target@example.test',
            password='Initial-test-password-2026!',
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse('send_user_password_reset', args=[target.id])
        )

        self.assertRedirects(response, reverse('user_management_list'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [target.email])
        self.assertIn('/accounts/reset/', mail.outbox[0].body)


class MaintenanceExecutionWorkflowTests(TestCase):

    def setUp(self):
        self.section = RailwaySection.objects.create(
            section_code='EXEC01',
            name='Execution Test Section',
            from_station='Station E',
            to_station='Station F',
        )
        self.engineer = User.objects.create_user(
            username='execution-engineer',
            password='test-password',
        )
        Group.objects.get_or_create(name='Maintenance Engineer')[0].user_set.add(
            self.engineer
        )
        self.supervisor = User.objects.create_user(
            username='execution-supervisor',
            password='test-password',
        )
        Group.objects.get_or_create(name='Maintenance Supervisor')[0].user_set.add(
            self.supervisor
        )
        self.controller = User.objects.create_user(
            username='execution-controller',
            password='test-password',
        )
        Group.objects.get_or_create(name='Operations Controller')[0].user_set.add(
            self.controller
        )
        self.admin = User.objects.create_user(
            username='execution-admin',
            password='test-password',
        )
        Group.objects.get_or_create(name='Admin')[0].user_set.add(self.admin)

        self.maintenance_request = MaintenanceRequest.objects.create(
            section=self.section,
            work_type='SIGNAL',
            description='Inspect signal relay',
            duration_minutes=120,
            priority='HIGH',
            status='PLANNED',
            submitted_by=self.engineer,
            assigned_to=self.supervisor,
        )
        self.plan = BlockPlan.objects.create(
            maintenance_request=self.maintenance_request,
            start_time=timezone.now() + timedelta(days=1),
            end_time=timezone.now() + timedelta(days=1, hours=2),
            status='APPROVED',
        )
        self.execution = MaintenanceExecution.objects.create(
            maintenance_request=self.maintenance_request,
        )

    def post_progress(self, status, note=''):
        return self.client.post(
            reverse('maintenance_work', args=[self.maintenance_request.id]),
            {'to_status': status, 'note': note},
        )

    def test_staff_progress_requires_sequential_safety_stages(self):
        self.client.force_login(self.supervisor)

        response = self.post_progress('IN_PROGRESS')
        self.execution.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.execution.status, 'NOT_STARTED')

        self.post_progress('TEAM_ARRIVED')
        self.post_progress('SAFETY_CHECKED', 'Trackside checklist complete.')
        self.post_progress('IN_PROGRESS')
        self.post_progress('COMPLETED', 'Signal inspection completed safely.')
        self.execution.refresh_from_db()

        self.assertEqual(self.execution.status, 'COMPLETED')
        self.assertIsNotNone(self.execution.actual_start)
        self.assertIsNotNone(self.execution.actual_end)
        self.assertEqual(
            self.execution.events.count(),
            4,
        )

    def test_only_assigned_supervisor_can_advance_execution(self):
        other_supervisor = User.objects.create_user(
            username='other-supervisor',
            password='test-password',
        )
        Group.objects.get(name='Maintenance Supervisor').user_set.add(
            other_supervisor
        )
        self.client.force_login(other_supervisor)

        response = self.post_progress('TEAM_ARRIVED')

        self.assertEqual(response.status_code, 302)
        self.execution.refresh_from_db()
        self.assertEqual(self.execution.status, 'NOT_STARTED')

    def test_full_completion_requires_evidence_inspection_and_admin_release(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.supervisor)
                self.post_progress('TEAM_ARRIVED')
                self.post_progress('SAFETY_CHECKED', 'Trackside checklist complete.')
                self.post_progress('IN_PROGRESS')
                self.post_progress('COMPLETED', 'Signal inspection completed safely.')
                self.post_progress(
                    'INSPECTION_PENDING',
                    'Completion submitted for independent inspection.',
                )
                self.execution.refresh_from_db()
                self.assertEqual(self.execution.status, 'INSPECTION_PENDING')

                self.client.post(
                    reverse(
                        'upload_maintenance_evidence',
                        args=[self.maintenance_request.id],
                    ),
                    {
                        'evidence_type': 'AFTER',
                        'caption': 'Post-work signal condition',
                        'file': SimpleUploadedFile(
                            'after.png',
                            b'\x89PNG\r\n\x1a\nsample-image-data',
                            content_type='image/png',
                        ),
                    },
                )
                self.client.force_login(self.controller)
                self.client.post(
                    reverse(
                        'upload_maintenance_evidence',
                        args=[self.maintenance_request.id],
                    ),
                    {
                        'evidence_type': 'INSPECTION',
                        'caption': 'Independent inspection report',
                        'file': SimpleUploadedFile(
                            'inspection.pdf',
                            b'%PDF-1.4\ninspection-data',
                            content_type='application/pdf',
                        ),
                    },
                )
                self.client.post(
                    reverse(
                        'verify_maintenance_work',
                        args=[self.maintenance_request.id],
                    )
                )
                self.execution.refresh_from_db()
                self.assertEqual(self.execution.status, 'VERIFIED')
                self.assertEqual(self.maintenance_request.block_plan.first().status, 'APPROVED')

                self.client.post(
                    reverse(
                        'release_maintenance_block',
                        args=[self.maintenance_request.id],
                    )
                )
                self.execution.refresh_from_db()
                self.assertEqual(self.execution.status, 'VERIFIED')

                self.client.force_login(self.admin)
                self.client.post(
                    reverse(
                        'release_maintenance_block',
                        args=[self.maintenance_request.id],
                    )
                )
                self.execution.refresh_from_db()
                self.maintenance_request.refresh_from_db()
                self.plan.refresh_from_db()
                self.assertEqual(self.execution.status, 'RELEASED')
                self.assertEqual(self.maintenance_request.status, 'COMPLETED')
                self.assertEqual(self.plan.status, 'COMPLETED')
                self.assertEqual(self.execution.evidence.count(), 2)
                self.assertEqual(
                    AuditLog.objects.filter(
                        action='maintenance_progress_changed'
                    ).count(),
                    5,
                )
                self.assertTrue(
                    Notification.objects.filter(
                        recipient=self.engineer,
                        message__contains='progressed',
                    ).exists()
                )

    def test_upload_rejects_mismatched_file_content(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.supervisor)
                response = self.client.post(
                    reverse(
                        'upload_maintenance_evidence',
                        args=[self.maintenance_request.id],
                    ),
                    {
                        'evidence_type': 'AFTER',
                        'caption': 'Fake image',
                        'file': SimpleUploadedFile(
                            'fake.png',
                            b'not-a-png',
                            content_type='image/png',
                        ),
                    },
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(self.execution.evidence.count(), 0)


@override_settings(
    DEMO_LOGIN_ENABLED=True,
    ALLOWED_HOSTS=['localhost', 'testserver'],
)
class DevelopmentLoginTests(TestCase):
    def test_login_page_has_public_login_about_and_contact_navigation(self):
        response = self.client.get(reverse('login'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="Public navigation"')
        self.assertContains(response, 'href="/accounts/login/"')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, 'href="/contact/"')

    def test_local_demo_buttons_create_and_sign_in_with_expected_roles(self):
        response = self.client.post(
            reverse('demo_role_login', kwargs={'role': 'admin'}),
            HTTP_HOST='localhost',
        )
        self.assertRedirects(response, reverse('dashboard'))
        admin = User.objects.get(username='Admin')
        self.assertTrue(admin.is_superuser)

        self.client.post(
            reverse('logout'),
            HTTP_HOST='localhost',
        )
        response = self.client.post(
            reverse('demo_role_login', kwargs={'role': 'staff'}),
            HTTP_HOST='localhost',
        )
        self.assertRedirects(
            response,
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        staff = User.objects.get(username='Rahul')
        self.assertFalse(staff.is_superuser)
        self.assertEqual(staff.first_name, 'Rahul')
        self.assertTrue(staff.groups.filter(name='Maintenance Engineer').exists())
        dashboard_response = self.client.get(
            reverse('dashboard'),
            HTTP_HOST='localhost',
        )
        self.assertContains(
            dashboard_response,
            'Signed in as Rahul (Maintenance Engineer).',
        )
        self.assertContains(dashboard_response, 'data-auto-dismiss="12000"')

    def test_demo_login_rejects_non_local_requests(self):
        response = self.client.post(
            reverse('demo_role_login', kwargs={'role': 'admin'}),
            HTTP_HOST='localhost',
            REMOTE_ADDR='192.0.2.10',
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username='Admin').exists())

    def test_staff_signup_creates_only_an_engineer_role(self):
        response = self.client.post(
            reverse('staff_signup'),
            {
                'username': 'new-engineer',
                'first_name': 'New',
                'last_name': 'Engineer',
                'email': 'engineer@example.test',
                'password1': 'Railway-Valid-Pass-8392!',
                'password2': 'Railway-Valid-Pass-8392!',
            },
            HTTP_HOST='localhost',
        )
        self.assertRedirects(response, reverse('dashboard'))
        staff = User.objects.get(username='new-engineer')
        self.assertTrue(staff.groups.filter(name='Maintenance Engineer').exists())
        self.assertFalse(staff.is_superuser)
        self.assertFalse(staff.groups.filter(name='Admin').exists())

    def test_seed_demo_data_is_repeatable_and_creates_expected_workflows(self):
        call_command('seed_demo_data', verbosity=0)
        first_counts = (
            RailwaySection.objects.count(),
            Train.objects.count(),
            TrainSchedule.objects.count(),
            MaintenanceRequest.objects.count(),
            BlockPlan.objects.count(),
        )

        proposed_plan = BlockPlan.objects.get(
            maintenance_request__description=(
                'DEMO SAMPLE - Request with proposed plan'
            )
        )
        proposed_plan.status = 'REJECTED'
        proposed_plan.decision_reason = 'Demonstration rejection'
        proposed_plan.save(update_fields=['status', 'decision_reason'])
        approved_plan = BlockPlan.objects.get(
            maintenance_request__description=(
                'DEMO SAMPLE - Request with approved plan'
            )
        )
        approved_plan.decision_reason = ''
        approved_plan.save(update_fields=['decision_reason'])

        call_command('seed_demo_data', verbosity=0)
        second_counts = (
            RailwaySection.objects.count(),
            Train.objects.count(),
            TrainSchedule.objects.count(),
            MaintenanceRequest.objects.count(),
            BlockPlan.objects.count(),
        )

        self.assertEqual(first_counts, (2, 4, 7, 5, 2))
        self.assertEqual(second_counts, first_counts)
        proposed_plan.refresh_from_db()
        self.assertEqual(proposed_plan.status, 'REJECTED')
        self.assertTrue(User.objects.get(username='Admin').is_superuser)
        self.assertTrue(
            User.objects.get(username='Rahul')
            .groups.filter(name='Maintenance Engineer')
            .exists()
        )

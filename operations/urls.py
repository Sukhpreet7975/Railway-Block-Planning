from django.urls import path
from . import views

urlpatterns = [
    path('', views.public_home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('reports/', views.reports, name='reports'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Railway Section CRUD
    path('assets/', views.assets, name='assets'),
    path('assets/add/', views.asset_create, name='asset_create'),
    path('assets/edit/<int:asset_id>/', views.asset_update, name='asset_update'),
    path('assets/delete/<int:asset_id>/', views.asset_delete, name='asset_delete'),
    path('railway-data/', views.railway_data, name='railway_data'),
    path('railway-data/zones/add/', views.railway_zone_create, name='railway_zone_create'),
    path('railway-data/divisions/add/', views.railway_division_create, name='railway_division_create'),
    path('railway-data/stations/add/', views.railway_station_create, name='railway_station_create'),
    path('sections/', views.section_list, name='section_list'),
    path('sections/add/', views.section_create, name='section_create'),
    path('sections/edit/<int:section_id>/', views.section_update, name='section_update'),
    path('sections/delete/<int:section_id>/', views.section_delete, name='section_delete'),

    # Train Management
    path('trains/', views.train_list, name='train_list'),
    path('trains/add/', views.train_create, name='train_create'),
    path('trains/edit/<int:train_id>/', views.train_update, name='train_update'),
    path('trains/delete/<int:train_id>/', views.train_delete, name='train_delete'),

    # Train Schedules CRUD
    path('train-schedules/', views.train_schedule_list, name='train_schedule_list'),
    path('train-schedules/add/', views.train_schedule_create, name='train_schedule_create'),
    path('train-schedules/edit/<int:schedule_id>/', views.train_schedule_update, name='train_schedule_update'),
    path('train-schedules/delete/<int:schedule_id>/', views.train_schedule_delete, name='train_schedule_delete'),   

    path('section/<int:section_id>/', views.section_details, name='section_details'),
    path('request-demo/', views.request_demo, name='request_demo'),
path('live-train-status/', views.live_train_status, name='live_train_status'),
    path('train-conflicts/', views.train_conflict_analysis, name='train_conflict_analysis'),
    path('block-calendar/', views.block_calendar, name='block_calendar'),
    path('notifications/', views.notification_list, name='notification_list'),
    path(
        'notifications/<int:notification_id>/read/',
        views.mark_notification_read,
        name='mark_notification_read',
    ),
    path('audit-log/', views.audit_log_list, name='audit_log_list'),
    path('users/', views.user_management_list, name='user_management_list'),
    path('users/add/', views.user_management_create, name='user_management_create'),
    path(
        'users/<int:user_id>/edit/',
        views.user_management_update,
        name='user_management_update',
    ),
    path(
        'users/<int:user_id>/password-reset/',
        views.send_user_password_reset,
        name='send_user_password_reset',
    ),
    # Maintenance Request CRUD
    path(
        'maintenance-requests/',
        views.maintenance_request_list,
        name='maintenance_request_list'
    ),

    path(
        'maintenance-requests/add/',
        views.maintenance_request_create,
        name='maintenance_request_create'
    ),

    path(
        'maintenance-requests/edit/<int:request_id>/',
        views.maintenance_request_update,
        name='maintenance_request_update'
    ),

    path(
        'maintenance-requests/delete/<int:request_id>/',
        views.maintenance_request_delete,
        name='maintenance_request_delete'
    ),
    path(
        'maintenance-requests/<int:request_id>/work/',
        views.maintenance_work,
        name='maintenance_work',
    ),
    path(
        'maintenance-requests/<int:request_id>/evidence/',
        views.upload_maintenance_evidence,
        name='upload_maintenance_evidence',
    ),
    path(
        'maintenance-requests/<int:request_id>/verify/',
        views.verify_maintenance_work,
        name='verify_maintenance_work',
    ),
    path(
        'maintenance-requests/<int:request_id>/release/',
        views.release_maintenance_block,
        name='release_maintenance_block',
    ),
    path(
        'maintenance-evidence/<int:evidence_id>/download/',
        views.download_maintenance_evidence,
        name='download_maintenance_evidence',
    ),

    path(
        'ai-planner/',
        views.ai_block_planner,
        name='ai_block_planner'
    ),

    path(
        'block-plans/',
        views.block_plan_list,
        name='block_plan_list'
    ),

    path(
        'block-plans/approve/<int:plan_id>/',
        views.approve_block_plan,
        name='approve_block_plan'
    ),

    path(
        'block-plans/reject/<int:plan_id>/',
        views.reject_block_plan,
        name='reject_block_plan'
    ),

    path(
        'block-plans/cancel/<int:plan_id>/',
        views.cancel_block_plan,
        name='cancel_block_plan'
    ),
    path(
        'block-plans/reschedule/<int:plan_id>/',
        views.reschedule_block_plan,
        name='reschedule_block_plan'
    ),

    path(
        'optimize-all/',
        views.optimize_all_requests,
        name='optimize_all_requests'
    ),

    path(
        'optimize-all/save/',
        views.save_optimized_plans,
        name='save_optimized_plans'
    ),
]
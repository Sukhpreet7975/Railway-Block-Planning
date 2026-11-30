from django.contrib import admin
from .models import (
    RailwaySection,
    Train,
    TrainSchedule,
    MaintenanceRequest,
    BlockPlan,
    MaintenanceExecution,
    MaintenanceProgressEvent,
    MaintenanceEvidence,
    AuditLog,
    Notification,
    LiveTrainSnapshot,
    RailwayZone,
    RailwayDivision,
    RailwayStation,
    RailwayAsset,
    StaffSectionAssignment,
)

@admin.register(RailwaySection)
class RailwaySectionAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'section_code',
        'name',
        'from_station',
        'to_station',
        'is_active'
    )
    search_fields = ('section_code', 'name')
    list_filter = ('is_active',)


@admin.register(Train)
class TrainAdmin(admin.ModelAdmin):
    list_display = ('id', 'train_number', 'train_name')
    search_fields = ('train_number', 'train_name')


@admin.register(TrainSchedule)
class TrainScheduleAdmin(admin.ModelAdmin):
    list_display = ('id', 'train', 'section', 'start_time', 'end_time')
    list_filter = ('section',)


@admin.register(MaintenanceRequest)
class MaintenanceRequestAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'section',
        'work_type',
        'priority',
        'duration_minutes',
        'status',
        'submitted_by',
        'assigned_to',
    )
    list_filter = ('priority', 'status', 'work_type')
    search_fields = ('description', 'submitted_by__username', 'assigned_to__username')

@admin.register(BlockPlan)
class BlockPlanAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'maintenance_request',
        'start_time',
        'end_time',
        'status',
        'decided_by',
        'created_at'
    )

    list_filter = ('status',)

    search_fields = (
        'maintenance_request__description',
        'maintenance_request__section__name'
    )


@admin.register(MaintenanceExecution)
class MaintenanceExecutionAdmin(admin.ModelAdmin):
    list_display = (
        'maintenance_request',
        'status',
        'actual_start',
        'actual_end',
        'inspected_by',
        'released_by',
    )
    list_filter = ('status',)
    search_fields = ('maintenance_request__description',)


@admin.register(MaintenanceProgressEvent)
class MaintenanceProgressEventAdmin(admin.ModelAdmin):
    list_display = ('execution', 'from_status', 'to_status', 'actor', 'created_at')
    list_filter = ('to_status',)
    readonly_fields = ('execution', 'from_status', 'to_status', 'actor', 'note', 'created_at')


@admin.register(MaintenanceEvidence)
class MaintenanceEvidenceAdmin(admin.ModelAdmin):
    list_display = ('execution', 'evidence_type', 'uploaded_by', 'created_at')
    list_filter = ('evidence_type',)
    readonly_fields = ('execution', 'evidence_type', 'file', 'caption', 'uploaded_by', 'created_at')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action', 'object_type', 'object_id')
    list_filter = ('action', 'object_type')
    readonly_fields = ('actor', 'action', 'object_type', 'object_id', 'details', 'created_at')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'message', 'created_at', 'read_at')
    list_filter = ('read_at',)
    readonly_fields = ('recipient', 'message', 'target_url', 'created_at', 'read_at')


@admin.register(LiveTrainSnapshot)
class LiveTrainSnapshotAdmin(admin.ModelAdmin):
    list_display = ('train_number', 'train_name', 'status', 'is_stale', 'fetched_at')
    list_filter = ('is_stale',)
    search_fields = ('train_number', 'train_name')
    readonly_fields = (
        'train_number',
        'train_name',
        'status',
        'is_stale',
        'raw_data',
        'fetched_at',
    )


@admin.register(RailwayZone)
class RailwayZoneAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(RailwayDivision)
class RailwayDivisionAdmin(admin.ModelAdmin):
    list_display = ('zone', 'code', 'name')
    list_filter = ('zone',)
    search_fields = ('code', 'name')


@admin.register(RailwayStation)
class RailwayStationAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'division')
    list_filter = ('division',)
    search_fields = ('code', 'name')


@admin.register(RailwayAsset)
class RailwayAssetAdmin(admin.ModelAdmin):
    list_display = ('asset_code', 'name', 'asset_type', 'section', 'is_active')
    list_filter = ('asset_type', 'is_active', 'section')
    search_fields = ('asset_code', 'name', 'location')


@admin.register(StaffSectionAssignment)
class StaffSectionAssignmentAdmin(admin.ModelAdmin):
    list_display = ('user', 'section', 'is_available', 'assigned_at')
    list_filter = ('is_available', 'section')
    search_fields = ('user__username', 'section__section_code')
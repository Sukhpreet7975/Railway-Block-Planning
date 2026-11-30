from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm, UserCreationForm
from django.contrib.auth.models import Group
from .models import (
    RailwaySection,
    Train,
    TrainSchedule,
    MaintenanceRequest,
    MaintenanceExecution,
    MaintenanceEvidence,
    RailwayAsset,
    RailwayZone,
    RailwayDivision,
    RailwayStation,
    StaffSectionAssignment,
)
from django.contrib.auth import get_user_model

User = get_user_model()

STAFF_ROLE_CHOICES = [
    ('Admin', 'Admin'),
    ('Operations Controller', 'Operations Controller'),
    ('Maintenance Engineer', 'Maintenance Engineer'),
    ('Maintenance Supervisor', 'Maintenance Supervisor'),
]


def assign_staff_role(user, role_name):
    role_group, _ = Group.objects.get_or_create(name=role_name)
    user.groups.set([role_group])


class RailwayZoneForm(forms.ModelForm):
    class Meta:
        model = RailwayZone
        fields = ['code', 'name']
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
        }


class RailwayDivisionForm(forms.ModelForm):
    class Meta:
        model = RailwayDivision
        fields = ['zone', 'code', 'name']
        widgets = {
            'zone': forms.Select(attrs={'class': 'form-select'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
        }


class RailwayStationForm(forms.ModelForm):
    class Meta:
        model = RailwayStation
        fields = ['division', 'code', 'name']
        widgets = {
            'division': forms.Select(attrs={'class': 'form-select'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
        }


class RailwayAssetForm(forms.ModelForm):
    class Meta:
        model = RailwayAsset
        fields = [
            'section',
            'asset_code',
            'name',
            'asset_type',
            'location',
            'condition',
            'is_active',
        ]
        widgets = {
            'section': forms.Select(attrs={'class': 'form-select'}),
            'asset_code': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'asset_type': forms.Select(attrs={'class': 'form-select'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'condition': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class RailwaySectionForm(forms.ModelForm):
    class Meta:
        model = RailwaySection
        fields = [
            'section_code',
            'name',
            'from_station',
            'to_station',
            'distance_km',
            'is_active',
            'zone',
            'division',
            'track_line',
            'line_information',
        ]
        widgets = {
            'section_code': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter section code'
            }),
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter section name'
            }),
            'from_station': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Starting station'
            }),
            'to_station': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Destination station'
            }),
            'distance_km': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Distance in KM',
                'step': '0.01'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }


class TrainForm(forms.ModelForm):
    class Meta:
        model = Train
        fields = ['train_number', 'train_name']
        widgets = {
            'train_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter train number'
            }),
            'train_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter train name'
            }),
        }

class TrainScheduleForm(forms.ModelForm):
    class Meta:
        model = TrainSchedule
        fields = [
            'train',
            'section',
            'start_time',
            'end_time',
            'direction'
        ]

        widgets = {
            'train': forms.Select(attrs={
                'class': 'form-select'
            }),
            'section': forms.Select(attrs={
                'class': 'form-select'
            }),
            'start_time': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }, format='%Y-%m-%dT%H:%M'),
            'end_time': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }, format='%Y-%m-%dT%H:%M'),
            'direction': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Example: Up or Down'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['start_time'].input_formats = [
            '%Y-%m-%dT%H:%M'
        ]
        self.fields['end_time'].input_formats = [
            '%Y-%m-%dT%H:%M'
        ]

    def clean(self):
        cleaned_data = super().clean()

        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        if start_time and end_time and end_time <= start_time:
            raise forms.ValidationError(
                'End time must be later than start time.'
            )

        return cleaned_data

class MaintenanceRequestForm(forms.ModelForm):
    class Meta:
        model = MaintenanceRequest
        fields = [
            'section',
            'work_type',
            'description',
            'duration_minutes',
            'priority',
            'preferred_start',
            'requested_date',
            'asset',
            'track_line',
            'workers_required',
            'equipment_required',
            'safety_requirements',
            'supporting_document',
        ]

        widgets = {
            'section': forms.Select(attrs={
                'class': 'form-select'
            }),

            'work_type': forms.Select(attrs={
                'class': 'form-select'
            }),

            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Describe the maintenance work'
            }),

            'duration_minutes': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Duration in minutes',
                'min': '1'
            }),

            'priority': forms.Select(attrs={
                'class': 'form-select'
            }),

            'preferred_start': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }, format='%Y-%m-%dT%H:%M'),
            'requested_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'asset': forms.Select(attrs={'class': 'form-select'}),
            'track_line': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Track or line number',
            }),
            'workers_required': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
            }),
            'equipment_required': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
            }),
            'safety_requirements': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
            }),
            'supporting_document': forms.ClearableFileInput(attrs={
                'class': 'form-control',
            }),

        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['preferred_start'].input_formats = [
            '%Y-%m-%dT%H:%M'
        ]
        self.fields['workers_required'].required = False
        self.fields['workers_required'].initial = 1


class MaintenanceRequestAdminForm(MaintenanceRequestForm):
    assigned_to = forms.ModelChoiceField(
        queryset=User.objects.filter(
            is_active=True,
            groups__name='Maintenance Supervisor',
        ).distinct().order_by('username'),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta(MaintenanceRequestForm.Meta):
        fields = MaintenanceRequestForm.Meta.fields + ['status', 'assigned_to']
        widgets = {
            **MaintenanceRequestForm.Meta.widgets,
            'status': forms.Select(attrs={'class': 'form-select'}),
        }


class RejectBlockPlanForm(forms.Form):
    reason = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Explain why this proposed plan is rejected',
        }),
    )


class RescheduleBlockPlanForm(forms.Form):
    start_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={
            'class': 'form-control',
            'type': 'datetime-local',
        }),
    )
    end_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={
            'class': 'form-control',
            'type': 'datetime-local',
        }),
    )
    reason = forms.CharField(
        min_length=5,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Explain the rescheduling decision',
        }),
    )

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        if start and end and end <= start:
            raise forms.ValidationError('The rescheduled end time must be after the start time.')
        return cleaned


class StaffUserCreateForm(UserCreationForm):
    role = forms.ChoiceField(
        choices=STAFF_ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    assigned_sections = forms.ModelMultipleChoiceField(
        queryset=RailwaySection.objects.filter(is_active=True).order_by('section_code'),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'size': '5'}),
    )
    is_available = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'email',
            'is_active',
        )
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            assign_staff_role(user, self.cleaned_data['role'])
            for section in self.cleaned_data['assigned_sections']:
                StaffSectionAssignment.objects.create(
                    user=user,
                    section=section,
                    is_available=self.cleaned_data['is_available'],
                )
        return user


class StaffSignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control',
                'autocomplete': 'username',
            }),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'autocomplete': 'email',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
        })

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            assign_staff_role(user, 'Maintenance Engineer')
        return user


class StaffUserUpdateForm(forms.ModelForm):
    role = forms.ChoiceField(
        choices=STAFF_ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    assigned_sections = forms.ModelMultipleChoiceField(
        queryset=RailwaySection.objects.filter(is_active=True).order_by('section_code'),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'size': '5'}),
    )
    is_available = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'email',
            'is_active',
        )
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        group_names = set(self.instance.groups.values_list('name', flat=True))
        if 'Operations Controller' in group_names or 'Planner' in group_names:
            self.fields['role'].initial = 'Operations Controller'
        else:
            self.fields['role'].initial = next(
                (
                    role_name
                    for role_name, _ in STAFF_ROLE_CHOICES
                    if role_name in group_names
                ),
                'Admin' if self.instance.is_superuser else 'Maintenance Engineer',
            )
        assignments = StaffSectionAssignment.objects.filter(
            user=self.instance
        )
        self.fields['assigned_sections'].initial = [
            assignment.section_id for assignment in assignments
        ]
        self.fields['is_available'].initial = (
            assignments.filter(is_available=True).exists()
            if assignments.exists()
            else True
        )

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            assign_staff_role(user, self.cleaned_data['role'])
            StaffSectionAssignment.objects.filter(user=user).exclude(
                section__in=self.cleaned_data['assigned_sections']
            ).delete()
            for section in self.cleaned_data['assigned_sections']:
                StaffSectionAssignment.objects.update_or_create(
                    user=user,
                    section=section,
                    defaults={'is_available': self.cleaned_data['is_available']},
                )
        return user


class SelectedUserPasswordResetForm(PasswordResetForm):
    def __init__(self, target_user, *args, **kwargs):
        self.target_user = target_user
        super().__init__(*args, **kwargs)

    def get_users(self, email):
        user = self.target_user
        if (
            user.email
            and user.email.casefold() == email.casefold()
            and user.is_active
            and user.has_usable_password()
        ):
            yield user


class MaintenanceProgressForm(forms.Form):
    to_status = forms.ChoiceField(
        choices=[],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Progress update or safety checklist notes',
        }),
    )

    def __init__(self, *args, allowed_statuses=(), **kwargs):
        super().__init__(*args, **kwargs)
        status_labels = dict(MaintenanceExecution.STATUS_CHOICES)
        self.fields['to_status'].choices = [
            (status, status_labels[status])
            for status in allowed_statuses
        ]

    def clean(self):
        cleaned_data = super().clean()
        to_status = cleaned_data.get('to_status')
        note = (cleaned_data.get('note') or '').strip()
        if to_status in {
            'SAFETY_CHECKED',
            'COMPLETED',
            'INSPECTION_PENDING',
        } and len(note) < 10:
            self.add_error(
                'note',
                'Provide at least 10 characters of checklist or completion detail.',
            )
        return cleaned_data


class MaintenanceEvidenceForm(forms.ModelForm):
    class Meta:
        model = MaintenanceEvidence
        fields = ['evidence_type', 'file', 'caption']
        widgets = {
            'evidence_type': forms.Select(attrs={'class': 'form-select'}),
            'file': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'caption': forms.TextInput(attrs={'class': 'form-control'}),
        }
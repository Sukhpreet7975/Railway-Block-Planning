"""
URL configuration for railway_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from operations.views import ProjectLoginView, demo_role_login, staff_signup

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication URLs
    path('accounts/login/', ProjectLoginView.as_view(), name='login'),
    path('accounts/staff-signup/', staff_signup, name='staff_signup'),
    path(
        'accounts/demo-login/<slug:role>/',
        demo_role_login,
        name='demo_role_login',
    ),
    path('accounts/', include('django.contrib.auth.urls')),

    # Application URLs
    path('', include('operations.urls')),
]

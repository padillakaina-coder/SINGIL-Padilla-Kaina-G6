from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('register/', views.register, name='register'),
    path('login/', views.SingilLoginView.as_view(), name='login'),
    path('logout/', views.SingilLogoutView.as_view(), name='logout'),
    path('dashboard/user/', views.user_dashboard, name='user_dashboard'),
    path('dashboard/admin/', views.admin_dashboard, name='admin_dashboard'),
    path('profile/', views.profile, name='profile'),
    path('profile/edit/', views.profile_edit, name='profile_edit'),
    path('profile/password/', views.SingilPasswordChangeView.as_view(), name='password_change'),
    path('password-reset/', views.SingilPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', views.SingilPasswordResetDoneView.as_view(), name='password_reset_done'),
    path(
        'password-reset/confirm/<uidb64>/<token>/',
        views.SingilPasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path(
        'password-reset/complete/',
        views.SingilPasswordResetCompleteView.as_view(),
        name='password_reset_complete',
    ),
]

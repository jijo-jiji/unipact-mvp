from django.urls import path
from .views import (
    RegisterCompanyView, RegisterClubView, RegisterStudentView, LoginView, LogoutView, CookieTokenRefreshView,
    InviteMemberView, UserView,
    AdminDashboardStatsView, AdminVerificationQueueView, AdminVerifyEntityView, AdminSystemLogsView,
    ClubPublicProfileView, ClubRosterView, StudentPublicProfileView,
    AdminEntityListView, AdminBlockUserView, AdminStudentPoolView,
    ClaimProfileView, ClaimInvitePreviewView, ClubInviteDetailView, TransferOwnershipView,
    AccountSettingsView, DeleteAccountView, DeviceTokenView, PasswordChangeView, PasswordResetRequestView, PasswordResetConfirmView,
    VerifyEmailView, ResendEmailVerificationView, VerifyUniversityEmailView, ResendUniversityEmailView,
    AgreementStatusView, AgreementAcceptView, AdminUserDetailView,
    AdminCreateAccountView, AdminResendInvitationView, AccountInvitationPreviewView, AccountInvitationAcceptView,
)

urlpatterns = [
    path('register/company/', RegisterCompanyView.as_view(), name='register_company'),
    path('register/club/', RegisterClubView.as_view(), name='register_club'),
    path('register/student/', RegisterStudentView.as_view(), name='register_student'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('token/refresh/', CookieTokenRefreshView.as_view(), name='token_refresh'),
    path('me/', UserView.as_view(), name='me'),
    path('agreements/', AgreementStatusView.as_view(), name='agreements'),
    path('agreements/accept/', AgreementAcceptView.as_view(), name='agreement_accept'),
    path('me/settings/', AccountSettingsView.as_view(), name='account_settings'),
    path('devices/', DeviceTokenView.as_view(), name='device_tokens'),
    path('me/delete/', DeleteAccountView.as_view(), name='delete_account'),
    path('password/change/', PasswordChangeView.as_view(), name='password_change'),
    path('password/forgot/', PasswordResetRequestView.as_view(), name='password_reset_request'),
    path('password/reset/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('email/verify/', VerifyEmailView.as_view(), name='verify_email'),
    path('invitation/preview/', AccountInvitationPreviewView.as_view(), name='account_invitation_preview'),
    path('invitation/accept/', AccountInvitationAcceptView.as_view(), name='account_invitation_accept'),
    path('email/verify/resend/', ResendEmailVerificationView.as_view(), name='resend_verify_email'),
    path('university-email/verify/', VerifyUniversityEmailView.as_view(), name='verify_university_email'),
    path('university-email/verify/resend/', ResendUniversityEmailView.as_view(), name='resend_university_email'),
    
    # Student Specific
    path('student/<int:user_id>/profile/', StudentPublicProfileView.as_view(), name='student_public_profile'),

    # Club Specific
    path('club/invite/', InviteMemberView.as_view(), name='club_invite'),
    path('club/invite/<int:pk>/', ClubInviteDetailView.as_view(), name='club_invite_detail'),
    path('club/invite/<int:pk>/resend/', ClubInviteDetailView.as_view(), name='club_invite_resend'),
    path('club/<int:user_id>/profile/', ClubPublicProfileView.as_view(), name='club_public_profile'),
    path('club/<int:user_id>/roster/', ClubRosterView.as_view(), name='club_roster'),

    # Admin
    path('admin/stats/', AdminDashboardStatsView.as_view(), name='admin_stats'),
    path('admin/queue/', AdminVerificationQueueView.as_view(), name='admin_queue'),
    path('admin/verify/<str:entity_type>/<int:entity_id>/', AdminVerifyEntityView.as_view(), name='admin_verify'),
    path('admin/logs/', AdminSystemLogsView.as_view(), name='admin_logs'),
    
    # Checkpoint 2 Additions
    path('admin/entities/', AdminEntityListView.as_view(), name='admin_entities'),
    path('admin/users/create/', AdminCreateAccountView.as_view(), name='admin_create_account'),
    path('admin/users/<int:user_id>/', AdminUserDetailView.as_view(), name='admin_user_detail'),
    path('admin/users/<int:user_id>/invite/', AdminResendInvitationView.as_view(), name='admin_resend_invitation'),
    path('admin/users/<int:user_id>/block/', AdminBlockUserView.as_view(), name='admin_block_user'),
    path('admin/students/', AdminStudentPoolView.as_view(), name='admin_student_pool'),
    path('club/transfer-ownership/', TransferOwnershipView.as_view(), name='club_transfer_ownership'),
    path('users/claim/', ClaimProfileView.as_view(), name='user_claim_profile'),
    path('users/claim/preview/', ClaimInvitePreviewView.as_view(), name='user_claim_preview'),
]

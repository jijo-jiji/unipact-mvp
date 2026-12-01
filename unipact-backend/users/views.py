import logging

from django.conf import settings
from django.utils import timezone
from rest_framework import status, generics, views, permissions
from rest_framework.response import Response
from unipact_backend.throttling import LoginThrottle, RegisterThrottle, TokenRefreshThrottle, PasswordResetThrottle, PasswordChangeThrottle, EmailVerifyThrottle
from unipact_backend import notifications
from .utils import email_verification_path, invitation_path, log_event, read_invitation_token
from . import agreements
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth import authenticate, logout
from django.db import transaction
from rest_framework import exceptions
from rest_framework_simplejwt.tokens import RefreshToken
from .models import User, CompanyProfile, ClubProfile, StudentProfile, ShadowUser, SystemLog
from django.shortcuts import get_object_or_404

from .utils import is_public_domain
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters
from rest_framework.pagination import PageNumberPagination
from .serializers import (
    CompanyProfileSerializer, 
    ClubProfileSerializer, 
    StudentProfileSerializer,
    StudentRegistrationSerializer,
    UserSerializer, 
    ShadowUserSerializer, 
    AdminEntityListSerializer,
    ClaimProfileSerializer
)

# How a successful sign-in is recorded. The admin activity feed leaves these out (see AdminSystemLogsView)
LOGIN_LOG_PREFIX = 'User Login: '


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }

def _cookie_options():
    # Secure/SameSite/domain come from settings so production cookies are HTTPS-only
    return {
        'httponly': True,
        'secure': settings.AUTH_COOKIE_SECURE,
        'samesite': settings.AUTH_COOKIE_SAMESITE,
        'domain': settings.AUTH_COOKIE_DOMAIN,
        'path': '/',
    }

def set_auth_cookies(response, tokens):
    response.auth_tokens = tokens  # NativeAppTokensMiddleware hands these to the phone app
    jwt = settings.SIMPLE_JWT
    response.set_cookie(
        key='access_token',
        value=tokens['access'],
        max_age=int(jwt['ACCESS_TOKEN_LIFETIME'].total_seconds()),
        **_cookie_options(),
    )
    response.set_cookie(
        key='refresh_token',
        value=tokens['refresh'],
        max_age=int(jwt['REFRESH_TOKEN_LIFETIME'].total_seconds()),
        **_cookie_options(),
    )

def clear_auth_cookies(response):
    response.auth_tokens = None  # signed out: the phone app forgets its tokens
    options = _cookie_options()
    for name in ('access_token', 'refresh_token'):
        response.delete_cookie(name, path=options['path'], domain=options['domain'], samesite=options['samesite'])

def campus_access(user):
    from campus.permissions import has_campus_access
    return has_campus_access(user)


def account_payload(user):
    """The signed-in user's account as the frontend expects it (used by /me/ and the settings endpoint)."""
    ver_status = None
    tier = None
    card_last_4 = None
    card_brand = None

    company_profile_data = None
    club_profile_data = None
    student_profile_data = None

    avatar_url = None

    if user.role == User.Role.COMPANY and hasattr(user, 'company_profile'):
        ver_status = user.company_profile.verification_status
        tier = user.company_profile.tier
        name = user.company_profile.company_name
        card_last_4 = user.company_profile.card_last_4
        card_brand = user.company_profile.card_brand
        company_profile_data = CompanyProfileSerializer(user.company_profile).data
        if user.company_profile.logo:
            avatar_url = user.company_profile.logo.url
    elif user.role == User.Role.CLUB and hasattr(user, 'club_profile'):
        ver_status = user.club_profile.verification_status
        name = user.club_profile.club_name
        club_profile_data = ClubProfileSerializer(user.club_profile).data
        if user.club_profile.logo:
            avatar_url = user.club_profile.logo.url
    elif user.role == User.Role.STUDENT and hasattr(user, 'student_profile'):
        ver_status = user.student_profile.verification_status
        name = user.student_profile.full_name
        student_profile_data = StudentProfileSerializer(user.student_profile).data
        if user.student_profile.profile_photo:
            avatar_url = user.student_profile.profile_photo.url
    elif user.role == User.Role.STAFF and hasattr(user, 'staff_profile'):
        name = user.staff_profile.full_name
    else:
        name = user.get_full_name() or user.username

    # Committee members who joined through a club invitation have no ClubProfile of their own
    club_membership = None
    if user.role == User.Role.CLUB and not hasattr(user, 'club_profile'):
        membership = user.shadow_membership.select_related('invited_by').filter(is_claimed=True).first()
        if membership:
            club = membership.invited_by
            club_membership = {"club_id": club.user_id, "club_name": club.club_name, "university": club.university, "role": membership.role}

    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        # Whether UniPact Campus (clubs, approvals, GHOCS) is open to this person, so the menu can offer it
        "campus_enabled": campus_access(user),
        "name": name,
        "avatar_url": avatar_url,
        "email_verified": user.email_verified,
        "verification_status": ver_status,
        "tier": tier,
        "card_last_4": card_last_4,
        "card_brand": card_brand,
        "company_profile": company_profile_data,
        "club_profile": club_profile_data,
        "student_profile": student_profile_data,
        # The Talent or Client Service Agreement, with whether this user has accepted the current version
        "agreements": agreements.status_for(user),
        "club_membership": club_membership,
        "has_verification_document": bool(
            getattr(getattr(user, 'student_profile', None), 'verification_document', None)
            or getattr(getattr(user, 'company_profile', None), 'ssm_document', None)
            or getattr(getattr(user, 'club_profile', None), 'verification_document', None)
        ) if user.role != User.Role.ADMIN else None,
    }


class UserView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(account_payload(request.user))


class AccountSettingsView(views.APIView):
    """GET or PATCH the signed-in user's own profile. Email, role, verification and ratings are not editable here."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(account_payload(request.user))

    def patch(self, request):
        from .serializers import StudentSettingsSerializer, CompanySettingsSerializer, ClubSettingsSerializer
        from .utils import log_event

        user = request.user
        config = {
            User.Role.STUDENT: ('student_profile', StudentSettingsSerializer, 'verification_document', StudentProfile.VerificationStatus.PENDING_VERIFICATION),
            User.Role.COMPANY: ('company_profile', CompanySettingsSerializer, 'ssm_document', CompanyProfile.VerificationStatus.PENDING_REVIEW),
            User.Role.CLUB: ('club_profile', ClubSettingsSerializer, 'verification_document', ClubProfile.VerificationStatus.PENDING_VERIFICATION),
        }.get(user.role)
        if not config or not hasattr(user, config[0]):
            return Response({"error": "There is no editable profile for this account."}, status=status.HTTP_400_BAD_REQUEST)

        profile_attr, serializer_class, document_field, pending_status = config
        profile = getattr(user, profile_attr)
        # Snapshot bank fields before save: the frontend's single profile form always resends every
        # field (including untouched ones), so checking "is this key in validated_data" would fire
        # on any unrelated edit. Only an actual value change should count.
        bank_field_names = ('bank_name', 'bank_account_number', 'bank_account_holder_name', 'duitnow_id')
        old_bank_snapshot = {f: getattr(profile, f, None) for f in bank_field_names} if user.role == User.Role.STUDENT else None
        serializer = serializer_class(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changed = sorted(serializer.validated_data.keys())

        with transaction.atomic():
            profile = serializer.save()
            # A rejected account that uploads a new document goes back into the review queue
            if document_field in serializer.validated_data and profile.verification_status == 'REJECTED':
                profile.verification_status = pending_status
                profile.save(update_fields=['verification_status'])
            if user.role == User.Role.STUDENT and 'full_name' in serializer.validated_data:
                user.first_name = profile.full_name[:150]
                user.save(update_fields=['first_name'])
            bank_fields_changed = old_bank_snapshot is not None and any(
                getattr(profile, f, None) != old_bank_snapshot[f] for f in bank_field_names
            )
            if bank_fields_changed:
                from payments.models import Payout
                unpaid = Payout.objects.filter(student=profile)
                if profile.has_bank_details:
                    snapshot = dict(
                        bank_name=profile.bank_name,
                        bank_account_number=profile.bank_account_number,
                        bank_account_holder_name=profile.bank_account_holder_name or profile.full_name,
                        duitnow_id=profile.duitnow_id or '',
                    )
                    # Already approved for transfer with the old account: take the new details (a real
                    # typo fix must reach the transfer), but flag it - the admin has to confirm with the
                    # student before sending money to an account that changed after approval.
                    unpaid.filter(status=Payout.Status.PROCESSING).update(
                        **snapshot,
                        bank_details_changed_at=timezone.now(),
                        notes='Student changed bank details after approval. Confirm the new account with them before transferring.',
                    )
                    # Waiting on details for the first time: nothing to confirm, just ready it
                    unpaid.filter(status=Payout.Status.PENDING).update(
                        **snapshot,
                        status=Payout.Status.PROCESSING,
                        notes='Ready for disbursement (bank details added by student).',
                    )
                else:
                    unpaid.filter(status=Payout.Status.PROCESSING).update(
                        status=Payout.Status.PENDING,
                        bank_name='', bank_account_number='', bank_account_holder_name='', duitnow_id='',
                        notes='Awaiting student bank details.',
                    )
                notifications.bank_details_changed(user, profile)

            remove_photo = str(request.data.get('remove_photo', '')).lower() in ('true', '1') or str(request.data.get('remove_logo', '')).lower() in ('true', '1')
            if remove_photo:
                if user.role == User.Role.STUDENT and profile.profile_photo:
                    profile.profile_photo.delete(save=False)
                    profile.profile_photo = None
                    profile.save(update_fields=['profile_photo'])
                    changed.append('profile_photo (removed)')
                elif user.role in (User.Role.COMPANY, User.Role.CLUB) and profile.logo:
                    profile.logo.delete(save=False)
                    profile.logo = None
                    profile.save(update_fields=['logo'])
                    changed.append('logo (removed)')


        if changed:
            log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"Profile updated by {user.email}: {', '.join(changed)}")
        user.refresh_from_db()
        return Response(account_payload(user))


class PasswordChangeView(views.APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeThrottle]

    def post(self, request):
        from .serializers import PasswordChangeSerializer
        from .utils import log_event

        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"Password changed: {user.email}")
        notifications.password_changed(user)

        response = Response({"message": "Your password has been updated."})
        set_auth_cookies(response, get_tokens_for_user(user))  # keep this device signed in
        return response


class DeleteAccountView(views.APIView):
    """GET: whether this account can be deleted now (and if not, why). POST {password}: delete it.
    Required by the App Store for apps that let people sign up; see users/deletion.py for what is kept."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeThrottle]

    def get(self, request):
        from .deletion import blockers
        reasons = blockers(request.user)
        return Response({'can_delete': not reasons, 'blockers': reasons})

    def post(self, request):
        from .deletion import blockers, delete_account
        if not request.user.check_password(request.data.get('password') or ''):
            return Response({'password': ['That password is not right.']}, status=status.HTTP_400_BAD_REQUEST)
        reasons = blockers(request.user)
        if reasons:
            return Response({'detail': reasons[0], 'blockers': reasons}, status=status.HTTP_409_CONFLICT)
        user_id = request.user.pk
        old_email = delete_account(request.user)
        log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f'Account deleted by its owner: user #{user_id}')
        notifications.account_deleted(old_email)
        response = Response({'message': 'Your account has been deleted.'})
        clear_auth_cookies(response)
        return response


class DeviceTokenView(views.APIView):
    """The phone app registers its push notification token after sign-in (POST) and removes it on sign-out
    (DELETE). Body: {token, platform: android|ios}."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from unipact_backend.push import token_hash
        from .models import DeviceToken

        token = str(request.data.get('token') or '').strip()
        platform = request.data.get('platform')
        if not token or len(token) > 4096 or platform not in DeviceToken.Platform.values:
            return Response({'detail': 'Send a token and platform (android or ios).'}, status=status.HTTP_400_BAD_REQUEST)
        # A phone has one token: if someone else signed in on it before, it now belongs to this account
        DeviceToken.objects.update_or_create(token_hash=token_hash(token), defaults={
            'user': request.user, 'token': token, 'platform': platform})
        return Response({'message': 'Notifications are on for this phone.'})

    def delete(self, request):
        from unipact_backend.push import token_hash
        from .models import DeviceToken

        token = str(request.data.get('token') or '').strip()
        DeviceToken.objects.filter(user=request.user, token_hash=token_hash(token)).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(views.APIView):
    """Always answers the same way so the form can't be used to discover which emails have accounts."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        from urllib.parse import urlencode
        from .serializers import PasswordResetRequestSerializer
        from .utils import log_event

        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user and user.has_usable_password():
            query = urlencode({'uid': urlsafe_base64_encode(force_bytes(user.pk)), 'token': default_token_generator.make_token(user)})
            notifications.password_reset(user, f'/reset-password?{query}')
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"Password reset requested: {user.email}")
        elif user and user.role in (User.Role.STUDENT, User.Role.COMPANY, User.Role.STAFF):
            # An account an admin created whose owner hasn't set a password yet: a fresh invitation
            # does the same job, so an expired link doesn't need an admin to resend it
            notifications.account_invitation(user, invitation_path(user))
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"Account invitation re-sent from 'Forgot password': {user.email}")

        return Response({"message": "If an account exists for that email, we've sent a link to reset the password."})


class VerifyEmailView(views.APIView):
    """Confirms the address behind a signed link. Visiting it twice is fine."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [EmailVerifyThrottle]

    def post(self, request):
        from .utils import log_event, read_email_verification_token

        user = read_email_verification_token(str(request.data.get('token', '')))
        if not user:
            return Response(
                {"error": "This confirmation link is invalid or has expired. Please ask for a new one."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=['email_verified'])
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"Email confirmed: {user.email}")

        return Response({"message": "Thanks, your email address is confirmed.", "email": user.email})


class ResendEmailVerificationView(views.APIView):
    """Sends a fresh link, either to the signed-in user or to an address given by someone locked out."""
    permission_classes = [AllowAny]
    throttle_classes = [EmailVerifyThrottle]

    def post(self, request):
        from .utils import email_verification_path

        user = request.user if request.user.is_authenticated else None
        if user is None:
            email = str(request.data.get('email', '')).strip()
            user = User.objects.filter(email__iexact=email, is_active=True).first() if email else None

        if user and not user.email_verified:
            notifications.confirm_email(user, email_verification_path(user))

        # Always the same answer, so this cannot be used to find out who has an account
        return Response({"message": "If that address needs confirming, we've sent a new link to it."})


class PasswordResetConfirmView(views.APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_str
        from django.utils.http import urlsafe_base64_decode
        from .serializers import PasswordResetConfirmSerializer
        from .utils import log_event

        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        invalid = Response({"error": "This reset link is invalid or has expired. Please request a new one."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data['uid'])), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            return invalid
        # Tokens are tied to the current password hash, so each link works only once
        if not default_token_generator.check_token(user, data['token']):
            return invalid

        try:
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError as DjangoValidationError
            validate_password(data['password'], user=user)
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(data['password'])
        user.save(update_fields=['password'])
        log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"Password reset completed: {user.email}")
        notifications.password_changed(user)

        response = Response({"message": "Your password has been reset. You can now sign in."})
        clear_auth_cookies(response)
        return response

class LoginView(views.APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        user = authenticate(request, username=email, password=password)

        if user:
            tokens = get_tokens_for_user(user)

            # Same shape as /users/me/, so the app knows as much right after signing in as it does on a reload
            account = account_payload(user)

            response = Response({
                "message": "Login successful",
                "role": user.role,
                "verification_status": account["verification_status"],
                "user": account,
            }, status=status.HTTP_200_OK)

            set_auth_cookies(response, tokens)

            # Log Success
            from .models import SystemLog
            from .utils import log_event
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.SUCCESS, f"{LOGIN_LOG_PREFIX}{email}")

            return response
        
        # Log Failure
        from .models import SystemLog
        from .utils import log_event
        # Differentiate simple failure vs suspicious later, for now just WARNING
        log_event(SystemLog.Category.SECURITY, SystemLog.Level.WARNING, f"Failed Login: {email}")
        
        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

class CookieTokenRefreshView(views.APIView):
    """Issues a fresh access token from the HttpOnly refresh cookie so sessions survive the 60-minute access lifetime."""
    permission_classes = [AllowAny]
    throttle_classes = [TokenRefreshThrottle]
    authentication_classes = []

    def post(self, request):
        from rest_framework_simplejwt.serializers import TokenRefreshSerializer
        from rest_framework_simplejwt.exceptions import TokenError, InvalidToken

        from unipact_backend.native_app import is_native_client
        native = is_native_client(request)
        raw_refresh = request.COOKIES.get('refresh_token') or (request.data.get('refresh') if native else None)
        if not raw_refresh:
            return Response({"error": "No active session."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={'refresh': raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        # The serializer looks the user up: a deleted account raises DoesNotExist (a 500 otherwise) and a
        # blocked one AuthenticationFailed - both mean "sign in again", and the dead cookie must be cleared.
        except (TokenError, InvalidToken, exceptions.ValidationError, exceptions.AuthenticationFailed, User.DoesNotExist):
            response = Response({"error": "Session expired. Please sign in again."}, status=status.HTTP_401_UNAUTHORIZED)
            clear_auth_cookies(response)
            return response

        tokens = {
            'access': serializer.validated_data['access'],
            # ROTATE_REFRESH_TOKENS issues a new refresh token; fall back to the current one otherwise
            'refresh': serializer.validated_data.get('refresh', raw_refresh),
        }
        response = Response({"message": "Session refreshed"}, status=status.HTTP_200_OK)
        set_auth_cookies(response, tokens)
        return response

class LogoutView(views.APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        response = Response({"message": "Logout successful"}, status=status.HTTP_200_OK)
        clear_auth_cookies(response)
        return response

def _new_invite_token():
    import secrets
    return secrets.token_urlsafe(32)


def _club_president_profile(user):
    """The ClubProfile the signed-in user runs, or a 403 for anyone else (including committee members)."""
    if user.role != User.Role.CLUB or not hasattr(user, 'club_profile'):
        raise exceptions.PermissionDenied("Only club presidents can manage committee invitations.")
    return user.club_profile


INVALID_INVITE_MESSAGE = "This invitation link is invalid or has expired. Ask your club to send a new one."


def _open_invitation(token):
    """An unclaimed, unexpired invitation for this token, or None."""
    shadow = ShadowUser.objects.select_related('invited_by').filter(token=token, is_claimed=False).first() if token else None
    return shadow if shadow and not shadow.is_expired else None


class InviteMemberView(generics.ListCreateAPIView):
    """GET: the club's committee invitations. POST: invite someone new by email (they get an email with a join link)."""
    serializer_class = ShadowUserSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        club = _club_president_profile(self.request.user)
        return ShadowUser.objects.filter(invited_by=club).select_related('user').order_by('-created_at')

    def perform_create(self, serializer):
        from .utils import log_event

        club = _club_president_profile(self.request.user)
        email = serializer.validated_data['email']

        existing = ShadowUser.objects.filter(email__iexact=email).select_related('invited_by').first()
        if existing and existing.invited_by_id == club.id:
            raise exceptions.ValidationError({"email": ["This person is already on your committee or has a pending invitation."]})
        if existing:
            raise exceptions.ValidationError({"email": ["This person has already been invited by another club."]})
        if User.objects.filter(email__iexact=email).exists():
            raise exceptions.ValidationError({"email": ["This email already has a UniPact account, so it can't be invited as a new committee member."]})

        shadow = serializer.save(invited_by=club, token=_new_invite_token())
        notifications.club_member_invitation(shadow)
        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"Club {club.club_name} invited {email} as {shadow.role}")


class ClubInviteDetailView(views.APIView):
    """DELETE cancels a pending invitation; POST .../resend/ emails a fresh link."""
    permission_classes = [IsAuthenticated]

    def _pending(self, request, pk):
        club = _club_president_profile(request.user)
        shadow = get_object_or_404(ShadowUser, pk=pk, invited_by=club)
        if shadow.is_claimed:
            raise exceptions.ValidationError("This member has already joined, so the invitation can't be changed.")
        return shadow

    def delete(self, request, pk):
        self._pending(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        shadow = self._pending(request, pk)
        # A new token invalidates the old link, and the expiry clock restarts
        ShadowUser.objects.filter(pk=shadow.pk).update(token=_new_invite_token(), created_at=timezone.now())
        shadow.refresh_from_db()
        notifications.club_member_invitation(shadow)
        return Response(ShadowUserSerializer(shadow).data)


class ClaimInvitePreviewView(views.APIView):
    """What the join page shows before the invitee sets a password. The token stays in the request body."""
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def post(self, request):
        shadow = _open_invitation(str(request.data.get('token') or '')[:64])
        if not shadow:
            return Response({"error": INVALID_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "email": shadow.email,
            "role": shadow.role,
            "club_name": shadow.invited_by.club_name,
            "university": shadow.invited_by.university,
        })


class ClaimProfileView(views.APIView):
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def post(self, request):
        serializer = ClaimProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        shadow = _open_invitation(data['token'])
        if not shadow:
            return Response({"error": INVALID_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(email__iexact=shadow.email).exists():
            return Response({"error": "An account with this email already exists. Sign in instead."}, status=status.HTTP_400_BAD_REQUEST)

        from .serializers import check_new_password
        try:
            check_new_password(data['password'], shadow.email)
        except exceptions.ValidationError as exc:
            return Response({"password": exc.detail}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Lock the invitation so a double-submit can't create two accounts
            shadow = ShadowUser.objects.select_for_update().select_related('invited_by__user').get(pk=shadow.pk)
            if shadow.is_claimed:
                return Response({"error": INVALID_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
            user = User.objects.create_user(
                username=shadow.email,
                email=shadow.email,
                password=data['password'],
                role=User.Role.CLUB,  # committee member of the inviting club (no ClubProfile of their own)
                first_name=data['first_name'].strip(),
                last_name=data.get('last_name', '').strip(),
                terms_accepted_at=timezone.now(),
            )
            shadow.user = user
            shadow.is_claimed = True
            shadow.save(update_fields=['user', 'is_claimed'])
            notifications.club_member_joined(shadow)

        response = Response({
            "message": f"Welcome to {shadow.invited_by.club_name}!",
            "user": account_payload(user),
        }, status=status.HTTP_201_CREATED)
        set_auth_cookies(response, get_tokens_for_user(user))
        return response

class TransferOwnershipView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Only existing President (Club Profile Owner) can do this
        if request.user.role != User.Role.CLUB or not hasattr(request.user, 'club_profile'):
             raise exceptions.PermissionDenied("Only Club Presidents can transfer ownership.")
        
        club_profile = request.user.club_profile
        new_owner_email = request.data.get('new_owner_email')
        
        if not new_owner_email:
            return Response({"error": "New owner email is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Find the new owner
        # They must be a claimed member (linked via ShadowUser) OR just a valid User
        try:
            new_owner = User.objects.get(email=new_owner_email)
        except User.DoesNotExist:
             return Response({"error": "User not found. Invite them first."}, status=status.HTTP_404_NOT_FOUND)

        if new_owner.role != User.Role.CLUB:
             return Response({"error": "New owner must be a Club/Student user."}, status=status.HTTP_400_BAD_REQUEST)

        # Logic: Swap
        # The ClubProfile is OneToOne with User. We need to update that FK.
        # But OneToOne is unique. request.user is currently holding it.
        # So:
        # 1. Update request.user.club_profile = None? No, accessed via related_name.
        #    We set club_profile.user = new_owner.
        
        with transaction.atomic():
            club_profile.user = new_owner
            club_profile.save()
            
            # Log
            from .models import SystemLog
            from .utils import log_event
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.WARNING, f"Club Ownership Transferred: {club_profile.club_name} from {request.user.email} -> {new_owner_email}")

        return Response({
            "message": f"Ownership transferred to {new_owner_email}. You are no longer the President."
        })

class ClubPublicProfileView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        try:
            profile = ClubProfile.objects.get(user_id=user_id)
            from .serializers import PublicClubProfileSerializer
            serializer = PublicClubProfileSerializer(profile)
            return Response(serializer.data)
        except ClubProfile.DoesNotExist:
            return Response({"error": "Club not found"}, status=status.HTTP_404_NOT_FOUND)

class StudentPublicProfileView(views.APIView):
    permission_classes = [AllowAny]

    def get(self, request, user_id):
        # Portfolio links use the user id; fall back to the profile id for older links.
        # Matching both in one OR query could return a different student whose ids collide.
        profile = (
            StudentProfile.objects.filter(user_id=user_id).first()
            or StudentProfile.objects.filter(id=user_id).first()
        )
        if not profile:
            return Response({"error": "Student profile not found"}, status=status.HTTP_404_NOT_FOUND)

        completed = profile.assigned_jobs.filter(status='COMPLETED').select_related('company')
        # Only published ledgers are public proof; drafts stay private until UniPact publishes them
        published_ledgers = dict(profile.impact_ledgers.filter(status='PUBLISHED').values_list('campaign_id', 'slug'))
        # Without the client's approval a job appears only as its type and that it was completed (Talent
        # Agreement 7.2, Client Service Agreement 5.4). A published ledger is that approval: the client signed
        # its impact statement. The student and admins still see their own full list.
        viewer = request.user if request.user.is_authenticated else None
        sees_everything = bool(viewer and (viewer.id == profile.user_id or viewer.role == User.Role.ADMIN))
        showcase = []
        for c in completed:
            approved = c.id in published_ledgers
            show_details = approved or sees_everything
            showcase.append({
                'id': c.id,
                'title': c.title if show_details else None,
                'company_name': c.company.company_name if show_details else None,
                'type': c.type,
                'requirements': c.requirements if show_details else [],
                'completed_at': c.completed_at or c.updated_at,
                'ledger_slug': published_ledgers.get(c.id),
                'client_approved': approved,
            })

        return Response({
            'id': profile.id,
            'user_id': profile.user.id,
            'full_name': profile.full_name,
            'university': profile.university,
            'major': profile.major,
            'domain_focus': profile.domain_focus,
            'skills': profile.skills,
            'bio': profile.bio,
            'rating': profile.public_rating(),
            'year_of_study': profile.year_of_study,
            'linkedin_url': profile.linkedin_url,
            'portfolio_url': profile.portfolio_url,
            'verification_status': profile.verification_status,
            'club_affiliation_name': profile.club_affiliation_name,
            'club_affiliation_role': profile.club_affiliation_role,
            'profile_photo': profile.profile_photo.url if profile.profile_photo else None,
            'completed_projects': showcase
        })

class ClubRosterView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        try:
            club_profile = ClubProfile.objects.get(user_id=user_id)
        except ClubProfile.DoesNotExist:
            return Response({"error": "Club not found"}, status=status.HTTP_404_NOT_FOUND)

        # Email addresses and pending invitations are private (PDPA): only the club president and admins see them.
        # Everyone else sees names and committee roles of people who have actually joined.
        can_see_private = request.user.role == User.Role.ADMIN or club_profile.user_id == request.user.id
        shadow_users = ShadowUser.objects.filter(invited_by=club_profile).select_related('user')
        if not can_see_private:
            shadow_users = shadow_users.filter(is_claimed=True, user__isnull=False)

        roster_data = []

        # Add President
        president = {
            'id': club_profile.user.id,
            'email': club_profile.user.email if can_see_private else None,
            'name': club_profile.user.get_full_name() or club_profile.club_name,
            'role': 'President',
            'status': 'ACTIVE',
            'joined_at': club_profile.user.date_joined
        }
        roster_data.append(president)

        for shadow in shadow_users:
            member = {
                'email': shadow.email if can_see_private else None,
                'role': shadow.role,
                'invited_by': shadow.invited_by.club_name,
                'created_at': shadow.created_at
            }

            if shadow.is_claimed and shadow.user:
                member['id'] = shadow.user.id
                member['name'] = shadow.user.first_name + " " + shadow.user.last_name
                member['status'] = 'Active Member'
            else:
                member['id'] = None
                member['name'] = "Pending Invitation"
                member['status'] = 'Pending'
            
            roster_data.append(member)
        
        return Response(roster_data)

class RegisterCompanyView(generics.CreateAPIView):
    queryset = CompanyProfile.objects.all()
    serializer_class = CompanyProfileSerializer
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        email = serializer.validated_data['email']
        password = serializer.validated_data['password']
        company_name = serializer.validated_data['company_name']
        company_details = serializer.validated_data.get('company_details', '')

        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "An account with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Create User
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                role=User.Role.COMPANY,
                terms_accepted_at=timezone.now(),
            )

            # Determine Verification Status. Student clubs often use personal email and are checked by hand
            # (from their signed proposal) anyway, so a personal address doesn't flag them as high risk.
            org_type = serializer.validated_data.get('org_type', CompanyProfile.OrgType.COMPANY)
            if is_public_domain(email) and org_type != CompanyProfile.OrgType.CLUB:
                ver_status = CompanyProfile.VerificationStatus.HIGH_RISK
            else:
                ver_status = CompanyProfile.VerificationStatus.PENDING_REVIEW

            # Create Profile
            profile = CompanyProfile.objects.create(
                user=user,
                company_name=company_name,
                company_details=company_details,
                org_type=org_type,
                registration_number=serializer.validated_data['registration_number'],
                university=serializer.validated_data['university'],
                verification_status=ver_status
            )

        # Generate Tokens & Login
        tokens = get_tokens_for_user(user)

        from .models import SystemLog
        from .utils import log_event

        if profile.verification_status == CompanyProfile.VerificationStatus.HIGH_RISK:
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.CRITICAL, f"High Risk Reg: {email} (Public Domain)")
        else:
            log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"New Company Joined: {company_name}")
        notifications.welcome(user, email_verification_path(user))

        response = Response({
            "message": "Company registered successfully.",
            "user": {
                "id": user.id,
                "email": user.email,
                "role": user.role,
                "name": company_name,
                "verification_status": profile.verification_status,
            }
        }, status=status.HTTP_201_CREATED)

        set_auth_cookies(response, tokens)
        return response

class RegisterClubView(generics.CreateAPIView):
    queryset = ClubProfile.objects.all()
    serializer_class = ClubProfileSerializer
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        email = serializer.validated_data['email']
        password = serializer.validated_data['password']
        club_name = serializer.validated_data['club_name']
        university = serializer.validated_data['university']
        # File handling would happen here if passed in request.FILES

        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "An account with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Create User
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                role=User.Role.CLUB,
                terms_accepted_at=timezone.now(),
            )

            # Create Profile
            profile = ClubProfile.objects.create(
                user=user,
                club_name=club_name,
                university=university,
                verification_status=ClubProfile.VerificationStatus.PENDING_VERIFICATION
            )
            
            # Handle Document Upload if present in request context
            if 'verification_document' in request.FILES:
                profile.verification_document = request.FILES['verification_document']
                profile.save()

        # Generate Tokens & Login
        tokens = get_tokens_for_user(user)

        from .models import SystemLog
        from .utils import log_event
        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"New Club Joined: {club_name} ({university})")
        notifications.welcome(user, email_verification_path(user))

        response = Response({
            "message": "Club registered successfully. Please wait for admin verification.",
            "user": {
                "id": user.id,
                "email": user.email,
                "role": user.role,
                "name": club_name,
                "verification_status": profile.verification_status,
            }
        }, status=status.HTTP_201_CREATED)

        set_auth_cookies(response, tokens)
        return response

class RegisterStudentView(generics.CreateAPIView):
    serializer_class = StudentRegistrationSerializer
    permission_classes = [AllowAny]
    throttle_classes = [RegisterThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        password = serializer.validated_data['password']
        full_name = serializer.validated_data['full_name']
        university = serializer.validated_data['university']
        major = serializer.validated_data.get('major', '')
        domain_focus = serializer.validated_data.get('domain_focus', 'SOFTWARE_DEV')
        secondary_email = serializer.validated_data.get('secondary_email')
        club_name = serializer.validated_data.get('club_affiliation_name')
        club_role = serializer.validated_data.get('club_affiliation_role')
        skills = serializer.validated_data.get('skills') or []
        bio = serializer.validated_data.get('bio', '')

        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "An account with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                role=User.Role.STUDENT,
                first_name=full_name[:150],
                terms_accepted_at=timezone.now(),
            )

            profile = StudentProfile.objects.create(
                user=user,
                full_name=full_name,
                university=university,
                major=major,
                domain_focus=domain_focus,
                secondary_email=secondary_email,
                club_affiliation_name=club_name,
                club_affiliation_role=club_role,
                skills=skills,
                bio=bio,
                verification_status=StudentProfile.VerificationStatus.PENDING_VERIFICATION,
                whatsapp_number=serializer.validated_data['whatsapp_number'],
                university_email=serializer.validated_data['university_email'],
                year_of_study=serializer.validated_data['year_of_study'],
                current_semester=serializer.validated_data['current_semester'],
                weekly_availability=serializer.validated_data['weekly_availability'],
                linkedin_url=serializer.validated_data.get('linkedin_url', ''),
                portfolio_url=serializer.validated_data.get('portfolio_url', ''),
            )

            doc = request.FILES.get('verification_doc') or request.FILES.get('verification_document')
            if doc:
                profile.verification_document = doc
                profile.save()

            # The sign-up form names the Talent Agreement beside its consent box and sends the version it
            # showed. An older cached form sends nothing, and that student is asked before their first job.
            if str(request.data.get('talent_agreement_version') or '') == agreements.CURRENT_VERSIONS[agreements.TALENT]:
                agreements.record_acceptance(user, agreements.TALENT)

        tokens = get_tokens_for_user(user)

        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"New Student Talent Joined: {full_name} ({university})")
        notifications.welcome(user, email_verification_path(user))
        notifications.university_email_verification(profile)

        response = Response({
            "message": "Student talent registered successfully. Account pending Admin verification.",
            "user": {
                "id": user.id,
                "email": user.email,
                "role": user.role,
                "name": full_name,
                "verification_status": profile.verification_status,
                "student_profile": StudentProfileSerializer(profile).data
            }
        }, status=status.HTTP_201_CREATED)

        set_auth_cookies(response, tokens)
        return response

class AdminDashboardStatsView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.ADMIN:
            raise exceptions.PermissionDenied("Admin access required.")
        
        pending_reviews = CompanyProfile.objects.filter(verification_status=CompanyProfile.VerificationStatus.PENDING_REVIEW).count() + \
                          ClubProfile.objects.filter(verification_status=ClubProfile.VerificationStatus.PENDING_VERIFICATION).count() + \
                          StudentProfile.objects.filter(verification_status=StudentProfile.VerificationStatus.PENDING_VERIFICATION).count()
        system_flags = CompanyProfile.objects.filter(verification_status=CompanyProfile.VerificationStatus.HIGH_RISK).count()
        total_users = User.objects.count()
        
        # Dynamic Revenue
        from payments.models import Transaction
        from django.db.models import Sum
        
        total_rev = Transaction.objects.filter(status=Transaction.Status.SUCCESS).aggregate(Sum('amount'))['amount__sum'] or 0
        
        return Response({
            "pending_reviews": pending_reviews,
            "system_flags": system_flags,
            "total_users": total_users,
            "total_revenue": total_rev
        })

class AdminVerificationQueueView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.ADMIN:
             raise exceptions.PermissionDenied("Admin access required.")

        pending_companies = CompanyProfile.objects.filter(verification_status__in=[
            CompanyProfile.VerificationStatus.PENDING_REVIEW,
            CompanyProfile.VerificationStatus.HIGH_RISK
        ])
        
        pending_clubs = ClubProfile.objects.filter(verification_status=ClubProfile.VerificationStatus.PENDING_VERIFICATION)
        pending_students = StudentProfile.objects.filter(verification_status=StudentProfile.VerificationStatus.PENDING_VERIFICATION)

        from .serializers import AdminCompanyVerificationSerializer, AdminClubVerificationSerializer
        
        # Request context makes document URLs absolute, so admins can open them from the frontend
        context = {'request': request}
        company_data = AdminCompanyVerificationSerializer(pending_companies, many=True, context=context).data
        club_data = AdminClubVerificationSerializer(pending_clubs, many=True, context=context).data
        student_data = StudentProfileSerializer(pending_students, many=True, context=context).data
        
        # Combine and structure for frontend
        results = []
        for c in company_data:
            c['type'] = 'COMPANY'
            results.append(c)
        
        for c in club_data:
            c['type'] = 'CLUB'
            results.append(c)

        for s in student_data:
            s['type'] = 'STUDENT'
            results.append(s)
            
        return Response(results)

class AdminVerifyEntityView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, entity_type, entity_id):
        if request.user.role != User.Role.ADMIN:
             raise exceptions.PermissionDenied("Admin access required.")
        
        action = request.data.get('action') # 'approve', 'reject', 'high_risk'
        allowed_actions = ('approve', 'reject', 'high_risk') if entity_type == 'COMPANY' else ('approve', 'reject')
        if action not in allowed_actions:
            return Response({"error": f"Invalid action. Use one of: {', '.join(allowed_actions)}."}, status=status.HTTP_400_BAD_REQUEST)

        if entity_type == 'COMPANY':
            try:
                profile = CompanyProfile.objects.get(id=entity_id)
                if action == 'approve' and profile.org_type == CompanyProfile.OrgType.NGO and not profile.ssm_document:
                    return Response({"error": "This NGO hasn't uploaded its ROS registration certificate yet. Ask them to add it under Account settings, then verify."},
                                    status=status.HTTP_400_BAD_REQUEST)
                if action == 'approve' and profile.org_type == CompanyProfile.OrgType.CLUB and not profile.ssm_document:
                    return Response({"error": "This student club hasn't uploaded its signed project proposal yet (signed by its advisor and deputy dean). Ask them to add it under Account settings, then verify."},
                                    status=status.HTTP_400_BAD_REQUEST)
                if action == 'approve':
                    profile.verification_status = CompanyProfile.VerificationStatus.VERIFIED
                elif action == 'reject':
                    profile.verification_status = CompanyProfile.VerificationStatus.REJECTED
                elif action == 'high_risk':
                    profile.verification_status = CompanyProfile.VerificationStatus.HIGH_RISK
                profile.save()
            except CompanyProfile.DoesNotExist:
                return Response({"error": "Company not found"}, status=status.HTTP_404_NOT_FOUND)
        
        elif entity_type == 'CLUB':
            try:
                profile = ClubProfile.objects.get(id=entity_id)
                if action == 'approve':
                    profile.verification_status = ClubProfile.VerificationStatus.VERIFIED
                elif action == 'reject':
                    profile.verification_status = ClubProfile.VerificationStatus.REJECTED
                profile.save()
            except ClubProfile.DoesNotExist:
                return Response({"error": "Club not found"}, status=status.HTTP_404_NOT_FOUND)

        elif entity_type == 'STUDENT':
            try:
                profile = StudentProfile.objects.get(id=entity_id)
                if action == 'approve':
                    profile.verification_status = StudentProfile.VerificationStatus.VERIFIED
                    profile.user.is_verified = True
                    profile.user.save()
                elif action == 'reject':
                    profile.verification_status = StudentProfile.VerificationStatus.REJECTED
                profile.save()
            except StudentProfile.DoesNotExist:
                return Response({"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND)
        
        else:
             return Response({"error": "Invalid entity type"}, status=status.HTTP_400_BAD_REQUEST)
        
        from .models import SystemLog
        from .utils import log_event
        
        log_event(
            SystemLog.Category.SECURITY,
            SystemLog.Level.INFO,
            f"Admin {action.replace('_', ' ')} for {entity_type.lower()} #{entity_id}"
        )
        if action in ('approve', 'reject'):
            notifications.verification_result(profile.user, approved=(action == 'approve'))

        return Response({"message": f"Entity {action}d successfully"})

class AdminSystemLogsView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.ADMIN:
             raise exceptions.PermissionDenied("Admin access required.")
        
        from .models import SystemLog
        from .serializers import SystemLogSerializer
        
        # Successful sign-ins are still recorded, but left out here: there are so many that they push
        # sign-ups, payments and failed sign-in attempts out of the 50 most recent lines.
        logs = SystemLog.objects.exclude(category=SystemLog.Category.SECURITY, message__startswith=LOGIN_LOG_PREFIX)[:50]
        serializer = SystemLogSerializer(logs, many=True)
        return Response(serializer.data)
        
class AdminStudentPoolView(views.APIView):
    """Student profiles for the Matchmaking Hub. The match endpoint expects StudentProfile ids, not User ids."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.ADMIN:
            raise exceptions.PermissionDenied("Admin access required.")

        students = StudentProfile.objects.filter(user__is_active=True).select_related('user').order_by('-verification_status', 'full_name')
        return Response(StudentProfileSerializer(students, many=True).data)

class AdminEntityListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AdminEntityListSerializer
    pagination_class = PageNumberPagination
    pagination_class.page_size = 10 # Explicitly set page size
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['role', 'company_profile__tier', 'club_profile__rank']
    search_fields = ['email', 'company_profile__company_name', 'club_profile__club_name', 'student_profile__full_name']

    def get_queryset(self):
        if self.request.user.role != User.Role.ADMIN:
             raise exceptions.PermissionDenied("Admin access required.")
        return User.objects.filter(role__in=[User.Role.CLUB, User.Role.COMPANY, User.Role.STUDENT]).order_by('-date_joined')

    def list(self, request, *args, **kwargs):
        # How many of each type match the search, for the count on each type's tab
        from django.db.models import Count
        response = super().list(request, *args, **kwargs)
        searched = filters.SearchFilter().filter_queryset(request, self.get_queryset(), self)
        counts = dict(searched.order_by().values_list('role').annotate(n=Count('id')))
        response.data['counts'] = {role: counts.get(role, 0) for role in (User.Role.STUDENT, User.Role.COMPANY, User.Role.CLUB)}
        return response

class AdminUserDetailView(views.APIView):
    """GET: everything UniPact holds about one student, company or club account, for an admin deciding
    whether to approve it. PATCH: correct the profile details that person entered."""
    permission_classes = [IsAuthenticated]

    PROFILES = {
        User.Role.STUDENT: ('student_profile', StudentProfileSerializer),
        User.Role.COMPANY: ('company_profile', CompanyProfileSerializer),
        User.Role.CLUB: ('club_profile', ClubProfileSerializer),
    }

    def get_account(self, request, user_id):
        if request.user.role != User.Role.ADMIN:
            raise exceptions.PermissionDenied("Admin access required.")
        return get_object_or_404(User, pk=user_id, role__in=list(self.PROFILES))

    def payload(self, request, user):
        profile_attr, serializer_class = self.PROFILES[user.role]
        profile = getattr(user, profile_attr, None)  # None for a club committee member who joined by invitation

        if profile is not None and user.role == User.Role.STUDENT:
            projects = profile.assigned_jobs.order_by('-created_at')[:20]
        elif profile is not None and user.role == User.Role.COMPANY:
            projects = profile.campaigns.order_by('-created_at')[:20]
        else:
            projects = []

        account = account_payload(user)
        return {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "name": account["name"],
            "is_active": user.is_active,
            "email_verified": user.email_verified,
            "date_joined": user.date_joined,
            "terms_accepted_at": user.terms_accepted_at,
            # Created by an admin and its owner hasn't set a password from the emailed link yet
            "invitation_pending": not user.has_usable_password(),
            "verification_status": account["verification_status"],
            # What the verify endpoint takes, so the account can be approved from its details
            "entity_type": user.role if profile is not None else None,
            "entity_id": profile.id if profile is not None else None,
            # Request context makes the document and picture links absolute
            "profile": serializer_class(profile, context={'request': request}).data if profile is not None else None,
            "club_membership": account["club_membership"],
            "agreements": account["agreements"],
            "projects": [{"id": c.id, "title": c.title, "status": c.status, "budget": c.budget} for c in projects],
        }

    def get(self, request, user_id):
        return Response(self.payload(request, self.get_account(request, user_id)))

    def patch(self, request, user_id):
        from .serializers import AdminStudentEditSerializer, AdminCompanyEditSerializer, AdminClubEditSerializer

        user = self.get_account(request, user_id)
        profile = getattr(user, self.PROFILES[user.role][0], None)
        if profile is None:
            return Response({"error": "This account has no profile to edit."}, status=status.HTTP_400_BAD_REQUEST)

        serializer_class = {
            User.Role.STUDENT: AdminStudentEditSerializer,
            User.Role.COMPANY: AdminCompanyEditSerializer,
            User.Role.CLUB: AdminClubEditSerializer,
        }[user.role]
        serializer = serializer_class(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # The form sends every field back, so only the ones whose value is different count as changed
        # (an empty box and a field that was never filled in are the same thing)
        changed = sorted(f for f, value in serializer.validated_data.items() if (getattr(profile, f) or None) != (value or None))

        if changed:
            with transaction.atomic():
                profile = serializer.save()
                if user.role == User.Role.STUDENT and 'full_name' in changed:
                    user.first_name = profile.full_name[:150]
                    user.save(update_fields=['first_name'])
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.WARNING,
                      f"Admin {request.user.email} edited {user.email}: {', '.join(changed)}")

        user.refresh_from_db()
        return Response(self.payload(request, user))


class AdminCreateAccountView(views.APIView):
    """An admin sets up a student or company account. It has no password: the person gets an email with a
    link to choose one (see AccountInvitationAcceptView), so the admin never knows it."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from .serializers import AdminCreateAccountSerializer

        if request.user.role != User.Role.ADMIN:
            raise exceptions.PermissionDenied("Admin access required.")
        serializer = AdminCreateAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        email, role, verified = data['email'], data['role'], data['verified']

        with transaction.atomic():
            user = User.objects.create_user(
                username=email, email=email, password=None, role=role,  # no password: an unusable one
                first_name=(data.get('full_name') or '').strip()[:150],
                is_verified=verified and role == User.Role.STUDENT,
            )
            if role == User.Role.STUDENT:
                name = data['full_name'].strip()
                StudentProfile.objects.create(
                    user=user, full_name=name, university=data['university'].strip(),
                    major=(data.get('major') or '').strip(), domain_focus=data['domain_focus'],
                    skills=data.get('skills') or [],
                    verification_status=StudentProfile.VerificationStatus.VERIFIED if verified
                    else StudentProfile.VerificationStatus.PENDING_VERIFICATION,
                )
            else:
                name = data['company_name'].strip()
                CompanyProfile.objects.create(
                    user=user, company_name=name, company_details=(data.get('company_details') or '').strip(),
                    org_type=data['org_type'], registration_number=data['registration_number'],
                    university=data['university'],
                    verification_status=CompanyProfile.VerificationStatus.VERIFIED if verified
                    else CompanyProfile.VerificationStatus.HIGH_RISK
                    if is_public_domain(email) and data['org_type'] != CompanyProfile.OrgType.CLUB
                    else CompanyProfile.VerificationStatus.PENDING_REVIEW,
                )
            notifications.account_invitation(user, invitation_path(user))

        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO,
                  f"Admin {request.user.email} created a {role.lower()} account: {name} ({email})")
        return Response({"id": user.id, "email": user.email, "role": user.role, "name": name},
                        status=status.HTTP_201_CREATED)


class AdminResendInvitationView(views.APIView):
    """Sends the "set your password" email again, for an account whose owner hasn't used it yet."""
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id):
        if request.user.role != User.Role.ADMIN:
            raise exceptions.PermissionDenied("Admin access required.")
        user = get_object_or_404(User, pk=user_id, role__in=[User.Role.STUDENT, User.Role.COMPANY])
        if user.has_usable_password():
            return Response({"error": "They've already set a password, so there's no invitation to resend."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not user.is_active:
            return Response({"error": "This account is blocked. Unblock it before sending the invitation again."},
                            status=status.HTTP_400_BAD_REQUEST)
        notifications.account_invitation(user, invitation_path(user))
        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"Admin {request.user.email} re-sent the invitation to {user.email}")
        return Response({"message": f"Invitation sent to {user.email}."})


INVALID_ACCOUNT_INVITE_MESSAGE = (
    "This link is invalid, has expired or has already been used. If you haven't set a password yet, "
    'use "Forgot password?" on the sign-in page to get a new one.'
)


class AccountInvitationPreviewView(views.APIView):
    """Who the "set your password" link is for, to greet them by name. The token stays in the request body."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegisterThrottle]

    def post(self, request):
        user = read_invitation_token(str(request.data.get('token') or '')[:512])
        if not user:
            return Response({"error": INVALID_ACCOUNT_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"email": user.email, "name": account_payload(user)["name"], "role": user.role})


class AccountInvitationAcceptView(views.APIView):
    """The owner of an account an admin created chooses their password and accepts the terms, which also
    confirms their email address (the link reached their inbox), then they're signed in."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegisterThrottle]

    def post(self, request):
        from .serializers import AccountInvitationAcceptSerializer, check_new_password

        serializer = AccountInvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = read_invitation_token(data['token'])
        if not user:
            return Response({"error": INVALID_ACCOUNT_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
        try:
            check_new_password(data['password'], user.email)
        except exceptions.ValidationError as exc:
            return Response({"password": exc.detail}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Lock the account and read the link again, so a double-submit can't set two passwords
            User.objects.select_for_update().filter(pk=user.pk).first()
            user = read_invitation_token(data['token'])
            if not user:
                return Response({"error": INVALID_ACCOUNT_INVITE_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)
            user.set_password(data['password'])
            user.email_verified = True
            user.terms_accepted_at = timezone.now()
            user.save(update_fields=['password', 'email_verified', 'terms_accepted_at'])
            # Students accept the Talent Agreement in the same box, as on the sign-up form
            if (user.role == User.Role.STUDENT
                    and str(request.data.get('talent_agreement_version') or '') == agreements.CURRENT_VERSIONS[agreements.TALENT]):
                agreements.record_acceptance(user, agreements.TALENT)

        log_event(SystemLog.Category.GROWTH, SystemLog.Level.INFO, f"Account set up from an invitation: {user.email}")
        response = Response({"message": "Your account is ready.", "user": account_payload(user)})
        set_auth_cookies(response, get_tokens_for_user(user))
        return response


class AdminBlockUserView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id):
        if request.user.role != User.Role.ADMIN:
             raise exceptions.PermissionDenied("Admin access required.")
        
        if user_id == request.user.id:
            return Response({"error": "You cannot block your own account."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(id=user_id)
            # Toggle status
            user.is_active = not user.is_active
            user.save()
            
            from .models import SystemLog
            from .utils import log_event
            status_str = "Unblocked" if user.is_active else "Blocked"
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.WARNING, f"Admin {status_str} User: {user.email}")
            
            return Response({"message": f"User {status_str} successfully", "is_active": user.is_active})
        except User.DoesNotExist:
            return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)


class AgreementStatusView(views.APIView):
    """GET: the agreement that applies to the signed-in user and whether they have accepted the current version."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(agreements.status_for(request.user))


class AgreementAcceptView(views.APIView):
    """POST {agreement, version}: record that the signed-in user accepts the agreement they were shown."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        agreement = str(request.data.get('agreement') or '').upper()
        if agreement != agreements.agreement_for(request.user):
            return Response({"error": "That agreement doesn't apply to your account."}, status=status.HTTP_400_BAD_REQUEST)
        # The version the user actually read must be the current one, so nobody accepts wording they weren't shown
        if str(request.data.get('version') or '') != agreements.CURRENT_VERSIONS[agreement]:
            return Response({"error": "This agreement has been updated. Please refresh the page and read the latest version.",
                             "code": "agreement_outdated"}, status=status.HTTP_409_CONFLICT)
        agreements.record_acceptance(request.user, agreement)
        log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO,
                  f"{request.user.email} accepted the {agreements.TITLES[agreement]} ({agreements.CURRENT_VERSIONS[agreement]})")
        return Response(agreements.status_for(request.user))


class VerifyUniversityEmailView(views.APIView):
    """Confirms a student's university email from the link we sent to it. Visiting it twice is fine."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [EmailVerifyThrottle]

    def post(self, request):
        from .utils import read_university_email_token

        profile = read_university_email_token(str(request.data.get('token', '')))
        if not profile:
            return Response({"error": "This confirmation link is invalid or has expired. Ask for a new one from your dashboard."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not profile.university_email_verified_at:
            profile.university_email_verified_at = timezone.now()
            profile.save(update_fields=['university_email_verified_at'])
            log_event(SystemLog.Category.SECURITY, SystemLog.Level.INFO, f"University email confirmed: {profile.university_email}")
        return Response({"message": "Thanks, your university email is confirmed.", "email": profile.university_email})


class ResendUniversityEmailView(views.APIView):
    """Sends the signed-in student a fresh link for their university email."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [EmailVerifyThrottle]

    def post(self, request):
        profile = getattr(request.user, 'student_profile', None) if request.user.role == User.Role.STUDENT else None
        if not profile or not profile.university_email:
            return Response({"error": "Add your university email in Account settings first."}, status=status.HTTP_400_BAD_REQUEST)
        if profile.university_email_verified_at:
            return Response({"message": "Your university email is already confirmed."})
        notifications.university_email_verification(profile)
        return Response({"message": f"We sent a new link to {profile.university_email}."})

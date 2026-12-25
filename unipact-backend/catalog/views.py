from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import SystemLog, User
from users.utils import log_event
from . import site_settings
from .models import Package, SiteSetting
from .serializers import ClientPackageSerializer, PackageSerializer


class IsAdmin(permissions.BasePermission):
    message = 'Only UniPact admins can do this.'

    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.role == User.Role.ADMIN)


class OptionsView(APIView):
    """The lists the website's forms offer. Public: the sign-up forms need them."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        changed = site_settings.stored()
        return Response({key: changed.get(key, spec['default']) for key, spec in site_settings.SETTINGS.items() if spec.get('public')})


class SettingsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        rows = {row.key: row for row in SiteSetting.objects.select_related('updated_by')}
        return Response([{
            'key': key, **{k: spec.get(k) for k in ('group', 'label', 'type', 'hint', 'min', 'max', 'default')},
            'value': rows[key].value if key in rows else spec['default'],
            'updated_at': rows[key].updated_at if key in rows else None,
            'updated_by': rows[key].updated_by.email if key in rows and rows[key].updated_by else None,
        } for key, spec in site_settings.SETTINGS.items()])

    def patch(self, request):
        unknown = [key for key in request.data if key not in site_settings.SETTINGS]
        if unknown:
            raise ValidationError({unknown[0]: ['There is no setting with this name.']})
        # Everything is checked before anything is saved
        cleaned = {key: site_settings.clean(key, value) for key, value in request.data.items()}
        with transaction.atomic():
            for key, value in cleaned.items():
                before = site_settings.get(key)
                if value == before:
                    continue
                SiteSetting.objects.update_or_create(key=key, defaults={'value': value, 'updated_by': request.user})
                change = f'{before} to {value}' if not isinstance(value, list) else f'{len(before)} to {len(value)} lines'
                log_event(SystemLog.Category.FINANCIAL if site_settings.SETTINGS[key]['group'] == 'Pricing' else SystemLog.Category.GROWTH,
                          SystemLog.Level.INFO, f"{request.user.email} changed the setting “{site_settings.SETTINGS[key]['label']}”: {change}")
        return self.get(request)


class PackageListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        context = {'markup': site_settings.markup_percent()}
        if request.user.role == User.Role.ADMIN:
            return Response(PackageSerializer(Package.objects.all(), many=True, context=context).data)
        if request.user.role != User.Role.COMPANY:
            return Response({'error': 'Only clients can see the packages.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(ClientPackageSerializer(Package.objects.filter(is_active=True, show_to_clients=True), many=True, context=context).data)

    def post(self, request):
        self.check(IsAdmin(), request)
        serializer = PackageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        last = Package.objects.order_by('-sort_order').values_list('sort_order', flat=True).first() or 0
        package = serializer.save(sort_order=last + 10)
        log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.INFO, f'{request.user.email} added the package “{package.name}”')
        return Response(PackageSerializer(package).data, status=status.HTTP_201_CREATED)

    def check(self, permission, request):
        if not permission.has_permission(request, self):
            self.permission_denied(request, message=permission.message)


class PackageDetailView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, pk):
        package = get_object_or_404(Package, pk=pk)
        serializer = PackageSerializer(package, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.INFO, f'{request.user.email} changed the package “{package.name}”')
        return Response(serializer.data)

    def delete(self, request, pk):
        package = get_object_or_404(Package, pk=pk)
        log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.WARNING, f'{request.user.email} deleted the package “{package.name}”')
        package.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PackageOrderView(APIView):
    """POST {"ids": [...]}: the order packages are listed in."""
    permission_classes = [IsAdmin]

    def post(self, request):
        ids = request.data.get('ids')
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValidationError({'ids': ['Send the package ids in order.']})
        with transaction.atomic():
            for place, pk in enumerate(ids, start=1):
                Package.objects.filter(pk=pk).update(sort_order=place * 10)
        return Response(status=status.HTTP_204_NO_CONTENT)

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from unipact_backend.throttling import OutreachSyncThrottle

from .models import OutreachItem
from .permissions import HasSyncToken, IsAdminRole, SyncTokenHeader
from .serializers import OutreachItemSerializer, SyncItemSerializer, acted_by_name

Status = OutreachItem.Status
SYNC_MAX_ITEMS = 500
ALREADY_IN_VAULT = 'Already recorded in the vault; tell Azizi.'


def owner_for(user):
    """Which sender the signed-in admin is, from OUTREACH_OWNERS, or None."""
    return settings.OUTREACH_OWNERS.get((user.email or '').lower())


def locked_items():
    """Row lock on outreach items only (no joins), so it is valid FOR UPDATE on PostgreSQL."""
    return OutreachItem.objects.select_for_update(of=('self',))


def note_from(request):
    note = request.data.get('note') if hasattr(request.data, 'get') else None
    if note is None:
        return None
    return str(note).strip()[:1000]


# ------------------------------------------------------------------
# People: the co-founders on the admin hub
# ------------------------------------------------------------------

class OutreachPagination(PageNumberPagination):
    page_size = 100


class ItemListView(generics.ListAPIView):
    """?owner=AZIZI|AKIF|NAQIIB|me (me falls back to everyone when unknown), ?status=OPEN|SENT|STOPPED|WITHDRAWN."""
    permission_classes = [IsAdminRole]
    serializer_class = OutreachItemSerializer
    pagination_class = OutreachPagination

    def get_queryset(self):
        items = OutreachItem.objects.select_related('acted_by').order_by('owner', 'day', 'created_at', 'id')
        owner = (self.request.query_params.get('owner') or '').upper()
        if owner == 'ME':
            owner = owner_for(self.request.user) or ''
        if owner in OutreachItem.Owner.values:
            items = items.filter(owner=owner)
        state = (self.request.query_params.get('status') or '').upper()
        if state in Status.values:
            items = items.filter(status=state)
        if state == Status.SENT:
            items = items.order_by('-sent_at', 'id')
        elif state == Status.STOPPED:
            items = items.order_by('-stopped_at', 'id')
        return items


class ItemDetailView(generics.RetrieveUpdateAPIView):
    """PATCH changes only the note."""
    permission_classes = [IsAdminRole]
    serializer_class = OutreachItemSerializer
    queryset = OutreachItem.objects.select_related('acted_by')
    http_method_names = ['get', 'patch', 'head', 'options']


class SummaryView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        owners = OutreachItem.Owner.values
        open_counts = dict.fromkeys(owners, 0)
        for row in OutreachItem.objects.filter(status=Status.OPEN).values('owner').annotate(n=Count('id')):
            open_counts[row['owner']] = row['n']
        start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        sent_today = dict.fromkeys(owners, 0)
        sent = OutreachItem.objects.filter(status=Status.SENT, sent_at__gte=start)
        for row in sent.values('owner').annotate(n=Count('id')):
            sent_today[row['owner']] = row['n']
        return Response({'me': owner_for(request.user), 'open': open_counts, 'sent_today': sent_today})


class ItemActionView(APIView):
    """POST .../sent/, .../stop/ and .../undo/ on one item."""
    permission_classes = [IsAdminRole]
    action = None

    def post(self, request, pk):
        with transaction.atomic():
            item = get_object_or_404(locked_items(), pk=pk)
            error = getattr(self, f'do_{self.action}')(item, request)
            if error:
                return Response({'detail': error}, status=status.HTTP_409_CONFLICT)
        item = OutreachItem.objects.select_related('acted_by').get(pk=item.pk)
        return Response(OutreachItemSerializer(item).data)

    def save(self, item, request, **changes):
        note = note_from(request)
        if note is not None:
            changes['note'] = note
        for field, value in changes.items():
            setattr(item, field, value)
        item.save()

    def do_sent(self, item, request):
        if item.status == Status.SENT:
            return None  # a second tap changes nothing
        if item.status != Status.OPEN:
            return f'This message is {item.get_status_display().lower()}, so it cannot be marked sent.'
        self.save(item, request, status=Status.SENT, sent_at=timezone.now(), acted_by=request.user,
                  acknowledged_at=None)
        return None

    def do_stop(self, item, request):
        if item.status == Status.STOPPED:
            return None
        if item.status not in (Status.OPEN, Status.SENT):
            return 'This message was withdrawn in the vault.'
        # A stop after a send the vault already recorded must reach the vault too
        self.save(item, request, status=Status.STOPPED, stopped_at=timezone.now(), acted_by=request.user,
                  acknowledged_at=None)
        return None

    def do_undo(self, item, request):
        if item.status == Status.OPEN:
            return None
        if item.status == Status.WITHDRAWN:
            return 'This message was withdrawn in the vault.'
        if item.acknowledged_at:
            return ALREADY_IN_VAULT
        if item.status == Status.STOPPED and item.sent_at:
            # Undoing a stop on a message that was sent goes back to sent, not to "to send"
            self.save(item, request, status=Status.SENT, stopped_at=None)
        else:
            self.save(item, request, status=Status.OPEN, sent_at=None, stopped_at=None, acted_by=None)
        return None


# ------------------------------------------------------------------
# Machine: the vault's sync script, with a shared token
# ------------------------------------------------------------------

class SyncView(APIView):
    authentication_classes = [SyncTokenHeader]  # token only; no cookies, so CSRF does not apply
    permission_classes = [HasSyncToken]
    throttle_classes = [OutreachSyncThrottle]


class SyncItemsView(SyncView):
    """PUT the vault's full list of open messages. New keys are created, open ones updated, open ones that
    are missing are withdrawn, withdrawn ones that are listed again reopen; sent and stopped items never change."""

    def put(self, request):
        items = request.data.get('items') if isinstance(request.data, dict) else None
        if not isinstance(items, list):
            return Response({'detail': 'Send {"items": [...]}.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(items) > SYNC_MAX_ITEMS:
            return Response({'detail': f'At most {SYNC_MAX_ITEMS} items per sync.'}, status=status.HTTP_400_BAD_REQUEST)

        valid, skipped, seen = {}, [], set()
        for raw in items:
            key = str(raw.get('key', '')) if isinstance(raw, dict) else ''
            if key:
                seen.add(key)  # an invalid item is skipped, not withdrawn
            if key in valid:
                skipped.append({'key': key, 'reason': 'Duplicate key in this sync.'})
                continue
            serializer = SyncItemSerializer(data=raw if isinstance(raw, dict) else {})
            if not serializer.is_valid():
                skipped.append({'key': key, 'reason': first_error(serializer.errors)})
                continue
            valid[serializer.validated_data['key']] = serializer.validated_data

        created = updated = 0
        with transaction.atomic():
            existing = {item.key: item for item in locked_items().filter(key__in=list(valid))}
            for key, data in valid.items():
                item = existing.get(key)
                if item is None:
                    OutreachItem.objects.create(**data)
                    created += 1
                elif item.status in (Status.OPEN, Status.WITHDRAWN):
                    # A withdrawn message the vault lists again (e.g. after a bad read of the queue) comes back
                    changed = [f for f, v in data.items() if getattr(item, f) != v]
                    for field in changed:
                        setattr(item, field, data[field])
                    if item.status == Status.WITHDRAWN:
                        item.status = Status.OPEN
                        changed.append('status')
                    if changed:
                        item.save(update_fields=changed + ['updated_at'])
                        updated += 1
            withdrawn = (OutreachItem.objects.filter(status=Status.OPEN).exclude(key__in=list(seen))
                         .update(status=Status.WITHDRAWN, updated_at=timezone.now()))
        return Response({'created': created, 'updated': updated, 'withdrawn': withdrawn, 'skipped': skipped})


def first_error(errors):
    for field, messages in errors.items():
        message = messages[0] if isinstance(messages, list) and messages else messages
        return str(message) if field == 'non_field_errors' else f'{field}: {message}'
    return 'Invalid item.'


class SyncResultsView(SyncView):
    """What people did that the vault has not recorded yet."""

    def get(self, request):
        items = (OutreachItem.objects.filter(status__in=[Status.SENT, Status.STOPPED], acknowledged_at__isnull=True)
                 .select_related('acted_by').order_by('updated_at', 'id'))
        return Response({'results': [{
            'key': item.key, 'status': item.status, 'sent_at': item.sent_at, 'stopped_at': item.stopped_at,
            'acted_by_name': acted_by_name(item), 'note': item.note,
        } for item in items]})


class SyncAckView(SyncView):
    def post(self, request):
        keys = request.data.get('keys') if isinstance(request.data, dict) else None
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            return Response({'detail': 'Send {"keys": [...]}.'}, status=status.HTTP_400_BAD_REQUEST)
        count = (OutreachItem.objects.filter(key__in=keys[:SYNC_MAX_ITEMS], status__in=[Status.SENT, Status.STOPPED],
                                             acknowledged_at__isnull=True)
                 .update(acknowledged_at=timezone.now()))
        return Response({'acknowledged': count})

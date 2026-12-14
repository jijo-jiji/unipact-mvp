"""The admin hub's Documents tab: write, preview, email and cancel documents made from UniPact's templates."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from campaigns.models import Campaign
from unipact_backend import notifications
from users.models import CompanyProfile, SystemLog, User
from users.utils import log_event

from . import documents
from .models import IssuedDocument
from .numbering import filename


class IsUniPactAdmin(permissions.IsAuthenticated):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == User.Role.ADMIN


class IssuedDocumentSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    project_title = serializers.CharField(source='campaign.title', read_only=True, default='')
    created_by = serializers.CharField(source='created_by.email', read_only=True, default='')
    party_email = serializers.SerializerMethodField()

    class Meta:
        model = IssuedDocument
        fields = ['id', 'kind', 'title', 'number', 'party_name', 'party_email', 'project_title', 'amount', 'issued_on', 'created_at',
                  'created_by', 'emailed_to', 'emailed_at', 'cancelled_at']

    def get_title(self, obj):
        return documents.KINDS[obj.kind]['title']

    def get_party_email(self, obj):
        return obj.data.get('party_email', '')


def _choice(source):
    """(kind, client, project) from the request; the project must be the client's own."""
    kind = source.get('kind')
    if kind not in documents.KINDS:
        raise ValidationError({'kind': ['Choose a document.']})
    company_id, campaign_id = str(source.get('company_id') or ''), str(source.get('campaign_id') or '')
    if not all(value.isdigit() for value in (company_id, campaign_id) if value):
        raise ValidationError({'company_id': ['Choose a client from the list.']})
    company = get_object_or_404(CompanyProfile.objects.select_related('user'), pk=company_id) if company_id else None
    campaign = get_object_or_404(Campaign, pk=campaign_id, company=company) if campaign_id else None
    return kind, company, campaign


def _pdf(content, name):
    response = HttpResponse(content, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{name}"'
    return response


class DocumentKindsView(APIView):
    """GET: the documents that can be written with their form fields, and the clients and projects to choose from."""
    permission_classes = [IsUniPactAdmin]

    def get(self, request):
        projects = {}
        for pk, title, company_id in Campaign.objects.order_by('-id').values_list('id', 'title', 'company_id'):
            projects.setdefault(company_id, []).append({'id': pk, 'title': title})
        clients = [{'id': pk, 'name': name, 'projects': projects.get(pk, [])}
                   for pk, name in CompanyProfile.objects.order_by('company_name').values_list('id', 'company_name')]
        return Response({'kinds': documents.schema(), 'clients': clients})


class DocumentPrefillView(APIView):
    permission_classes = [IsUniPactAdmin]

    def get(self, request):
        kind, company, campaign = _choice(request.query_params)
        values, options = documents.prefill(kind, request.user, company, campaign)
        return Response({'values': values, 'options': options})


class DocumentPreviewView(APIView):
    """POST: the PDF as it would look, marked DRAFT. Nothing is saved and no number is used."""
    permission_classes = [IsUniPactAdmin]

    def post(self, request):
        kind, company, campaign = _choice(request.data)
        data, _ = documents.compose(kind, request.data.get('data'), company, campaign)
        return _pdf(documents.render(kind, 'Draft', data, stamp='DRAFT'), 'draft.pdf')


class DocumentListCreateView(APIView):
    permission_classes = [IsUniPactAdmin]

    def get(self, request):
        issued = IssuedDocument.objects.select_related('campaign', 'created_by')[:300]
        return Response(IssuedDocumentSerializer(issued, many=True).data)

    def post(self, request):
        kind, company, campaign = _choice(request.data)
        document = documents.issue(kind, request.data.get('data'), request.user, company, campaign)
        log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.INFO,
                  f"{documents.KINDS[kind]['title']} {document.number} written for {document.party_name} by {request.user.email}")
        return Response(IssuedDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class DocumentPdfView(APIView):
    permission_classes = [IsUniPactAdmin]

    def get(self, request, document_id):
        document = get_object_or_404(IssuedDocument, pk=document_id)
        return _pdf(documents.render_issued(document), filename(document.number))


class DocumentEmailView(APIView):
    """POST {"email", "message"}: send the PDF to the person it is for."""
    permission_classes = [IsUniPactAdmin]

    def post(self, request, document_id):
        document = get_object_or_404(IssuedDocument, pk=document_id)
        if document.cancelled_at:
            raise ValidationError({'error': 'This document was cancelled, so it can\'t be sent.'})
        email = str(request.data.get('email') or '').strip()
        try:
            validate_email(email)
        except DjangoValidationError:
            raise ValidationError({'email': ['Enter a valid email address.']})
        document.emailed_to, document.emailed_at = email, timezone.now()
        content = documents.render_issued(document)
        document.save(update_fields=['emailed_to', 'emailed_at'])
        notifications.document_issued(document, content, filename(document.number), str(request.data.get('message') or '')[:2000])
        log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.INFO, f'{document.number} emailed to {email} by {request.user.email}')
        return Response(IssuedDocumentSerializer(document).data)


class DocumentCancelView(APIView):
    """POST: mark a mistake as cancelled. It keeps its number, and a credit note stops counting."""
    permission_classes = [IsUniPactAdmin]

    def post(self, request, document_id):
        document = get_object_or_404(IssuedDocument, pk=document_id)
        if not document.cancelled_at:
            document.cancelled_at = timezone.now()
            document.save(update_fields=['cancelled_at'])
            log_event(SystemLog.Category.FINANCIAL, SystemLog.Level.INFO, f'{document.number} cancelled by {request.user.email}')
        return Response(IssuedDocumentSerializer(document).data)

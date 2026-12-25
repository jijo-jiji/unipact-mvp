from rest_framework import serializers
from .models import Invoice, Subscription, Transaction, Payout, Quotation

class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = ['plan_name', 'status', 'start_date', 'end_date', 'auto_renew']

class TransactionSerializer(serializers.ModelSerializer):
    has_official_receipt = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = ['id', 'amount', 'transaction_type', 'status', 'reference', 'created_at', 'receipt_number', 'has_official_receipt']

    def get_has_official_receipt(self, obj):
        from .receipts import has_receipt
        return has_receipt(obj)

class TreasurySummarySerializer(serializers.Serializer):
    subscription = SubscriptionSerializer(read_only=True)
    transactions = TransactionSerializer(many=True) # Nested Serialization
    tier = serializers.CharField()
    balance = serializers.DecimalField(max_digits=12, decimal_places=2) # Mocked available balance

class PayoutSerializer(serializers.ModelSerializer):
    campaign_title = serializers.CharField(source='campaign.title', read_only=True)
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_email = serializers.EmailField(source='student.user.email', read_only=True)
    milestone_title = serializers.CharField(source='milestone.title', read_only=True, default=None)
    # Talent are paid within 7 working days of the client accepting the work
    due_at = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    def get_due_at(self, obj):
        from .payouts import due_at
        return due_at(obj)

    def get_is_overdue(self, obj):
        from .payouts import is_overdue
        return is_overdue(obj)

    class Meta:
        model = Payout
        fields = [
            'id', 'campaign', 'campaign_title', 'student', 'student_name', 'student_email',
            'milestone', 'milestone_title', 'due_at', 'is_overdue',
            'amount', 'status', 'bank_name', 'bank_account_number', 'bank_account_holder_name',
            'duitnow_id', 'bank_details_changed_at', 'transfer_reference', 'notes', 'paid_at', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'campaign', 'student', 'milestone', 'bank_details_changed_at', 'created_at', 'updated_at']



class InvoiceSerializer(serializers.ModelSerializer):
    campaign_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Invoice
        fields = ['id', 'number', 'campaign_id', 'project_title', 'amount', 'status', 'issued_at', 'due_date', 'paid_at',
                  'bank_name', 'bank_account_name', 'bank_account_number', 'po_number', 'description']
        read_only_fields = fields


class QuotationSerializer(serializers.ModelSerializer):
    campaign_id = serializers.IntegerField(read_only=True)
    po_document = serializers.FileField(read_only=True)

    class Meta:
        model = Quotation
        fields = ['id', 'number', 'campaign_id', 'status', 'line_items', 'discount', 'total', 'payment_terms', 'milestones',
                  'included', 'excluded', 'scope_notes', 'client_needs', 'delivery', 'prepared_by', 'talent_rates', 'talent_pay',
                  'valid_until', 'created_at', 'sent_at', 'responded_at', 'accepted_name', 'po_number', 'po_document', 'change_request']
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get('request')
        if not request or request.user.role != 'ADMIN':
            data.pop('talent_rates')
            data.pop('talent_pay')
        return data

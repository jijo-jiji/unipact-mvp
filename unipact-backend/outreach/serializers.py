from rest_framework import serializers

from .models import MESSAGE_MAX, OutreachItem, whatsapp_digits


class OutreachItemSerializer(serializers.ModelSerializer):
    wa_url = serializers.CharField(read_only=True)
    acted_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OutreachItem
        fields = ('id', 'kind', 'company', 'owner', 'day', 'offer', 'channel', 'phone', 'link', 'message',
                  'status', 'sent_at', 'stopped_at', 'acted_by_name', 'note', 'acknowledged_at', 'wa_url')
        read_only_fields = tuple(f for f in fields if f != 'note')

    def get_acted_by_name(self, item):
        return acted_by_name(item)


def acted_by_name(item):
    user = item.acted_by
    if not user:
        return ''
    return user.get_full_name() or user.email


class SyncItemSerializer(serializers.Serializer):
    """One item as the vault sends it."""
    key = serializers.CharField(max_length=80)
    kind = serializers.ChoiceField(choices=OutreachItem.Kind.choices)
    company = serializers.CharField(max_length=200)
    note_path = serializers.CharField(max_length=300)
    owner = serializers.ChoiceField(choices=OutreachItem.Owner.choices)
    day = serializers.IntegerField(min_value=0, max_value=32767, required=False, allow_null=True)
    offer = serializers.CharField(max_length=60, required=False, allow_blank=True, default='')
    channel = serializers.ChoiceField(choices=OutreachItem.Channel.choices, required=False,
                                      default=OutreachItem.Channel.WHATSAPP)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default='')
    link = serializers.URLField(max_length=500, required=False, allow_blank=True, default='')
    message = serializers.CharField(max_length=MESSAGE_MAX, trim_whitespace=False)

    def validate_phone(self, value):
        if value and len(whatsapp_digits(value)) < 9:
            raise serializers.ValidationError('Not a phone number.')
        return value

    def validate(self, data):
        if not data.get('phone') and not data.get('link'):
            raise serializers.ValidationError('Needs a phone or a link.')
        return data

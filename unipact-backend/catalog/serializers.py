from decimal import Decimal

from rest_framework import serializers

from users.serializers import clean_skills
from . import pricing
from .models import Package


class PackageSerializer(serializers.ModelSerializer):
    """The admin's view: what the client pays and what the talent gets."""
    price = serializers.SerializerMethodField()
    lines = ('included', 'excluded', 'client_needs', 'questions')

    class Meta:
        model = Package
        fields = ['id', 'name', 'group', 'category', 'summary', 'is_addon', 'unit', 'talent_rate', 'talent_rate_max', 'client_price',
                  'markup_percent', 'included', 'excluded', 'client_needs', 'questions', 'delivery', 'revisions', 'skills',
                  'is_active', 'show_to_clients', 'sort_order', 'price']

    def get_price(self, obj):
        found = pricing.prices(obj, self.context.get('markup'))
        return found and {side: [str(p) for p in pair] for side, pair in found.items()}

    def validate_skills(self, value):
        return clean_skills(value)

    def validate(self, attrs):
        now = lambda field: attrs.get(field, getattr(self.instance, field, None))  # noqa: E731
        for field in self.lines:
            if field in attrs:
                attrs[field] = '\n'.join(line.strip() for line in attrs[field].splitlines() if line.strip())
        rate, high, price = now('talent_rate'), now('talent_rate_max'), now('client_price')
        percent = now('unit') == Package.Unit.PERCENT
        if percent and not now('is_addon'):
            raise serializers.ValidationError({'unit': ['Only an add-on can be a percentage of the order.']})
        if percent and price is not None:
            raise serializers.ValidationError({'client_price': ['Leave this empty: a percentage applies to both sides.']})
        if high is not None and rate is None:
            raise serializers.ValidationError({'talent_rate': ['Enter the lower rate too.']})
        if high is not None and high < rate:
            raise serializers.ValidationError({'talent_rate_max': ['This must be more than the lower rate.']})
        if price is not None and high is not None:
            raise serializers.ValidationError({'client_price': ['Use a range of talent rates or one client price, not both.']})
        if price is not None and rate is not None and rate > price:
            raise serializers.ValidationError({'client_price': ['The client would pay less than the talent gets.']})
        if Decimal('0') in (price, rate if price is None else None):
            raise serializers.ValidationError({'talent_rate': ['Enter more than 0, or leave it empty to price on request.']})
        return attrs


class ClientPackageSerializer(PackageSerializer):
    """What a client may see: their price only."""
    price = serializers.SerializerMethodField()

    class Meta:
        model = Package
        fields = ['id', 'name', 'group', 'category', 'summary', 'is_addon', 'unit', 'included', 'excluded', 'client_needs', 'questions',
                  'delivery', 'revisions', 'price']

    def get_price(self, obj):
        found = pricing.prices(obj, self.context.get('markup'))
        return found and [str(p) for p in found['client']]

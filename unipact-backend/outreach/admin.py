from django.contrib import admin

from .models import OutreachItem


@admin.register(OutreachItem)
class OutreachItemAdmin(admin.ModelAdmin):
    list_display = ('company', 'kind', 'owner', 'day', 'status', 'sent_at', 'acknowledged_at')
    list_filter = ('status', 'owner', 'kind')
    search_fields = ('company',)
    readonly_fields = ('key', 'message', 'created_at', 'updated_at')

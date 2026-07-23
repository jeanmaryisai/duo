from django.contrib import admin

from .models import Match, MatchEvent, MatchScore


class EventInline(admin.TabularInline):
    model = MatchEvent
    extra = 0
    readonly_fields = ("seq", "actor", "kind", "payload", "created_at")
    can_delete = False


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("id", "game", "mode", "couple", "status", "winner", "created_at")
    list_filter = ("game", "status")
    inlines = [EventInline]


admin.site.register(MatchScore)

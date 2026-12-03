from django.contrib import admin
from django.db.models import BLANK_CHOICE_DASH
from django import forms

from pdns.models import Domain, Record, PdnsCfg, PdnsRecursorCfg, RecurseNetworks
from gui.models import User


class DomainAdminForm(forms.ModelForm):
    class Meta:
        model = Domain
        exclude = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['master'].required = False
        self.fields['user'].required = False
        self.fields['user'].widget = forms.Select(
            choices=BLANK_CHOICE_DASH + [(i.id, i.username) for i in User.objects.all()]
        )


class RecordAdminForm(forms.ModelForm):
    class Meta:
        model = Record
        exclude = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['prio'].initial = Record.PRIO
        self.fields['ttl'].initial = Record.TTL
        self.fields['ordername'].required = False


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    form = DomainAdminForm
    list_display = ('name', 'type', 'master')
    readonly_fields = ('account', 'last_check', 'notified_serial')


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    form = RecordAdminForm
    list_display = ('name', 'type', 'content', 'domain')
    readonly_fields = ('change_date',)


class PdnsCfgAdminForm(forms.ModelForm):
    class Meta:
        model = PdnsCfg
        exclude = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['key'].required = True
        self.fields['val'].required = True


@admin.register(PdnsCfg, PdnsRecursorCfg)
class PdnsCfgAdmin(admin.ModelAdmin):
    form = PdnsCfgAdminForm
    list_display = ('key', 'val')
    readonly_fields = ('change_date',)


class RecurseNetsAdminForm(forms.ModelForm):
    class Meta:
        model = RecurseNetworks
        exclude = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subnet'].required = True
        self.fields['net_name'].required = False
        self.fields['id'].required = True


@admin.register(RecurseNetworks)
class RecurseNetsAdmin(admin.ModelAdmin):
    form = RecurseNetsAdminForm
    list_display = ('subnet', 'net_name', 'id')
    readonly_fields = ('change_date',)

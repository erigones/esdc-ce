"""
Incompatible with Django 1.8.
Support for database lookups is missing.
"""

import uuid

from django.core.exceptions import ValidationError
from django.db.models.fields import Field, TextField
from django.utils.translation import gettext_lazy as _

from vms.forms import fields as form_fields

__all__ = ('UUIDField', 'CommaSeparatedUUIDField')


class UUIDField(Field):
    """
    Django 1.8 UUID DB field (without support for native uuid column).
    """
    description = 'Universally unique identifier'
    empty_strings_allowed = False
    default_error_messages = {
        'invalid': _("'%(value)s' is not a valid UUID."),
    }

    def __init__(self, *args, **kwargs):
        kwargs['max_length'] = 32
        super().__init__(*args, **kwargs)

    def get_prep_value(self, value):
        if value is None:
            return None
        if not isinstance(value, uuid.UUID):
            try:
                value = uuid.UUID(value)
            except AttributeError:
                raise TypeError(self.error_messages['invalid'] % {'value': value})
        return value.hex

    def to_python(self, value):
        if value and not isinstance(value, uuid.UUID):
            try:
                return uuid.UUID(value)
            except ValueError:
                raise ValidationError(self.error_messages['invalid'], code='invalid', params={'value': value})
        return value

    def from_db_value(self, value, expression, connection):
        return self.to_python(value)

    def value_to_string(self, obj):
        val = getattr(obj, self.attname)
        if not val:
            return ''
        return str(val)

    def formfield(self, **kwargs):
        defaults = {
            'form_class': form_fields.UUIDField,
        }
        defaults.update(kwargs)
        return super().formfield(**defaults)


class CommaSeparatedUUIDField(TextField):
    """
    Comma-separated UUID field.
    """
    _uuid_field = UUIDField()
    description = _('Comma-separated list of UUIDs')

    def get_prep_value(self, value):
        value = self.to_python(value)
        return ','.join(map(self._uuid_field.get_prep_value, value))

    def to_python(self, value):
        if not value:
            return []
        if isinstance(value, str):
            value = value.split(',')
        return list(map(self._uuid_field.to_python, value))

    def from_db_value(self, value, expression, connection):
        return self.to_python(value)

    def value_to_string(self, obj):
        val = getattr(obj, self.attname)
        if not val:
            return ''
        return ','.join(map(str, val))

    def formfield(self, **kwargs):
        defaults = {
            'form_class': form_fields.CommaSeparatedUUIDField,
        }
        defaults.update(kwargs)
        return super().formfield(**defaults)

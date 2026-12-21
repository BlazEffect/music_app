from django import forms

from .models import NotificationPreference


class NotificationPreferenceForm(forms.ModelForm):
    class Meta:
        model = NotificationPreference
        fields = ["new_releases_enabled"]

        labels = {
            "new_releases_enabled": (
                "Уведомлять о новых релизах исполнителей, "
                "на которых я подписан"
            ),
        }

        widgets = {
            "new_releases_enabled": forms.CheckboxInput(
                attrs={"class": "notification-setting-checkbox"}
            ),
        }

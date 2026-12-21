from django import forms
from django.db import models


class ModerationReviewForm(forms.Form):
    class Decision(models.TextChoices):
        APPROVE = "approve", "Одобрить"
        REJECT = "reject", "Отклонить"

    decision = forms.ChoiceField(
        label="Решение",
        choices=Decision.choices,
        widget=forms.RadioSelect,
    )

    reason = forms.CharField(
        label="Причина отклонения",
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def clean(self):
        cleaned_data = super().clean()

        decision = cleaned_data.get("decision")
        reason = (cleaned_data.get("reason") or "").strip()

        if decision == self.Decision.REJECT and not reason:
            self.add_error(
                "reason",
                "Укажите причину отклонения релиза.",
            )

        cleaned_data["reason"] = reason
        return cleaned_data

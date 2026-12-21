
from django import forms

from .models import Playlist


class PlaylistForm(forms.ModelForm):
    class Meta:
        model = Playlist
        fields = [
            "title",
            "description",
            "cover",
            "is_public",
        ]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "placeholder": "Название плейлиста",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Описание плейлиста",
                }
            ),
        }

    def clean_cover(self):
        cover = self.cleaned_data.get("cover")

        if cover and hasattr(cover, "size"):
            if cover.size > 3 * 1024 * 1024:
                raise forms.ValidationError(
                    "Размер обложки не должен превышать 3 МБ."
                )

        return cover

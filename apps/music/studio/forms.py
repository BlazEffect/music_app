from django import forms
from django.contrib.auth import get_user_model

from ..models import Album, Artist, Genre, Track


class ArtistStudioForm(forms.ModelForm):
    class Meta:
        model = Artist
        fields = ["name", "biography", "image"]
        widgets = {
            "biography": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, can_rename, **kwargs):
        super().__init__(*args, **kwargs)
        if not can_rename:
            del self.fields["name"]


class ArtistManagerForm(forms.Form):
    username = forms.ModelChoiceField(
        label="Имя пользователя",
        queryset=get_user_model().objects.filter(is_active=True),
        to_field_name="username",
        widget=forms.TextInput,
        error_messages={"invalid_choice": "Активный пользователь не найден."},
    )


class AlbumStudioForm(forms.ModelForm):
    class Meta:
        model = Album
        fields = [
            "title",
            "slug",
            "cover",
            "release_type",
            "release_date",
        ]
        widgets = {
            "release_date": forms.DateInput(
                attrs={"type": "date"},
                format="%Y-%m-%d",
            ),
        }


class TrackStudioForm(forms.ModelForm):
    class Meta:
        model = Track
        fields = [
            "title",
            "slug",
            "album",
            "audio_file",
            "cover",
            "duration",
            "track_number",
            "release_date",
            "genres",
        ]
        widgets = {
            "release_date": forms.DateInput(
                attrs={"type": "date"},
                format="%Y-%m-%d",
            ),
            "genres": forms.SelectMultiple(
                attrs={"size": 6},
            ),
        }

    def __init__(self, *args, artist, **kwargs):
        super().__init__(*args, **kwargs)

        self.artist = artist

        # Only this artist's albums can be selected.
        self.fields["album"].queryset = (
            Album.objects.filter(artist=artist)
            .order_by("-release_date", "title")
        )

        self.fields["album"].required = False
        self.fields["genres"].queryset = Genre.objects.all()

    def clean_audio_file(self):
        audio_file = self.cleaned_data.get("audio_file")

        if not audio_file:
            raise forms.ValidationError(
                "Загрузите аудиофайл."
            )

        return audio_file

    def clean(self):
        cleaned_data = super().clean()

        album = cleaned_data.get("album")
        track_number = cleaned_data.get("track_number")

        if album and album.artist_id != self.artist.pk:
            self.add_error(
                "album",
                "Альбом принадлежит другому исполнителю.",
            )

        if track_number and not album:
            self.add_error(
                "track_number",
                "Для номера трека необходимо выбрать альбом.",
            )

        return cleaned_data

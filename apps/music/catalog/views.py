from django.db.models import Q
from django.views.generic import DetailView, ListView

from ..models import Album, Artist, Genre, Track, ArtistFollow


class CatalogView(ListView):
    model = Track
    template_name = "music/catalog.html"
    context_object_name = "tracks"
    paginate_by = 12

    def get_queryset(self):
        queryset = (
            Track.objects.published()
            .select_related("album")
            .prefetch_related("artists", "genres")
        )

        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        sorting = self.request.GET.get("sort", "newest")

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(artists__name__icontains=query)
                | Q(album__title__icontains=query)
            ).distinct()

        if genre:
            queryset = queryset.filter(
                genres__slug=genre
            )

        ordering = {
            "newest": ("-release_date", "-pk"),
            "oldest": ("release_date", "pk"),
            "title": ("title", "pk"),
        }

        return queryset.order_by(
            *ordering.get(sorting, ordering["newest"])
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context["genres"] = Genre.objects.all()
        context["search_query"] = (
            self.request.GET.get("q", "").strip()
        )
        context["selected_genre"] = (
            self.request.GET.get("genre", "")
        )
        context["selected_sort"] = (
            self.request.GET.get("sort", "newest")
        )

        return context


class ArtistListView(ListView):
    model = Artist
    template_name = "music/artist_list.html"
    context_object_name = "artists"
    paginate_by = 20

    def get_queryset(self):
        queryset = Artist.objects.all()

        query = self.request.GET.get("q", "").strip()

        if query:
            queryset = queryset.filter(
                name__icontains=query
            )

        return queryset.order_by("name")


class ArtistDetailView(DetailView):
    model = Artist
    template_name = "music/artist_detail.html"
    context_object_name = "artist"
    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context["albums"] = (
            self.object.albums
            .filter(status="published")
            .order_by("-release_date", "-pk")[:12]
        )

        context["tracks"] = (
            Track.objects.published()
            .filter(artists=self.object)
            .select_related("album")
            .prefetch_related("artists")
            .order_by("-release_date", "-pk")[:24]
        )

        context["followers_count"] = (
            ArtistFollow.objects
            .filter(artist=self.object)
            .count()
        )

        context["is_following"] = False

        if self.request.user.is_authenticated:
            context["is_following"] = (
                ArtistFollow.objects
                .filter(
                    artist=self.object,
                    user=self.request.user,
                )
                .exists()
            )

        return context


class AlbumDetailView(DetailView):
    model = Album
    template_name = "music/album_detail.html"
    context_object_name = "album"

    def get_queryset(self):
        return (
            Album.objects
            .filter(status="published")
            .select_related("artist")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context["tracks"] = (
            Track.objects.published()
            .filter(album=self.object)
            .prefetch_related("artists")
            .order_by("track_number", "pk")
        )

        return context


class TrackDetailView(DetailView):
    model = Track
    template_name = "music/track_detail.html"
    context_object_name = "track"

    def get_queryset(self):
        return (
            Track.objects.published()
            .select_related("album")
            .prefetch_related("artists", "genres")
        )

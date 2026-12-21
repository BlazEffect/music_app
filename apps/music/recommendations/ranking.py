from collections import Counter, defaultdict
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.player.models import ListeningSession
from apps.playlists.models import FavoriteTrack

from ..models import ArtistFollow, Track

RECOMMENDATION_LIMIT = 20
CANDIDATE_LIMIT = 300

HISTORY_LIMIT = 200
FAVORITES_LIMIT = 100

MAX_SIGNAL_WEIGHT = 30
MAX_TRACKS_PER_ARTIST = 2


def build_preferences(user):
    now = timezone.now()
    cutoff = now - timedelta(days=90)

    artist_weights = Counter()
    genre_weights = Counter()

    recent_listened_ids = set()

    followed_artist_ids = set(
        ArtistFollow.objects.filter(
            user=user,
        ).values_list("artist_id", flat=True)
    )

    for artist_id in followed_artist_ids:
        artist_weights[artist_id] += 5

    favorites = (
        FavoriteTrack.objects.filter(user=user)
        .select_related("track")
        .prefetch_related(
            "track__artists",
            "track__genres",
        )
        .order_by("-created_at", "-pk")[:FAVORITES_LIMIT]
    )

    for favorite in favorites:
        track = favorite.track

        for artist in track.artists.all():
            artist_weights[artist.pk] += 3

        for genre in track.genres.all():
            genre_weights[genre.pk] += 3

    sessions = (
        ListeningSession.objects.filter(
            user=user,
            listened_seconds__gte=5,
            started_at__gte=cutoff,
        )
        .select_related("track")
        .prefetch_related(
            "track__artists",
            "track__genres",
        )
        .order_by("-started_at", "-pk")[:HISTORY_LIMIT]
    )

    for session in sessions:
        age_days = (now - session.started_at).days

        if age_days <= 7:
            artist_weight = 3
            genre_weight = 2
        elif age_days <= 30:
            artist_weight = 2
            genre_weight = 1
        else:
            artist_weight = 1
            genre_weight = 1

        recent_listened_ids.add(session.track_id)

        for artist in session.track.artists.all():
            artist_weights[artist.pk] += artist_weight

        for genre in session.track.genres.all():
            genre_weights[genre.pk] += genre_weight

    # Avoid one artist or genre dominating indefinitely.
    artist_weights = {
        key: min(value, MAX_SIGNAL_WEIGHT)
        for key, value in artist_weights.items()
    }

    genre_weights = {
        key: min(value, MAX_SIGNAL_WEIGHT)
        for key, value in genre_weights.items()
    }

    return {
        "artist_weights": artist_weights,
        "genre_weights": genre_weights,
        "followed_artist_ids": followed_artist_ids,
        "recent_listened_ids": recent_listened_ids,
    }


def score_track(track, preferences):
    artists = list(track.artists.all())
    genres = list(track.genres.all())

    artist_score = sum(
        preferences["artist_weights"].get(artist.pk, 0)
        for artist in artists
    )

    genre_score = sum(
        preferences["genre_weights"].get(genre.pk, 0)
        for genre in genres
    )

    score = artist_score + genre_score

    if any(
            artist.pk in preferences["followed_artist_ids"]
            for artist in artists
    ):
        reason = "Музыка исполнителя из ваших подписок"

    elif genre_score >= artist_score and genre_score > 0:
        reason = "Подходит вашим любимым жанрам"

    elif artist_score > 0:
        reason = "Похоже на музыку, которую вы слушаете"

    else:
        reason = "Новый релиз"

    return score, reason


def get_recommendations(user, limit=RECOMMENDATION_LIMIT):
    if not user.is_authenticated or not user.is_active:
        return []

    limit = max(
        1,
        min(int(limit), RECOMMENDATION_LIMIT),
    )

    preferences = build_preferences(user)

    base = (
        Track.objects.published()
        .exclude(
            pk__in=preferences["recent_listened_ids"]
        )
        .exclude(
            favorited_by__user=user
        )
        .exclude(
            recommendation_dismissals__user=user
        )
    )

    artist_ids = set(
        preferences["artist_weights"]
    )

    genre_ids = set(
        preferences["genre_weights"]
    )

    ranked = []

    if artist_ids or genre_ids:
        matches = Q()

        if artist_ids:
            matches |= Q(artists__pk__in=artist_ids)

        if genre_ids:
            matches |= Q(genres__pk__in=genre_ids)

        candidates = (
            base.filter(matches)
            .select_related("album")
            .prefetch_related("artists", "genres")
            .distinct()
            .order_by("-release_date", "-pk")[:CANDIDATE_LIMIT]
        )

        for track in candidates:
            score, reason = score_track(track, preferences)

            if score > 0:
                track.recommendation_reason = reason
                ranked.append((score, track))

        # Stable sort: for equal scores, newer tracks
        # remain ahead of older tracks.
        ranked.sort(
            key=lambda item: item[0],
            reverse=True,
        )

    selected = []
    selected_ids = set()

    artist_counts = defaultdict(int)

    def artist_keys(track):
        ids = [artist.pk for artist in track.artists.all()]

        # Avoid treating all tracks without artists
        # as belonging to one common artist.
        return ids or [f"track-{track.pk}"]

    def add_track(track):
        if track.pk in selected_ids:
            return False

        selected.append(track)
        selected_ids.add(track.pk)

        for artist_id in artist_keys(track):
            artist_counts[artist_id] += 1

        return True

    def can_add_diverse(track):
        return all(
            artist_counts[artist_id] < MAX_TRACKS_PER_ARTIST
            for artist_id in artist_keys(track)
        )

    # Prepare recent published tracks for fallback.
    fallback_tracks = list(
        base.select_related("album")
        .prefetch_related("artists", "genres")
        .order_by("-release_date", "-pk")[:CANDIDATE_LIMIT]
    )

    for track in fallback_tracks:
        track.recommendation_reason = "Новый релиз"

    # Ranked candidates first, then newer music.
    pool = [
               track for _, track in ranked
           ] + fallback_tracks

    # Pass 1: prioritize diversity.
    for track in pool:
        if len(selected) >= limit:
            break

        if can_add_diverse(track):
            add_track(track)

    # Pass 2: relax diversity if needed.
    # A small catalog should still return available music.
    if len(selected) < limit:
        for track in pool:
            if len(selected) >= limit:
                break

            add_track(track)

    return selected

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from ..models import PublicationStatus
from ..permissions import can_moderate
from .forms import ModerationReviewForm
from .services import review_release


class ModerationAdminMixin:
    moderation_readonly_fields = (
        "status",
        "submitted_at",
        "reviewed_at",
        "reviewed_by",
        "moderation_note",
    )

    def get_readonly_fields(self, request, obj=None):
        fields = list(
            super().get_readonly_fields(request, obj)
        )

        for field in self.moderation_readonly_fields:
            if field not in fields:
                fields.append(field)

        return fields

    def moderation_url(self, obj):
        opts = obj._meta

        return reverse(
            f"admin:{opts.app_label}_{opts.model_name}_review",
            args=[obj.pk],
            current_app=self.admin_site.name,
        )

    @admin.display(description="Модерация")
    def review_link(self, obj):
        if obj.status != PublicationStatus.PENDING:
            return "—"

        return format_html(
            '<a href="{}">Проверить</a>',
            self.moderation_url(obj),
        )

    def get_urls(self):
        opts = self.model._meta

        custom_urls = [
            path(
                "<path:object_id>/review/",
                self.admin_site.admin_view(
                    self.review_view
                ),
                name=(
                    f"{opts.app_label}_"
                    f"{opts.model_name}_review"
                ),
            ),
        ]

        return custom_urls + super().get_urls()

    def review_view(self, request, object_id):
        obj = get_object_or_404(
            self.get_queryset(request),
            pk=object_id,
        )

        if (
                not self.has_change_permission(request, obj)
                or not can_moderate(request.user, obj)
        ):
            raise PermissionDenied(
                "Недостаточно прав для модерации."
            )

        changelist_url = reverse(
            f"admin:{obj._meta.app_label}_"
            f"{obj._meta.model_name}_changelist",
            current_app=self.admin_site.name,
        )

        if obj.status != PublicationStatus.PENDING:
            self.message_user(
                request,
                "Релиз больше не ожидает модерации.",
                level=messages.WARNING,
            )

            return redirect(changelist_url)

        if request.method == "POST":
            form = ModerationReviewForm(request.POST)

            if form.is_valid():
                approve = (
                        form.cleaned_data["decision"]
                        == ModerationReviewForm.Decision.APPROVE
                )

                try:
                    review_release(
                        obj,
                        moderator=request.user,
                        approve=approve,
                        reason=form.cleaned_data["reason"],
                    )
                except ValidationError as error:
                    form.add_error(None, error)
                else:
                    message = (
                        "Релиз успешно опубликован."
                        if approve
                        else "Релиз отклонён."
                    )

                    self.message_user(
                        request,
                        message,
                        level=messages.SUCCESS,
                    )

                    return redirect(changelist_url)

        else:
            form = ModerationReviewForm()

        context = {
            **self.admin_site.each_context(request),
            "title": f"Модерация: {obj}",
            "opts": obj._meta,
            "original": obj,
            "release": obj,
            "form": form,
            "changelist_url": changelist_url,
        }

        return render(
            request,
            "admin/music/review_release.html",
            context,
        )

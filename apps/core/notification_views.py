from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .forms import NotificationPreferenceForm
from .models import Notification, NotificationPreference


@login_required
@require_GET
def notifications_page(request):
    notifications = (
        Notification.objects
        .filter(recipient=request.user)
        .order_by("-created_at", "-pk")
    )

    page_obj = Paginator(notifications, 20).get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "core/notifications.html",
        {
            "notifications": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
        },
    )


@login_required
@require_GET
def unread_count(request):
    count = Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).count()

    return JsonResponse({
        "unread_count": count,
    })


@login_required
@require_POST
def mark_read(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )

    Notification.objects.filter(
        pk=notification.pk,
        read_at__isnull=True,
    ).update(
        read_at=timezone.now(),
    )

    return JsonResponse({
        "success": True,
        "notification_id": notification.pk,
    })


@login_required
@require_POST
def mark_all_read(request):
    updated = (
        Notification.objects
        .filter(
            recipient=request.user,
            read_at__isnull=True,
        )
        .update(read_at=timezone.now())
    )

    return JsonResponse({
        "success": True,
        "updated": updated,
    })


@login_required
@require_http_methods(["GET", "POST"])
def notification_settings(request):
    preference, _ = NotificationPreference.objects.get_or_create(
        user=request.user,
    )

    if request.method == "POST":
        form = NotificationPreferenceForm(
            request.POST,
            instance=preference,
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Настройки уведомлений сохранены.",
            )

            return redirect("notifications:settings")
    else:
        form = NotificationPreferenceForm(
            instance=preference,
        )

    return render(
        request,
        "core/notification_settings.html",
        {"form": form},
    )


@login_required
@require_POST
def delete_notification(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )

    notification.delete()

    return JsonResponse({
        "success": True,
        "notification_id": pk,
    })


@login_required
@require_POST
def delete_all_notifications(request):
    deleted_count, _ = (
        Notification.objects
        .filter(recipient=request.user)
        .delete()
    )

    return JsonResponse({
        "success": True,
        "deleted_count": deleted_count,
    })

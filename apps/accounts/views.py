from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    ProfileUpdateForm,
    RegisterForm,
    UserUpdateForm,
)
from .models import Profile


User = get_user_model()


def register_view(request):
    if request.user.is_authenticated:
        return redirect("core:home")

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                Profile.objects.create(user=user)

            login(request, user)

            messages.success(
                request,
                "Аккаунт успешно создан!",
            )

            return redirect("user_profile", username=user.username)

    else:
        form = RegisterForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form},
    )


def profile_view(request, username):
    user = get_object_or_404(
        User,
        username=username,
        is_active=True,
    )

    profile = Profile.objects.filter(user=user).first()

    return render(
        request,
        "accounts/profile.html",
        {
            "profile_user": user,
            "profile": profile,
        },
    )


@login_required
def profile_edit_view(request):
    profile, _ = Profile.objects.get_or_create(
        user=request.user,
    )

    if request.method == "POST":
        user_form = UserUpdateForm(
            request.POST,
            instance=request.user,
        )

        profile_form = ProfileUpdateForm(
            request.POST,
            request.FILES,
            instance=profile,
        )

        if user_form.is_valid() and profile_form.is_valid():
            with transaction.atomic():
                user_form.save()
                profile_form.save()

            messages.success(
                request,
                "Профиль успешно обновлён.",
            )

            return redirect(
                "user_profile",
                username=request.user.username,
            )

    else:
        user_form = UserUpdateForm(
            instance=request.user,
        )

        profile_form = ProfileUpdateForm(
            instance=profile,
        )

    return render(
        request,
        "accounts/profile_edit.html",
        {
            "user_form": user_form,
            "profile_form": profile_form,
        },
    )
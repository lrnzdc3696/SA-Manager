"""
Staff chat on the clinic network. No internet needed: the browser asks this
server for new messages every few seconds.
"""
import mimetypes
import os
import uuid
from functools import wraps

from django.contrib.auth.models import User
from django.contrib.auth.views import redirect_to_login
from django.db.models import Max
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from apps.patients.models import Patient
from apps.patients.replies import patient_reply
from .models import Message, ReadState

MAX_FILE_MB = 25
MAX_TEXT = 4000
PAGE = 100
INLINE_IMAGES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}


def signed_in(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if request.path.rstrip("/") == "/chat":
                return redirect_to_login(request.get_full_path())
            return JsonResponse({"error": "Please sign in again."}, status=401)
        return view(request, *args, **kwargs)
    return wrapped


def _channel_for(user, key):
    """Turns the page's conversation key into a channel this user may use."""
    if key == "team":
        return "team"
    if key == "lookup":
        return f"lookup:{user.pk}"
    if key.startswith("u") and key[1:].isdigit():
        other = get_object_or_404(User, pk=int(key[1:]), is_active=True)
        if other.pk != user.pk:
            low, high = sorted((user.pk, other.pk))
            return f"dm:{low}:{high}"
    raise Http404("No such conversation.")


def _may_read(user, channel):
    kind, *ids = channel.split(":")
    return kind == "team" or str(user.pk) in ids


def _display(user):
    return user.first_name or user.username


@signed_in
@ensure_csrf_cookie
def home(request):
    others = User.objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("username")
    conversations = [("team", "Everyone"), ("lookup", "Patient lookup")]
    conversations += [(f"u{u.pk}", _display(u)) for u in others]
    return render(request, "chat/home.html", {"conversations": conversations, "max_file_mb": MAX_FILE_MB})


def _as_json(message, user):
    data = {
        "id": message.pk,
        "sender": "SA Manager" if message.is_bot else _display(message.sender),
        "mine": message.sender_id == user.pk and not message.is_bot,
        "bot": message.is_bot,
        "body": message.body,
        "at": timezone.localtime(message.created_at).strftime("%b %d, %I:%M %p"),
        "file": None,
        "copy_url": reverse("patients:copy_info", args=[message.patient_id])
                    if message.patient_id and message.patient and not message.patient.is_deleted else None,
    }
    if message.file:
        data["file"] = {"url": reverse("chat:file", args=[message.pk]), "name": message.file_name,
                        "size": message.file_size, "image": message.is_image}
    return data


@signed_in
@require_GET
def messages_view(request):
    channel = _channel_for(request.user, request.GET.get("c", "team"))
    after = request.GET.get("after", "0")
    after = int(after) if after.isdigit() else 0
    query = Message.objects.filter(channel=channel).select_related("sender", "patient")
    rows = list(query.filter(pk__gt=after)[:PAGE]) if after else list(query.order_by("-pk")[:PAGE])[::-1]
    if rows:
        ReadState.objects.update_or_create(
            user=request.user, channel=channel, defaults={"last_id": rows[-1].pk})
    return JsonResponse({"messages": [_as_json(m, request.user) for m in rows]})


def _lookup(user, channel, text):
    """Adds the automatic patient reply(ies) for a code or a name."""
    text = text.strip()
    if text.isascii() and text.isdigit() and len(text) <= 9:
        found = list(Patient.objects.filter(code=int(text)))
    elif len(text) >= 2:
        found = list(Patient.objects.filter(name__icontains=text).order_by("name")[:6])
    else:
        found = []
    for patient in found[:5]:
        Message.objects.create(channel=channel, sender=user, is_bot=True,
                               patient=patient, body=patient_reply(patient))
    if not found or len(found) > 5:
        Message.objects.create(
            channel=channel, sender=user, is_bot=True,
            body="More than 5 matches. Type more of the name or the code." if found
                 else "No patient found. Type a code, or at least 2 letters of a name.")


def _image_type(upload):
    try:
        from PIL import Image
        with Image.open(upload) as picture:
            return picture.format if picture.format in INLINE_IMAGES else None
    except Exception:  # noqa: BLE001 - anything unreadable is just a normal file
        return None
    finally:
        upload.seek(0)


@signed_in
@require_POST
def send(request):
    channel = _channel_for(request.user, request.POST.get("c", "team"))
    body = request.POST.get("body", "").strip()[:MAX_TEXT]
    upload = request.FILES.get("file")
    if not body and not upload:
        return JsonResponse({"error": "Type a message or attach a file."}, status=400)
    message = Message(channel=channel, sender=request.user, body=body)
    if upload:
        if upload.size > MAX_FILE_MB * 1024 * 1024:
            return JsonResponse({"error": f"Files can be up to {MAX_FILE_MB} MB."}, status=400)
        message.file_name = os.path.basename(upload.name)[-200:]
        message.file_size = upload.size
        message.is_image = _image_type(upload) is not None
        # Stored under a random name; the real name is only used for downloading.
        message.file.save(uuid.uuid4().hex + os.path.splitext(message.file_name)[1][:10].lower(),
                          upload, save=False)
    message.save()

    if channel.startswith("lookup:") and body:
        _lookup(request.user, channel, body)
    elif body.lower().startswith("/find "):
        _lookup(request.user, channel, body[6:])
    return JsonResponse({"ok": True})


@signed_in
@require_GET
def unread(request):
    """Unread counts per conversation, keyed as the page knows them."""
    me = request.user.pk
    read = dict(ReadState.objects.filter(user=request.user).values_list("channel", "last_id"))
    latest = Message.objects.exclude(sender=request.user).values("channel").annotate(last=Max("pk"))
    counts = {}
    for row in latest:
        channel = row["channel"]
        if channel.startswith("lookup:") or not _may_read(request.user, channel):
            continue
        number = (Message.objects.filter(channel=channel, pk__gt=read.get(channel, 0))
                  .exclude(sender=request.user).count())
        if number:
            if channel == "team":
                key = "team"
            else:
                _, a, b = channel.split(":")
                key = f"u{b if int(a) == me else a}"
            counts[key] = number
    return JsonResponse({"total": sum(counts.values()), "counts": counts})


@signed_in
@require_GET
def download(request, pk):
    message = get_object_or_404(Message, pk=pk)
    if not message.file or not _may_read(request.user, message.channel):
        raise Http404
    try:
        handle = message.file.open("rb")
    except OSError as exc:
        raise Http404("The file is missing.") from exc
    content_type = "application/octet-stream"
    if message.is_image:
        content_type = mimetypes.guess_type(message.file_name)[0] or content_type
        if content_type not in INLINE_IMAGES.values():
            content_type = "application/octet-stream"
    # Only real pictures open in the page; everything else is downloaded.
    response = FileResponse(handle, content_type=content_type, filename=message.file_name,
                            as_attachment=content_type == "application/octet-stream")
    response["X-Content-Type-Options"] = "nosniff"
    return response

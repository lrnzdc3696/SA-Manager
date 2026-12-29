from django.urls import path
from . import views

app_name = "chat"

urlpatterns = [
    path("", views.home, name="home"),
    path("messages/", views.messages_view, name="messages"),
    path("send/", views.send, name="send"),
    path("unread/", views.unread, name="unread"),
    path("file/<int:pk>/", views.download, name="file"),
]

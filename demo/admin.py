"""The demo's admin registrations."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from demo.models import Comment, Post, User

# Django registers its own user model in the admin, and only that one. The
# demo's model takes its place, so the admin keeps its Users page.
admin.site.register(User, UserAdmin)

admin.site.register(Post)
admin.site.register(Comment)

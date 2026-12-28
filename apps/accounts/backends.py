from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class UsernameOrEmailBackend(ModelBackend):
    """Allow login with either username or email (case-insensitive) plus password."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        identifier = (username or kwargs.get(UserModel.USERNAME_FIELD) or '').strip()
        if not identifier or password is None:
            return None

        # Check all case-insensitive matches (username or email) so an earlier
        # user sharing the same email/case-folded name does not block the real owner.
        candidates = UserModel.objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier)
        ).order_by('pk')
        for user in candidates:
            if user.check_password(password) and self.user_can_authenticate(user):
                return user
        return None

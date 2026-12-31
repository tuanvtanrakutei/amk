from __future__ import annotations

from django.conf import settings
from django.db import models


class PermissionGrant(models.Model):
    """A function code granted to a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="permission_grants",
        verbose_name="利用者",
        help_text="権限を付与された利用者",
    )
    function_cd = models.CharField(max_length=40, verbose_name="機能コード", help_text="AppFunctionCd の値")

    class Meta:
        db_table = "permission_grants"
        verbose_name = "権限付与"
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["user", "function_cd"], name="uq_permission_grant")]

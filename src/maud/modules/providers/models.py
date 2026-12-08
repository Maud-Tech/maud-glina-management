"""Só este módulo escreve nas tabelas de prestadores e do histórico deles.

O prestador é o papel de uma Entity jurídica (seguradora, securitizadora, gestora de recursos,
estruturadora, custodiante, corretora, administradora). A empresa continua no módulo entities;
aqui ficam só os papéis e o que a gestora precisa para operar.
"""

import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q

from maud.modules.providers.domain.provider import ProviderRole
from maud.shared.db import append_only


class ServiceProvider(models.Model):
    class Role(models.TextChoices):
        INSURER = ProviderRole.INSURER.value, "Seguradora"
        SECURITIZER = ProviderRole.SECURITIZER.value, "Securitizadora"
        ASSET_MANAGER = ProviderRole.ASSET_MANAGER.value, "Gestora de recursos"
        STRUCTURER = ProviderRole.STRUCTURER.value, "Estruturadora"
        CUSTODIAN = ProviderRole.CUSTODIAN.value, "Custodiante"
        BROKER = ProviderRole.BROKER.value, "Corretora"
        ADMINISTRATOR = ProviderRole.ADMINISTRATOR.value, "Administradora"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity = models.OneToOneField(
        "entities.Entity", on_delete=models.PROTECT, related_name="service_provider"
    )
    roles = ArrayField(models.CharField(max_length=20, choices=Role.choices))
    swift_bic = models.CharField(max_length=11, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(roles__len__gt=0), name="ck_provider_has_role"),
        ]

    def __str__(self) -> str:
        return f"{self.entity_id} {','.join(self.roles)}"


@append_only
class ProviderChange(models.Model):
    """Histórico do prestador. Só INSERT (o banco recusa o resto)."""

    class Action(models.TextChoices):
        CREATED = "CREATED", "Criado"
        UPDATED = "UPDATED", "Alterado"
        ARCHIVED = "ARCHIVED", "Arquivado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.ForeignKey(ServiceProvider, on_delete=models.PROTECT, related_name="changes")
    action = models.CharField(max_length=20, choices=Action.choices)
    changes = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    reason = models.TextField(blank=True, default="")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    changed_at = models.DateTimeField()

    def __str__(self) -> str:
        return f"{self.provider_id} {self.action}"

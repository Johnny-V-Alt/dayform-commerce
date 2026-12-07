"""Execution records, not a second order/stock ledger."""
import uuid
from django.db import models
from django.conf import settings


class CareSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    guest_session = models.CharField(max_length=64, blank=True)
    order = models.ForeignKey('order.Order', on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class CareMessage(models.Model):
    session = models.ForeignKey(CareSession, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=12)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class CareTask(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(CareSession, on_delete=models.PROTECT, related_name='tasks')
    request_id = models.UUIDField(default=uuid.uuid4, unique=True)
    status = models.CharField(max_length=24, default='queued', db_index=True)
    transcript = models.JSONField(default=list)
    agent_role = models.CharField(max_length=16, default='order')
    handoffs = models.JSONField(default=dict)
    error = models.CharField(max_length=80, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    calls = models.PositiveSmallIntegerField(default=0)
    lease_until = models.DateTimeField(null=True)
    lease = models.UUIDField(null=True)
    started_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class CareEvent(models.Model):
    task = models.ForeignKey(CareTask, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=24)
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class CareCall(models.Model):
    task = models.ForeignKey(CareTask, on_delete=models.CASCADE, related_name='model_calls')
    state = models.CharField(max_length=20, default='reserved')
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    reserved_usd = models.DecimalField(max_digits=12, decimal_places=6)
    estimated_usd = models.DecimalField(max_digits=12, decimal_places=6, null=True)
    latency_ms = models.PositiveIntegerField(null=True)
    model = models.CharField(max_length=150)
    agent_role = models.CharField(max_length=16, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class CareApproval(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(CareSession, on_delete=models.PROTECT)
    task = models.ForeignKey(CareTask, on_delete=models.PROTECT)
    order = models.ForeignKey('order.Order', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    policy_digest = models.CharField(max_length=64)
    request_id = models.UUIDField(default=uuid.uuid4, unique=True)
    status = models.CharField(max_length=16, default='pending')
    expires_at = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True)
    result = models.OneToOneField('store.ReturnRequest', null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class CareDocument(models.Model):
    key = models.CharField(max_length=180)
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    text = models.TextField()
    source = models.CharField(max_length=300)
    conditions = models.JSONField(default=dict)
    digest = models.CharField(max_length=64)
    active = models.BooleanField(default=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['key', 'version'], name='care_document_version')]

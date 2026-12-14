"""Django models. db_table names/columns are fixed because the analysis engine (engine/pipeline.py, qa.py) reads and writes the same SQLite tables
with plain SQL from its background thread. DB-level defaults (db_default) let those raw INSERTs omit columns."""
from django.contrib.auth.models import User
from django.db import models
from django.db.models.functions import Now


class Workspace(models.Model):
    name = models.CharField(max_length=80)
    is_demo = models.IntegerField(default=0, db_default=0)
    created_by = models.IntegerField(null=True)
    created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "workspaces"


class Member(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=[("owner", "Owner"), ("admin", "Admin"), ("member", "Member"), ("viewer", "Viewer")])
    class Meta: db_table = "members"; unique_together = ("workspace", "user")


class Document(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    name = models.TextField(null=True); title = models.TextField(null=True); ext = models.CharField(max_length=8, null=True); path = models.TextField(null=True)
    sha256 = models.CharField(max_length=64, null=True); size = models.IntegerField(null=True)
    status = models.CharField(max_length=12, default="pending", db_default="pending"); stage = models.TextField(default="queued", db_default="queued"); error = models.TextField(null=True)
    page_count = models.IntegerField(default=0, db_default=0); parties = models.TextField(default="[]", db_default="[]"); defined_terms = models.TextField(default="{}", db_default="{}")
    version_group = models.TextField(null=True); version_no = models.IntegerField(default=1, db_default=1); supersedes_id = models.IntegerField(null=True)
    is_demo = models.IntegerField(default=0, db_default=0); uploaded_by = models.IntegerField(null=True); extraction_mode = models.TextField(null=True)
    graph_ids = models.TextField(default="[]", db_default="[]"); facts = models.TextField(default="{}", db_default="{}")
    effective_date = models.TextField(null=True); superseded_by = models.IntegerField(null=True); superseded_at = models.TextField(null=True)
    created_at = models.DateTimeField(db_default=Now()); processed_at = models.TextField(null=True)
    class Meta: db_table = "documents"


class Page(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    page = models.IntegerField(); text = models.TextField()
    class Meta: db_table = "pages"


class Finding(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE); document = models.ForeignKey(Document, on_delete=models.CASCADE)
    rule_id = models.TextField(); category = models.TextField(); severity = models.CharField(max_length=10); score = models.IntegerField(default=0, db_default=0)
    title = models.TextField(); explanation = models.TextField(); passage = models.TextField(); page = models.IntegerField(null=True); section = models.TextField(null=True)
    confidence = models.FloatField(); why = models.TextField(); action = models.TextField(); origin = models.TextField(); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "findings"


class Obligation(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE); document = models.ForeignKey(Document, on_delete=models.CASCADE)
    kind = models.TextField(); title = models.TextField(); party = models.TextField(null=True); due_date = models.TextField(null=True); due_basis = models.TextField(null=True)
    calc_note = models.TextField(null=True); passage = models.TextField(); page = models.IntegerField(null=True); section = models.TextField(null=True)
    status = models.CharField(max_length=8, default="open", db_default="open"); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "obligations"


class Conflict(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    doc_a = models.IntegerField(); doc_b = models.IntegerField(); kind = models.CharField(max_length=14); fact_key = models.TextField(); title = models.TextField()
    passage_a = models.TextField(); page_a = models.IntegerField(null=True); passage_b = models.TextField(); page_b = models.IntegerField(null=True)
    entities = models.TextField(default="[]", db_default="[]"); explanation = models.TextField(); confidence = models.FloatField(); review = models.TextField()
    status = models.CharField(max_length=10, default="open", db_default="open"); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "conflicts"


class Convo(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE); user_id = models.IntegerField(); title = models.TextField(); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "convos"


class Message(models.Model):
    convo = models.ForeignKey(Convo, on_delete=models.CASCADE); role = models.CharField(max_length=10); content = models.TextField(); payload = models.TextField(null=True)
    feedback = models.CharField(max_length=10, null=True); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "messages"


class Notification(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE); user_id = models.IntegerField(null=True); level = models.CharField(max_length=10)
    title = models.TextField(); body = models.TextField(); read = models.IntegerField(default=0, db_default=0); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "notifications"


class LLMUsage(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, null=True); purpose = models.TextField(null=True)
    prompt_tokens = models.IntegerField(default=0); completion_tokens = models.IntegerField(default=0); latency_ms = models.IntegerField(default=0); created_at = models.DateTimeField(db_default=Now())
    class Meta: db_table = "llm_usage"

from django.contrib.auth.models import User
from django.db import models
from django.db.models import Max
from django.utils.text import slugify


def _image_upload_path(instance, filename):
    return f"wiki/pages/{instance.page_id}/{filename}"


def _attachment_upload_path(instance, filename):
    return f"wiki/pages/{instance.page_id}/attachments/{filename}"


class Page(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, blank=True)

    # Contenuto Markdown + elementi custom (sintassi da definire, qui trattato come testo opaco)
    content = models.TextField(blank=True)

    # Albero: ogni pagina può avere un padre; le pagine radice hanno parent=None
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )
    # Ordine tra i figli dello stesso padre; multipli di 10 per permettere
    # inserimenti "in mezzo" senza dover aggiornare tutti i valori.
    order = models.PositiveIntegerField(default=0, db_index=True)

    created_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="created_pages"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title

    # ------------------------------------------------------------------
    # Slug

    def _generate_unique_slug(self) -> str:
        base = slugify(self.title) or "page"
        slug = base
        qs = Page.objects.exclude(pk=self.pk) if self.pk else Page.objects.all()
        counter = 1
        while qs.filter(slug=slug).exists():
            slug = f"{base}-{counter}"
            counter += 1
        return slug

    # ------------------------------------------------------------------
    # Ordine

    @classmethod
    def next_order_for(cls, parent_id) -> int:
        """Ritorna il prossimo valore d'ordine in coda ai figli di `parent_id`."""
        result = cls.objects.filter(parent_id=parent_id).aggregate(m=Max("order"))
        return (result["m"] or 0) + 10

    # ------------------------------------------------------------------
    # Salvataggio con revisione automatica

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()

        if self.order == 0 and not self.pk:
            self.order = self.next_order_for(self.parent_id)

        # Rileva se titolo o contenuto sono cambiati (non conta move/reorder)
        is_new = self.pk is None
        content_changed = is_new
        if not is_new:
            prev = Page.objects.only("title", "content").get(pk=self.pk)
            content_changed = prev.title != self.title or prev.content != self.content

        super().save(*args, **kwargs)

        if content_changed:
            PageRevision.objects.create(
                page=self,
                title=self.title,
                content=self.content,
                edited_by=getattr(self, "_edited_by", None),
                edit_summary=getattr(self, "_edit_summary", ""),
            )

    # ------------------------------------------------------------------
    # Utilità albero

    def move_to(self, new_parent, new_order: int | None = None):
        """Sposta la pagina sotto `new_parent` (None = radice)."""
        self.parent = new_parent
        self.order = new_order if new_order is not None else self.next_order_for(
            new_parent.pk if new_parent else None
        )
        # update_fields evita di ricalcolare slug e di creare una revisione
        Page.objects.filter(pk=self.pk).update(parent=self.parent, order=self.order)

    def ancestors(self):
        """Ritorna la lista di antenati dal più lontano al padre diretto."""
        chain = []
        node = self
        while node.parent_id is not None:
            node = node.parent
            chain.append(node)
        chain.reverse()
        return chain

    def descendants(self):
        """Ritorna tutti i discendenti (BFS). Utile per operazioni in bulk."""
        result = []
        queue = list(self.children.all())
        while queue:
            node = queue.pop(0)
            result.append(node)
            queue.extend(node.children.all())
        return result


class PageImage(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="images")
    file = models.FileField(upload_to=_image_upload_path)
    name = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="uploaded_images"
    )

    class Meta:
        unique_together = [("page", "name")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.page.title}/{self.name}"

    def delete(self, *args, **kwargs):
        self.file.delete(save=False)
        super().delete(*args, **kwargs)


class PageAttachment(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=_attachment_upload_path)
    name = models.CharField(max_length=200)
    original_filename = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="uploaded_attachments"
    )

    class Meta:
        unique_together = [("page", "name")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.page.title}/{self.name}"

    def delete(self, *args, **kwargs):
        self.file.delete(save=False)
        super().delete(*args, **kwargs)


class WikiConfig(models.Model):
    wiki_name = models.CharField(max_length=100, default="Wiki")

    class Meta:
        verbose_name = "Configurazione wiki"

    def __str__(self):
        return self.wiki_name

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class PageRevision(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="revisions")
    title = models.CharField(max_length=200)
    content = models.TextField(blank=True)
    edited_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name="revisions"
    )
    edit_summary = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.page.title} — {self.created_at:%Y-%m-%d %H:%M}"

    def restore(self, restored_by=None, summary: str = ""):
        """Ripristina questa revisione come contenuto corrente della pagina."""
        page = self.page
        page.title = self.title
        page.content = self.content
        page._edited_by = restored_by
        page._edit_summary = summary or f"Ripristino a revisione {self.pk}"
        page.save()

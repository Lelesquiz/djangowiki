from pathlib import Path

import markdown as md
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .forms import MovePageForm, PageForm, WikiConfigForm
from .markdown_extensions import WikiAttachmentExtension, WikiChartExtension, WikiImageExtension, WikiLinkExtension, WikiMenuExtension
from .models import Page, PageAttachment, PageImage, PageRevision, WikiConfig

_ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/svg+xml"}

_MAX_ATTACHMENT_SIZE = 50 * 1024 * 1024  # 50 MB

_MD_EXTENSIONS = ["extra", "toc", "nl2br"]

ROOT_SLUG = "home"


def _render_markdown(content, base_page=None):
    all_pages = list(Page.objects.only("slug", "title", "parent_id", "order"))
    pages_by_slug = {p.slug: p for p in all_pages}
    pages_by_pk = {p.pk: p for p in all_pages}

    children_by_slug: dict = {}
    for p in all_pages:
        if p.parent_id and p.parent_id in pages_by_pk:
            parent_slug = pages_by_pk[p.parent_id].slug
            children_by_slug.setdefault(parent_slug, []).append(p)
    for slug in children_by_slug:
        children_by_slug[slug].sort(key=lambda p: p.title)

    all_images = PageImage.objects.select_related("page").only("name", "file", "page__slug")
    images_by_name = {}
    cross_page_images = {}
    for img in all_images:
        cross_page_images.setdefault(img.page.slug, {})[img.name] = img
    if base_page:
        images_by_name = cross_page_images.get(base_page.slug, {})

    all_attachments = PageAttachment.objects.select_related("page").only(
        "name", "file", "original_filename", "page__slug"
    )
    attachments_by_name = {}
    cross_page_attachments = {}
    for att in all_attachments:
        cross_page_attachments.setdefault(att.page.slug, {})[att.name] = att
    if base_page:
        attachments_by_name = cross_page_attachments.get(base_page.slug, {})

    wikilink_ext = WikiLinkExtension(pages_by_slug=pages_by_slug, base_page=base_page)
    wikiimage_ext = WikiImageExtension(
        images_by_name=images_by_name,
        cross_page_images=cross_page_images,
    )
    wikiattachment_ext = WikiAttachmentExtension(
        attachments_by_name=attachments_by_name,
        cross_page_attachments=cross_page_attachments,
    )
    wikimenu_ext = WikiMenuExtension(
        pages_by_slug=pages_by_slug,
        children_by_slug=children_by_slug,
        base_page=base_page,
    )
    return md.markdown(
        content,
        extensions=[*_MD_EXTENSIONS, wikilink_ext, wikiimage_ext, wikiattachment_ext, wikimenu_ext, WikiChartExtension()],
    )


# ---------------------------------------------------------------------------
# Albero / home

def page_tree(request):
    page, created = Page.objects.get_or_create(
        slug=ROOT_SLUG,
        defaults={"title": "Home", "content": ""},
    )
    return redirect("wiki:page_detail", slug=page.slug)


# ---------------------------------------------------------------------------
# Lettura

def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug)
    content_html = _render_markdown(page.content, base_page=page)
    page_is_empty = not page.content.strip()
    children_menu_html = _render_markdown("[menu:.|Sottopagine|deep]", base_page=page) if page_is_empty else ""
    return render(request, "wiki/page_detail.html", {
        "page": page,
        "content_html": content_html,
        "ancestors": [a for a in page.ancestors() if a.slug != ROOT_SLUG],
        "children": page.children.order_by("order", "title"),
        "page_is_empty": page_is_empty,
        "children_menu_html": children_menu_html,
        "is_root": page.slug == ROOT_SLUG,
    })


def page_history(request, slug):
    page = get_object_or_404(Page, slug=slug)
    revisions = page.revisions.select_related("edited_by")
    return render(request, "wiki/page_history.html", {
        "page": page,
        "revisions": revisions,
    })


def page_revision_detail(request, slug, rev_id):
    page = get_object_or_404(Page, slug=slug)
    revision = get_object_or_404(PageRevision, pk=rev_id, page=page)
    content_html = _render_markdown(revision.content, base_page=page)
    return render(request, "wiki/page_revision_detail.html", {
        "page": page,
        "revision": revision,
        "content_html": content_html,
    })


# ---------------------------------------------------------------------------
# Scrittura

@login_required
def page_create(request, slug=None):
    """Crea una nuova pagina. Se slug è fornito, la nuova pagina sarà figlia di quella pagina."""
    if slug:
        parent = get_object_or_404(Page, slug=slug)
    else:
        parent = Page.objects.filter(slug=ROOT_SLUG).first()

    if request.method == "POST":
        form = PageForm(request.POST)
        if form.is_valid():
            page = form.save(commit=False)
            page.parent = parent
            page.created_by = request.user
            page._edited_by = request.user
            page._edit_summary = form.cleaned_data.get("edit_summary") or "Creazione pagina"
            page.save()
            return redirect("wiki:page_detail", slug=page.slug)
    else:
        form = PageForm()

    return render(request, "wiki/page_form.html", {
        "form": form,
        "parent": parent,
        "action": "Crea pagina",
    })


@login_required
def page_edit(request, slug):
    page = get_object_or_404(Page, slug=slug)

    if request.method == "POST":
        form = PageForm(request.POST, instance=page)
        if form.is_valid():
            updated = form.save(commit=False)
            updated._edited_by = request.user
            updated._edit_summary = form.cleaned_data.get("edit_summary", "")
            updated.save()
            return redirect("wiki:page_detail", slug=updated.slug)
    else:
        form = PageForm(instance=page)

    return render(request, "wiki/page_form.html", {
        "form": form,
        "page": page,
        "action": "Modifica pagina",
    })


@login_required
def page_delete(request, slug):
    page = get_object_or_404(Page, slug=slug)

    if page.slug == ROOT_SLUG:
        messages.error(request, "La pagina Home non può essere eliminata.")
        return redirect("wiki:page_detail", slug=page.slug)

    if request.method == "POST":
        parent = page.parent
        title = page.title
        Page.objects.filter(parent=page).update(parent=parent)
        page.delete()
        messages.success(request, f'Pagina "{title}" eliminata.')
        if parent:
            return redirect("wiki:page_detail", slug=parent.slug)
        return redirect("wiki:page_tree")

    return render(request, "wiki/page_confirm_delete.html", {"page": page})


@login_required
def page_restore(request, slug, rev_id):
    page = get_object_or_404(Page, slug=slug)
    revision = get_object_or_404(PageRevision, pk=rev_id, page=page)

    if request.method == "POST":
        revision.restore(
            restored_by=request.user,
            summary=f"Ripristino a revisione del {revision.created_at:%d/%m/%Y %H:%M}",
        )
        messages.success(request, "Revisione ripristinata.")
        return redirect("wiki:page_detail", slug=page.slug)

    return render(request, "wiki/page_confirm_restore.html", {
        "page": page,
        "revision": revision,
    })


@login_required
def page_image_upload(request, slug):
    page = get_object_or_404(Page, slug=slug)
    if request.method == "POST":
        files = request.FILES.getlist("image")
        if not files:
            messages.error(request, "Nessun file selezionato.")
        else:
            uploaded, skipped = [], []
            for f in files:
                if f.content_type not in _ALLOWED_IMAGE_TYPES:
                    skipped.append(f.name)
                    continue
                stem = slugify(Path(f.name).stem) or "image"
                ext = Path(f.name).suffix.lower()
                name, base, counter = stem, stem, 1
                while page.images.filter(name=name).exists():
                    name = f"{base}-{counter}"
                    counter += 1
                f.name = f"{name}{ext}"
                PageImage.objects.create(page=page, file=f, name=name, uploaded_by=request.user)
                uploaded.append(name)
            if uploaded:
                messages.success(request, f'{len(uploaded)} immagine/i caricata/e.')
            for s in skipped:
                messages.error(request, f'Tipo non supportato: {s}')
    return redirect("wiki:page_edit", slug=slug)


@login_required
def page_image_delete(request, slug, image_id):
    page = get_object_or_404(Page, slug=slug)
    image = get_object_or_404(PageImage, pk=image_id, page=page)
    if request.method == "POST":
        name = image.name
        image.delete()
        messages.success(request, f'Immagine "{name}" eliminata.')
    return redirect("wiki:page_edit", slug=slug)


@login_required
def page_attachment_upload(request, slug):
    page = get_object_or_404(Page, slug=slug)
    if request.method == "POST":
        files = request.FILES.getlist("attachment")
        if not files:
            messages.error(request, "Nessun file selezionato.")
        else:
            uploaded, skipped = [], []
            for f in files:
                if f.size > _MAX_ATTACHMENT_SIZE:
                    skipped.append(f.name)
                    continue
                original_filename = f.name
                stem = slugify(Path(f.name).stem) or "file"
                ext = Path(f.name).suffix.lower()
                name, base, counter = stem, stem, 1
                while page.attachments.filter(name=name).exists():
                    name = f"{base}-{counter}"
                    counter += 1
                f.name = f"{name}{ext}"
                PageAttachment.objects.create(
                    page=page,
                    file=f,
                    name=name,
                    original_filename=original_filename,
                    uploaded_by=request.user,
                )
                uploaded.append(name)
            if uploaded:
                messages.success(request, f'{len(uploaded)} allegato/i caricato/i.')
            for s in skipped:
                messages.error(request, f'File troppo grande (max 50 MB): {s}')
    return redirect("wiki:page_edit", slug=slug)


@login_required
def page_attachment_delete(request, slug, attachment_id):
    page = get_object_or_404(Page, slug=slug)
    attachment = get_object_or_404(PageAttachment, pk=attachment_id, page=page)
    if request.method == "POST":
        name = attachment.name
        attachment.delete()
        messages.success(request, f'Allegato "{name}" eliminato.')
    return redirect("wiki:page_edit", slug=slug)


@require_POST
@login_required
def page_preview(request):
    content = request.POST.get("content", "")
    slug = request.POST.get("slug", "")
    base_page = Page.objects.filter(slug=slug).first() if slug else None
    html = _render_markdown(content, base_page=base_page)
    return JsonResponse({"html": html})


@login_required
def page_move(request, slug):
    page = get_object_or_404(Page, slug=slug)

    if request.method == "POST":
        form = MovePageForm(request.POST, page=page)
        if form.is_valid():
            new_parent = form.cleaned_data["new_parent"]
            page.move_to(new_parent)
            messages.success(request, "Pagina spostata.")
            return redirect("wiki:page_detail", slug=page.slug)
    else:
        form = MovePageForm(page=page)

    excluded = {page.pk} | {d.pk for d in page.descendants()}
    root_page = Page.objects.filter(slug=ROOT_SLUG).first()
    if root_page:
        excluded.add(root_page.pk)
    all_pages = list(
        Page.objects.exclude(pk__in=excluded)
        .select_related("parent")
        .order_by("title")
    )
    tree_choices = []

    def _walk(parent_id, depth):
        for p in all_pages:
            if p.parent_id == parent_id:
                tree_choices.append({"page": p, "label": "    " * depth + p.title})
                _walk(p.pk, depth + 1)

    _walk(root_page.pk if root_page else None, 0)

    return render(request, "wiki/page_move.html", {
        "form": form,
        "page": page,
        "tree_choices": tree_choices,
        "root_page": root_page,
    })


# ---------------------------------------------------------------------------
# Configurazione wiki

@login_required
def wiki_settings(request):
    cfg = WikiConfig.get()
    if request.method == "POST":
        form = WikiConfigForm(request.POST, instance=cfg)
        if form.is_valid():
            form.save()
            messages.success(request, "Configurazione salvata.")
            return redirect("wiki:wiki_settings")
    else:
        form = WikiConfigForm(instance=cfg)
    return render(request, "wiki/wiki_settings.html", {"form": form})

import markdown as md
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .forms import MovePageForm, PageForm
from .markdown_extensions import WikiLinkExtension
from .models import Page, PageRevision

_MD_EXTENSIONS = ["extra", "toc", "nl2br"]


def _render_markdown(content, base_page=None):
    pages_by_slug = {p.slug: p for p in Page.objects.only("slug", "title", "parent_id")}
    wikilink_ext = WikiLinkExtension(pages_by_slug=pages_by_slug, base_page=base_page)
    return md.markdown(content, extensions=[*_MD_EXTENSIONS, wikilink_ext])


# ---------------------------------------------------------------------------
# Albero / home

def page_tree(request):
    all_pages = Page.objects.all().select_related("parent").order_by("order", "title")

    # Costruisce una lista piatta con il livello di indentazione per il template
    tree = []

    def _walk(parent_id, depth):
        for page in all_pages:
            if page.parent_id == parent_id:
                tree.append({"page": page, "depth": depth})
                _walk(page.pk, depth + 1)

    _walk(None, 0)
    return render(request, "wiki/tree.html", {"tree": tree})


# ---------------------------------------------------------------------------
# Lettura

def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug)
    content_html = _render_markdown(page.content, base_page=page)
    return render(request, "wiki/page_detail.html", {
        "page": page,
        "content_html": content_html,
        "ancestors": page.ancestors(),
        "children": page.children.order_by("order", "title"),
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
    parent = get_object_or_404(Page, slug=slug) if slug else None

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

    if request.method == "POST":
        parent = page.parent
        title = page.title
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

    return render(request, "wiki/page_move.html", {"form": form, "page": page})

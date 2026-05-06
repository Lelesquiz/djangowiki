from django.urls import resolve, Resolver404

from .models import Page


def sidebar_tree(request):
    all_pages = list(Page.objects.all().order_by("order", "title"))
    by_id = {p.pk: p for p in all_pages}

    try:
        current_slug = resolve(request.path_info).kwargs.get("slug")
    except Resolver404:
        current_slug = None

    # Collect ancestor slugs so the path to the current page is expanded
    ancestor_slugs = set()
    if current_slug:
        ancestor_slugs.add(current_slug)  # espande la pagina corrente per mostrarne i figli
        by_slug = {p.slug: p for p in all_pages}
        node = by_slug.get(current_slug)
        while node and node.parent_id is not None:
            node = by_id.get(node.parent_id)
            if node:
                ancestor_slugs.add(node.slug)

    parent_ids = {p.parent_id for p in all_pages if p.parent_id is not None}

    tree = []

    def _walk(parent_id, depth, parent_slug):
        for page in all_pages:
            if page.parent_id == parent_id:
                tree.append({
                    "page": page,
                    "depth": depth,
                    "parent_slug": parent_slug or "",
                    "has_children": page.pk in parent_ids,
                    "is_current": page.slug == current_slug,
                    "is_open": page.slug in ancestor_slugs,
                })
                _walk(page.pk, depth + 1, page.slug)

    _walk(None, 0, "")
    return {"sidebar_tree": tree}

import re
from xml.etree import ElementTree as ET

import markdown
from markdown.inlinepatterns import InlineProcessor

# [[slug]] or [[slug|Custom Text]] or [[./child]] or [[../sibling]]
_PATTERN = r'\[\[([^\]|]+?)(?:\|([^\]]*?))?\]\]'


class WikiLinkInlineProcessor(InlineProcessor):
    def __init__(self, pattern, md, pages_by_slug, children_by_slug, siblings_by_slug,
                 current_page=None, parent_page=None):
        super().__init__(pattern, md)
        self.pages_by_slug = pages_by_slug
        self.children_by_slug = children_by_slug
        self.siblings_by_slug = siblings_by_slug
        self.current_page = current_page
        self.parent_page = parent_page

    def handleMatch(self, m, data):
        target = m.group(1).strip()
        custom_text = m.group(2).strip() if m.group(2) is not None else None

        page = self._resolve(target)
        el = ET.Element('a')
        if page:
            el.set('href', f'/{page.slug}/')
            el.text = custom_text if custom_text is not None else page.title
        else:
            el.set('href', '#')
            el.set('class', 'wiki-broken-link')
            el.text = custom_text if custom_text is not None else target
        return el, m.start(0), m.end(0)

    def _resolve(self, target):
        if target == '.':
            return self.current_page
        if target == '..':
            return self.parent_page
        if target.startswith('./'):
            return self.children_by_slug.get(target[2:])
        if target.startswith('../'):
            return self.siblings_by_slug.get(target[3:])
        return self.pages_by_slug.get(target)


class WikiLinkExtension(markdown.Extension):
    def __init__(self, pages_by_slug=None, base_page=None, **kwargs):
        self._pages_by_slug = pages_by_slug or {}
        self._base_page = base_page
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        children_by_slug = {}
        siblings_by_slug = {}
        if self._base_page:
            children_by_slug = {
                p.slug: p for p in self._base_page.children.all()
            }
            if self._base_page.parent_id:
                siblings_by_slug = {
                    p.slug: p
                    for p in self._base_page.parent.children.exclude(pk=self._base_page.pk)
                }

        parent_page = None
        if self._base_page and self._base_page.parent_id:
            parent_page = self._base_page.parent

        processor = WikiLinkInlineProcessor(
            _PATTERN, md,
            pages_by_slug=self._pages_by_slug,
            children_by_slug=children_by_slug,
            siblings_by_slug=siblings_by_slug,
            current_page=self._base_page,
            parent_page=parent_page,
        )
        md.inlinePatterns.register(processor, 'wikilink', 175)

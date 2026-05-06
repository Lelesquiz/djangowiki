import re
from xml.etree import ElementTree as ET

import markdown
from markdown.inlinepatterns import InlineProcessor

# [[slug]] or [[slug|Custom Text]] or [[./child]] or [[../sibling]]
_WIKILINK_PATTERN = r'\[\[([^\]|]+?)(?:\|([^\]]*?))?\]\]'
# ![[name|size]] or ![[page-slug/name|size]]
_WIKIIMAGE_PATTERN = r'!\[\[([^\]|]+?)(?:\|([^\]]*?))?\]\]'
# [[file:name]] or [[file:name|Label]] or [[file:page-slug/name|Label]]
_WIKIATTACHMENT_PATTERN = r'\[\[file:([^\]|]+?)(?:\|([^\]]*?))?\]\]'

_SEMANTIC_SIZES = {"small", "mid", "large"}


def _parse_size(size_str):
    """Return (style, css_class) from a size spec string."""
    s = size_str.strip().lower() if size_str else ""
    if not s:
        return "", ""
    if s in _SEMANTIC_SIZES:
        return "", f"wiki-img-{s}"
    # Optional: WxH [crop|stretch], W, xH
    m = re.fullmatch(r'(\d+)?(?:x(\d+))?(?:\s+(crop|stretch))?', s)
    if m and (m.group(1) or m.group(2)):
        w, h, mod = m.group(1), m.group(2), m.group(3)
        style = ""
        if w:
            style += f"width:{w}px;"
        if h:
            style += f"height:{h}px;"
        if w and h:
            fit = {"crop": "cover", "stretch": "fill"}.get(mod, "contain")
            style += f"object-fit:{fit};"
        return style, ""
    return "", ""


class WikiImageInlineProcessor(InlineProcessor):
    def __init__(self, pattern, md, images_by_name, cross_page_images):
        super().__init__(pattern, md)
        self.images_by_name = images_by_name
        self.cross_page_images = cross_page_images

    def handleMatch(self, m, data):
        target = m.group(1).strip()
        size_str = m.group(2) or ""

        image = self._resolve(target)
        if image:
            el = ET.Element("img")
            el.set("src", image.file.url)
            el.set("alt", image.name)
            style, cls = _parse_size(size_str)
            if style:
                el.set("style", style)
            if cls:
                el.set("class", cls)
        else:
            el = ET.Element("span")
            el.set("class", "wiki-broken-image")
            el.text = f"⚠ immagine non trovata: {target}"
        return el, m.start(0), m.end(0)

    def _resolve(self, target):
        if "/" in target:
            page_slug, _, name = target.partition("/")
            return self.cross_page_images.get(page_slug, {}).get(name)
        return self.images_by_name.get(target)


class WikiImageExtension(markdown.Extension):
    def __init__(self, images_by_name=None, cross_page_images=None, **kwargs):
        self._images_by_name = images_by_name or {}
        self._cross_page_images = cross_page_images or {}
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        processor = WikiImageInlineProcessor(
            _WIKIIMAGE_PATTERN, md,
            images_by_name=self._images_by_name,
            cross_page_images=self._cross_page_images,
        )
        md.inlinePatterns.register(processor, "wikiimage", 180)


class WikiAttachmentInlineProcessor(InlineProcessor):
    def __init__(self, pattern, md, attachments_by_name, cross_page_attachments):
        super().__init__(pattern, md)
        self.attachments_by_name = attachments_by_name
        self.cross_page_attachments = cross_page_attachments

    def handleMatch(self, m, data):
        target = m.group(1).strip()
        label = (m.group(2) or "").strip()

        attachment = self._resolve(target)
        if attachment:
            el = ET.Element("a")
            el.set("href", attachment.file.url)
            el.set("class", "wiki-attachment")
            el.set("download", attachment.original_filename)
            el.text = label or attachment.original_filename
        else:
            el = ET.Element("span")
            el.set("class", "wiki-broken-attachment")
            el.text = f"⚠ allegato non trovato: {target}"
        return el, m.start(0), m.end(0)

    def _resolve(self, target):
        if "/" in target:
            page_slug, _, name = target.partition("/")
            return self.cross_page_attachments.get(page_slug, {}).get(name)
        return self.attachments_by_name.get(target)


class WikiAttachmentExtension(markdown.Extension):
    def __init__(self, attachments_by_name=None, cross_page_attachments=None, **kwargs):
        self._attachments_by_name = attachments_by_name or {}
        self._cross_page_attachments = cross_page_attachments or {}
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        processor = WikiAttachmentInlineProcessor(
            _WIKIATTACHMENT_PATTERN, md,
            attachments_by_name=self._attachments_by_name,
            cross_page_attachments=self._cross_page_attachments,
        )
        md.inlinePatterns.register(processor, "wikiattachment", 182)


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
            _WIKILINK_PATTERN, md,
            pages_by_slug=self._pages_by_slug,
            children_by_slug=children_by_slug,
            siblings_by_slug=siblings_by_slug,
            current_page=self._base_page,
            parent_page=parent_page,
        )
        md.inlinePatterns.register(processor, 'wikilink', 175)

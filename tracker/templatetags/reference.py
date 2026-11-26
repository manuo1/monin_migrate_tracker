from django import template

register = template.Library()


def _label(context, key, name):
    """`name` (stored French name) in the active language; unknown values (free text) are shown as they are."""
    labels = context.get(key)
    if not name or labels is None:
        return name or ""
    return labels.get(name, name)


@register.simple_tag(takes_context=True)
def page_label(context, name):
    return _label(context, "ref_page_labels", name)


@register.simple_tag(takes_context=True)
def tab_label(context, name):
    return _label(context, "ref_tab_labels", name)

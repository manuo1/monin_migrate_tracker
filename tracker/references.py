"""Page/tab reference lists seen from the request: entries loaded once, labels in the active language, English lookups.

The tickets always store the French name (the canonical one, see `models.ReferenceName`): what is displayed or searched
in English goes through the helpers below.
"""


def reference_entries(request, model):
    """Entries of a reference list, loaded once per request (several templates and views need them)."""
    cache = getattr(request, "reference_cache", None)
    if cache is None:
        cache = request.reference_cache = {}
    if model not in cache:
        cache[model] = list(model.objects.all())
    return cache[model]


def reference_labels(request, model):
    """{French name: name in the active language} of a reference list."""
    return {entry.name: entry.label for entry in reference_entries(request, model)}


def names_matching_english(request, model, text):
    """French names of the entries whose English name contains `text` (case-insensitive)."""
    text = text.lower()
    return [entry.name for entry in reference_entries(request, model) if text in entry.name_en.lower()]


def french_name(model, value):
    """The French (canonical) name for a value typed in French or in English; any other value is returned unchanged."""
    value = (value or "").strip()
    if not value or model.objects.filter(name=value).exists():
        return value
    entry = model.objects.filter(name_en__iexact=value).first()
    return entry.name if entry else value

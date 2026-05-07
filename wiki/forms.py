from django import forms

from .models import Page, WikiConfig


class PageForm(forms.ModelForm):
    edit_summary = forms.CharField(
        max_length=300,
        required=False,
        label="Riepilogo modifica",
        widget=forms.TextInput(attrs={"placeholder": "Cosa hai cambiato?"}),
    )

    class Meta:
        model = Page
        fields = ["title", "content"]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 24, "class": "content-editor"}),
        }


class WikiConfigForm(forms.ModelForm):
    class Meta:
        model = WikiConfig
        fields = ["wiki_name"]
        labels = {"wiki_name": "Nome della wiki"}
        widgets = {
            "wiki_name": forms.TextInput(attrs={"placeholder": "Es. My Wiki"}),
        }


class MovePageForm(forms.Form):
    new_parent = forms.ModelChoiceField(
        queryset=Page.objects.none(),
        required=False,
        empty_label="(radice — nessun padre)",
        label="Nuovo padre",
    )

    def __init__(self, *args, page=None, **kwargs):
        super().__init__(*args, **kwargs)
        if page:
            # Esclude la pagina stessa e tutti i suoi discendenti per evitare cicli
            excluded = {page.pk} | {d.pk for d in page.descendants()}
            self.fields["new_parent"].queryset = (
                Page.objects.exclude(pk__in=excluded).order_by("title")
            )

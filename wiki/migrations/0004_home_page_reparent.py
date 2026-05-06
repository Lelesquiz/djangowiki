from django.db import migrations


def reparent_root_pages(apps, schema_editor):
    Page = apps.get_model("wiki", "Page")
    home, _ = Page.objects.get_or_create(
        slug="home",
        defaults={"title": "Home", "content": "", "order": 0},
    )
    Page.objects.filter(parent__isnull=True).exclude(pk=home.pk).update(parent=home)


def undo_reparent(apps, schema_editor):
    Page = apps.get_model("wiki", "Page")
    try:
        home = Page.objects.get(slug="home")
    except Page.DoesNotExist:
        return
    Page.objects.filter(parent=home).update(parent=None)


class Migration(migrations.Migration):
    dependencies = [
        ("wiki", "0003_pageattachment"),
    ]

    operations = [
        migrations.RunPython(reparent_root_pages, undo_reparent),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tracker', '0004_alter_tab_options'),
    ]

    operations = [
        migrations.AlterField(
            model_name='page',
            name='name',
            field=models.CharField(max_length=200, unique=True, verbose_name='French name'),
        ),
        migrations.AddField(
            model_name='page',
            name='name_en',
            field=models.CharField(blank=True, max_length=200, verbose_name='English name'),
        ),
        migrations.AlterField(
            model_name='tab',
            name='name',
            field=models.CharField(max_length=200, unique=True, verbose_name='French name'),
        ),
        migrations.AddField(
            model_name='tab',
            name='name_en',
            field=models.CharField(blank=True, max_length=200, verbose_name='English name'),
        ),
    ]

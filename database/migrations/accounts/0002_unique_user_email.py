from django.db import migrations


class Migration(migrations.Migration):
    """E-mail is the login, so it must be unique (case-insensitive).

    Empty e-mails are allowed more than once (e.g. accounts created in tests or
    with createsuperuser without an e-mail). PostgreSQL partial index.
    """

    dependencies = [
        ("accounts", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX IF NOT EXISTS accounts_user_email_ci_uniq "
                "ON auth_user (UPPER(email)) WHERE email <> '';"
            ),
            reverse_sql="DROP INDEX IF EXISTS accounts_user_email_ci_uniq;",
        ),
    ]

# 03 | Reproducible setup on Windows and SQL Server

This is a standalone backend repository. Put manage.py, config/, apps/, integrations/, tests/ and CLAUDE.md at its root. Never nest another Git repository. Keep frontend sources in a separate checkout.

## Baseline

Use CPython 3.12 x64, supported patched Django 5.2 LTS, compatible stable DRF, Microsoft's mssql-django with pyodbc and Microsoft ODBC Driver 18 for SQL Server. Target SQL Server 2022 Developer for local development and CI. Test the actual server version if different. Check released package metadata and provider support, then lock exact tested transitive versions. Record versions in README. Avoid prereleases and master-only features.

Runtime candidates: Django, djangorestframework, mssql-django, pyodbc, Pillow, django-environ, drf-spectacular, one provider SDK if enabled. Add django-cors-headers only for separate origins. Dev: pytest, pytest-django, pytest-cov, ruff, pip-tools. Use requirements/{base,dev}.in and compiled .txt files with consistent constraints. Keep CI and Windows locks compatible or document separate platform builds.

## Windows bootstrap

Install Python, Git, SQL Server and its native ODBC driver. Verify instance name, TCP port and login in SSMS. For an existing named instance ask for its actual address. Never assume Express uses port 1433. Create a dedicated empty OdaDev database with a separate migration principal. Use a disposable test database and isolated test login with rights to create/drop the test DB, or have CI provision it. Never reuse production credentials.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
# After the first slice creates dependency files
python -m pip install -r requirements/dev.txt
python -m pip check
python -c "import pyodbc; print(pyodbc.drivers())"
Copy-Item .env.example .env
# Populate private values locally before running the following
python manage.py check
python manage.py migrate --plan
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_catalog
python manage.py runserver 127.0.0.1:8000
```

Never overwrite an existing .env. If PowerShell activation is restricted, run .\.venv\Scripts\python.exe directly. Do not relax machine-wide policy.

## Required .env.example template

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.local
DJANGO_SECRET_KEY=
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DB_HOST=localhost
DB_PORT=1433
DB_NAME=OdaDev
DB_TEST_NAME=test_OdaDev
DB_USER=
DB_PASSWORD=
DB_DRIVER=ODBC Driver 18 for SQL Server
DB_TRUST_SERVER_CERTIFICATE=False
PRIVATE_MEDIA_ROOT=./private_media
PHOTO_TTL_HOURS=24
ANALYSIS_TTL_HOURS=24
AI_ENABLED=False
AI_PROVIDER=gemini
AI_MODEL=
GEMINI_API_KEY=
AI_TIMEOUT_SECONDS=30
AI_MAX_IMAGES=3
AI_IMAGE_MAX_SIDE=1024
AI_MAX_OUTPUT_TOKENS=4096
AI_GUEST_HOURLY_LIMIT=5
AI_DAILY_LIMIT=200
```

Use typed env parsing and fail fast for missing required values. SQL login is the portable starting option. For Windows integrated auth use the backend's documented trusted connection settings and the actual Windows identity, without SQL credentials. Never ask the user to paste a password into chat.

```python
DATABASES = {
    "default": {
        "ENGINE": "mssql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST"),
        "PORT": env("DB_PORT"),
        "OPTIONS": {
            "driver": env("DB_DRIVER"),
            "extra_params": (
                "Encrypt=yes;TrustServerCertificate="
                + ("yes" if env.bool("DB_TRUST_SERVER_CERTIFICATE", default=False) else "no")
            ),
        },
        "TEST": {"NAME": env("DB_TEST_NAME")},
    }
}
```

For a local self-signed development instance only, document the optional trust override. Enforce verified certificates, DEBUG=False and explicit hosts in production. Reject identical DB_NAME and DB_TEST_NAME. Verify SELECT 1, actual DB name, migration round trip and Arabic Unicode read/write. Diagnose missing driver, TCP reachability, certificate and login separately. No database substitution.

## Official sources to recheck at bootstrap

- [Microsoft Django backend, support matrix and limitations](https://github.com/microsoft/mssql-django)
- [Microsoft SQL Server ODBC driver](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server)
- [Django 5.2 settings](https://docs.djangoproject.com/en/5.2/ref/settings/)
- [DRF requirements](https://www.django-rest-framework.org/) and [APIView](https://www.django-rest-framework.org/api-guide/views/)
- [DRF serializers](https://www.django-rest-framework.org/api-guide/serializers/) and [testing](https://www.django-rest-framework.org/api-guide/testing/)

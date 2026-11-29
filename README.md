# Activity Management Cloud

Prototipo local de gestión de actividades, adaptado de un proyecto de prácticas. Demostración técnica con identidad genérica y datos ficticios únicamente. No representa un sistema en producción ni una implementación en AWS.

## Funciones
Registro, búsqueda, edición y filtrado de actividades; autenticación con Argon2; sesiones de servidor; protección CSRF; separación por cuenta; exportación e importación de JSON. FastAPI, Jinja2, SQLAlchemy y SQLite.

## Inicio local con Docker (propuesto)
Requiere Docker Engine o Docker Desktop con Compose. Desde la raíz:

```bash
docker compose up --build -d
docker compose exec app python -m eco_app.cli create-user
```

Crear una cuenta propia de prueba (contraseña de 12 caracteres como mínimo); no hay usuarios predeterminados. Visitar http://127.0.0.1:8000. Consultar `docker compose ps` y `docker compose logs app`. Detener con `docker compose down` (conserva el volumen). `down -v` elimina los datos del volumen: no usar si se desean conservar. El entorno está restringido a localhost y usa HTTP; no exponerlo públicamente.

## Pruebas sin Docker
Python 3.11 o posterior. Crear entorno virtual, activarlo e instalar `python -m pip install -r requirements-dev.txt`; ejecutar `python -m pytest -q`. Los tests crean sus propios usuarios y bases temporales. No usar credenciales de prueba fuera de tests.

## CI y evolución Cloud
Se incluye una definición GitHub Actions para ejecutar las pruebas y construir la imagen. Pendiente de ejecución en GitHub. Consultar [arquitectura](docs/ARCHITECTURE.md). PostgreSQL, Terraform y AWS son objetivos futuros, no logros ya implementados. El contenedor y Compose requieren validación en un equipo con Docker.

## English overview
Local activity management prototype with account-isolated records, server-side sessions, CSRF protection and JSON backups. The demo uses generic branding and synthetic data. Docker and a CI workflow are prepared; AWS deployment and PostgreSQL migration remain planned.

## Estado del proyecto / Project status

- 18 pruebas automatizadas superadas en la revisión local.
- Docker Compose y GitHub Actions: configurados, ejecución pendiente de validar.
- AWS, PostgreSQL y Terraform: pendientes de implementación.

[Portafolio profesional / Professional portfolio](https://g4brielx0.github.io/aws-cloud-portfolio/)

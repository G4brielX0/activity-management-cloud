# Activity Management Cloud

**Cloud & DevOps portfolio project | Proyecto de portafolio Cloud y DevOps**

A generic demonstration adapted from a software engineering internship project for an institutional activity tracking system. The original project addressed a real organizational need. This portfolio version uses synthetic data and does not contain institutional records. It is a local prototype, not a production deployment.

## Current status / Estado actual

The demonstration source package has been prepared locally and its 18 automated tests passed. The source code has not yet been imported into this repository. Docker and GitHub Actions configurations are prepared but their execution is pending validation. No AWS resources have been provisioned.

El paquete demostrativo está preparado localmente y superó 18 pruebas automatizadas. Falta importar el código a este repositorio y validar Docker y GitHub Actions. Todavía no hay infraestructura AWS desplegada.

## Features / Funcionalidades

- Activity registration, search, editing and filtering / Registro, búsqueda, edición y filtrado.
- Authentication with Argon2 and server-side sessions / Autenticación y sesiones de servidor.
- CSRF protection and account-isolated records / Protección CSRF y separación de datos por cuenta.
- JSON export and restore / Exportación y restauración JSON.
- FastAPI, Python, Jinja2, SQLAlchemy, SQLite and pytest.

## Roadmap / Ruta técnica

- [x] Prepare a generic local demonstration and run automated tests.
- [ ] Import the source code into GitHub.
- [ ] Validate Docker Compose and GitHub Actions CI.
- [ ] Migrate SQLite to PostgreSQL and validate the migration.
- [ ] Design and test infrastructure with Terraform.
- [ ] Deploy a cost-controlled AWS demonstration and document the results.

## Portfolio

[Gabriel Ruiz Romero — Cloud & DevOps](https://g4brielx0.github.io/aws-cloud-portfolio/)

This is a learning project, not an official institutional service. No production credentials or real records should be committed.

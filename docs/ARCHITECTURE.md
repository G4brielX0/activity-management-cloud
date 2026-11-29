# Arquitectura / Architecture

## Actual (local)
Navegador → Uvicorn/FastAPI → SQLAlchemy → SQLite (volumen persistente).
Jinja2 renderiza HTML; sesiones almacenadas en el servidor; contraseñas Argon2; validación CSRF; aislamiento por cuenta. `/health` verifica respuesta del proceso, no la disponibilidad de la base de datos.

## Objetivo futuro (no desplegado)
Usuarios → HTTPS / Application Load Balancer → EC2 con Docker y FastAPI en subredes privadas de dos AZ → RDS PostgreSQL Multi-AZ. S3 privado para copias de seguridad, CloudWatch para métricas y logs, IAM de mínimo privilegio. Terraform para definir infraestructura; pipeline con pruebas y construcción de imagen antes del despliegue.

Requisitos pendientes: migración de esquema y datos, driver PostgreSQL, readiness con consulta de BD, secretos, TLS, roles IAM, pruebas de concurrencia, pruebas de recuperación y presupuesto. La arquitectura tiene costos potenciales; no aprovisionar sin aprobación. No usar datos reales.

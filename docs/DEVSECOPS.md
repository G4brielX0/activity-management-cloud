# DevSecOps — controles automatizados V3

El workflow [DevSecOps](../.github/workflows/devsecops.yml) complementa el CI existente. Ejecuta cuatro trabajos independientes en pushes, pull requests y ejecución manual. No usa secretos de despliegue, no publica imágenes ni despliega servicios. Las credenciales de checkout no se conservan.

| Control | Alcance | Falla cuando |
| --- | --- | --- |
| Bandit | Código Python de eco_app | Encuentra problemas de severidad media o alta |
| pip-audit | requirements.txt y dependencias transitivas resueltas | Hay vulnerabilidades conocidas o no se completa la auditoría |
| Gitleaks | Historial Git alcanzable desde el checkout | Detecta posibles secretos; salida redactada |
| Trivy | Imagen Docker recién construida, SO y paquetes | Detecta vulnerabilidades altas o críticas, incluso sin corrección disponible |

Los trabajos fallidos deben investigarse; un fallo de red, instalación o descarga de bases también impide considerar el control aprobado. No se han añadido exclusiones ni permitido fallos silenciosos. Las versiones de las herramientas se fijan, pero las dependencias de la aplicación se resuelven desde rangos y la imagen base usa una etiqueta mutable: para reproducibilidad completa quedan pendientes un lockfile y fijar imágenes y acciones por digest/SHA. GitHub Actions conserva permisos de lectura; los escáneres de contenedor se ejecutan con montajes de solo lectura, sin montar el socket Docker.

## Cómo actuar ante resultados

1. Revisar la ejecución de CI y DevSecOps en Actions y confirmar si el hallazgo es aplicable.
2. Para dependencias o imagen vulnerable, evaluar versión corregida, actualizar y repetir pruebas.
3. Ante un secreto real, revocar y rotar antes de limpiar el historial. Nunca copiar el valor a issues o documentación pública.
4. Documentar cualquier falso positivo con justificación y revisión antes de incorporar una excepción.
5. No fusionar hasta revisar resultados. Los checks pueden marcar la ejecución como fallida, pero no se ha configurado protección obligatoria de main.

## Reproducción local

En un entorno virtual de desarrollo:
```bash
python -m pip install bandit==1.9.4 pip-audit==2.10.1
python -m bandit -r eco_app -ll
python -m pip_audit -r requirements.txt --strict
```

Los comandos de Docker para Gitleaks y Trivy se encuentran en el workflow. No uses datos reales en el laboratorio. Las herramientas detectan clases específicas de problemas, no garantizan ausencia de vulnerabilidades.

## Pendiente

Validar cada ejecución, corregir hallazgos, automatizar pruebas dinámicas OWASP ZAP contra una instancia local aislada, comprobar límites de solicitudes, configurar observabilidad y respaldos, y verificar TLS antes de exponer el servicio. Mantener esta rama sin fusionar hasta completar revisión funcional y visual.

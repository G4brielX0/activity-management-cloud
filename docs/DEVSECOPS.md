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

## Hallazgo y remediación — 2026-11-30

[Primera ejecución de DevSecOps](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46495503981): Bandit, pip-audit y Gitleaks aprobaron. Trivy reportó 54 hallazgos HIGH, 0 CRITICAL, en paquetes del sistema operativo Debian 13.8; los paquetes Python detectados registraron cero hallazgos dentro del filtro HIGH/CRITICAL. El conteo incluye una misma CVE en distintos paquetes. La actualización disponible para libzstd1 (CVE-2026-124851) fue identificada por el escáner; otros hallazgos no mostraban versión corregida.

Acción correctiva inicial: especificar la familia Debian trixie de la imagen oficial Python, actualizar paquetes de distribución al construir y descargar la imagen base de nuevo en CI; el análisis de seguridad reconstruye sin caché. Se conserva la ejecución con usuario no privilegiado. No se excluyen CVE ni se modifica el umbral HIGH/CRITICAL. La corrección de libzstd1 y cualquier reducción del conteo deben verificarse mediante una nueva ejecución; no se promete resolver hallazgos sin parche mediante una actualización. Si persisten, evaluar una imagen alternativa compatible, revisar aplicabilidad y mitigaciones documentadas. No exponer el prototipo públicamente ni fusionar hasta revisar el riesgo residual.

## Comparación de imagen alternativa

[Segunda ejecución](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46496003382): 53 HIGH, 0 CRITICAL tras actualizar Debian (54 anteriormente). CI y los otros tres controles aprobaron. Se añade una candidata Python 3.12 Alpine en Dockerfile.alpine sin cambiar el Dockerfile predeterminado ni Compose. Se requieren wheels compatibles con musl; si faltan, la compilación debe fallar y se investigará en vez de omitir dependencias. El trabajo de comparación construye, ejecuta con usuario no privilegiado y sin red externa, prueba salud, autenticación, CSRF, creación, indicadores, respaldo y cierre de sesión usando datos sintéticos efímeros, y aplica el mismo escaneo estricto. El control original permanece obligatorio en el workflow; ninguno de los resultados se oculta. No se debe adoptar Alpine hasta confirmar compatibilidad, revisar resultados comparativos y validar nuevamente el flujo CI. Las etiquetas siguen siendo mutables; fijar digest es una tarea posterior a la selección.

## Selección de Alpine — 2026-11-30

La [tercera ejecución comparativa](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46497512307) confirmó que la candidata Alpine 3.24.4 superó la construcción, las pruebas de funcionamiento en contenedor sin red externa ni privilegios adicionales y el escaneo estricto de Trivy (0 HIGH/CRITICAL). Debian continuó fallando. CI, Bandit, Gitleaks y pip-audit aprobaron. Se adopta el Dockerfile Alpine como predeterminado en la rama V3 y se retira el Dockerfile experimental duplicado. Compose seguirá construyendo el Dockerfile predeterminado; la versión Debian queda disponible en el historial, no como imagen activa. El job de contenedor ahora construye, prueba y escanea la misma imagen de aplicación, con idéntico umbral y sin excepciones; se retira la comparación temporal porque ya se seleccionó una candidata. No se suprimen hallazgos de la imagen activa. Pendiente: confirmar nueva ejecución, validar Compose y revisión visual, fijar versiones/digests y efectuar análisis dinámico autorizado. Los resultados describen la imagen evaluada en ese momento, no garantizan ausencia de vulnerabilidades futuras. No se fusiona main ni se despliega.

## Auditoría web pasiva — ZAP

[Cuarta ejecución](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46497981636): los cuatro controles DevSecOps aprobaron con Alpine como imagen predeterminada; [CI](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46497981530) también aprobó.

Se añade un quinto control basado en [ZAP Baseline Scan](https://www.zaproxy.org/docs/docker/baseline-scan/). Se construye una instancia desechable con base SQLite vacía, sin puertos publicados, conectada únicamente a una red Docker interna con el escáner. No usa credenciales, datos reales, ni objetivos externos. Se realiza rastreo y análisis pasivo sin escaneo activo. El script verifica el objetivo y el formato del reporte JSON, imprime metadatos de alertas y falla ante cualquier alerta media o alta, reporte ausente/inválido o error de herramienta. Las alertas bajas e informativas permanecen visibles; no se ignora ninguna regla. La prueba HTTP local puede producir avisos de cookies o TLS propios de ese entorno: deben documentarse y comprobarse por separado en HTTPS, nunca considerarse corregidos por omisión. No se publican reportes con evidencias completas; el laboratorio y los archivos se eliminan al finalizar.

Alcance inicial: superficie sin autenticación (login y recursos accesibles), no una auditoría completa del dashboard ni un pentest. La prueba autenticada existente en contenedor y los tests de aislamiento complementan, pero no reemplazan, un futuro escaneo autenticado. El tag estable de ZAP es mutable; queda pendiente fijar digest. Verificar el primer resultado antes de afirmar aprobación.

## Resultado ZAP y validación de interfaz

[Quinta ejecución DevSecOps](https://github.com/G4brielX0/activity-management-cloud/actions/runs/46498731655): los cinco trabajos aprobaron. ZAP registró dos grupos informativos (10111 y 10112, reconocimiento de autenticación y sesión), cero alertas bajas, medias y altas, y 60 reglas sin alertas según la salida del escáner. El alcance sigue siendo pasivo y no autenticado.

Se incorpora un trabajo CI de navegador Chromium mediante Playwright, contra un contenedor desechable accesible solo por localhost en el runner. Crea dos usuarios sintéticos con contraseñas aleatorias no impresas; verifica login, indicadores, tema persistente, creación, CSRF inválido, aislamiento de respaldos y edición, cierre de sesión y ausencia de desbordamiento horizontal en dos tamaños. Genera cuatro PNG de datos sintéticos (login, escritorio oscuro, escritorio claro y móvil) como artefacto temporal de GitHub Actions. No sube base de datos, cookies ni credenciales. El navegador restringe las solicitudes al objetivo local. Playwright se instala desde un rango, pendiente de fijar versión para reproducibilidad. Estas pruebas no son un pentest autenticado integral ni sustituyen una revisión humana de las capturas. Pendiente confirmar ejecución.

# HORUS IA V7 RA: seguridad (AEGIS PRIME)

Fecha: 22-12-2026.

| Riesgo | Protección | Comprobado con |
|---|---|---|
| El modelo ejecuta órdenes | Solo puede calcular y buscar en los documentos enviados. No tiene consola, archivos, red ni MCP | Pruebas de API |
| Fuga de claves | Solo viven en variables del servidor. Ninguna respuesta las devuelve. Se rechazan textos con forma de credencial | `secret_scan.py`, pruebas |
| Código fuente expuesto | La web no sirve el motor, los requisitos ni archivos de entorno | Peticiones al sitio público: 404 |
| Acceso a Admin | Token de operador de 24 caracteres o más, comparación en tiempo constante, 10 intentos por minuto | Pruebas, sitio público: 401 |
| Códigos de invitado falsos | Firma HMAC y caducidad | Pruebas |
| Ver ejecuciones ajenas | Cada ejecución pertenece a una sesión aleatoria de 122 bits | Pruebas |
| Abuso de cómputo | Límite de peticiones por visitante, de tamaño de entrada y de cálculos simultáneos | Pruebas |
| Archivos maliciosos | Tipos, tamaño y expansión limitados. Se analizan en memoria | Pruebas |
| Inyección de HTML | Ningún texto se inserta como HTML. Política CSP y sin marcos externos | Revisión, cabeceras públicas |
| Fórmulas en CSV | Se neutralizan al exportar | Prueba unitaria |
| Gasto | Presupuesto de 0 USD y solo proveedores gratuitos. Al agotarse la cuota, el chat se detiene | Pruebas |
| Otros sitios usando la API | CORS cerrado salvo lista explícita | Pruebas |

## Análisis automáticos

- `pip-audit` sobre `requirements-api.txt`: sin vulnerabilidades conocidas.
- `npm audit`: 0 vulnerabilidades.
- `bandit`, severidad media o alta: 0 hallazgos en `amonra`, `api` y `deploy`.
- Los tres se repiten en cada subida a GitHub.

## Riesgos que quedan

1. **Límites por instancia.** Con varias instancias de Vercel, un visitante puede superar el límite por minuto. No genera gasto: el plan Hobby se detiene al llegar a su tope.
2. **`'unsafe-inline'` en scripts.** Next lo necesita en páginas estáticas. El riesgo es bajo porque no se inserta texto externo como HTML.
3. **Documentación de la API.** `/api/docs` carga Swagger desde un CDN externo.
4. **Sin cuentas de usuario.** El control se basa en códigos. Es suficiente para una demostración, no para datos confidenciales de clientes.
5. **Sin auditoría externa.** Esta revisión la hizo el mismo proceso que escribió el código.

## Cambios de 7.1

- La sesión de una cuenta vive en cookies HttpOnly, Secure y SameSite=Lax: el código de la página no puede leerla.
- Cada consulta a Supabase usa el token de la persona, y las reglas de fila de Postgres limitan lo que ve. El servidor no tiene clave de servicio.
- El único HTML insertado es el que genera KaTeX, con `trust: false`. El texto del modelo se muestra como texto.
- Los informes repiten los cálculos en el servidor y escriben como texto lo que una hoja de cálculo ejecutaría como fórmula.
- Las métricas de tráfico guardan la ruta, el código y el tiempo. No guardan direcciones ni contenidos.
- Las conversaciones quedan en el navegador: en un equipo compartido, bórralas o usa una cuenta y sal al terminar.

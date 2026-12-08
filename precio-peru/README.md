# PRECIO PERÚ — estado del proyecto

**Principio:** un precio sólo entra si viene de una fuente revisada, con enlace, fecha de observación y
cantidad/unidad. Si no hay datos verificados, la app lo dice. No hay precios de prueba en la base de datos.

## Estado actual (fase 1)

| Módulo | Estado |
|---|---|
| Normalización de unidades (kg, g, lb, t, L, ml, und, docena, m) | ✅ con pruebas |
| Precio por unidad base y comparación (sólo entre magnitudes compatibles) | ✅ |
| Presentaciones sin contenido neto (bolsa, caja...) | ✅ se guardan, no se comparan |
| Modelo de datos (tiendas, fuentes, productos, precios, trámites) | ✅ |
| Ingesta con validación (sin fuente permitida, sin enlace, precio ≤ 0 → rechazado) | ✅ con pruebas |
| Clasificación de frescura: tiempo real / reciente / histórico | ✅ con pruebas |
| Buscador de texto («5 kilos de papa», «certificado de nacimiento») | ✅ con pruebas |
| Comparador ordenado por precio normalizado | ✅ con pruebas |
| API REST (`/api/buscar`, `/api/tramites`, `/api/fuentes`, `/api/salud`) | ✅ probada |
| Catálogo: 7 tiendas y 8 trámites **sin precio** (pendientes de verificar) | ✅ |
| Adaptadores de fuentes reales | ❌ **no integrado todavía** (ver bloqueos) |
| Listas de compra, trámites en lista, alertas, historial | ⏳ fase 2 |
| App Android | ⏳ fase 3 (se puede envolver la web con el generador de APK que ya existe) |

Pruebas: `pytest -q` → 21 pasan.

## Bloqueos (verificados)

1. **Red**: desde este entorno, todas las fuentes piden un túnel que el proxy rechaza con **403 de política**:
   Plaza Vea, Metro, Wong, Tottus, Makro, Mass, Vivanda, gob.pe, RENIEC, SUNARP, SUNAT, MIDAGRI y SISAP.
   No es un fallo técnico del código: el entorno no permite esos dominios. Para integrarlas hace falta
   permitirlas en la configuración del entorno (decisión tuya) o ejecutar los adaptadores en tu ordenador.
2. **Términos de uso**: supermercados y portales del Estado tienen condiciones distintas. Antes de activar
   cada fuente, una persona debe revisar sus términos y marcarla como revisada (`terms_reviewed`). Hasta entonces
   el sistema se niega a usarla.
3. **Trámites**: los costos y enlaces oficiales deben copiarse de páginas oficiales verificadas. No los he
   puesto de memoria porque cambian; quedan como «pendiente de verificar».

## Plan propuesto

1. **Fuente oficial primero (SISAP / MIDAGRI)**: precios de mercados mayoristas, publicados por el Estado.
   Es la fuente más sólida para papa, cebolla, tomate, frutas y verduras. Requiere permiso de red y revisión de términos.
2. **Tiendas**: una por una, empezando por las que tengan API o catálogo público permitido. Cada una con su
   adaptador y su revisión. Meta: 10 tiendas verificadas antes que 100 inventadas, como pediste.
3. **Trámites**: cargar desde gob.pe y las páginas de RENIEC, SUNARP, Policía y Poder Judicial, con la fecha
   de verificación de cada uno.
4. **Fase 2**: MI LISTA (presupuesto y ahorro), alertas y historial de precios.
5. **Fase 3**: app Android (envoltorio web + generador de APK).

## Cómo ejecutar

```bash
pip install -r requirements.txt
pytest -q
uvicorn precio_peru.api.main:app --port 8010    # http://localhost:8010/docs
```

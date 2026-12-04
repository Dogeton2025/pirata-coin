# PIRATA COIN — Proyecto web completo (versión estática)

Esta carpeta es la web completa de Pirata Coin, con su visual al 100 %:
el mismo diseño, colores, textos, imágenes y secciones que la web en vivo.
Sirve para probarla en tu computadora y para que un asistente de IA
(Claude) construya encima la funcionalidad completa con servidor.

## Estructura

- `index.html` — la página completa (portada, catálogo, misiones, wallet,
  campañas, referidos, tripulación, publicidad, comunidad, soporte, FAQ).
- `assets/` — todas las imágenes como archivos separados (21 archivos):
  logo de la moneda, 6 portadas, cofre, holograma, 4 marcos de rango,
  4 fotos de la tripulación, banners publicitarios (ipweb 468x60 y
  240x400, TeaseFast 480x853).
- `docs/BUILD_BRIEF.md` — resumen de toda la lógica de la plataforma
  (reparto del tesoro, precios, saldos, reglas, decisiones pendientes).
- `docs/Pirata_Coin_Instrucciones_Completas_para_Claude.txt` — las
  instrucciones originales del propietario.
- `docs/Pirata_Coin_Identidad_de_Marca_y_Especificaciones.pdf` — la
  especificación oficial v1.0 (documento maestro: manda sobre el TXT
  si hay conflictos).

## Cómo probarla en tu computadora

Opción rápida: haz doble clic en `index.html` y se abre en el navegador.

Opción recomendada (como un servidor local, igual que en hosting):

```bash
cd pirata-coin-proyecto
python -m http.server 8000
```

y abre http://localhost:8000 en el navegador. Para parar el servidor,
pulsa Ctrl+C en la terminal. También vale la extensión "Live Server"
de VS Code.

## Qué es demo y qué falta por construir

Esta versión es una DEMO navegable: todo funciona en el navegador
(registro, misiones, wallet, campañas), pero los datos viven solo en
tu navegador (localStorage) y los saldos empiezan en 0. No hay servidor
ni base de datos real todavía.

Para la web completa con servidor, Claude debe construir el backend
según `docs/`:
- Flask/Python + SQLite (según las instrucciones originales).
- Usuarios y sesiones reales, saldos separados (ganancias vs publicidad).
- Misiones con envío y aprobación de evidencias, recompensas 65/5/5/5/20.
- Campañas, retiros con comisión del 10 %, referidos al 5 %.
- La parte visual NO debe cambiar: usa este `index.html` y `assets/`
  tal cual, solo conecta la lógica por debajo.

## Notas

- Las fuentes (Orbitron, Rajdhani, Inter, Manrope) se cargan desde
  Google Fonts; sin internet se verán con fuentes del sistema.
- Los banners publicitarios enlazan a los referidos del propietario
  (ipweb.pro ?Michelino, teaserfast.ru/u/Michelino).
- El logo de la moneda y los marcos de rango son imágenes oficiales
  del proyecto: no los redibujes ni los sustituyas.

## Backend Flask (proyecto real)
La aplicación Flask con funcionalidad real (registro, misiones, cartera, juego) está en la carpeta [`piratacoin/`](piratacoin/). Ver `piratacoin/README.md` para ejecutarla en local.



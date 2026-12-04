# Pirata Coin — versión con funcionalidad real (local)

## Primera vez (Windows, PowerShell DENTRO de esta carpeta)
    pip install -r requirements.txt
    python test_flow.py                          (7 pruebas; deben decir OK)
    python app.py create-admin TU_USUARIO tucorreo@ejemplo.com   (te pide la contraseña, 10+ caracteres)
    python app.py run                            (o doble clic en INICIAR.bat)

Abre http://127.0.0.1:5000 · entra con tu CORREO y contraseña · panel admin: /admin

Datos de prueba (solo local): `python app.py seed-demo` → usuarios demo_admin, demo_anunciante,
demo_ana, demo_luis, contraseña `demo12345678` (inicia sesión con demo_admin@... usa el usuario: `demo_admin`).

## Qué incluye
- CAPTCHA propio (imagen, de un solo uso, verificado en el servidor) en registro, login y retiro.
  Opcional: Cloudflare Turnstile con variables TURNSTILE_SITE_KEY y TURNSTILE_SECRET.
- Un correo = una cuenta (se ignoran alias +x y puntos de Gmail). Una wallet por cuenta.
- Reparto por tarea: 60 % trabajador · 5 % invitador · 5 % administradores · 5 % seguridad · 5 % Fondo del Mar (juego) · 20 % empresa.
  Sin referente, el 5 % va a la empresa. El reparto se congela al crear cada campaña. Editable en /admin/distribution.
- Precios del PDF v1.0 en /admin/prices (con historial). El precio lo fija el servidor, nunca el navegador.
- Depósitos 0 % (Solana y BNB Smart Chain) · retiro mínimo 2 USD con comisión 10 % calculada sobre el bruto.
- Cuentas sociales verificadas a mano (/admin/accounts) · enlaces validados por red · anti-repetición.
- Fondos internos (empresa, administradores, seguridad, comisiones) en /admin/pools.
- Soporte (formulario → /admin/support), redes oficiales (/admin/links), tripulación (/admin/crew).
- NO se incluyen "comentarios negativos" ni "reportar cuentas".

## Telegram (opcional)
Variables de entorno TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID para avisos al admin.

## Pendiente / decisiones tuyas
Cómo repartir "administradores" y "seguridad" entre personas; revisión legal/fiscal antes de dinero real;
hosting (HTTPS: COOKIE_SECURE=1, TRUST_PROXY=1).

## Juego Ciber-Pirata (Fondo del Mar)
- Ruta `/juego`: solo usuarios con sesión. El nombre del barco es tu usuario.
- Reparto actual: 60 % trabajador · 20 % empresa · 5 % referente · 5 % admins · 5 % seguridad · **5 % Fondo del Mar**. Editable en `/admin/distribution`.
- El servidor es la fuente de verdad del dinero (`game.py`): al llegar el Fondo a $0.010 caen 10 cofres reales de $0.001; el primero que llega se lo lleva; botín caliente 45 s; al atracar pasa a la cartera de ganancias; si hunden el barco vuelve al fondo; cofres sin reclamar vuelven al fondo a los 240 s.
- Ajustes en `/admin/settings`: juego abierto/cerrado y tareas aprobadas mínimas para cobrar (0 = ninguna).
- Imágenes del juego en `static/game/assets/*.webp`. Efectos de luz: `static/game/game-net.js` y `game-fx.css`.

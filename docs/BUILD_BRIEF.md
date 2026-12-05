# PIRATA COIN — Brief de construcción de la web (demo navegable)

Fuente: documentos entregados por el propietario el 2026-12-01:
- `workspace/user/files/Pirata_Coin_Instrucciones_Completas_para_Claude.txt`
- `workspace/user/files/Pirata_Coin_Identidad_de_Marca_y_Especificaciones.pdf` (v1.0, 1 dic 2026 — documento maestro; en caso de conflicto con el TXT, manda el PDF)

## Situación importante
El propietario NO entregó el ZIP del proyecto Flask/Python/SQLite que las
instrucciones mencionan como fuente de verdad. Se buscó en `workspace/user/`
y no existe ningún ZIP. Por tanto esta entrega es la **web completa como
aplicación navegable en modo DEMO** (estado guardado en el navegador del
visitante, sin backend real): todas las pantallas, navegación, formularios
con validación, misiones, cartera, campañas, referidos y panel de
administración funcionan en el navegador. Debe llevar visible una insignia
**"MODO DEMO"** y los datos de ejemplo deben estar marcados como demo
(según las reglas de los documentos: no mostrar datos ficticios como reales).
Cuando el propietario entregue el ZIP, se conecta el backend Flask real.

## Identidad
- Nombre: PIRATA COIN. Concepto: FUTURISTIC CYBER PIRATE. Personalidad:
  aventurera, tecnológica, audaz, premium, transparente y confiable.
- Frase principal: "EXPLORA. COMPLETA. DESBLOQUEA TU RECOMPENSA."
- Descripción pública: "Gana dinero por internet de manera directa
  completando tareas encargadas por la misma comunidad. Explora misiones
  disponibles, sigue sus instrucciones y recibe recompensas cuando tu
  trabajo sea revisado y aprobado."
- NO prometer ingresos garantizados, empleo, rentabilidad fija ni ingresos
  automáticos. NO presentarse como banco, bolsa, casino ni inversión.
- Tono: directo, aventurero, optimista y transparente; metáforas de
  navegación y tesoro con moderación.

## Paleta oficial (exacta)
- Negro espacial #070817 (fondo principal), Azul profundo #0B1026
- Panel holográfico #111A35, Panel elevado #182447
- Cian eléctrico #00E5FF, Violeta eléctrico #895CFF, Magenta neón #FF3CAC
- Oro de la moneda #F5B82E, Blanco hielo #F4F7FF, Gris tecnológico #93A2C8
- Verde éxito #B7FF3C, Coral alerta #FF5C7A
- Tipografía: Orbitron o Rajdhani para títulos, Inter o Manrope para interfaz.
- El propietario pidió además: brillo y resplandores neón en los textos
  (azul, morado, violeta, rojo, amarillo).

## Moneda / emblema (obligatorio)
- La moneda dorada original es el símbolo central. NO sustituirla por P,
  Bitcoin, Ethereum ni otro logo. NO redibujar el símbolo (una T estilizada
  con barras horizontales). Mantener acabado circular, metálico, dorado, con
  relieve. Usar la imagen original siempre que sea posible.
- Animación permitida: moneda 3D flotante y giratoria con aros
  holográficos, sin deformar el símbolo.
- Archivo: `workspace/pirata-coin/assets/logo-local.webp` (1280x1280, fondo
  transparente, actualizada 2026-12-03 con la versión corregida del usuario)
  — usarlo en logotipo, portada, dashboard, cartera,
  recompensas y confirmaciones.

## Imágenes entregadas (usar las reales, no generar parecidos)
Carpeta: `workspace/pirata-coin/assets/`
- `logo-local.webp` — moneda dorada oficial (1280x1280, transparente,
  actualizada 2026-12-03 con la versión corregida del usuario)
- `marco-local.webp` — marco genérico original (896x1200, transparente).
  SUPERSEDED 2026-12-01: cada rango tiene ahora su propio marco con el
  nombre del rango integrado (ver `marco-*.webp` abajo).
- `marco-capitan.webp` — marco dorado con escudo/corona, "CAPITÁN" abajo
  (896x1200, transparente, centro transparente para la foto).
- `marco-contramaestre.webp` — marco azul/cian con ancla y llaves,
  "CONTRAMAESTRE / DESARROLLO" (896x1200, transparente).
- `marco-comodoro.webp` — marco violeta con ancla,
  "COMODORO / OPERACIONES" (896x1200, transparente).
- `marco-almirante.webp` — marco rojo con calavera pirata,
  "ALMIRANTE / COMUNIDAD" (896x1200, transparente).
  Cada marco va alrededor de la foto de su rango, con la foto por detrás
  del marco (el centro del marco es transparente).
- `portada1.webp` … `portada6.webp` — portadas para fondos de las
  diferentes páginas (con desenfoque o sin él, según la página)
- `cofre.webp` — cofre de monedas (tesoro)
- `holograma.webp` — holograma 4x4
- `miembro-capitan.jpg` — foto del Capitán (Michel Díaz)
- `miembro-contramaestre.jpg`, `miembro-comodoro.jpg`,
  `miembro-almirante.jpeg` — fotos de los otros 3 miembros
- NOTA 2026-12-03: las 4 fotos de la tripulación fueron reemplazadas por
  retratos piratas generados por IA enviados por el usuario (las fotos
  reales anteriores están respaldadas en
  `assets/backup-fotos-reales-2026-12-03/`). Los marcos por rango no
  cambiaron: los marcos nuevos que envió el usuario eran byte-idénticos
  a los que ya estaban en la web.
- Nota: las portadas/cofre/holograma descargados de ibb.co llegaron como
  miniaturas 180x180; si hay versión a mayor resolución en la misma
  carpeta, usar esa. Si solo existe la miniatura, usarla con desenfoque
  fuerte + gradiente oscuro encima como fondo ambiental (nunca estirada
  nítida a pantalla completa).

## Páginas (una sola app con navegación entre vistas)
1. **Inicio público**: logotipo + moneda 3D protagonista, fondo espacial /
   pirata tecnológico, frase principal, explicación, botones Crear cuenta /
   Iniciar sesión, Cómo funciona, ventajas, tipos de tareas, Distribución
   del Tesoro (rueda/dona animada), redes oficiales, tripulación, FAQ,
   términos, privacidad y pie.
2. **Registro / Login**: paneles neón, formularios claros, validaciones
   (una sola cuenta por correo), mostrar/ocultar contraseña. Sin CAPTCHA
   real (no hay backend): indicar que la protección anti-bot se activa con
   el backend real. El registro/login guarda la sesión en el navegador
   (modo demo).
3. **Dashboard** (tras entrar): centro de mando con saldos, recompensas
   pendientes, tareas completadas, actividad reciente y accesos rápidos.
   NO inventar cifras como reales: los saldos demo empiezan en 0 y cambian
   solo con las acciones del usuario en la demo.
4. **Centro de misiones**: filtros TikTok, YouTube, Telegram, Instagram,
   Facebook, X, WhatsApp y Tráfico web. Cada tarjeta: acción, instrucciones,
   recompensa, requisitos, plazas y estado. Precios reales del catálogo
   (abajo). Botón para ver detalle y enviar evidencia (captura simulada);
   estados: disponible / enviada / pendiente / aprobada / rechazada.
   La recompensa SOLO se acredita al aprobarse (en demo, el usuario puede
   aprobar su propia evidencia de prueba, marcado como demo).
5. **Detalle de misión**: instrucciones, URL, requisitos, recompensa,
   evidencia y estado.
6. **Cartera**: ganancias disponibles (`balance_earn`) y saldo publicitario
   (`balance_ads`) SEPARADOS, nunca mezclados. Depósitos, retiros y
   movimientos. Depósito: comisión propia 0%. Retiro: comisión 10%
   (mostrar antes de confirmar: importe solicitado, comisión y neto
   estimado; ejemplo USD 10 → USD 1 comisión → USD 9 netos).
7. **Campañas**: crear campaña eligiendo red / acción / cantidad / URL;
   mostrar precio unitario, cantidad, total y reparto antes de pagar;
   validar URL (la URL debe ser de la red elegida; si no, error claro).
   Gestionar: consultar, pausar.
8. **Referidos**: enlace personal para copiar
   (`https://piratacoin.com/ref/tuusuario`), referidos válidos, comisiones
   realmente acreditadas e historial. Datos de ejemplo del diseño de
   referencia (12 referidos, +450 USD, 12%) NO deben mostrarse como reales:
   en demo empiezan en 0 o se marcan "ejemplo".
9. **Perfil / seguridad**: datos, correo, redes vinculadas, wallet Solana
   (si existe), seguridad.
10. **Administración**: usuarios, campañas, tareas/evidencias, depósitos,
    retiros, movimientos, precios, reparto, comisiones, redes sociales,
    tripulación y auditoría (paneles funcionales en demo, con datos de
    ejemplo marcados como tales).

## Distribución del Tesoro (sección pública, dona animada)
Reparto del 100% del pago del anunciante:
- Trabajador que completó la tarea: **60%**
- Persona que invitó al trabajador: **5%**
- Administradores: **5%**
- Encargado de seguridad: **5%**
- Empresa: **20%**
- Fondo del Mar: **5%**
- Total: 100%. Ejemplo con USD 100: referido USD 5, administradores USD 5,
  seguridad USD 5, empresa USD 20, trabajador USD 60, Fondo del Mar USD 5.
- Fondo del Mar: el 5% de cada comisión se acumula y cae como cofres de
  USD 0.001 en el juego "CIBER-PIRATA: MAR DE COMISIONES" para que los
  jugadores lo disputen.
- Al pasar el cursor o tocar un segmento: mostrar porcentaje y descripción.
- Regla (según PDF v1.0): si el trabajador NO tiene referente, el 5% de
  invitación se asigna a la empresa. Mostrar esa regla en la sección.
- El trabajador solo recibe saldo disponible cuando tarea y evidencia son
  aprobadas.

## Catálogo de tareas y precios (USD por acción, del propietario)
EXCLUIDOS por el PDF v1.0 (NO implementarlos como servicios pagados ni
publicarlos en el catálogo): "Comentario negativo" y "Reportar cuenta"
(pueden facilitar hostigamiento, reportes coordinados o daño a terceros).
El catálogo de la web es SOLO lo siguiente:

- **TikTok**: Like $0.005 · Seguidores $0.05 · Comentario positivo $0.05 ·
  Compartir publicación $0.01 · Ver Reel $0.007
- **YouTube**: Like $0.005 · Suscriptores $0.02 · Comentario positivo $0.02 ·
  Compartir en otras redes $0.01 · Ver video corto / Reel $0.005 ·
  Ver video largo $0.01
- **Telegram**: Like o reacción $0.005 · Seguidores (grupos y canales) $0.01 ·
  Comentario positivo $0.01 · Compartir en grupos $0.005
- **Instagram**: Like $0.005 · Seguidores $0.02 · Comentario positivo $0.02 ·
  Compartir publicación $0.01 · Ver Reel $0.007
- **Facebook**: Like o reacciones $0.003 · Seguidores en páginas $0.01 ·
  Comentario positivo $0.01 · Compartir publicación $0.01 · Ver Reel $0.007
- **X**: Like $0.003 · Seguidores $0.01 · Comentario positivo $0.01 ·
  Compartir publicación $0.01
- **WhatsApp**: Seguidores en canales $0.01
- **Tráfico web**: Visita a página de terceros durante 40 segundos $0.01

Mostrar siempre precio unitario, cantidad y coste total. Usar la
terminología real de cada red (YouTube: suscriptores, no seguidores).

## Redes sociales oficiales ("NUESTRA TRIPULACIÓN EN LAS REDES")
Mínimo YouTube y Telegram, preparada para TikTok, Instagram, Facebook y X.
Iconos oficiales reconocibles (SVG, no emojis), tarjetas neón, nombre,
descripción y botón de visita. **NO inventar enlaces**: el propietario no
entregó URLs, así que las tarjetas deben mostrar "Enlace pendiente de
configuración" con el botón desactivado, nunca un botón activo falso.

## Tripulación oficial ("LA TRIPULACIÓN OFICIAL")
Estética pirata futurista, tarjetas con borde neón. El Capitán destacado
(oro) con su foto DENTRO del marco (`marco-local.webp`).
- **Capitán — Michel Díaz** — Líder del Proyecto (nombre real, del
  propietario). Foto: `miembro-capitan.jpg` dentro de su marco dorado
  `marco-capitan.webp` ("CAPITÁN").
- **Contramaestre — Elieser Tirado** — Operaciones.
  Foto: `miembro-contramaestre.jpg` dentro de su marco azul
  `marco-contramaestre.webp` ("CONTRAMAESTRE / DESARROLLO").
- **Comodoro — Nelson Rodríguez** — Desarrollo.
  Foto: `miembro-comodoro.jpg` dentro de su marco violeta
  `marco-comodoro.webp` ("COMODORO / OPERACIONES").
- **Almirante — Reinier Jomarrón** — Comunidad.
  Foto: `miembro-almirante.jpeg` dentro de su marco rojo
  `marco-almirante.webp` ("ALMIRANTE / COMUNIDAD").
  Nombres finales dados por el propietario el 2026-12-01 (antes temporales
  Carlos Vega / Andrés León / Luis Herrera); sin etiqueta "temporal".
Los 3 nombres temporales deben llevar la etiqueta visible "temporal" para
que el propietario los cambie. Cierre de la sección: "Juntos navegamos
hacia un futuro lleno de recompensas".

## Animaciones y experiencia
- Moneda dorada flotante y giratoria con aros holográficos; partículas
  luminosas; tarjetas con borde neón y brillo al hover; botones luminosos;
  transiciones suaves; barras de progreso animadas; aparición gradual;
  animación de recompensa al aprobar una tarea.
- Responsive (escritorio, tablet, Android, iPhone), menú adaptable,
  contraste suficiente, `prefers-reduced-motion` respetado.
- Rendimiento: no efectos que dificulten leer o navegar.

## Referencias visuales (estilo)
El usuario mostró 5 capturas de ejemplo: registro (capitán señalando),
inicio (hero PIRATA COIN), login (barco de noche con luna), referidos
(estadísticas) y tripulación (4 tarjetas). El diseño debe seguir ese
estilo: fondo oscuro azul noche, bordes neón azul/violeta, dorado en
botones y moneda, tarjetas redondeadas con glow.

## Decisiones pendientes del propietario (mostrar en la web solo lo decidido)
NO inventar respuestas. Pendientes: qué pasa con el 5% del invitador sin
referido (el PDF v1.0 indica que va a la empresa — aplicado así y visible);
cómo se divide el 5% de administradores; si el 5% de seguridad es persona,
equipo o fondo; base exacta del 10% de retiro; qué ocurre con la comisión
si el retiro se cancela/rechaza; proveedor CAPTCHA; proveedor de
depósitos/retiros y redes aceptadas. Estas preguntas deben listarse al
propietario en la entrega, no resolverse por cuenta propia.

## Espacio publicitario pagado (añadido 2026-12-01)
Zona visible en la web PRINCIPAL pública (la ve todo visitante, registrado
o no), etiquetada claramente "Promoción pagada" / "Publicidad". Otra vía de
monetización: quien pague puede poner su banner ahí. Banners de ejemplo del
propietario (su enlace de referido ipweb.pro ?Michelino, 468x60, guardados
locales `banner-ipweb-1.png` / `banner-ipweb-2.png`, enlaces a
https://www.ipweb.pro/es/?Michelino). Las imágenes de los banners se usan
como código de inserción remoto tal como las dio el propietario (no copias
locales), con rel="sponsored" y target="_blank". La reserva/pago real
depende del proveedor de pagos, aún pendiente — en la demo el botón "Quiero
anunciar mi banner aquí" lleva al registro.
- **Grupo de la Comunidad y botón de Soporte (añadido 2026-12-01):** grupo
  de la comunidad visible en la web principal. Enlaces REALES dados por el
  propietario 2026-12-01: canal de Telegram https://t.me/Pirata_Coin_Canal
  y grupo de comunidad https://t.me/PC_Comunidad_es — el botón de Comunidad
  lleva a ambos (grupo y canal). Botón de Soporte con mensaje automático:
  "Se le responderá desde el equipo de soporte en cuanto sea posible.
  Espere respuesta."
- **Banners laterales (añadido 2026-12-01):** dos banners verticales
  240x400 de ipweb.pro (uno a cada lado de la página, mismo enlace de
  referido ?Michelino), para rellenar el espacio publicitario. Locales:
  `banner-ipweb-240x400-1.png` / `banner-ipweb-240x400-2.png`.
- **Precio del banner publicitario (dato del propietario, 2026-12-01):**
  "Agregar Banner Publicitario" cuesta **3 USD por cada 24 horas** — es
  una opción de precios del catálogo, por días, Y debe verse en la
  PANTALLA PRINCIPAL junto al precio de unirse a canales de WhatsApp, no
  solo en el catálogo.
- **Banner TeaseFast (añadido 2026-12-01):** banner 1080x1920 creado por
  el propietario en DynaPictures ("TEASE FAST — Gana Rublos Gratis Solo
  por Ver anuncios en tu navegador Web, Disponible para Chrome, Ganar").
  Enlace de referido: https://teaserfast.ru/u/Michelino. Copia local
  `banner-teasefast-1080x1920.png` (descargada de inmediato — DynaPictures
  borra los archivos a las 24 h). Va en uno de los espacios laterales del
  panel publicitario, con rel="sponsored".

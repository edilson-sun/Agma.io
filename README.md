# Órbita Arena — v0.2
Prototipo original de un servidor privado de juego multijugador. No se conecta a servicios de terceros ni reutiliza sus clientes, protocolos o recursos. El servidor es dueño del estado de la partida.

## Probar en Windows
1. Instala Python 3.11+ con el instalador oficial y su lanzador `py`.
2. Extrae el ZIP en una carpeta.
3. Ejecuta `iniciar-windows.bat`. La primera vez requiere Internet para instalar aiohttp.
4. Abre http://127.0.0.1:8080 en Chrome. Abre otra pestaña e ingresa otro nombre para comprobar que los dos jugadores comparten el mapa.
5. Usa WASD o las flechas para moverte, y Espacio para activar el impulso. En teléfono, arrastra en el mapa y pulsa Impulso.
6. Para detener el servidor, pulsa Ctrl+C en la consola.

También puedes hacerlo manualmente: abre la terminal en la carpeta, ejecuta `py -3 -m venv .venv`, `.venv\Scripts\python.exe -m pip install -r requirements.txt` y `.venv\Scripts\python.exe server.py`.

## Configuración
Variables de entorno (antes de arrancar):
- HOST = 127.0.0.1 por defecto. Para pruebas LAN: 0.0.0.0.
- PORT = 8080.
- BOTS = 4, entre 0 y 12.
- ROOM_CODE = vacío por defecto; configura una clave si quieres controlar quién entra.
- PUBLIC_ORIGIN = origen HTTPS exacto del dominio cuando haya proxy (p. ej., https://juego.ejemplo.com).

Ejemplo PowerShell para jugar en red local privada:
```powershell
$env:HOST="0.0.0.0"
$env:ROOM_CODE="mi-codigo-de-prueba"
.venv\Scripts\python.exe server.py
```
En el mismo dispositivo, abre http://127.0.0.1:8080. Otro dispositivo de tu misma red puede abrir http://IP-LOCAL-DEL-PC:8080. Si Windows pregunta, solo permite redes privadas de confianza. No abras puertos del router para esta prueba.

## Próxima fase: dominio
Para jugar fuera de la red local, se necesita un host que ejecute Python de forma persistente, permita conexiones WebSocket y sirva HTTPS. El dominio es únicamente el nombre: DNS lo dirige al host y un proxy HTTPS gestiona las conexiones web y WSS. El mismo servidor sirve la página y /ws. Establece ROOM_CODE y PUBLIC_ORIGIN, usa una clave robusta y mantén HOST en 127.0.0.1 si el proxy está en el mismo host.

Antes de publicarlo: protección contra abuso de conexiones y tráfico, límites del proxy, monitorización, actualizaciones, cuentas/persistencia y pruebas de carga. El código de sala es una barrera de acceso sencilla y no equivale a autenticación de usuarios. Los datos existen solo durante la ejecución: puntos y jugadores se reinician al reiniciar el proceso. El límite inicial es 32 jugadores humanos; no representa una capacidad comprobada bajo carga.

## Estructura
- server.py: HTTP, WebSocket, simulación de 30 ticks/s, validación de movimiento y puntuación, bots y objetos.
- public/: cliente canvas, interfaz y controles táctiles.
- tests/test_server.py: pruebas automáticas de HTTP, acceso, dos jugadores, movimiento, energía e impulso.

Ejecuta las pruebas desde la carpeta del proyecto: `python -m unittest discover -s tests -v`.

## v0.2 · Control de la arena
- Entrar con nombre y contraseña crea o inicia una cuenta de demostración (sin correo). Usa una contraseña exclusiva.
- La ruta /admin permite configurar registro, lista de usuarios autorizados, bans, expulsiones, impulso sin recarga, multiplicador de energía, energía inicial, velocidad y premios de energía.
- Para habilitar /admin, configura ADMIN_TOKEN como secreto de entorno en el servidor. No lo incluyas en el repositorio.
- Las cuentas, los bans y las reglas se conservan solamente en memoria. Se pierden al reiniciar el proceso o al suspenderse el alojamiento gratuito. Se necesita almacenamiento duradero para una versión estable.
- En Render, configura HOST=0.0.0.0; el servidor usa PORT y RENDER_EXTERNAL_URL cuando están disponibles. Usa el plan Free (para pruebas), con /health como health check.
- No existe integración con ningún cliente de juego de terceros; el protocolo, motor, cliente y reglas son originales.

## v0.3 · Arena de crecimiento
- El indicador comprueba la salud del servidor al abrir la página; una conexión de partida se confirma al entrar con una cuenta.
- Movimiento con ratón, teclado o tacto. Los exploradores crecen al recolectar energía; los de mayor tamaño pueden transferir parte de la energía de exploradores considerablemente menores.
- Habilidades originales: impulso (1 o Espacio), escudo (2), imán (3) y pulso (4). El panel administrativo permite recargas ilimitadas de todas las habilidades.
- La posición, los efectos, las recargas y las transferencias se resuelven en el servidor. No reproduce los protocolos ni recursos de ningún juego comercial.

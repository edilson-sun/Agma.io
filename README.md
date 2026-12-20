# Órbita Arena v0.6
Juego de células de plasma original, multijugador, autoritativo mediante WebSocket propio. Independiente de juegos de terceros.

## Jugar
- Ratón, WASD o flechas; en pantallas táctiles, arrastra.
- Espacio: dividir; E: expulsar masa; 1–0: impulso, escudo, imán, pulso, Speed, Recombine, Fusión, Masa, Crio y Anti-freeze. F: Freeze, P: Portal, V: Velo, B: Barrera.
- Las partículas dan masa y monedas; compra habilidades en Inventario. Las células vuelven a reunirse al finalizar su temporizador.
- Las esporas dividen células grandes y los portales conectan dos ubicaciones. Equipos Aurora, Ocaso y Nova (sin absorción entre compañeros).
- Chat público, clasificación y minimapa. El navegador nunca determina la masa, inventario ni monedas.

## Ejecutar
Python 3.11+, instala `pip install -r requirements.txt`, ejecuta `python server.py` o usa iniciar-windows.bat. Abre http://127.0.0.1:8080. Pruebas: `python -m unittest discover -s tests -v`.

## Administración
Configura ADMIN_TOKEN como secreto del entorno y abre /admin. Administra acceso, registro, bans, expulsiones, grants de masa, monedas, poderes, ventajas ilimitadas, tamaño inicial, velocidad, equipos, chat, portales y esporas. Las monedas únicamente se usan dentro del juego; no tienen valor monetario ni compras con dinero real.

Variables: HOST (127.0.0.1; en Render 0.0.0.0), PORT (8080 o asignado por Render), ROOM_CODE (opcional), PUBLIC_ORIGIN (origen exacto HTTPS; se usa RENDER_EXTERNAL_URL si existe), BOTS (4, 0–12), DATA_PATH (por defecto arena.sqlite3), ADMIN_TOKEN (secreto). Cuentas, contraseñas scrypt con salt, inventario, monedas y configuración guardados en SQLite local cada 15 segundos y al administrar/conectar/desconectar. El estado de la partida se reinicia al arrancar. El plan gratuito de Render tiene almacenamiento efímero; las cuentas y reglas pueden perderse al reiniciar/reimplementar. Para durabilidad real necesitas almacenamiento persistente externo. No incluyas archivos SQLite ni secretos en GitHub.

El límite de 32 humanos es de diseño, no una validación de capacidad bajo carga. El alojamiento gratuito puede suspenderse por inactividad.


## Poderes de plasma (v0.5)
Cada poder consume una unidad (excepto el modo ilimitado). Speed acelera durante seis segundos, Recombine elimina los temporizadores de división y atrae células hacia su centro durante cinco segundos; Fusión reúne todas las células instantáneamente cuando la masa total no excede el límite individual. Masa añade un 25% (mínimo 30), Crio ralentiza rivales cercanos salvo aliados y protegidos, y Liberación elimina y evita la ralentización temporal. Valores originales y ajustables: en /admin puedes habilitar poderes, establecer su duración, recarga y precio, entregar unidades individuales o ilimitadas a una cuenta. No se reutilizan recursos ni reglas exactas de otros juegos.


## Actualización v0.6
Cuatro poderes nuevos originales: Freeze inmoviliza a rivales cercanos e impide sus acciones; Anti-freeze elimina tanto la inmovilidad como la ralentización y ofrece inmunidad temporal. Portal crea dos puertas enlazadas, que desaparecen al expirar la duración; pueden atravesarlas todos los jugadores, salvo los inmovilizados. Velo oculta la posición y células ante adversarios (no elimina su nombre de la clasificación); usar otro poder de acción o absorber a un rival revela al jugador. Barrera crea un obstáculo temporal que bloquea a enemigos y permite el paso de su creador y aliados. El panel administra unidades, precio, duración, recargas y disponibilidad de los 14 poderes. No se reproduce el inventario ni los valores o reglas exactas de otro juego.

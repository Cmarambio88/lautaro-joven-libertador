# Lautaro Joven Libertador de Arauco

![Portada del juego](docs/portada.png)

Juego de rol y acción en pixel art, con espíritu de Game Boy Advance. **Basado en el libro de Fernando Alegría**, *Lautaro, joven libertador de Arauco*.

Lautaro empieza como un muchacho a orillas del río Andalién y termina al frente de los suyos en el Mataquito. En el camino conversa con la gente, elige qué responder y suma compañeros que pelean a su lado.

## Jugar

| Dónde | Cómo |
|---|---|
| PC | Abre `index.html` en cualquier navegador. Es un solo archivo y no necesita internet. |
| Android 7 o superior | Copia `descargas/Lautaro-Joven-Libertador.apk` al teléfono, ábrelo y permite instalar apps de esa fuente. No pide permisos. |

## Controles

| Acción | PC | Android |
|---|---|---|
| Moverse | Flechas o WASD | Cruceta |
| Hablar, aceptar, montar | X o Enter | X |
| Atacar | Z o Espacio | Z |
| Tocar el cuerno | C | C |
| Menú: diario, grupo, bolsa, dificultad, etapas | M o Esc | MENÚ |
| Reiniciar la etapa | R | Menú > Etapas |
| Sonido | N | Menú > Sonido |

## Dificultad

| Nivel | Para quién |
|---|---|
| 0 Very easy | Disfrutar la historia |
| 1 Easy | Un viaje tranquilo |
| 2 Normal | La aventura como fue pensada |
| 3 Hard | Más enemigos y más rápidos |
| 4 Very hard | Cada error se paga caro |

Se elige al empezar y se puede cambiar desde el menú.

## La aventura

Son 20 etapas en cuatro partes: *El Conquistador y su paje*, *La insurrección*, *El toqui joven* y *La campaña final*. Hay exploración, sigilo, ritmo, carreras, escoltas, oleadas y duelos con jefes.

Se unen al grupo Ñancu, Tucapel, Chillicán, el perro Trewa, Millaray, Guacolda, Rengo y, según lo que elijas, Orompello o Leucotón. Pueden ir tres a la vez, y cada uno tiene su propia habilidad. Los diálogos se escribieron para el juego. Ñancu, Millaray y Trewa son personajes inventados.

## Para desarrollar

Todo el juego está en `index.html`: JavaScript puro, sin bibliotecas ni imágenes externas.

```
python tools/construir_apk.py    # arma y firma el APK (requiere Pillow; no usa el SDK de Android)
python tools/verificar_apk.py    # revisa ZIP, DEX y firmas
python tools/armar_prueba.py     # crea tests/prueba.html, el juego con el robot de pruebas
```

Con `tests/prueba.html` abierto, en la consola del navegador:

```js
Robot.revisar()      // mapas, textos y rutas de las 20 etapas
Robot.jugar(0, 2)    // juega la etapa 1 en dificultad Normal
```

La clave de firma se crea en `firma/` y no se sube al repositorio. Guárdala: sin ella no se pueden publicar actualizaciones del APK.
# Radar de empleos

Junta empleos de Get on Board, Google Jobs (JSearch) y tus alertas de LinkedIn,
los puntúa según tu perfil y los muestra en una web que se actualiza cada 6 horas.

## Puesta en marcha
1. Creá un repositorio público en GitHub y subí **todo** el contenido de esta carpeta a la rama `main`,
   incluida la carpeta oculta `.github`. Desde la terminal:

       git init -b main
       git add .
       git commit -m "Primera versión"
       git remote add origin https://github.com/TU_USUARIO/radar-empleos.git
       git push -u origin main

2. En el repo: **Settings → Pages → Source: GitHub Actions**.
3. **Actions → Actualizar empleos → Run workflow**. Con esto ya funciona Get on Board.
4. Tu página queda en `https://TU_USUARIO.github.io/radar-empleos/`.

## JSearch (incluye parte de LinkedIn)
1. Creá una cuenta en RapidAPI, buscá "JSearch" y suscribite al plan gratis (Basic).
2. En el repo: **Settings → Secrets and variables → Actions → New repository secret**,
   nombre `RAPIDAPI_KEY`.

El script lo consulta una vez al día: 5 búsquedas × 30 días = 150 consultas.
Si agregás búsquedas, revisá tu cuota.

## Alertas de LinkedIn
1. Creá un Gmail **nuevo**, solo para esto.
2. En LinkedIn, creá alertas de empleo (p. ej. "desarrollador junior", "data analyst", Costa Rica,
   frecuencia diaria). Que lleguen a ese Gmail: agregándolo como correo principal de las
   notificaciones, o con un filtro de reenvío automático desde tu correo actual.
3. En el Gmail nuevo activá la verificación en 2 pasos y creá una **contraseña de aplicación**.
4. Agregá los secrets `GMAIL_USER` y `GMAIL_APP_PASSWORD`.

El lector solo abre el buzón en modo lectura y solo procesa correos de linkedin.com.
Si reenviás los correos, comprobá que el remitente siga siendo LinkedIn.

## Ajustar a tu gusto
Todo está en `config.json`: búsquedas, habilidades y sus pesos, palabras de nivel,
`puntaje_minimo` y `dias_maximos`. Los empleos ya guardados no se vuelven a puntuar:
para recalcular, borrá la lista `empleos` de `docs/jobs.json`.

## Cosas a saber
- **No subás tu CV** ni escribás llaves en el código.
- La página es pública para quien tenga el enlace.
- GitHub apaga las tareas programadas tras 60 días sin actividad; si pasa, se reactivan en Actions.
- Los empleos de Get on Board enlazan a su sitio y muestran la fuente, como piden sus términos.

## Probar en tu compu
    python -m unittest discover -s tests
    python buscar.py
    python -m http.server -d docs 8000   # abrir http://localhost:8000
